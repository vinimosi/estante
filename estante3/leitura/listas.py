"""A lista de leitura em arquivo: guardar no formato do MyAnimeList (XML), e trazer desse formato ou do CSV do Comix.
Trazer é em dois passos: primeiro a Estante diz o que vai acontecer; só depois, com o sim da pessoa, ela guarda."""
import csv
import io
import re
import secrets
import time
import xml.etree.ElementTree as ET
import zlib

from flask import Blueprint, Response, jsonify, request

from . import biblioteca as Bi
from . import obras as O
from .repositorios import NaoDa
from .sinc import trazer

MAIOR, MUITAS = 30 << 20, 20_000
LISTA = {"reading": "Lendo", "completed": "Terminado", "plan to read": "Quero ler", "dropped": "Larguei", "on-hold": "Pausado", "on hold": "Pausado", "1": "Lendo", "2": "Terminado", "3": "Pausado", "4": "Larguei", "6": "Quero ler"}
PARA = {"Lendo": "Reading", "Quero ler": "Plan to Read", "Terminado": "Completed", "Larguei": "Dropped", "Pausado": "On-Hold"}


def numero(t):
    m = re.fullmatch(r"\s*(\d{1,5}(?:[.,]\d{1,3})?)\s*", str(t or ""))
    return float(m[1].replace(",", ".")) if m else 0


def exportar(c):
    raiz = ET.Element("myanimelist")
    info, n = ET.SubElement(raiz, "myinfo"), 0
    for s in c.execute("SELECT s.* FROM series s WHERE NOT s.guardada AND s.tirada_em IS NULL AND NOT (EXISTS (SELECT 1 FROM obra_fontes o WHERE o.serie = s.id AND o.fonte = 'pc') AND s.mu_id IS NULL AND s.mal_id IS NULL) ORDER BY s.nome COLLATE NOCASE"):
        m = ET.SubElement(raiz, "manga")
        for k, x in (("manga_mangadb_id", s["mal_id"] or 0), ("manga_title", s["nome"]), ("my_read_chapters", int(s["lido"] or 0)), ("my_score", round(s["nota"] or 0)),
                     ("my_status", PARA.get(s["lista"]) or ("Reading" if s["lido"] else "Plan to Read")), ("update_on_import", 1)):
            ET.SubElement(m, k).text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(x))
        n += 1
    ET.SubElement(info, "user_export_type").text = "2"  # 2: lista de mangás
    ET.SubElement(info, "user_total_manga").text = str(n)
    ET.indent(raiz)
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(raiz, encoding="utf-8")


def ler(bruto):
    """[{titulo, cap, lista, nota, favorito, mal, mu, al}] de um XML do MyAnimeList (ou .gz) ou de um CSV do Comix."""
    if bruto[:2] == b"\x1f\x8b":
        try:
            bruto = zlib.decompressobj(31).decompress(bruto, MAIOR)
        except zlib.error:
            raise NaoDa("Não consegui ler esse arquivo.") from None
    r = _csv(bruto) if re.match(rb"(\xef\xbb\xbf)?title,chapter,folder", bruto, re.I) else _xml(bruto)
    if not r:
        raise NaoDa("Esse arquivo não tem nenhuma obra.")
    if len(r) > MUITAS:
        raise NaoDa("Esse arquivo tem obras demais.")
    return r


def _xml(bruto):
    if re.search(rb"<!\s*(DOCTYPE|ENTITY)", bruto, re.I) or b"\x00" in bruto:  # uma lista de verdade não tem isso
        raise NaoDa("Não consegui ler esse arquivo.")
    try:
        raiz = ET.fromstring(bruto)
    except (ET.ParseError, ValueError, LookupError):
        raise NaoDa("Não consegui ler esse arquivo. Use a lista em XML do MyAnimeList ou do AniList, ou o CSV do Comix.") from None
    r = []
    for m in raiz.iter("manga"):
        t = lambda *k: next((x.strip() for x in (m.findtext(y) for y in k) if x and x.strip()), "")
        titulo, mal = t("manga_title", "series_title"), t("manga_mangadb_id", "series_mangadb_id")
        if titulo:
            r.append({"titulo": titulo[:300], "cap": numero(t("my_read_chapters")), "lista": LISTA.get(t("my_status").lower()), "nota": min(10, numero(t("my_score"))) or None, "favorito": False,
                      "mal": int(mal) if re.fullmatch(r"[1-9]\d{0,8}", mal) else None, "mu": None, "al": None})
    return r


def _csv(bruto):
    r = []
    csv.field_size_limit(1 << 20)
    try:
        for x in csv.DictReader(io.StringIO(bruto.decode("utf-8-sig", "replace"))):
            acha = lambda k, onde: (lambda m: m and m[1])(re.search(onde, x.get(k) or "", re.I))
            titulo, pasta = (x.get("title") or "").strip(), (x.get("folder") or "").strip()
            mal, al, mu = acha("url_mal", r"myanimelist\.net/manga/(\d{1,9})"), acha("url_al", r"anilist\.co/manga/(\d{1,9})"), acha("url_mu", r"mangaupdates\.com/series/([0-9a-z]{1,12})")
            if titulo:
                r.append({"titulo": titulo[:300], "cap": numero(x.get("chapter")), "lista": LISTA.get(pasta.lower()), "nota": None, "favorito": bool(pasta) and pasta.lower() not in LISTA,
                          "mal": int(mal) if mal else None, "al": int(al) if al else None, "mu": int(mu, 36) if mu else None})  # o código do link é o número da obra em base 36
    except csv.Error:
        raise NaoDa("Não consegui ler esse arquivo.") from None
    return r


def separar(c, itens):
    """Junta cada item a (obra da estante ou None). Vale o número dela nos serviços; sem ele, o nome, se só uma obra tem esse nome."""
    por = {k: {} for k in ("mal_id", "mu_id", "anilist_id")}
    nomes = {}
    for s in c.execute("SELECT id, nome, mal_id, mu_id, anilist_id FROM series WHERE NOT guardada AND tirada_em IS NULL"):
        for k in por:
            if s[k]:
                por[k].setdefault(s[k], s["id"])
        nomes.setdefault(O._igual(s["nome"]), set()).add(s["id"])
    for n in c.execute("SELECT n.serie, n.nome FROM serie_nomes n JOIN series s ON s.id = n.serie WHERE NOT s.guardada AND s.tirada_em IS NULL"):
        nomes.setdefault(O._igual(n["nome"]), set()).add(n["serie"])
    ligadas, novas, duvida, vistas = [], [], [], set()
    for x in itens:
        s = (x["mu"] and por["mu_id"].get(x["mu"])) or (x["mal"] and por["mal_id"].get(x["mal"])) or (x["al"] and por["anilist_id"].get(x["al"]))
        if not s:
            iguais = nomes.get(O._igual(x["titulo"]), set())
            if len(iguais) > 1:
                duvida.append(x["titulo"])
                continue
            s = next(iter(iguais), None)
        quem = s or O._igual(x["titulo"])
        if quem in vistas:  # duas linhas da mesma obra: vale a primeira
            continue
        vistas.add(quem)
        (ligadas if s else novas).append((s, x))
    return ligadas, novas, duvida


def guardar(c, ligadas, novas, agora):
    """O capítulo só avança. Lista, nota e números só entram onde não havia nada."""
    mudaram = 0
    for s, x in ligadas + novas:
        nova = s is None
        if nova:
            s = O.obra_vazia(c, x["titulo"], agora)
            c.execute("INSERT INTO obra_dados VALUES ('serie', ?, 'completar', '0')", (s,))
        a = c.execute("SELECT * FROM series WHERE id=?", (s,)).fetchone()
        campos = {k: x[k] for k in ("lista", "nota") if x[k] and not a[k]}
        if x["cap"] > (a["lido"] or 0):
            campos["cap"] = x["cap"]
        trazer(c, s, campos, agora)
        if "cap" in campos:
            c.execute("UPDATE series SET novo_desde=iif(lido >= disponivel, NULL, novo_desde) WHERE id=?", (s,))
        poe = {k: x[de] for k, de in (("mal_id", "mal"), ("mu_id", "mu"), ("anilist_id", "al")) if x[de] and not a[k] and not c.execute(f"SELECT 1 FROM series WHERE {k}=? AND tirada_em IS NULL AND NOT guardada", (x[de],)).fetchone()}
        if x["favorito"] and not a["favorito"]:
            poe["favorito"] = 1
        if poe:
            c.execute(f"UPDATE series SET {', '.join(k + '=?' for k in poe)} WHERE id=?", (*poe.values(), s))
            Bi.anotar(c, s, *poe)
        mudaram += bool(campos or poe) and not nova
    return mudaram


def rotas(est, banco):
    bp, espera = Blueprint("listas", __name__, url_prefix="/api/lista"), {}

    @bp.before_request
    def com_dados():
        banco()

    @bp.errorhandler(NaoDa)
    def nao_da(e):
        return jsonify({"erro": str(e)}), 409

    @bp.get("")
    def baixar():
        return Response(exportar(est.banco.ler()), mimetype="application/xml", headers={"Content-Disposition": f'attachment; filename="estante-leitura-{time.strftime("%Y-%m-%d")}.xml"'})

    @bp.post("/ver")
    def ver():
        if (request.content_length or 0) > MAIOR:
            raise NaoDa("Esse arquivo é grande demais.")
        itens = ler(request.get_data(cache=False))
        ligadas, novas, duvida = separar(est.banco.ler(), itens)
        espera.clear()
        espera["codigo"], espera["itens"] = secrets.token_hex(8), itens
        c = est.banco.ler()
        lido = {r[0]: r[1] or 0 for r in c.execute("SELECT id, lido FROM series")}
        return jsonify({"codigo": espera["codigo"], "total": len(itens), "tem": len(ligadas), "avancam": sum(x["cap"] > lido[s] for s, x in ligadas), "novas": len(novas), "nomes": [x["titulo"] for _, x in novas[:8]], "duvida": duvida[:50]})

    @bp.post("/por")
    def por():
        b = request.get_json(silent=True) or {}
        if est.trazendo:
            raise NaoDa("Espere a Estante terminar de trazer os dados.")
        if not espera or b.get("codigo") != espera["codigo"]:
            raise NaoDa("Escolha o arquivo de novo.")
        with est.banco.gravar() as c:
            ligadas, novas, duvida = separar(c, espera["itens"])
            if b.get("so_as_minhas"):
                novas = []
            mudaram = guardar(c, ligadas, novas, time.time())
        espera.clear()
        est.avisos.mandar("mudou")
        est.navegador.acordar()
        est.sinc.acordar()
        return jsonify({"novas": len(novas), "mudaram": mudaram, "duvida": len(duvida)})

    return bp

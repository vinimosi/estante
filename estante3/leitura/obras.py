"""Obras achadas numa fonte: guardar na estante, ligar a uma que já existe, atualizar os capítulos, marcar o que foi lido, tirar e devolver."""
import json
import os
import re
import secrets
import threading
import time
import unicodedata
from pathlib import Path

from flask import Blueprint, Response, jsonify, request

from ..jogos import acervo as Ac
from ..jogos import capas
from ..jogos import pastas as P
from ..jogos import servico as jogos
from . import capitulos as C
from . import downloads as B
from . import unir as U
from .catalogo import Catalogo
from .motor import Falha
from .pesquisa import Pesquisa
from .proprias import Pc, WeebCentral
from .repositorios import NaoDa
from .servico import limpar

NOVO = """INSERT INTO series (id, ordem, nome, descricao, autor, publicacao, entrou_em, aqui)
  SELECT ?, coalesce(max(ordem), -1) + 1, ?, ?, ?, ?, ?, 1 FROM series"""


PASTAS, FORA = "estante3.quadrinhos", "estante3.fora_da_procura"


def pastas(est):
    """As pastas de quadrinhos: as que a pessoa escolheu aqui ou, antes disso, as que vieram da Estante 2."""
    if not est.banco:
        return []
    c = est.banco.ler()
    l = Ac.ajuste(c, PASTAS)
    return [x for x in (l if isinstance(l, list) else Ac.ajuste(c, "leitura", {}).get("pastas_quadrinhos") or []) if isinstance(x, str) and x]


def ligar(est):
    """Põe as fontes da própria Estante ao lado das extensões."""
    from .navegador import sites
    est.fontes.juntar([Pc(lambda: pastas(est), est.dados / "leitura/cache"), WeebCentral()], lambda: sites(est.banco.ler()) if est.banco else [])
    est.pesquisa, est.catalogo = Pesquisa(est.fontes, est.avisos), Catalogo()


def _igual(t):
    """O título sem acento, pontuação nem maiúscula. Só para sugerir: nada é juntado por causa dele."""
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKD", str(t)).casefold()) or str(t).strip().casefold()


def parecidas(c, titulos):
    quais, achei = {_igual(t) for t in titulos if t}, {}
    for r in c.execute("SELECT s.id, s.nome, n.nome AS outro, s.capa FROM series s LEFT JOIN serie_nomes n ON n.serie = s.id WHERE NOT s.guardada AND s.tirada_em IS NULL ORDER BY s.ordem"):
        if r["id"] not in achei and quais & {_igual(r["nome"]), _igual(r["outro"] or r["nome"])}:
            achei[r["id"]] = {"id": r["id"], "nome": r["nome"]}
    return list(achei.values())[:6]


def cap_de(c, fonte, chave, capitulo):
    """O capítulo da estante que é este da fonte, para abrir direto no leitor."""
    r = c.execute("SELECT e.cap FROM edicoes e JOIN obra_fontes o ON o.id = e.obra_fonte JOIN series s ON s.id = o.serie WHERE o.fonte=? AND o.chave=? AND e.chave=? AND s.tirada_em IS NULL", (fonte, chave, capitulo)).fetchone()
    return r[0] if r else None


def onde(c, fonte, chave):
    r = c.execute("SELECT o.serie FROM obra_fontes o JOIN series s ON s.id = o.serie WHERE o.fonte=? AND o.chave=? AND s.tirada_em IS NULL", (fonte, chave)).fetchone()
    return r[0] if r else None


def _pedir(fontes, fonte, obra):
    r = limpar(fontes.pedir(fonte, "obra", {"obra": obra}, 90))
    if not isinstance(r, dict) or not isinstance(r.get("obra"), dict) or not isinstance(r.get("capitulos"), list) or not all(isinstance(x, dict) for x in r["capitulos"]):
        raise Falha("extensao", "resposta estranha")
    fim = r.get("endereco")
    return {**obra, **{k: x for k, x in r["obra"].items() if x not in (None, "", [])}, "endereco": fim if isinstance(fim, str) and re.match(r"https?://", fim) else None}, r["capitulos"]


def _listar(c, serie, of, caps, agora):
    havia = c.execute("SELECT vista_em FROM obra_fontes WHERE id=?", (of,)).fetchone()[0]
    antes = c.execute("SELECT disponivel FROM series WHERE id=?", (serie,)).fetchone()[0]
    try:
        r = C.aplicar(c, of, caps, agora)
    except (TypeError, ValueError, KeyError) as e:  # a gravação inteira é desfeita
        raise Falha("extensao", f"lista de capítulos estranha: {type(e).__name__}") from None
    C.resumir(c, serie)
    vai = c.execute("SELECT disponivel FROM series WHERE id=?", (serie,)).fetchone()[0]
    if havia and vai and vai > (antes or 0):
        c.execute("UPDATE series SET novo_desde=? WHERE id=?", (agora, serie))
        c.execute("INSERT INTO novidades (serie, capitulo, em, site, aqui) SELECT ?, ?, ?, fonte, 1 FROM obra_fontes WHERE id=?", (serie, vai, agora, of))
    return r


def guardar(est, fonte, obra, ligar=None, nova=False):
    """Devolve {id} ou {parecidas}: quando já há uma obra com o mesmo nome, a pessoa escolhe."""
    if not isinstance(obra, dict) or not isinstance(obra.get("url"), str) or not obra["url"]:
        raise NaoDa("Essa obra não veio completa da fonte.")
    ja = onde(est.banco.ler(), fonte, obra["url"])
    if ja:
        return {"id": ja}
    o, caps = _pedir(est.fontes, fonte, obra)
    titulo, agora = str(o.get("titulo") or "").strip()[:300], time.time()
    if not titulo:
        raise NaoDa("A fonte não disse o nome dessa obra.")
    outros = [str(x).strip()[:300] for x in o.get("outros_nomes") or [] if str(x).strip()][:40]
    if not ligar and not nova:
        p = parecidas(est.banco.ler(), [titulo, *outros])
        if p:
            return {"parecidas": p}
    with est.banco.gravar() as c:
        ja = onde(c, fonte, obra["url"])  # dois cliques seguidos
        if ja:
            return {"id": ja}
        texto = lambda k, n: str(o.get(k) or "")[:n] or None
        if ligar:
            if not c.execute("SELECT 1 FROM series WHERE id=? AND tirada_em IS NULL", (ligar,)).fetchone():
                raise NaoDa("Essa obra não está mais na estante.")
            s = ligar
            c.execute("UPDATE series SET descricao=coalesce(nullif(descricao, ''), ?), autor=coalesce(nullif(autor, ''), ?), publicacao=coalesce(nullif(publicacao, ''), ?) WHERE id=?",
                      (texto("descricao", 20_000), texto("autor", 300), texto("situacao", 60), s))
        else:
            tirada = c.execute("SELECT s.id FROM obra_fontes o JOIN series s ON s.id = o.serie WHERE o.fonte=? AND o.chave=? AND s.aqui AND s.id NOT IN (SELECT sai FROM unioes WHERE situacao='unida')", (fonte, obra["url"])).fetchone()
            if tirada:  # já esteve aqui: volta com o que foi lido
                c.execute("UPDATE series SET tirada_em=NULL WHERE id=?", (tirada[0],))
                s = tirada[0]
            else:
                s = "l" + secrets.token_hex(8)
                c.execute(NOVO, (s, titulo, texto("descricao", 20_000), texto("autor", 300), texto("situacao", 60), agora))
                c.executemany("INSERT INTO serie_nomes VALUES (?,?,?)", [(s, i, x) for i, x in enumerate(dict.fromkeys(outros))])
                c.executemany("INSERT INTO etiquetas VALUES ('serie', ?, 'genero', ?, ?)", [(s, i, x) for i, x in enumerate(dict.fromkeys(str(x)[:80] for x in (o.get("generos") or [])[:40]))])
        of = c.execute("SELECT id FROM obra_fontes WHERE serie=? AND fonte=? AND chave=?", (s, fonte, obra["url"])).fetchone()
        dados = json.dumps({k: o.get(k) for k in ("titulo", "capa", "endereco")}, ensure_ascii=False)
        if of:
            of = of[0]
        else:
            primeira = not c.execute("SELECT 1 FROM obra_fontes WHERE serie=? AND principal", (s,)).fetchone()
            of = c.execute("INSERT INTO obra_fontes (serie, fonte, chave, titulo, dados, memo, origem, principal) VALUES (?,?,?,?,?,?,'pessoa',?)",
                           (s, fonte, obra["url"], titulo, dados, json.dumps(o.get("memo"), ensure_ascii=False), primeira)).lastrowid
        r = _listar(c, s, of, caps, agora)
    _capa(est, s, fonte, o.get("capa"))
    est.avisos.mandar("mudou")
    return {"id": s, "confirmar": r["confirmar"]}


def _capa(est, s, fonte, url):
    _por_capa(est, s, "fonte", lambda: est.fontes.imagem(fonte, "", url, 20)[0] if url else None)


def _por_capa(est, s, de, pegar):
    """Só na obra que ainda não tem. Sem capa ela continua guardada: a tela escreve o nome."""
    if not est.banco.ler().execute("SELECT capa FROM series WHERE id=?", (s,)).fetchone()[0]:
        por_capa(est, s, de, pegar)


def por_capa(est, s, de, pegar, sua=False):
    """Troca a capa; a de antes continua no disco. sua: escolhida pela pessoa, e nada mais troca. Devolve se deu certo."""
    try:
        bruto = pegar()
        linha = bruto and capas.por_no_disco(est.dados / "capas", s, bruto)
    except (Falha, OSError):
        return False
    if linha:
        with est.banco.gravar() as c:
            c.execute("INSERT OR REPLACE INTO capas VALUES (?,?,?,?,?,?,?)", linha)
            c.execute("UPDATE series SET capa=?, capa_de=?, capa_manual=? WHERE id=?", (linha[0], de, int(sua), s))
            if sua:
                for k in ("capa", "capa_de", "capa_manual"):
                    Ac.anotar(c, "serie:" + s, k)
    return bool(linha)


def atualizar(est, serie, pular=(), avisar=True):
    """Pergunta a cada fonte da obra. Uma que falha não atrapalha as outras."""
    r = {"novos": 0, "incompletas": [], "falhas": [], "vistas": 0, "puladas": []}
    for of in est.banco.ler().execute("SELECT * FROM obra_fontes WHERE serie=? AND fonte NOT LIKE 'site:%' ORDER BY principal DESC, id", (serie,)).fetchall():
        nome = est.fontes.nome(of["fonte"])
        if of["fonte"] in pular:
            r["puladas"].append(of["fonte"])
            continue
        try:
            o, caps = _pedir(est.fontes, of["fonte"], {**json.loads(of["dados"] or "{}"), "url": of["chave"], "memo": json.loads(of["memo"] or "null")})
            with est.banco.gravar() as c:
                x = _listar(c, serie, of["id"], caps, time.time())
                c.execute("UPDATE obra_fontes SET memo=?, dados=? WHERE id=?", (json.dumps(o.get("memo"), ensure_ascii=False), json.dumps({k: o.get(k) for k in ("titulo", "capa", "endereco")}, ensure_ascii=False), of["id"]))
                c.execute("UPDATE OR IGNORE obra_fontes SET chave=? WHERE id=?", (o["url"], of["id"]))  # uma pasta do computador que trocou de nome
            r["novos"] += len(x["novos"])
            r["vistas"] += 1
            if x["incompleta"]:
                r["incompletas"].append(nome)
        except Falha as f:
            r["falhas"].append({"id": of["fonte"], "fonte": nome, "frase": str(f), "codigo": f.codigo})
    if avisar:
        est.avisos.mandar("mudou")
    return r


def separar(est, of):
    """Desfaz uma ligação: a fonte vira uma obra à parte, com a leitura dos capítulos dela. A obra de antes fica como estava."""
    with est.banco.gravar() as c:
        o = c.execute("SELECT o.*, s.nome, s.descricao, s.autor, s.publicacao, s.capa FROM obra_fontes o JOIN series s ON s.id = o.serie WHERE o.id=? AND o.origem='pessoa'", (of,)).fetchone()
        if not o or c.execute("SELECT count(*) FROM obra_fontes WHERE serie=?", (o["serie"],)).fetchone()[0] < 2:
            raise NaoDa("Essa obra só tem esta fonte.")
        s = "l" + secrets.token_hex(8)
        c.execute(NOVO, (s, o["titulo"] or o["nome"], o["descricao"], o["autor"], o["publicacao"], time.time()))
        c.execute("UPDATE series SET capa=? WHERE id=?", (o["capa"], s))
        for cap in c.execute("SELECT DISTINCT c.* FROM caps c JOIN edicoes e ON e.cap = c.id WHERE e.obra_fonte=?", (of,)).fetchall():
            novo = c.execute("INSERT INTO caps (serie, temporada, volume, numero, rotulo, leitura, leitura_de, lido_em) VALUES (?,?,?,?,?,?,?,?)", (s, *(cap[k] for k in ("temporada", "volume", "numero", "rotulo", "leitura", "leitura_de", "lido_em")))).lastrowid
            c.execute("UPDATE edicoes SET cap=? WHERE cap=? AND obra_fonte=?", (novo, cap["id"], of))
            c.execute("UPDATE baixados SET cap=? WHERE cap=? AND edicao IN (SELECT id FROM edicoes WHERE obra_fonte=?)", (novo, cap["id"], of))
        c.execute("UPDATE obra_fontes SET serie=?, principal=1 WHERE id=?", (s, of))
        c.execute("UPDATE obra_fontes SET principal=1 WHERE id=(SELECT min(id) FROM obra_fontes WHERE serie=?) AND NOT EXISTS (SELECT 1 FROM obra_fontes WHERE serie=? AND principal)", (o["serie"], o["serie"]))
        C.resumir(c, s)
        c.execute("UPDATE series SET disponivel=(SELECT max(ultimo) FROM serie_sites WHERE serie=?1) WHERE id=?1", (o["serie"],))
        C.resumir(c, o["serie"])
    est.avisos.mandar("mudou")
    return s


def criar_obra(c, o):
    """Uma obra com os dados de um catálogo, ainda sem fonte."""
    s = obra_vazia(c, o["titulo"] or "Sem nome", time.time())
    _completar(c, s, o)
    nomes_e_generos(c, s, o)
    return s


def obra_vazia(c, nome, agora):
    s = "l" + secrets.token_hex(8)
    c.execute(NOVO, (s, nome, None, None, None, agora))
    return s


def nomes_e_generos(c, s, o):
    """Só para a obra que ainda não tem nenhum."""
    if not c.execute("SELECT 1 FROM serie_nomes WHERE serie=?", (s,)).fetchone():
        c.executemany("INSERT INTO serie_nomes VALUES (?,?,?)", [(s, i, x) for i, x in enumerate(dict.fromkeys(o["outros_nomes"]))])
    if not c.execute("SELECT 1 FROM etiquetas WHERE tipo='serie' AND obra=? AND grupo='genero'", (s,)).fetchone():
        c.executemany("INSERT INTO etiquetas VALUES ('serie', ?, 'genero', ?, ?)", [(s, i, x) for i, x in enumerate(dict.fromkeys(o["generos"]))])


def do_catalogo(est, mu_id, nova=False):
    """Guarda uma obra do MangaUpdates, ainda sem fonte. Devolve {id} ou {parecidas}."""
    ja = lambda c: c.execute("SELECT id FROM series WHERE mu_id=? AND tirada_em IS NULL AND NOT guardada", (mu_id,)).fetchone()
    tem = ja(est.banco.ler())
    if tem:
        return {"id": tem[0]}
    o = est.catalogo.obra(mu_id)
    if not nova:
        p = parecidas(est.banco.ler(), [o["titulo"], *o["outros_nomes"]])
        if p:
            return {"parecidas": p}
    with est.banco.gravar() as c:
        tem = ja(c)
        if tem:
            return {"id": tem[0]}
        tirada = c.execute("SELECT id FROM series WHERE mu_id=? AND aqui AND tirada_em IS NOT NULL AND id NOT IN (SELECT sai FROM unioes WHERE situacao='unida')", (mu_id,)).fetchone()
        if tirada:
            c.execute("UPDATE series SET tirada_em=NULL WHERE id=?", (tirada[0],))
            est.avisos.mandar("mudou")
            return {"id": tirada[0]}
        s = criar_obra(c, o)
    _por_capa(est, s, "MangaUpdates", lambda: est.catalogo.capa(o["capa"])[0] if o["capa"] else None)
    est.avisos.mandar("mudou")
    return {"id": s}


def _completar(c, s, o):
    """Só preenche o que está vazio."""
    novos = {"mu_id": o.get("mu_id"), "mal_id": o.get("mal_id"), "pagina_mu": o.get("pagina"), "tipo": o["tipo"], "ano": o["ano"], "nota_mu": o.get("nota"), "votos_mu": o.get("votos"), "disponivel": o["ultimo"], "descricao": o["descricao"], "autor": o["autor"], "publicacao": o["situacao"]}
    c.execute(f"UPDATE series SET {', '.join(f'{k}=coalesce(nullif({k}, {chr(39) * 2}), ?)' for k in novos)} WHERE id=?", (*novos.values(), s))


def ligar_catalogo(est, serie, mu_id):
    """Diz qual obra do MangaUpdates é esta, e preenche o que falta."""
    o = est.catalogo.obra(mu_id)
    with est.banco.gravar() as c:
        s = c.execute("SELECT mu_id FROM series WHERE id=? AND tirada_em IS NULL", (serie,)).fetchone()
        if not s:
            raise NaoDa("Essa obra não está mais na estante.")
        if s["mu_id"] and s["mu_id"] != mu_id:
            raise NaoDa("Esta obra já está ligada a outra do MangaUpdates.")
        _completar(c, serie, o)
        Ac.anotar(c, "serie:" + serie, "mu_id")
    est.sinc.acordar()
    _por_capa(est, serie, "MangaUpdates", lambda: est.catalogo.capa(o["capa"])[0] if o["capa"] else None)
    est.avisos.mandar("mudou")
    return {"id": serie}


def endereco(est, of, edicao=None):
    """O endereço de uma obra ou de um capítulo no site dele, para abrir no navegador."""
    c = est.banco.ler()
    o = c.execute("SELECT * FROM obra_fontes WHERE id=?", (of,)).fetchone()
    e = edicao and c.execute("SELECT * FROM edicoes WHERE id=? AND obra_fonte=?", (edicao, of)).fetchone()
    if not o or edicao and not e:
        raise NaoDa("Isso não está mais na estante.")
    if "endereco" in est.fontes.sabe(o["fonte"]):
        d = {"obra": {"url": o["chave"], "memo": json.loads(o["memo"] or "null")}}
        if e:
            d["capitulo"] = {"url": e["chave"], "numero": e["numero"], "memo": json.loads(e["memo"] or "null")}
        u = est.fontes.pedir(o["fonte"], "endereco", d)
    else:
        u = None if e else json.loads(o["dados"] or "{}").get("endereco")
    if not u or not re.match(r"https?://[^\s\"'<>\\]+$", u):
        raise NaoDa("A Estante não sabe o endereço disso no site.")
    return u


def abrir_no_navegador(u, navegador=""):
    """No navegador onde a extensão da Estante está, para a leitura contar; sem ele, no de sempre."""
    exe = {"edge": "msedge.exe", "chrome": "chrome.exe"}.get(navegador)
    try:
        if exe:
            return os.startfile(exe, arguments=f'"{u}"')
    except OSError:
        pass
    os.startfile(u)


def pagina(c, fontes, serie):
    """O que a página da obra mostra: as fontes e os capítulos, com as edições de cada um."""
    ofs = [{"id": r["id"], "fonte": r["fonte"], "nome": fontes.nome(r["fonte"]), "sabe": sorted(fontes.sabe(r["fonte"])), "endereco": json.loads(r["dados"] or "{}").get("endereco") or "", "abre": bool(json.loads(r["dados"] or "{}").get("endereco")) or r["fonte"].startswith("site:") and bool(r["chave"]), "titulo": r["titulo"], "chave": r["chave"], "memo": json.loads(r["memo"] or "null"), "situacao": r["situacao"], "vista_em": r["vista_em"],
            "principal": bool(r["principal"]), "site": r["fonte"].startswith("site:"), "sua": r["origem"] == "pessoa"} for r in c.execute("SELECT * FROM obra_fontes WHERE serie=? ORDER BY principal DESC, id", (serie,))]
    eds = {}
    for e in c.execute("SELECT e.* FROM edicoes e JOIN obra_fontes o ON o.id = e.obra_fonte WHERE o.serie=? ORDER BY e.na_fonte = 'disponivel' DESC, o.principal DESC, e.ordem", (serie,)):
        eds.setdefault(e["cap"], []).append({"id": e["id"], "of": e["obra_fonte"], "url": e["chave"], "nome": e["nome"], "grupos": json.loads(e["grupos"] or "[]"), "saiu_em": e["saiu_em"], "na_fonte": e["na_fonte"], "trancado": e["acesso"] == "trancado", "memo": json.loads(e["memo"] or "null")})
    juntas = [dict(r) for r in c.execute("SELECT u.id, u.em, s.nome FROM unioes u JOIN series s ON s.id = u.sai WHERE u.fica=? AND u.situacao='unida' ORDER BY u.id DESC", (serie,))]
    em = c.execute("SELECT u.id, u.fica, s.nome FROM unioes u JOIN series s ON s.id = u.fica WHERE u.sai=? AND u.situacao='unida'", (serie,)).fetchone()
    return {"juntas": juntas, "juntada_a": dict(em) if em else None, "fontes": ofs, "caps": [{k: x[k] for k in ("id", "temporada", "volume", "numero", "rotulo", "leitura")} | {"edicoes": eds.get(x["id"], [])} for x in C.lista(c, serie)], "baixados": B.dos_capitulos(c, serie)}


def rotas(est, banco):
    bp = Blueprint("obras", __name__, url_prefix="/api/leitura")
    voltas, trava = {}, threading.Lock()  # marcações que ainda dá para desfazer

    @bp.errorhandler(NaoDa)
    def nao_da(e):
        return jsonify({"erro": str(e)}), 409

    @bp.errorhandler(Falha)
    def falha(e):
        return jsonify({"erro": str(e), "codigo": e.codigo, "fonte": e.fonte}), 502

    @bp.before_request
    def com_dados():
        banco()

    def corpo():
        b = request.get_json(silent=True)
        return b if isinstance(b, dict) else {}

    def existe(serie):
        if not est.banco.ler().execute("SELECT 1 FROM series WHERE id=?", (serie,)).fetchone():
            raise NaoDa("Essa obra não está na estante.")

    @bp.get("/onde")
    def esta():
        fonte, chave, cap = (request.args.get(k, "") for k in ("fonte", "chave", "capitulo"))
        return jsonify({"id": onde(est.banco.ler(), fonte, chave), **({"cap": cap_de(est.banco.ler(), fonte, chave, cap)} if cap else {})})

    @bp.post("/obras")
    def por():
        b = corpo()
        return jsonify(guardar(est, str(b.get("fonte")), b.get("obra"), b.get("ligar"), b.get("nova") is True))

    @bp.post("/<serie>/atualizar")
    def ver_novos(serie):
        from . import lancamentos
        existe(serie)
        r = atualizar(est, serie)
        if est.banco.ler().execute("SELECT mu_id FROM series WHERE id=?", (serie,)).fetchone()[0] and not est.banco.ler().execute("SELECT 1 FROM obra_fontes WHERE serie=? AND fonte NOT LIKE 'site:%'", (serie,)).fetchone():
            r["novos"] += lancamentos.renovar(est, serie)  # lida no navegador, ou sem fonte: quem sabe é o MangaUpdates
            est.avisos.mandar("mudou")
        return jsonify(r)

    @bp.post("/<serie>/dados")
    def dados_de_novo(serie):
        from . import lancamentos
        existe(serie)
        lancamentos.renovar(est, serie, True)
        est.avisos.mandar("mudou")
        return jsonify({"ok": True})

    @bp.post("/<serie>/capa")
    def sua_capa(serie):
        existe(serie)
        if (request.content_length or 0) > capas.MAIOR:
            raise NaoDa("Essa imagem é grande demais.")
        if not por_capa(est, serie, "voce", lambda: request.get_data(cache=False), True):
            raise NaoDa("Não consegui abrir essa imagem. Use JPG, PNG ou WebP.")
        est.avisos.mandar("mudou")
        return jsonify({"ok": True})

    @bp.post("/<serie>/marcar")
    def marcar(serie):
        b = corpo()
        ids, leitura = b.get("caps"), b.get("leitura")
        if leitura not in ("lido", "nao_lido") or not isinstance(ids, list) or not ids or not all(type(i) is int for i in ids):
            raise NaoDa("Escolha os capítulos antes.")
        existe(serie)
        with est.banco.gravar() as c:
            s = c.execute("SELECT lido, lido_em FROM series WHERE id=?", (serie,)).fetchone()
            antes = C.marcar(c, serie, ids, leitura, time.time(), b.get("ate_aqui") is True)
            C.resumir(c, serie, time.time())
        est.sinc.acordar()
        volta = secrets.token_hex(6)
        with trava:
            voltas[volta] = (serie, antes, tuple(s))
            while len(voltas) > 20:
                voltas.pop(next(iter(voltas)))
        est.avisos.mandar("mudou")
        return jsonify({"mudaram": len(antes), "volta": volta})

    @bp.post("/desfazer")
    def desfazer():
        with trava:
            v = voltas.pop(corpo().get("volta"), None)
        if not v:
            raise NaoDa("Não dá mais para desfazer isso.")
        est.sinc.acordar()
        with est.banco.gravar() as c:
            C.desfazer(c, v[1])
            c.execute("UPDATE series SET lido=?, lido_em=? WHERE id=?", (*v[2], v[0]))
        est.avisos.mandar("mudou")
        return jsonify({"ok": True})

    @bp.post("/<serie>/tirar")
    def tirar(serie):
        """Sai da vista com tudo guardado, e dá para devolver."""
        existe(serie)
        with est.banco.gravar() as c:
            if c.execute("SELECT 1 FROM unioes WHERE sai=? AND situacao='unida'", (serie,)).fetchone():
                raise NaoDa("Esta obra está junta com outra. Desfaça a união para ela voltar.")
            c.execute("UPDATE series SET tirada_em=? WHERE id=?", (None if corpo().get("devolver") else time.time(), serie))
        est.avisos.mandar("mudou")
        return jsonify({"ok": True})

    # ------------------------------------------------------------ procurar em várias fontes
    def fora():
        l = Ac.ajuste(est.banco.ler(), FORA)
        return l if isinstance(l, list) else ["weebcentral"]  # um site só entra na procura quando a pessoa escolhe

    @bp.get("/procura")
    def procura():
        c, f, s = est.banco.ler(), fora(), est.pesquisa.situacao()
        for x in s["fontes"] if s else ():
            for o in x["obras"]:
                o["na_estante"] = onde(c, x["fonte"], o["url"])
        return jsonify({"procura": s, "fontes": [{"id": x, "nome": est.fontes.nome(x), "idioma": est.fontes.idioma(x), "dentro": x not in f} for x in est.fontes.para_procurar()]})

    @bp.post("/procura")
    def procurar():
        b, f = corpo(), fora()
        t, c = str(b.get("texto") or "").strip()[:200], est.banco.ler()
        if not t:
            raise NaoDa("Escreva o nome da obra.")
        quais = [x for x in est.fontes.para_procurar() if x not in f]
        if not quais:
            raise NaoDa("Nenhuma fonte está escolhida para procurar.")
        outros = [r[0] for r in c.execute("SELECT nome FROM (SELECT nome, -1 AS ordem FROM series WHERE id=?1 UNION SELECT nome, ordem FROM serie_nomes WHERE serie=?1) ORDER BY ordem", (b.get("serie"),))]
        # só nomes em letras latinas: é nelas que as fontes escrevem os títulos
        titulos = {_igual(x): x for x in reversed([t, *(x for x in outros if re.search(r"[a-zA-Z]{2}", x))])}
        return jsonify({"id": est.pesquisa.comecar([t, *(x for x in reversed(list(titulos.values())) if _igual(x) != _igual(t))], quais)})

    @bp.post("/procura/parar")
    def parar():
        est.pesquisa.parar()
        return jsonify({"ok": True})

    @bp.post("/procura/de-novo")
    def procurar_de_novo():
        est.pesquisa.de_novo(str(corpo().get("fonte")))
        return jsonify({"ok": True})

    @bp.put("/procura/fontes")
    def escolher_fontes():
        b, l = corpo(), fora()
        f = str(b.get("fonte"))
        with est.banco.gravar() as c:
            Ac.guardar_ajuste(c, FORA, [x for x in l if x != f] + ([] if b.get("dentro") else [f]))
        return jsonify({"ok": True})

    # ------------------------------------------------------------ pastas de quadrinhos
    @bp.post("/pastas")
    def nova_pasta():
        p = jogos.escolher("pasta", "Escolha a pasta com os seus quadrinhos")
        if not p:
            return jsonify({"desistiu": True})
        l = pastas(est)
        if not os.path.isdir(p) or Path(p).parent == Path(p):
            raise NaoDa("Escolha a pasta onde ficam os quadrinhos, e não o disco inteiro.")
        if P.norm_path(p) in {P.norm_path(x) for x in l}:
            raise NaoDa("A Estante já acompanha essa pasta.")
        with est.banco.gravar() as c:
            Ac.guardar_ajuste(c, PASTAS, [*l, p])
        est.fontes.vez += 1
        return jsonify({"ok": True})

    @bp.delete("/pastas")
    def tirar_pasta():
        """Deixa de acompanhar. As obras guardadas e o que foi lido continuam."""
        q = P.norm_path(str(corpo().get("caminho")))
        with est.banco.gravar() as c:
            Ac.guardar_ajuste(c, PASTAS, [x for x in pastas(est) if P.norm_path(x) != q])
        est.fontes.vez += 1
        return jsonify({"ok": True})

    @bp.post("/abrir")
    def abrir():
        b = corpo()
        from .navegador import navegador
        abrir_no_navegador(endereco(est, b.get("obra_fonte"), b.get("edicao")), navegador(est.banco.ler()))
        return jsonify({"ok": True})

    # ------------------------------------------------------------ obras repetidas
    @bp.get("/repetidas")
    def repetidas():
        return jsonify(U.repetidas(est.banco.ler(), _igual))

    @bp.post("/<serie>/juntar")
    def juntar(serie):
        ids = corpo().get("com")
        if not isinstance(ids, list) or not ids or not all(isinstance(i, str) for i in ids):
            raise NaoDa("Escolha a obra que é a mesma.")
        with est.banco.gravar() as c:  # ou juntam todas, ou nenhuma
            r = [U.unir(c, serie, i, time.time()) for i in dict.fromkeys(ids)]
        est.avisos.mandar("mudou")
        return jsonify({"id": serie, "unioes": [x["id"] for x in r], "separados": any(x["separados"] for x in r)})

    @bp.post("/juntar/desfazer")
    def desfazer_uniao():
        ids = corpo().get("unioes")
        if not isinstance(ids, list) or not all(type(i) is int for i in ids):
            raise NaoDa("Essas obras já não estão juntas.")
        with est.banco.gravar() as c:
            for i in sorted(ids, reverse=True):
                U.desfazer(c, i, time.time())
        est.avisos.mandar("mudou")
        return jsonify({"ok": True})

    @bp.post("/repetidas/nao")
    def nao_sao():
        ids = corpo().get("ids")
        if not isinstance(ids, list) or len(ids) < 2 or not all(isinstance(i, str) for i in ids):
            raise NaoDa("Escolha as obras antes.")
        with est.banco.gravar() as c:
            U.nao_sao(c, ids, time.time())
        return jsonify({"ok": True})

    # ------------------------------------------------------------ catálogo
    @bp.get("/catalogo")
    def catalogo():
        t = request.args.get("texto", "").strip()[:200]
        r = est.catalogo.buscar(t, max(1, request.args.get("pagina", 1, int))) if t else {"obras": [], "mais": False}
        tem = {x[0]: x[1] for x in est.banco.ler().execute("SELECT mu_id, id FROM series WHERE mu_id IS NOT NULL AND tirada_em IS NULL AND NOT guardada")}
        return jsonify({**r, "obras": [{**o, "na_estante": tem.get(o["mu_id"])} for o in r["obras"]]})

    @bp.get("/catalogo/<int:mu>")
    def do_mu(mu):
        tem = est.banco.ler().execute("SELECT id FROM series WHERE mu_id=? AND tirada_em IS NULL AND NOT guardada", (mu,)).fetchone()
        return jsonify({**est.catalogo.obra(mu), "na_estante": tem[0] if tem else None})

    @bp.post("/catalogo/<int:mu>")
    def guardar_do_mu(mu):
        b = corpo()
        return jsonify(ligar_catalogo(est, b["ligar"], mu) if isinstance(b.get("ligar"), str) else do_catalogo(est, mu, b.get("nova") is True))

    @bp.get("/catalogo/capa")
    def capa_do_mu():
        b, t = est.catalogo.capa(request.args.get("nome", ""))
        return Response(b, mimetype=t, headers={"Cache-Control": "private, max-age=86400"})

    @bp.post("/separar")
    def separa():
        return jsonify({"id": separar(est, corpo().get("obra_fonte"))})

    return bp

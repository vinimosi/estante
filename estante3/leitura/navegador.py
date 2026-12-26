"""O que a pessoa lê nos sites, contado pela extensão do navegador (pasta `extensao/`).

A extensão manda o endereço aberto e o que a página mostra; aqui isso vira obra, capítulo lido, posição e capítulo novo, no mesmo lugar do que
é lido dentro da Estante. Os caminhos e as respostas são os da Estante 2: a mesma extensão conversa com as duas enquanto você tiver as duas.
Só a extensão da Estante alcança estes caminhos (ID, conferido em servidor.py), e só estes."""
import html
import json
import math
import os
import re
import time
import urllib.parse
from pathlib import Path

from flask import Blueprint, jsonify, request

from ..jogos import acervo as Ac
from . import capitulos as C
from . import obras as O
from . import lancamentos as L
from . import repositorios as R
from .motor import Falha
from .novos import PODE_TER_NOVO, lancamentos, na_hora
from .repositorios import NaoDa
from .vigia import Vigia

ID = "fgibofnnkoakhoolflmhnadfpbmlbflf"  # sai da "key" em extensao/manifest.json: o navegador dá sempre este número à extensão da Estante
PASTA = Path(__file__).resolve().parents[2] / "extensao"
# tudo por POST, até o que só lê: é quando o navegador diz, no Origin, qual extensão está pedindo
ROTAS = {"/api/leitura/sites", "/api/leitura/para-verificar", "/api/leitura/minhas", "/api/leitura/posicao", "/api/leitura/para-buscar",
         "/api/leitura/progresso", "/api/leitura/lista-site", "/api/leitura/busca-site"}
SITES, VISTA, PREFERIDO = "estante3.sites", "estante3.extensao", "estante3.site_preferido"
DE_NOVO, TENTATIVAS = 7 * 86400, 4  # obra procurada num site sem achar: só de novo depois de uma semana

# As regras dos sites conhecidos, no formato do navegador. Precisam ser iguais às do PADRAO de extensao/background.js. Nenhum vem ligado.
CONHECIDOS = [
    {"chave": "comix", "nome": "Comix", "dominio": "comix.ws", "antigos": ["comix.to"],
     "capitulo": r"^/title/(?<slug>[^/]+)/\d+-chapter-(?<num>\d+(?:\.\d+)?)", "serie": r"^/title/(?<slug>[^/]+?)/?$", "modelo_serie": "/title/{slug}", "modelo_capitulo": "",
     "lista": {"endereco": "/user?tab=titles", "caminho": r"^/user/?$", "parametro": "tab=titles", "cartao": "a.card[href^='/title/']", "titulo": ".card__title",
               "capitulos": ".card__ch", "proxima": "button[aria-label='Next page']", "pagina_ativa": ".npager__num.is-active"},
     "atualizacoes": {"endereco": "/", "codigo": "hid", "numero": "latestChapter"},
     "busca": {"campo": "form.search__form input", "resultado": ".search-pop a.search-pop__item-link", "codigo_no_endereco": True, "espera": 8}, "paginas": ".rpage-page"},
    {"chave": "asura", "nome": "Asura Scans", "dominio": "asurascans.com", "antigos": ["asuracomic.net"],
     "capitulo": r"^/(?:comics|series)/(?<slug>[^/]+?)(?:-(?=[a-f]*\d)[0-9a-f]{8})?/chapter/(?<num>\d+(?:\.\d+)?)",
     "serie": r"^/(?:comics|series)/(?<slug>[^/]+?)(?:-(?=[a-f]*\d)[0-9a-f]{8})?/?$", "modelo_serie": "/comics/{slug}", "modelo_capitulo": "/comics/{slug}/chapter/{n}",
     "atualizacoes": {"endereco": "/"}},
    {"chave": "demonic", "nome": "Demonic Scans", "dominio": "demonicscans.org", "antigos": [],
     "capitulo": r"^/title/(?<slug>[^/]+)/chapter/(?<num>\d+(?:\.\d+)?)",
     "capitulo_extra": r"^/chaptered\.php\?(?=.*\bmanga=(?<slug>\d+))(?=.*\bchapter=(?<num>\d+(?:\.\d+)?))",
     "serie": r"^/manga/(?<slug>[^/?]+?)/?$", "modelo_serie": "/manga/{slug}", "modelo_capitulo": "/title/{slug}/chapter/{n}/1", "atualizacoes": {"endereco": "/lastupdates.php"}}]
REGRAS = ("capitulo", "capitulo_extra", "serie", "modelo_serie", "modelo_capitulo", "lista", "atualizacoes", "paginas", "busca")
GENERICO = r"(?:chapter|chapitre|capitulo|cap[ií]tulo|episode|ch)[-_/ ]?(?<num>\d+(?:\.\d+)?)"
PALAVRA = r"(?:chapter|chapitre|capitulo|cap[ií]tulo|episode|ch)"
TIPO_NO_NOME = re.compile(r"(?:MANHWA|MANHUA|MANGA|OTHER|NOVEL|ONE[- ]?SHOT|DOUJINSHI|WEBTOON|COMIC)\s*(?:[·•|-].*)?$")
VIVAS = "NOT s.guardada AND s.tirada_em IS NULL"


# ---------------------------------------------------------------- os sites
def sites(c):
    """Os que a pessoa escolheu aqui ou, antes disso, os que vieram da Estante 2. As regras dos conhecidos são sempre as desta versão."""
    l, r = Ac.ajuste(c, SITES), []
    for s in l if isinstance(l, list) else Ac.ajuste(c, "leitura", {}).get("sites") or []:
        if not isinstance(s, dict) or not s.get("chave") or not s.get("dominio"):
            continue
        s, p = dict(s), next((p for p in CONHECIDOS if p["chave"] == s["chave"]), None)
        s["antigos"] = [d for d in s.get("antigos") or [] if isinstance(d, str)]
        if p:
            s.update({k: p.get(k, "") for k in REGRAS})
            if s["dominio"] in p["antigos"]:  # o site mudou de endereço: quem já o tinha na lista vai junto
                s["dominio"] = p["dominio"]
            s["antigos"] = [d for d in dict.fromkeys([*s["antigos"], *p["antigos"], p["dominio"]]) if d != s["dominio"]]
        r.append({"nome": s["dominio"], **s})
    return r


def preferido(c):
    """O site onde a pessoa prefere abrir os capítulos: o escolhido aqui ou o que veio da Estante 2. Vazio: o principal de cada obra."""
    x = Ac.ajuste(c, PREFERIDO)
    x = x if isinstance(x, str) else str(Ac.ajuste(c, "leitura", {}).get("preferido") or "")
    return x if any(s["chave"] == x for s in sites(c)) else ""


def proximo(c, serie):
    """O próximo capítulo a ler num site: {of, ed, numero, nome, metade}. Sem ed, a Estante ainda não viu o endereço do capítulo, e abre a página da obra.
    None: não há site, ou não há capítulo depois do último lido."""
    ss, s = {"site:" + x["chave"]: x for x in sites(c)}, c.execute("SELECT * FROM series WHERE id=?", (serie,)).fetchone()
    ofs = [o for o in c.execute("SELECT * FROM obra_fontes WHERE serie=? AND fonte LIKE 'site:%'", (serie,)) if o["fonte"] in ss]
    if not ofs:
        return None
    eds, pref = {}, "site:" + preferido(c)
    for e in c.execute("SELECT e.id, e.obra_fonte, k.id AS cap, k.numero, k.leitura FROM edicoes e JOIN caps k ON k.id = e.cap JOIN obra_fontes o ON o.id = e.obra_fonte "
                       "WHERE o.serie=? AND o.fonte LIKE 'site:%' AND k.temporada IS NULL AND k.numero IS NOT NULL AND e.na_fonte <> 'removido'", (serie,)):
        eds.setdefault(e["numero"], {})[e["obra_fonte"]] = e
    maior = {o["id"]: max((n for n, x in eds.items() if o["id"] in x), default=-1) for o in ofs}
    ofs.sort(key=lambda o: (o["fonte"] != pref, not o["principal"], -maior[o["id"]]))
    diz = lambda o, n, ed, metade=False: {"of": o["id"], "ed": ed, "numero": n, "nome": ss[o["fonte"]]["nome"], "metade": metade}
    meio = c.execute("SELECT k.numero, p.edicao FROM cap_posicoes p JOIN caps k ON k.id = p.cap WHERE k.serie=? AND k.leitura='andamento' ORDER BY p.em DESC LIMIT 1", (serie,)).fetchone()
    if meio and meio["numero"] in eds:
        x = eds[meio["numero"]]
        o = next((o for o in ofs if o["id"] in x and x[o["id"]]["id"] == meio["edicao"]), None) or next(o for o in ofs if o["id"] in x)  # continua no site onde parou
        return diz(o, meio["numero"], x[o["id"]]["id"], True)
    n = min((k for k in eds if s["lido"] is None or k > s["lido"]), default=1.0 if s["lido"] is None else math.floor(s["lido"]) + 1.0)
    for o in ofs:
        if o["id"] in eds.get(n, {}):
            return diz(o, n, eds[n][o["id"]]["id"])
    if s["disponivel"] is not None and n > s["disponivel"]:
        return None
    if s["publicacao"] == "Completa" and max(maior.values()) > 0 and n > max(maior.values()) and s["traducao_completa"]:
        return None  # acabou, e nenhum site tem esse capítulo
    return diz(ofs[0], n, None)


def _host(u):
    h = (u.hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def por_site(c, endereco):
    """Acrescenta um site. Os conhecidos são reconhecidos pelo endereço; nos outros, o capítulo é achado por "chapter-12" e parecidos."""
    t = str(endereco or "").strip().lower()
    try:
        dom = _host(urllib.parse.urlsplit(t if "://" in t else "https://" + t))
    except ValueError:
        dom = ""
    if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}", dom):
        raise NaoDa("Isso não parece o endereço de um site.")
    l = sites(c)
    if any(dom in (s["dominio"], *s["antigos"]) for s in l):
        raise NaoDa("Esse site já está na lista.")
    p = next((p for p in CONHECIDOS if dom in (p["dominio"], *p["antigos"])), None)
    chave, base = (p["chave"], p["nome"]) if p else (re.sub(r"[^a-z0-9]", "", dom.split(".")[0]) or "site", dom)
    usadas, n = {s["chave"] for s in l}, 2
    if not p:
        raiz = chave
        while chave in usadas or any(chave == k["chave"] for k in CONHECIDOS):
            chave, n = f"{raiz}{n}", n + 1
    Ac.guardar_ajuste(c, SITES, [{k: s[k] for k in ("chave", "nome", "dominio", "antigos") if k in s} | {k: s[k] for k in REGRAS if s.get(k)} for s in l] + [{"chave": chave, "nome": base, "dominio": dom, "antigos": []}])


def _rx(r):
    try:
        return re.compile(re.sub(r"\(\?<(?=[A-Za-z])", "(?P<", r), re.I) if r else None
    except re.error:
        return None


def num(x):
    try:
        v = float(str(x).replace(",", "."))
        return v if math.isfinite(v) and 0 <= v < 100_000 else None
    except (TypeError, ValueError):
        return None


def entender(ss, url):
    """O site, a obra e o número do capítulo, pelo próprio endereço. None: o site não está na lista."""
    url = str(url or "").strip()[:2000]
    try:
        u = urllib.parse.urlsplit(url if re.match(r"https?://", url, re.I) else "https://" + url)
        host = _host(u)
    except ValueError:
        return None
    caminho = (u.path or "/") + (f"?{u.query}" if u.query else "")
    s = next((s for s in ss if any(host == d or host.endswith("." + d) for d in (s["dominio"], *s["antigos"]))), None)
    if not s:
        return None
    r = {"site": s, "caminho": caminho, "slug": "", "num": None, "tipo": "outro"}
    for regra in ("capitulo", "capitulo_extra"):
        m = s.get(regra) and _rx(s[regra]) and _rx(s[regra]).search(caminho)
        if m:
            return r | {"slug": m["slug"], "num": num(m["num"]), "tipo": "capitulo"}
    m = s.get("serie") and _rx(s["serie"]) and _rx(s["serie"]).search(caminho)
    if m:
        return r | {"slug": m["slug"], "tipo": "serie"}
    m = _rx(GENERICO).search(caminho)
    return r | {"slug": _slug(caminho), "num": num(m["num"]), "tipo": "capitulo"} if m else r


def _slug(caminho):
    """Num site sem regra própria, a obra é o pedaço do endereço antes de "chapter"."""
    partes = [p for p in caminho.split("/") if p]
    for i, p in enumerate(partes):
        m = re.search(PALAVRA + r"(?=[-_/ ]?\d)", p, re.I)
        if m or re.fullmatch(PALAVRA, p, re.I) and i + 1 < len(partes):
            return (p[:m.start()].strip("-_ ") if m else "") or (partes[i - 1] if i else "")
    return partes[0] if partes else ""


def limpar_titulo(t):
    """'Solo Leveling Chapter 108 - Read Online | Asura Scans' vira 'Solo Leveling'."""
    t = html.unescape(str(t or "")).strip()[:400]
    t = re.split(r"\s*(?:[-|–—:·•]\s*)?\b(?:chapter|ch\.|chapitre|cap[ií]tulo|episode|ep\.)\s*\d", t, flags=re.I)[0]
    t = re.split(r"(?<=[a-z])(?:Chapter|Ch\.)\s*\d", t)[0]
    t = re.sub(r"\s*[|–—]\s*[^|–—]*$", "", t) if re.search(r"\s[|–—]\s", t) else t
    return re.sub(r"\s+-\s+(read|ler)\b.*$", "", t, flags=re.I).strip(" -|–—:")[:300]


def titulo_do_slug(slug, site):
    s = re.sub(r"^[a-z0-9]+-(?=.)", "", slug) if (site.get("busca") or {}).get("codigo_no_endereco") else slug
    s = re.sub(r"-(?=[a-f]*\d)[0-9a-f]{8}$", "", re.sub(r"^\d+-", "", s))
    for _ in range(3):  # há site que escreve o endereço codificado duas vezes
        s = urllib.parse.unquote(s)
    return " ".join(w if w.isupper() else w.capitalize() for w in re.sub(r"[-_]", " ", s).split()) or "Sem nome"


def _pagina(site, o):
    """O endereço da obra no site, ou "" quando não dá para saber."""
    memo = json.loads(o["memo"] or "null") if o["memo"] else None
    cam = (memo or {}).get("caminho") if isinstance(memo, dict) else None
    cam = cam or (str(site.get("modelo_serie") or "").replace("{slug}", o["chave"]) if o["chave"] else "")
    return f"https://{site['dominio']}{cam}" if re.match(r"/(?!/)", cam) else ""


# ---------------------------------------------------------------- achar e ligar
def _da_pagina(c, fonte, slug):
    return slug and c.execute("SELECT o.* FROM obra_fontes o JOIN series s ON s.id = o.serie WHERE o.fonte=? AND o.chave=? AND NOT s.guardada AND s.id NOT IN (SELECT sai FROM unioes WHERE situacao='unida') "
                              "ORDER BY s.tirada_em IS NOT NULL, o.id LIMIT 1", (fonte, slug)).fetchone() or None


def _ligar(c, serie, site, slug, trocar=True):
    """A ligação da obra com o site: uma por site, no endereço mais novo. Devolve a linha."""
    fonte = "site:" + site["chave"]
    o = c.execute("SELECT * FROM obra_fontes WHERE serie=? AND fonte=? ORDER BY chave=? DESC, id LIMIT 1", (serie, fonte, slug)).fetchone()
    if not o:
        primeira = not c.execute("SELECT 1 FROM obra_fontes WHERE serie=? AND principal", (serie,)).fetchone()
        i = c.execute("INSERT INTO obra_fontes (serie, fonte, chave, origem, principal) VALUES (?,?,?,'navegador',?)", (serie, fonte, slug, primeira)).lastrowid
    else:
        i = o["id"]
        if slug and o["chave"] != slug and (trocar or not o["chave"]):
            c.execute("UPDATE obra_fontes SET chave=? WHERE id=?", (slug, i))
    return c.execute("SELECT * FROM obra_fontes WHERE id=?", (i,)).fetchone()


def _cap(c, serie, n, leitura="nao_lido", de=None):
    """O capítulo n da obra, criado se faltar. O que a Estante 2 já sabia que foi lido nasce lido."""
    k = c.execute("SELECT * FROM caps WHERE serie=? AND numero=? AND temporada IS NULL ORDER BY volume IS NOT NULL, id LIMIT 1", (serie, n)).fetchone()
    if not k:
        if leitura == "nao_lido" and c.execute("SELECT 1 FROM caps WHERE serie=? AND leitura='lido' AND leitura_de IN ('trazido', 'servico') AND temporada IS NULL AND numero >= ?", (serie, n)).fetchone():
            leitura, de = "lido", "servico"
        i = c.execute("INSERT INTO caps (serie, numero, rotulo, leitura, leitura_de) VALUES (?,?,?,?,?)", (serie, n, f"Capítulo {n:g}".replace(".", ","), leitura, de)).lastrowid
        k = c.execute("SELECT * FROM caps WHERE id=?", (i,)).fetchone()
    return k


def _capitulos(c, o, caps, agora, avisar):
    """Os capítulos vistos num site ({número: caminho}). A página mostra só uma parte da lista: o que não apareceu continua como estava."""
    s = c.execute("SELECT lido, disponivel FROM series WHERE id=?", (o["serie"],)).fetchone()
    tem = {r["chave"]: r for r in c.execute("SELECT * FROM edicoes WHERE obra_fonte=?", (o["id"],))}
    for n, caminho in caps.items():
        chave, memo = f"{n:g}", json.dumps({"caminho": caminho}, ensure_ascii=False)
        e = tem.get(chave)
        if not e:
            c.execute("INSERT INTO edicoes (cap, obra_fonte, chave, numero, ordem, memo, na_fonte, vista_em) VALUES (?,?,?,?,?,?,'disponivel',?)", (_cap(c, o["serie"], n)["id"], o["id"], chave, n, len(tem), memo, agora))
            tem[chave] = True
        elif e is not True and (e["memo"] != memo or e["na_fonte"] != "disponivel"):
            c.execute("UPDATE edicoes SET memo=?, na_fonte='disponivel', vista_em=?, sumiu_em=NULL WHERE id=?", (memo, agora, e["id"]))
    c.execute("UPDATE obra_fontes SET vista_em=? WHERE id=?", (agora, o["id"]))
    _subiu(c, o, s, max(caps), agora, avisar)


def _subiu(c, o, s, n, agora, avisar):
    if s["disponivel"] is not None and n <= s["disponivel"]:
        return
    c.execute("UPDATE series SET disponivel=? WHERE id=?", (n, o["serie"]))
    if avisar and s["disponivel"] is not None and (s["lido"] is None or n > s["lido"]):
        c.execute("UPDATE series SET novo_desde=? WHERE id=?", (agora, o["serie"]))
        c.execute("INSERT INTO novidades (serie, capitulo, em, site, aqui) VALUES (?,?,?,?,1)", (o["serie"], n, agora, o["fonte"]))


def _lidos_ate(c, serie, n, agora):
    """Abriu o capítulo seguinte: os de antes estão lidos. O que a pessoa desmarcou continua desmarcado."""
    antes = c.execute("SELECT max(numero) FROM caps WHERE serie=? AND temporada IS NULL AND numero < ?", (serie, n)).fetchone()[0]
    if n >= 2 and n == int(n) and (antes is None or n - 1 > antes):
        _cap(c, serie, n - 1, "lido", "servico")
    onde = "serie=? AND temporada IS NULL AND numero < ? AND (leitura='andamento' OR leitura='nao_lido' AND coalesce(leitura_de, '') <> 'pessoa')"
    c.execute(f"DELETE FROM cap_posicoes WHERE cap IN (SELECT id FROM caps WHERE {onde})", (serie, n))
    c.execute(f"UPDATE caps SET leitura='lido', leitura_de='servico', lido_em=? WHERE {onde}", (agora, serie, n))


def _anotar(c, serie, n, t, fonte):
    """O capítulo no histórico, uma vez só: de novo em menos de uma hora, ou a mesma entrega repetida, não conta."""
    if not c.execute("SELECT 1 FROM leituras WHERE serie=? AND capitulo IS ? AND abs(em - ?) <= 3600", (serie, n, t)).fetchone():
        c.execute("INSERT INTO leituras (serie, capitulo, em, site, aqui) VALUES (?,?,?,?,1)", (serie, n, t, fonte))


def registrar(est, d):
    """O que foi aberto num site. ValueError: a Estante não entende este endereço (a extensão desiste dele)."""
    c0 = est.banco.ler()
    ss = sites(c0)
    i = entender(ss, d.get("url"))
    if not i:
        raise ValueError("Esse site não está na sua lista. Acrescente o endereço dele em Fontes.")
    n = num(d["capitulo"]) if d.get("capitulo") not in (None, "") else i["num"]
    if i["tipo"] == "outro" or i["tipo"] == "capitulo" and n is None:
        raise ValueError("Esse endereço não parece o de um capítulo ou de uma obra.")
    site, cap = i["site"], i["tipo"] == "capitulo"
    fonte, titulo, agora = "site:" + site["chave"], limpar_titulo(d.get("titulo")), time.time()
    do_link, titulo = not titulo, titulo or titulo_do_slug(i["slug"], site)
    q = num_ms(d.get("quando"))
    if q and agora - 5 * 366 * 86400 < q < agora:  # guardado com a Estante fechada; mais velho que isso é relógio errado
        agora = q
    aqui = lambda u: (lambda p: p if p and p["site"]["chave"] == site["chave"] and p["num"] is not None else None)(entender(ss, u))
    caps = {}
    for x in (d.get("capitulos") if isinstance(d.get("capitulos"), list) else [])[:5000]:
        p = aqui(x.get("url") if isinstance(x, dict) else x)
        if p:
            caps[p["num"]] = p["caminho"]
    if cap:
        caps[n] = i["caminho"]
        p = d.get("proximo") and aqui(d["proximo"])
        if p and p["num"] > n:
            caps[p["num"]] = p["caminho"]
    nova = False
    with est.banco.gravar() as c:
        o = _da_pagina(c, fonte, i["slug"])
        serie = o["serie"] if o else next((x["id"] for x in O.parecidas(c, [titulo])), None)
        if not serie:
            if not cap:
                return {"ok": True, "ignorado": "obra que não está na estante"}
            serie, nova = O.obra_vazia(c, titulo, agora), True
            if do_link:
                _dado(c, serie, "nome_do_link", True)
        s = c.execute("SELECT * FROM series WHERE id=?", (serie,)).fetchone()
        if s["tirada_em"]:
            if not cap or d.get("posicao"):
                return {"ok": True, "ignorado": "obra tirada da estante"}
            c.execute("UPDATE series SET tirada_em=NULL WHERE id=?", (serie,))  # voltou a ler: volta com o que já tinha
        visto = o and o["vista_em"]
        o = _ligar(c, serie, site, i["slug"], cap)
        if not cap:
            c.execute("UPDATE obra_fontes SET memo=? WHERE id=?", (json.dumps({"caminho": i["caminho"]}, ensure_ascii=False), o["id"]))
        if caps:
            _capitulos(c, o, caps, time.time(), bool(visto or d.get("novo")) and (not cap or max(caps) > n))  # o que a pessoa mesma abriu não é novidade
        if cap:
            k, acompanha = _cap(c, serie, n), any(x in d for x in ("lendo", "posicao", "terminou"))
            if not acompanha or d.get("terminou"):  # um link colado conta como lido; a extensão diz quando o capítulo acaba
                _lidos_ate(c, serie, n, agora)
                c.execute("DELETE FROM cap_posicoes WHERE cap=?", (k["id"],))
                c.execute("UPDATE caps SET leitura='lido', leitura_de='pessoa', lido_em=? WHERE id=?", (agora, k["id"]))
            else:
                _lidos_ate(c, serie, n, agora)
                pos = d["posicao"] if isinstance(d.get("posicao"), dict) else None
                if k["leitura"] != "lido":
                    if k["leitura"] == "nao_lido":
                        c.execute("UPDATE caps SET leitura='andamento', leitura_de='pessoa' WHERE id=?", (k["id"],))
                    if pos:
                        ed = c.execute("SELECT id FROM edicoes WHERE cap=? AND obra_fonte=?", (k["id"], o["id"])).fetchone()
                        inteiro = lambda x: int(min(num(x) or 0, 3000))
                        c.execute("INSERT OR REPLACE INTO cap_posicoes VALUES (?,?,?,?,?,?)", (k["id"], ed and ed[0], inteiro(pos.get("pagina")), min(1, num(pos.get("pct")) or 0), inteiro(pos.get("total")) or None, agora))
            C.resumir(c, serie)
            c.execute("UPDATE series SET lido_em=max(coalesce(lido_em, 0), ?), novo_desde=iif(lido >= disponivel, NULL, novo_desde) WHERE id=?", (agora, serie))
            if "posicao" not in d:
                _anotar(c, serie, n, agora, fonte)
        if d.get("capa") and not s["capa"] and re.match(r"https://", str(d["capa"])):
            _dado(c, serie, "capa_do_site", str(d["capa"])[:1000])
        if nova or not s["capa"] and _dado(c, serie, "completar") is None and not s["mu_id"]:
            _dado(c, serie, "completar", 0)
            est.navegador.acordar()
        nome = c.execute("SELECT nome FROM series WHERE id=?", (serie,)).fetchone()[0]
    if cap or caps:
        est.avisos.mandar("mudou")
    if cap and not d.get("posicao"):
        est.sinc.acordar()
    return {"ok": True, "id": serie, "nova": nova, "nome": nome, "capitulo": f"{n:g}" if cap else None}


def num_ms(x):
    v = x / 1000 if type(x) in (int, float) and math.isfinite(x) else None
    return v if v and v > 0 else None


def _dado(c, serie, chave, *valor):
    """Lê (sem valor), guarda ou, com None, apaga um dado solto da obra."""
    if not valor:
        r = c.execute("SELECT valor FROM obra_dados WHERE tipo='serie' AND obra=? AND chave=?", (serie, chave)).fetchone()
        return json.loads(r[0]) if r else None
    if valor[0] is None:
        c.execute("DELETE FROM obra_dados WHERE tipo='serie' AND obra=? AND chave=?", (serie, chave))
    else:
        c.execute("INSERT OR REPLACE INTO obra_dados VALUES ('serie',?,?,?)", (serie, chave, json.dumps(valor[0], ensure_ascii=False)))


def posicao(c, ss, url):
    """Onde a pessoa parou neste capítulo, para a página rolar até lá. Vale também o que foi lido dentro da Estante."""
    i = entender(ss, url)
    o = i and i["tipo"] == "capitulo" and _da_pagina(c, "site:" + i["site"]["chave"], i["slug"])
    p = o and c.execute("SELECT p.*, o.fonte FROM cap_posicoes p JOIN caps k ON k.id = p.cap LEFT JOIN edicoes e ON e.id = p.edicao LEFT JOIN obra_fontes o ON o.id = e.obra_fonte WHERE k.serie=? AND k.numero=? AND k.leitura='andamento'", (o["serie"], i["num"])).fetchone()
    if not p:
        return {}
    n = p["paginas"] or 0
    return {"pagina": p["pagina"], "pct": p["parte"] if (p["fonte"] or "").startswith("site:") or not n else min(1, (p["pagina"] + p["parte"]) / n), "total": n}


# ---------------------------------------------------------------- a lista e a busca de um site
def _nomes(c):
    """{nome igualado: [obras]} de tudo que está na estante."""
    r = {}
    for s, nome in c.execute(f"SELECT s.id, s.nome FROM series s WHERE {VIVAS} UNION SELECT s.id, n.nome FROM serie_nomes n JOIN series s ON s.id = n.serie WHERE {VIVAS}"):
        r.setdefault(O._igual(nome), set()).add(s)
    return r


def lista_do_site(est, site, cartoes):
    """Os cartões da lista da pessoa num site: liga cada obra ao endereço dela, quando um único nome bate. O lido só anda para a frente."""
    ligadas = ja = 0
    sem, fonte, agora = [], "site:" + site["chave"], time.time()
    with est.banco.gravar() as c:
        nomes = _nomes(c)
        da_lista = {O._igual(json.loads(v)): {s} for s, v in c.execute(f"SELECT d.obra, d.valor FROM obra_dados d JOIN series s ON s.id = d.obra WHERE d.tipo='serie' AND d.chave=? AND {VIVAS}", ("nome_" + site["chave"],))}
        for x in cartoes[:2000]:
            slug, titulo = (str(x.get(k) or "").strip()[:300] for k in ("slug", "titulo")) if isinstance(x, dict) else ("", "")
            if not slug or not titulo:
                continue
            o = _da_pagina(c, fonte, slug)
            quais = {o["serie"]} if o else da_lista.get(O._igual(titulo)) or nomes.get(O._igual(titulo)) or set()
            if len(quais) != 1:
                sem.append(titulo)
                continue
            serie, = quais
            ja, ligadas = ja + bool(o), ligadas + (not o)
            visto, o = o and o["vista_em"], _ligar(c, serie, site, slug)
            _dado(c, serie, "nome_" + site["chave"], titulo)
            s, lido, ultimo = c.execute("SELECT * FROM series WHERE id=?", (serie,)).fetchone(), num(x.get("lido")), num(x.get("ultimo"))
            if lido and lido > (s["lido"] or 0):
                C.por_ate(c, serie, lido, agora)
            if ultimo:
                _subiu(c, o, s, ultimo, agora, bool(visto))
    if ligadas or cartoes:
        est.avisos.mandar("mudou")
        est.sinc.acordar()
    return {"ligadas": ligadas, "ja": ja, "sem_par": len(sem), "nomes_sem_par": sem[:30]}


def para_buscar(c, site):
    """As obras sem fonte nenhuma, as que a pessoa está lendo primeiro."""
    agora, r = time.time(), []
    for s in c.execute(f"SELECT s.* FROM series s WHERE {VIVAS} AND NOT coalesce(s.escondido, 0) AND NOT EXISTS (SELECT 1 FROM obra_fontes o WHERE o.serie = s.id)").fetchall():
        if agora - ((_dado(c, s["id"], "buscada") or {}).get(site["chave"]) or 0) < DE_NOVO:
            continue
        nomes = [s["nome"], *(x[0] for x in c.execute("SELECT nome FROM serie_nomes WHERE serie=? ORDER BY ordem LIMIT 6", (s["id"],)))]
        r.append((s["lista"] != "Lendo", -(s["lido_em"] or 0), s["id"], list(dict.fromkeys(x for x in nomes if x.strip()))[:3]))
    return [{"id": i, "nomes": x} for *_, i, x in sorted(r)]


def resultado_da_busca(est, site, serie, resultados):
    """Só liga quando um único resultado tem o nome da obra. Com dois parecidos ou nenhum, não chuta."""
    fonte = "site:" + site["chave"]
    with est.banco.gravar() as c:
        if not c.execute(f"SELECT 1 FROM series s WHERE s.id=? AND {VIVAS}", (serie,)).fetchone():
            return None
        _dado(c, serie, "buscada", {**(_dado(c, serie, "buscada") or {}), site["chave"]: time.time()})
        if c.execute("SELECT 1 FROM obra_fontes WHERE serie=? AND fonte=?", (serie, fonte)).fetchone():
            return {"ligada": True, "ja": True}
        nomes = {O._igual(x[0]) for x in c.execute("SELECT nome FROM series WHERE id=?1 UNION SELECT nome FROM serie_nomes WHERE serie=?1", (serie,))}
        bate = set()
        for x in resultados[:200]:
            slug = str(x.get("slug") or "").strip()[:300] if isinstance(x, dict) else ""
            texto = slug and TIPO_NO_NOME.sub("", str(x.get("texto") or "").strip()).strip()
            if slug and {O._igual(titulo_do_slug(slug, site)), O._igual(texto) if texto else None} & nomes:
                bate.add(slug)
        if len(bate) != 1 or _da_pagina(c, fonte, *bate):
            return {"ligada": False, "motivo": "nenhum" if not bate else "varios" if len(bate) > 1 else "de_outra"}
        _ligar(c, serie, site, *bate)
    est.avisos.mandar("mudou")
    return {"ligada": True, "slug": bate.pop()}


# ---------------------------------------------------------------- as obras que a extensão acompanha
def acompanhadas(c, ss, so_na_hora=False):
    """As obras ligadas a sites que ainda podem ter capítulo novo, as que a pessoa está lendo primeiro."""
    regras, saiu, agora, r = {"site:" + s["chave"]: s for s in ss}, lancamentos(c), time.time(), {}
    for o in c.execute(f"SELECT o.*, s.nome, s.lista, s.lido, s.lido_em, s.disponivel FROM obra_fontes o JOIN series s ON s.id = o.serie WHERE o.fonte LIKE 'site:%' AND {PODE_TER_NOVO} ORDER BY o.id"):
        site = regras.get(o["fonte"])
        url = site and _pagina(site, o)
        if not url or so_na_hora and not na_hora(saiu.get(o["serie"], ()), o["vista_em"] or 0, agora):
            continue
        x = r.setdefault(o["serie"], {"id": o["serie"], "nome": o["nome"], "lendo": o["lista"] == "Lendo", "ultimo": o["disponivel"], "lido": o["lido"], "sites": {},
                                      "_": (o["lista"] != "Lendo", -sum(t > agora - 60 * 86400 for t in saiu.get(o["serie"], ())), -(o["lido_em"] or 0))})
        x["sites"].setdefault(site["chave"], {"slug": o["chave"], "url": url})
    l = sorted(r.values(), key=lambda x: x.pop("_"))
    return [{"id": x["id"], "site": k, **e} for x in l for k, e in x["sites"].items()][:900] if so_na_hora else l


class DoNavegador(Vigia):
    """As obras que nasceram de um endereço ganham nome certo, resumo e capa pelo MangaUpdates, devagar e em segundo plano."""
    ESPERA, PRIMEIRA, JUNTAR = 1800, 20, 2

    def __init__(self, est):
        super().__init__(est)
        self.vista = 0  # quando a extensão falou com a Estante pela última vez

    def volta(self):
        c = self.est.banco.ler()
        for s, v in c.execute(f"SELECT d.obra, d.valor FROM obra_dados d JOIN series s ON s.id = d.obra WHERE d.tipo='serie' AND d.chave='completar' AND {VIVAS}").fetchall():
            if self.parar.is_set():
                return
            if json.loads(v) >= TENTATIVAS:
                continue
            try:
                self._completar(s)
                feito = TENTATIVAS
            except Falha as f:
                if f.codigo in ("rede", "prazo", "limite"):
                    return  # sem internet: a próxima volta tenta de novo, sem gastar as tentativas
                feito = json.loads(v) + 1
            except NaoDa:
                feito = TENTATIVAS
            with self.est.banco.gravar() as c2:
                _dado(c2, s, "completar", feito)
            self.est.avisos.mandar("mudou")

    def _completar(self, serie):
        c = self.est.banco.ler()
        s = c.execute("SELECT * FROM series WHERE id=?", (serie,)).fetchone()
        if s["mu_id"] and not s["descricao"]:  # veio de uma lista, já com o número de lá
            L.renovar(self.est, serie, True)
            return
        nomes = {O._igual(s["nome"]), *(O._igual(x[0]) for x in c.execute("SELECT nome FROM serie_nomes WHERE serie=?", (serie,)))}
        achou = None
        if not s["mu_id"]:
            for x in self.est.catalogo.buscar(s["nome"])["obras"][:4]:
                o = self.est.catalogo.obra(x["mu_id"])
                if nomes & {O._igual(t) for t in (o["titulo"], *o["outros_nomes"])}:
                    achou = o
                    break
        if achou:
            O.ligar_catalogo(self.est, serie, achou["mu_id"])
            with self.est.banco.gravar() as g:
                O.nomes_e_generos(g, serie, achou)
                if _dado(g, serie, "nome_do_link") and achou["titulo"]:
                    g.execute("UPDATE series SET nome=? WHERE id=?", (achou["titulo"], serie))
        u = _dado(c, serie, "capa_do_site")
        if u:  # só se o MangaUpdates não trouxe uma
            O._por_capa(self.est, serie, "site", lambda: self._capa(u))

    @staticmethod
    def _capa(u):
        try:
            return R.buscar(u, 20 << 20)
        except NaoDa:
            return None


# ---------------------------------------------------------------- rotas
def rotas(est, banco):
    bp = Blueprint("navegador", __name__)

    @bp.before_request
    def com_dados():
        if est.trazendo:  # o que chegasse agora se perderia na troca dos dados: a extensão guarda e manda depois
            return jsonify({"error": "A Estante está trazendo os dados."}), 503
        banco()
        if request.path in ROTAS:
            est.navegador.vista = time.time()

    @bp.errorhandler(NaoDa)
    def nao_da(e):
        return jsonify({"erro": str(e)}), 409

    c = lambda: est.banco.ler()

    def corpo():
        b = request.get_json(silent=True)
        return b if isinstance(b, dict) else {}

    def do_site(chave, *precisa):
        s = next((s for s in sites(c()) if s["chave"] == chave), None)
        return s if s and all(s.get(k) for k in precisa) else None

    nao_conheco = lambda: (jsonify({"error": "Site desconhecido."}), 400)

    # ---- o que a extensão usa
    @bp.post("/api/leitura/sites")
    def os_sites():
        v, nav = request.args.get("v", ""), request.args.get("nav")
        if re.fullmatch(r"\d{1,5}(\.\d{1,5}){0,3}", v):
            tem = Ac.ajuste(c(), VISTA, {})
            novo = {"versao": v, "navegador": nav if nav in ("edge", "chrome") else tem.get("navegador")}
            if tem != novo:
                with est.banco.gravar() as g:
                    Ac.guardar_ajuste(g, VISTA, novo)
        ss = sites(c())
        return jsonify({"sites": ss, "generico": GENERICO, "preferido": preferido(c()), "bases": {s["chave"]: f"https://{s['dominio']}/" for s in ss}, "conhecidos": []})

    @bp.post("/api/leitura/progresso")
    def progresso():
        try:
            return jsonify(registrar(est, corpo()))
        except ValueError as e:
            return jsonify({"error": str(e)}), 400

    @bp.post("/api/leitura/posicao")
    def parou():
        return jsonify(posicao(c(), sites(c()), request.args.get("url")))

    @bp.post("/api/leitura/minhas")
    def minhas():
        return jsonify(acompanhadas(c(), sites(c())))

    @bp.post("/api/leitura/para-verificar")
    def verificar():
        return jsonify(acompanhadas(c(), sites(c()), True))

    @bp.post("/api/leitura/lista-site")
    def a_lista():
        b = corpo()
        s = do_site(b.get("site"))
        return jsonify(lista_do_site(est, s, b["cartoes"] if isinstance(b.get("cartoes"), list) else [])) if s else nao_conheco()

    @bp.post("/api/leitura/para-buscar")
    def buscar():
        s = do_site(request.args.get("site"), "busca")
        return jsonify({"series": para_buscar(c(), s)}) if s else nao_conheco()

    @bp.post("/api/leitura/busca-site")
    def buscou():
        b = corpo()
        s = do_site(b.get("site"), "busca")
        if not s:
            return nao_conheco()
        r = resultado_da_busca(est, s, str(b.get("id")), b["resultados"] if isinstance(b.get("resultados"), list) else [])
        return jsonify(r) if r else (jsonify({"error": "Essa obra não está na estante."}), 404)

    # ---- o que a tela usa
    @bp.get("/api/navegador")
    def como_esta():
        from . import migrar
        try:
            da_pasta = json.loads((PASTA / "manifest.json").read_text("utf-8"))["version"]
        except (OSError, ValueError, KeyError):
            da_pasta = None
        v, numeros = Ac.ajuste(c(), VISTA, {}), lambda t: [int(x) for x in re.findall(r"\d+", t or "")]
        quantas = dict(c().execute(f"SELECT o.fonte, count(DISTINCT o.serie) FROM obra_fontes o JOIN series s ON s.id = o.serie WHERE o.fonte LIKE 'site:%' AND {VIVAS} GROUP BY o.fonte").fetchall())
        comp = migrar.compativeis(est, c())
        return jsonify({"preferido": preferido(c()), "sites": [{"chave": s["chave"], "nome": s["nome"], "dominio": s["dominio"], "obras": quantas.get("site:" + s["chave"], 0), "lista": bool(s.get("lista")), "busca": bool(s.get("busca")), "compativeis": comp.get(s["chave"], [])} for s in sites(c())],
                        "versao": v.get("versao"), "nova": da_pasta if v.get("versao") and numeros(v["versao"]) < numeros(da_pasta) else None, "vista": est.navegador.vista or None, "pasta": str(PASTA) if da_pasta else None})

    @bp.post("/api/navegador/migrar/previa")
    def migrar_previa():
        from . import migrar
        b = corpo()
        return jsonify(migrar.previa(est, b.get("site"), b.get("fonte")))

    @bp.post("/api/navegador/migrar")
    def migrar_executar():
        from . import migrar
        b = corpo()
        return jsonify(migrar.migrar(est, b.get("site"), b.get("fonte"), bool(b.get("usar_busca", True)), bool(b.get("remover_antigo", True))))

    @bp.post("/api/navegador/sites")
    def por():
        with est.banco.gravar() as g:
            por_site(g, corpo().get("endereco"))
        est.fontes.vez += 1
        return jsonify({"ok": True})

    @bp.delete("/api/navegador/sites")
    def tirar():
        """As obras e o que foi lido nele continuam na estante."""
        with est.banco.gravar() as g:
            Ac.guardar_ajuste(g, SITES, [s for s in sites(g) if s["chave"] != corpo().get("chave")])
        est.fontes.vez += 1
        return jsonify({"ok": True})

    @bp.put("/api/navegador/preferido")
    def preferir():
        x = corpo().get("chave") or ""
        if x and not any(s["chave"] == x for s in sites(c())):
            raise NaoDa("Esse site não está na lista.")
        with est.banco.gravar() as g:
            Ac.guardar_ajuste(g, PREFERIDO, x)
        return jsonify({"ok": True})

    @bp.post("/api/navegador/link")
    def link():
        try:
            u = str(corpo().get("url") or "").strip()
            i = entender(sites(c()), u)
            if i and i["tipo"] != "capitulo":
                raise ValueError("Cole o endereço de um capítulo, a página onde você lê.")
            return jsonify(registrar(est, {"url": u}))
        except ValueError as e:
            raise NaoDa(str(e)) from None

    @bp.post("/api/navegador/abrir")
    def abrir():
        """A lista da pessoa num site, a busca dele, ou a pasta da extensão."""
        b = corpo()
        if b.get("faz") == "pasta":
            if not PASTA.is_dir():
                raise NaoDa("A pasta da extensão não está no lugar. Instale a Estante de novo.")
            os.startfile(PASTA)
            return jsonify({"ok": True})
        s = do_site(b.get("site"), b.get("faz")) if b.get("faz") in ("lista", "busca") else None
        if not s:
            raise NaoDa("A Estante não sabe fazer isso neste site.")
        fim = str(s["lista"].get("endereco") or "/") + "#estante-ligar" if b["faz"] == "lista" else "/#estante-buscar"
        O.abrir_no_navegador(f"https://{s['dominio']}{fim}", navegador(c()))
        return jsonify({"ok": True})

    return bp


def navegador(c):
    """Onde a extensão está instalada."""
    return Ac.ajuste(c, VISTA, {}).get("navegador") or Ac.ajuste(c, "leitura", {}).get("navegador") or ""

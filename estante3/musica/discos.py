"""O disco e quem canta, pelo MusicBrainz. Só os dados centrais deles, que são de domínio público (CC0).

As capas vêm do programa que está tocando: o direito de uso das do Cover Art Archive não está claro nos termos deles."""
import re
import urllib.parse

from . import nomes as N
from .rede import Lugar, SemRede

MB = Lugar("O MusicBrainz", 1.2)  # eles pedem no máximo um pedido por segundo
TIPOS = {"Album": "álbum", "EP": "EP", "Single": "single", "Live": "gravação ao vivo", "Compilation": "coletânea", "Soundtrack": "trilha sonora", "Remix": "disco de remixes"}
LINKS = {"official homepage": "Página oficial", "bandcamp": "Bandcamp", "youtube": "YouTube"}
MBID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")


def _frase(t):
    return '"' + re.sub(r'(["\\])', r"\\\1", t) + '"'


def _ano(d):
    m = re.match(r"(1[89]|20)\d\d", d or "")
    return int(m[0]) if m else None


def _sem_parenteses(t):
    return N._PARENTESES.sub("", t or "").strip() or (t or "")


def _gravacoes(consulta, mus, art):
    r = MB.pedir("https://musicbrainz.org/ws/2/recording?" + urllib.parse.urlencode({"query": consulta, "fmt": "json", "limit": 100}))
    for g in (r or {}).get("recordings") or []:
        credito = g.get("artist-credit") or []
        quem = next((x for x in credito if N.artista_parecido(x.get("name"), art)), None)
        if quem and N.parecido(g.get("title"), mus):
            yield g, quem


def procurar(titulo, artista, album, dur, navegador):
    """{"disco", "ano", "tipo", "artista", "artista_id"} ou {} se não achou. Coletânea não vale: melhor não dizer o disco do que dizer um qualquer."""
    cands, quer = N.candidatos(titulo, artista, "", navegador), N.versao(titulo)
    if not cands:
        return {}
    mus, art, disse = N.sem_feat(cands[0][0]), cands[0][1], _sem_parenteses(album)
    base = f"recording:{_frase(mus)} AND artist:{_frase((N.nomes_do_artista(art) or [art])[0])}"
    achados = []
    for mais in (f" AND release:{_frase(disse)}" if album else " AND status:official AND primarytype:album", ""):
        for g, quem in _gravacoes(base + mais, mus, art):
            longe = bool(dur and g.get("length") and abs(g["length"] / 1000 - dur) > 8)
            for l in g.get("releases") or [{}]:
                grupo = l.get("release-group") or {}
                outros = grupo.get("secondary-types") or []
                dono = l.get("artist-credit")  # só vem quando o disco é creditado a outro nome, como "Various Artists"
                varios = "Compilation" in outros or "DJ-mix" in outros or bool(dono) and not any(N.artista_parecido(x.get("name"), art) for x in dono)
                achados.append(((bool(album) and N.normal(_sem_parenteses(l.get("title"))) == N.normal(disse), N.normal(quem.get("name")) == N.normal(art), N.versao(g.get("title")) == quer, not longe, l.get("status") == "Official",
                                 not varios, {"Album": 3, "EP": 2, "Single": 1}.get(grupo.get("primary-type"), 0) - bool(outros), -(_ano(l.get("date")) or 9999)),
                                {"disco": l.get("title") or "", "ano": _ano(l.get("date")), "tipo": TIPOS.get(next((t for t in outros if t in TIPOS), grupo.get("primary-type")), ""),
                                 "artista": quem.get("name") or "", "artista_id": (quem.get("artist") or {}).get("id") or "", "grupo": grupo.get("id") or ""}))
        if achados:
            break
    if not achados:
        return {}
    nota, d = max(achados, key=lambda x: x[0])
    grupo = d.pop("grupo")
    if album and not nota[0] or not album and not nota[5]:  # o programa diz um disco que o MusicBrainz não conhece, ou só há coletâneas: fica só quem canta
        return {**d, "disco": "", "ano": None, "tipo": ""}
    if MBID.fullmatch(grupo):  # a data de cima é a desta edição, que pode ser um relançamento
        try:
            d["ano"] = _ano((MB.pedir(f"https://musicbrainz.org/ws/2/release-group/{grupo}?fmt=json") or {}).get("first-release-date")) or d["ano"]
        except SemRede:
            pass
    return d


def artista(mbid):
    if not MBID.fullmatch(mbid):
        return {}
    r = MB.pedir(f"https://musicbrainz.org/ws/2/artist/{mbid}?inc=url-rels&fmt=json") or {}
    vida, links = r.get("life-span") or {}, {}
    for x in r.get("relations") or []:
        url = (x.get("url") or {}).get("resource") or ""
        if x.get("type") in LINKS and not x.get("ended") and url.startswith("https://"):
            links.setdefault(LINKS[x["type"]], url)
    return {"id": mbid, "nome": r.get("name") or "", "tipo": {"Person": "pessoa", "Group": "grupo", "Orchestra": "orquestra", "Choir": "coro"}.get(r.get("type"), ""),
            "pais": r.get("country") or "", "lugar": (r.get("begin-area") or {}).get("name") or "", "de": _ano(vida.get("begin")), "ate": _ano(vida.get("end")),
            "links": {**links, "MusicBrainz": f"https://musicbrainz.org/artist/{mbid}"}}

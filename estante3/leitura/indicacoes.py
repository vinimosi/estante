"""Indicações da Leitura: no clima de quê, a escolha da semana, as parecidas com uma obra e a retrospectiva. Tudo sai do que a pessoa tem e lê.

Portado da Estante 2, com os mesmos resultados. As notas e as parecidas são as que já vieram guardadas com cada obra (do MangaUpdates e do AniList):
nada aqui vai à internet, e o AniList fica sem consulta até eles responderem se a Estante pode (decisão D4)."""
import datetime
import html
import json
import random
import re
from collections import Counter
from functools import lru_cache

from flask import Blueprint, abort, jsonify, request

from ..jogos import acervo as Ac

LIDAS = ("Lendo", "Terminado")
ADULTO = {"hentai", "adult", "smut"}

# cada clima é um conjunto de gêneros e etiquetas (do AniList e dos temas do MangaUpdates), em minúsculas;
# "sem" tira o que não combina (algo leve não pode ser tragédia)
CLIMAS = [
    {"chave": "romance", "nome": "Romance", "marcas": {"romance", "shoujo", "josei", "love triangle", "enemies to lovers",
     "office lover", "boys' love", "yuri", "heterosexual", "childhood friend/s"}},
    {"chave": "acao", "nome": "Ação", "marcas": {"action", "martial arts", "super power", "swordplay", "dungeon", "battle", "murim"}},
    {"chave": "comedia", "nome": "Comédia", "marcas": {"comedy", "parody", "satire", "gag humor"}},
    {"chave": "terror", "nome": "Terror", "marcas": {"horror", "thriller", "survival", "gore", "zombie", "death game", "psychological horror"}},
    {"chave": "leve", "nome": "Algo leve", "marcas": {"slice of life", "iyashikei", "food", "cooking", "family life",
     "cute girls doing cute things"}, "sem": {"tragedy", "horror", "gore"}},
    {"chave": "isekai", "nome": "Isekai", "marcas": {"isekai", "reincarnation", "transported to another world",
     "reincarnated in another world", "regression", "returner", "summoned to another world"}},
    {"chave": "drama", "nome": "Drama", "marcas": {"drama", "tragedy"}},
    {"chave": "fantasia", "nome": "Fantasia", "marcas": {"fantasy", "supernatural", "magic", "dragons", "elf", "demons"}},
    {"chave": "misterio", "nome": "Mistério", "marcas": {"mystery", "psychological", "detective", "crime"}},
]
SEMANA = "estante3.escolha_semana"


@lru_cache(20_000)
def chave_nome(t):
    return re.sub(r"[^a-z0-9]+", "", re.sub(r"[’'`´]", "", html.unescape(t or "").lower()))


def cap_txt(x):
    return f"{x:g}".replace(".", ",")


def ler(c):
    """As obras com o que as indicações usam, e o histórico."""
    ss = {r["id"]: {**dict(r), "generos": [], "temas": [], "nomes": [], "al": {}, "recs_mu": []} for r in c.execute(
        "SELECT id, nome, lista, favorito, escondido, lido, anilist_id, mu_id, nota_mu, tipo FROM series WHERE NOT guardada AND tirada_em IS NULL ORDER BY ordem")}
    for r in c.execute("SELECT obra, grupo, valor FROM etiquetas WHERE tipo='serie' AND grupo IN ('genero', 'tema') ORDER BY ordem"):
        if r["obra"] in ss:
            ss[r["obra"]]["generos" if r["grupo"] == "genero" else "temas"].append(r["valor"])
    for r in c.execute("SELECT serie, nome FROM serie_nomes ORDER BY ordem"):
        if r["serie"] in ss:
            ss[r["serie"]]["nomes"].append(r["nome"])
    for r in c.execute("SELECT obra, chave, valor FROM obra_dados WHERE tipo='serie' AND chave IN ('al', 'recs_mu')"):
        if r["obra"] in ss:
            ss[r["obra"]][r["chave"]] = json.loads(r["valor"]) or ss[r["obra"]][r["chave"]]
    return {"series": list(ss.values()), "leituras": [{"s": r[0], "c": r[1], "t": r[2]} for r in c.execute("SELECT serie, capitulo, em FROM leituras ORDER BY em, id")]}


# ---------------------------------------------------------------- o que a pessoa lê
def _marcas(s):
    al = s.get("al") or {}
    return {x.lower() for x in list(s.get("generos") or []) + list(al.get("tags") or []) + list(s.get("temas") or []) if x}


def _adulta(s):
    return bool((s.get("al") or {}).get("adulto")) or bool({g.lower() for g in s.get("generos") or []} & ADULTO)


def _nota(s):
    """De 0 a 1: a do AniList, se tiver; senão a do MangaUpdates; senão None."""
    al = (s.get("al") or {}).get("nota")
    if al:
        return al / 100
    mu = s.get("nota_mu")
    return mu / 10 if mu else None


def _lida(s):
    return not s.get("escondido") and (s.get("lista") in LIDAS or s.get("favorito") or (s.get("lido") or 0) > 0)


def perfil(d):
    """O peso de cada gênero no que a pessoa lê: as séries lidas contam, as favoritas contam em dobro e cada
    capítulo aberto no histórico soma um pouco. De 0 a 1 (o gênero mais lido vale 1)."""
    lidos = Counter(x["s"] for x in d.get("leituras") or [])
    peso = Counter()
    for s in d["series"]:
        if not _lida(s):
            continue
        p = (2 if s.get("favorito") else 1) + min(3, lidos.get(s["id"], 0) * 0.2)
        for g in s.get("generos") or []:
            peso[g.lower()] += p
    topo = max(peso.values() or [1])
    return {g: v / topo for g, v in peso.items()}


def _afinidade(generos, pf):
    ws = sorted((pf.get(g.lower(), 0) for g in generos or []), reverse=True)[:3]
    return sum(ws) / 3 if ws else 0.3


# só para o texto do motivo; os gêneros continuam como vêm do MangaUpdates e do AniList no resto da Estante
GENEROS_PT = {"action": "ação", "adventure": "aventura", "comedy": "comédia", "drama": "drama", "fantasy": "fantasia",
              "horror": "terror", "mystery": "mistério", "psychological": "psicológico", "romance": "romance",
              "slice of life": "slice of life", "supernatural": "sobrenatural", "martial arts": "artes marciais",
              "historical": "histórico", "school life": "vida escolar", "sci-fi": "ficção científica", "sports": "esporte",
              "tragedy": "tragédia", "thriller": "suspense", "seinen": "seinen", "shounen": "shounen", "shoujo": "shoujo",
              "josei": "josei", "isekai": "isekai"}


def _generos_fortes(generos, pf, n=2):
    """Os gêneros desta série que a pessoa mais lê, em português, para o motivo (sem os adultos)."""
    gs = [g for g in sorted(generos or [], key=lambda g: -pf.get(g.lower(), 0))
          if pf.get(g.lower(), 0) > 0.3 and g.lower() in GENEROS_PT]
    return [GENEROS_PT[g.lower()] for g in gs][:n]


# ---------------------------------------------------------------- candidatas

def _na_estante(d):
    """Para saber se uma indicação já está na estante: pelo número do AniList, do MangaUpdates ou pelo nome."""
    por_al, por_mu, por_nome = {}, {}, {}
    for s in d["series"]:
        if s.get("anilist_id"):
            por_al[s["anilist_id"]] = s
        if s.get("mu_id"):
            por_mu[s["mu_id"]] = s
        for n in [s["nome"]] + list(s.get("nomes") or []):
            k = chave_nome(n)
            if k:
                por_nome.setdefault(k, s)
    return lambda aid=None, mid=None, nome="": (por_al.get(aid) if aid else None) or (por_mu.get(mid) if mid else None) \
        or (por_nome.get(chave_nome(nome)) if nome else None)


def _recs_das_lidas(d, achar):
    """As parecidas das séries que a pessoa leu, juntas: quantas lidas apontam para cada uma, e quais."""
    juntas, nomes = {}, set()
    for s in d["series"]:
        if not _lida(s):
            continue
        for r in (s.get("al") or {}).get("recs") or []:
            k = ("a", r["anilist_id"])
            j = juntas.setdefault(k, {**r, "fontes": [], "peso": 0})
            nomes.add(chave_nome(j["nome"]))
            j["fontes"].append(s["nome"])
            j["peso"] += max(1, r.get("votos") or 1)
        for r in s.get("recs_mu") or []:
            if chave_nome(r["nome"]) in nomes:
                continue
            nomes.add(chave_nome(r["nome"]))
            k = ("m", r["mu_id"])
            j = juntas.setdefault(k, {"mu_id": r["mu_id"], "nome": r["nome"], "capa": r["capa"], "genres": [], "nota": None,
                                      "adulto": False, "fontes": [], "peso": 0})
            j["fontes"].append(s["nome"])
            j["peso"] += 1
    return juntas


def candidatas(d):
    """As séries que valem indicar, cada uma com nota, gêneros, marcas, motivo e pontuação.
    Da estante: as da lista Quero ler e as pausadas. De fora: as parecidas das que a pessoa leu (sem conteúdo adulto)."""
    pf, achar = perfil(d), _na_estante(d)
    recs = _recs_das_lidas(d, achar)
    apontadas = {}  # série da estante -> as lidas que apontam para ela
    out = []
    for (tipo, rid), r in recs.items():
        s = achar(aid=r.get("anilist_id"), mid=r.get("mu_id"), nome=r["nome"])
        if s:
            apontadas.setdefault(s["id"], r["fontes"])
            continue
        if r.get("adulto"):
            continue
        nota = (r["nota"] / 100) if r.get("nota") else None
        out.append({"chave": f"{tipo}:{rid}", "de_fora": True, "anilist_id": r.get("anilist_id"), "mu_id": r.get("mu_id"),
                    "nome": r["nome"], "capa": r.get("capa") or "", "nota": r.get("nota"), "genres": r.get("genres") or [],
                    "marcas": {g.lower() for g in list(r.get("genres") or []) + list(r.get("tags") or [])}, "tipo": r.get("tipo") or "",
                    "motivo": "Parecida com " + _lista_nomes(r["fontes"]) + ", que você leu",
                    "pontos": 0.55 * (nota if nota is not None else 0.6) + 0.45 * _afinidade(r.get("genres"), pf)
                    + 0.04 * min(3, len(r["fontes"]))})
    for s in d["series"]:
        if s.get("escondido") or s.get("lista") not in ("Quero ler", "Pausado"):
            continue
        nota = _nota(s)
        if s["id"] in apontadas:
            motivo = "Parecida com " + _lista_nomes(apontadas[s["id"]]) + ", que você leu"
        elif s.get("lista") == "Pausado":
            motivo = f"Você pausou no capítulo {cap_txt(s['lido'])}" if s.get("lido") else "Está entre as pausadas"
        else:
            gs = _generos_fortes(s.get("generos"), pf)
            motivo = "Está na sua lista Quero ler" + (" e é de " + " e ".join(gs) + ", que você mais lê" if gs else "")
        out.append({"chave": "s:" + s["id"], "de_fora": False, "id": s["id"], "nome": s["nome"],
                    "nota": round(nota * 100) if nota else None,
                    "genres": s.get("generos") or [], "marcas": _marcas(s), "tipo": s.get("tipo") or "", "motivo": motivo,
                    "lista": s.get("lista"), "lido": cap_txt(s.get("lido")) if s.get("lido") else "",
                    "pontos": 0.55 * (nota if nota is not None else 0.6) + 0.45 * _afinidade(s.get("generos"), pf)
                    + (0.1 if s["id"] in apontadas else 0) + (0.3 if s.get("lista") == "Quero ler" else 0.2)})
    out.sort(key=lambda c: -c["pontos"])
    return out


def _lista_nomes(nomes):
    nomes = list(dict.fromkeys(nomes))
    if len(nomes) == 1:
        return nomes[0]
    if len(nomes) == 2:
        return nomes[0] + " e " + nomes[1]
    return f"{nomes[0]}, {nomes[1]} e mais {len(nomes) - 2}"


def _no_clima(c, clima):
    return bool(c["marcas"] & clima["marcas"]) and not (c["marcas"] & clima.get("sem", set()))


def _saida(c):
    return {k: v for k, v in c.items() if k not in ("marcas", "pontos")}


def indicar(d, clima, pular=()):
    cl = next((x for x in CLIMAS if x["chave"] == clima), None)
    if not cl:
        abort(404)
    # quem bate com mais de uma marca do clima (Romance e Josei, ou Isekai e Reincarnation) vem antes
    todas = sorted((c for c in candidatas(d) if _no_clima(c, cl)), key=lambda c: -(c["pontos"] + 0.12 * min(2, len(c["marcas"] & cl["marcas"]))))
    resto = [c for c in todas if c["chave"] not in set(pular)]
    if not resto and todas:  # já viu todas: começa de novo
        resto = todas
    return {"clima": cl["nome"], "item": _saida(resto[0]) if resto else None, "total": len(todas)}


def semana_atual():
    a, s, _ = datetime.date.today().isocalendar()
    return f"{a}-{s:02d}"


def escolha_da_semana(est):
    """Uma obra para a semana inteira, entre as mais bem pontuadas. Fica guardada até a semana virar."""
    sem, g = semana_atual(), Ac.ajuste(est.banco.ler(), SEMANA, {})
    if g.get("semana") == sem and g.get("item"):
        return g
    topo = candidatas(ler(est.banco.ler()))[:12]
    g = {"semana": sem, "item": _saida(random.Random(sem).choice(topo)) if topo else None}
    with est.banco.gravar() as c:
        Ac.guardar_ajuste(c, SEMANA, g)
    return g


def parecidas(d, sid):
    """As parecidas com uma série (AniList primeiro, completa com o MangaUpdates), dizendo quais já estão na estante.
    Conteúdo adulto só aparece como parecida de uma série adulta."""
    s = next((x for x in d["series"] if x["id"] == sid), None)
    if not s:
        return None
    achar, adulta = _na_estante(d), _adulta(s)
    out, vistos = [], set()
    itens = [{**r, "fonte": "al"} for r in (s.get("al") or {}).get("recs") or []] + \
            [{**r, "fonte": "mu", "genres": [], "nota": None, "adulto": False} for r in s.get("recs_mu") or []]
    for r in itens:
        k = chave_nome(r["nome"])
        if not k or k in vistos or (r.get("adulto") and not adulta):
            continue
        vistos.add(k)
        e = achar(aid=r.get("anilist_id"), mid=r.get("mu_id"), nome=r["nome"])
        if e and e["id"] == sid:
            continue
        out.append({"nome": e["nome"] if e else r["nome"], "capa": r.get("capa") or "",
                    "nota": r.get("nota"), "genres": r.get("genres") or [], "anilist_id": r.get("anilist_id"), "mu_id": r.get("mu_id"),
                    "id": e["id"] if e else None, "lista": e.get("lista") if e else None})
    return out[:10]


def retrospectiva(d, periodo="mes", ref=""):
    """O mês ou o ano na Leitura, pelo histórico de capítulos abertos."""
    hoje = datetime.date.today()
    if periodo == "ano":
        ano = int(ref) if str(ref).isdigit() else hoje.year
        ini, fim, nome, chave = datetime.datetime(ano, 1, 1), datetime.datetime(ano + 1, 1, 1), str(ano), str(ano)
    else:
        try:
            ano, mes = [int(x) for x in str(ref).split("-")]
        except ValueError:
            ano, mes = hoje.year, hoje.month
        ini = datetime.datetime(ano, mes, 1)
        fim = datetime.datetime(ano + (mes == 12), mes % 12 + 1, 1)
        chave = f"{ano}-{mes:02d}"
        nome = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
                "novembro", "dezembro"][mes - 1] + f" de {ano}"
    t0, t1 = ini.timestamp(), fim.timestamp()
    por_id = {s["id"]: s for s in d["series"]}
    todas = [x for x in d.get("leituras") or [] if x.get("s") in por_id]
    primeira = {}
    for x in todas:
        primeira[x["s"]] = min(primeira.get(x["s"], x["t"]), x["t"])
    caps = {}
    for x in todas:
        if t0 <= x["t"] < t1:
            caps.setdefault((x["s"], x["c"]), x["t"])
    por_serie, por_dia, generos, tipos = Counter(), Counter(), Counter(), Counter()
    for (sid, _c), t in caps.items():
        por_serie[sid] += 1
        por_dia[datetime.date.fromtimestamp(t).isoformat()] += 1
        s = por_id[sid]
        for g in s.get("generos") or []:
            if g.lower() not in ADULTO:
                generos[g] += 1
        if s.get("tipo"):
            tipos[s["tipo"]] += 1

    def serie(sid, n):
        s = por_id[sid]
        return {"id": sid, "nome": s["nome"], "capitulos": n}

    dia, n_dia = por_dia.most_common(1)[0] if por_dia else ("", 0)
    meses = sorted({datetime.date.fromtimestamp(x["t"]).strftime("%Y-%m") for x in todas})
    return {
        "periodo": "ano" if periodo == "ano" else "mes", "ref": chave, "nome": nome,
        "capitulos": len(caps), "dias": len(por_dia), "series": len(por_serie),
        "mais_lidas": [serie(sid, n) for sid, n in por_serie.most_common(5)],
        "dia_top": {"data": dia, "capitulos": n_dia} if dia else None,
        "generos": [g for g, _ in generos.most_common(3)], "tipos": dict(tipos.most_common()),
        "comecadas": [serie(sid, por_serie[sid]) for sid, t in sorted(primeira.items(), key=lambda kv: kv[1]) if t0 <= t < t1][:12],
        "pouco": len(caps) < 10, "desde": min((x["t"] for x in todas), default=None), "meses": meses,
    }


def rotas(est, banco):
    bp = Blueprint("indicacoes", __name__, url_prefix="/api/indicacoes")

    @bp.get("")
    def inicio():
        banco()
        return jsonify({"climas": [{"chave": x["chave"], "nome": x["nome"]} for x in CLIMAS], "semana": escolha_da_semana(est)["item"]})

    @bp.get("/clima/<chave>")
    def no_clima(chave):
        return jsonify(indicar(ler(banco()), chave, request.args.getlist("pular")))

    @bp.get("/parecidas/<serie>")
    def as_parecidas(serie):
        r = parecidas(ler(banco()), serie)
        return jsonify(r) if r is not None else abort(404)

    @bp.get("/retrospectiva")
    def retro():
        ref = request.args.get("ref", "")
        if ref and not re.fullmatch(r"(19|20)\d\d(-(0[1-9]|1[0-2]))?", ref):
            abort(404)
        return jsonify(retrospectiva(ler(banco()), "ano" if len(ref) == 4 or request.args.get("periodo") == "ano" else "mes", ref))

    return bp

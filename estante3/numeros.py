"""Os números das duas estantes: quanto foi jogado e lido, semana por semana. Portado da Estante 2, com os mesmos resultados."""
import math
import time

SEMANAS = 12


def inicio_da_semana(t):
    """Segunda-feira, 0h, da semana de t (no horário deste computador)."""
    lt = time.localtime(t)
    return time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday - lt.tm_wday, 0, 0, 0, 0, 0, -1))


def por_semana(eventos, agora, n=SEMANAS):
    """eventos: [(quando, valor)]. As últimas n semanas, da mais antiga para a atual."""
    inicios = [inicio_da_semana(agora)]
    for _ in range(n - 1):
        inicios.insert(0, inicio_da_semana(inicios[0] - 3600))  # uma hora antes da segunda-feira: a semana anterior
    soma = dict.fromkeys(inicios, 0)
    for t, v in eventos:
        if t >= inicios[0] and (k := inicio_da_semana(t)) in soma:
            soma[k] += v
    return [{"inicio": int(k), "valor": soma[k]} for k in inicios]


def _resto(ev, agora):
    return {"semana": int(sum(v for t, v in ev if t >= agora - 7 * 86400)), "mes": int(sum(v for t, v in ev if t >= agora - 30 * 86400)), "por_semana": por_semana(ev, agora), "desde": int(min(t for t, _ in ev)) if ev else None}


def jogos(c, agora=None):
    agora, onde = agora or time.time(), "NOT j.guardado AND j.tirado_em IS NULL AND NOT coalesce(j.escondido, 0)"
    ev = [tuple(r) for r in c.execute(f"SELECT s.inicio, s.segundos FROM jogo_sessoes s JOIN jogos j ON j.id = s.jogo WHERE {onde}")]
    gs = c.execute(f"SELECT j.id, j.nome, coalesce(j.segundos, 0) AS s, j.situacao FROM jogos j WHERE {onde} ORDER BY s DESC, j.ordem").fetchall()
    sit = {}
    for g in gs:
        if g["situacao"]:
            sit[g["situacao"]] = sit.get(g["situacao"], 0) + 1
    return {"total": int(sum(g["s"] for g in gs)), "jogados": sum(g["s"] > 0 for g in gs), "jogos": len(gs), "top": [{"id": g["id"], "nome": g["nome"], "valor": int(g["s"])} for g in gs[:10] if g["s"]], "situacoes": sit, **_resto(ev, agora)}


def leitura(c, agora=None):
    agora = agora or time.time()
    ss = {s["id"]: s for s in c.execute("SELECT id, nome, lista, lido FROM series WHERE NOT guardada AND tirada_em IS NULL AND NOT coalesce(escondido, 0) ORDER BY ordem")}
    ev, conta, listas = [], {}, {}
    for s, t in c.execute("SELECT serie, em FROM leituras ORDER BY em, id"):
        if s in ss:
            ev.append((t, 1))
            conta[s] = conta.get(s, 0) + 1
    for s in ss.values():
        if s["lista"]:
            listas[s["lista"]] = listas.get(s["lista"], 0) + 1
    return {"series": len(ss), "comecadas": sum(s["lido"] is not None for s in ss.values()), "capitulos": sum(math.floor(s["lido"]) for s in ss.values() if (s["lido"] or 0) > 0),
            "top": [{"id": k, "nome": ss[k]["nome"], "valor": v} for k, v in sorted(conta.items(), key=lambda x: -x[1])[:10]], "listas": listas, **_resto(ev, agora)}

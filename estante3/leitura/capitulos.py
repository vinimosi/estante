"""Os capítulos de uma obra e as edições deles em cada fonte. A leitura mora no capítulo; o que a fonte muda só alcança a edição. Nada aqui apaga linha nenhuma."""
import json

from .numeros import reconhecer

def mesmo(cap, n):
    """O capítulo da obra é este número? Volumes diferentes, quando os dois dizem, são capítulos diferentes."""
    return n.numero is not None and cap["numero"] == n.numero and cap["temporada"] == n.temporada and (None in (cap["volume"], n.volume) or cap["volume"] == n.volume)


def aplicar(c, obra_fonte, lista, agora):
    """Aplica a lista que veio da fonte. Quem chama abre a gravação: ou entra inteira, ou nada muda.

    Devolve o que aconteceu: novos, voltaram, sumiram, mudaram de número, se a lista pareceu incompleta e se é preciso confirmar a numeração."""
    of = c.execute("SELECT * FROM obra_fontes WHERE id=?", (obra_fonte,)).fetchone()
    tem = {e["chave"]: dict(e) for e in c.execute("SELECT * FROM edicoes WHERE obra_fonte=?", (obra_fonte,))}
    caps = {x["id"]: dict(x) for x in c.execute("SELECT * FROM caps WHERE serie=? ORDER BY id", (of["serie"],))}
    r = {"novos": [], "voltaram": [], "sumiram": [], "renumerados": [], "incompleta": False, "confirmar": False}
    vieram = {}
    for i, x in enumerate(lista):
        if x.get("url") and x["url"] not in vieram:
            vieram[x["url"]] = (i, x, reconhecer(x.get("nome"), x.get("numero"), x.get("volume"), of["titulo"] or ""))

    # uma fonte conta por temporada e a outra não: o número igual não quer dizer o mesmo capítulo
    de_outras = c.execute("SELECT DISTINCT e.temporada FROM edicoes e JOIN obra_fontes o ON o.id = e.obra_fonte WHERE o.serie=? AND o.id<>?", (of["serie"], obra_fonte)).fetchall()
    r["confirmar"] = bool(de_outras) and any(x[0] for x in de_outras) != any(n.temporada for _, _, n in vieram.values()) and bool(vieram)
    minhas = {e["cap"] for e in tem.values()}
    # a Estante 2 só sabia "lido até o 120": o que vier de uma fonte até ali já foi lido
    ate = max((x["numero"] for x in caps.values() if x["leitura"] == "lido" and x["leitura_de"] in ("trazido", "servico") and x["numero"] is not None), default=-1)

    def cap_para(n, x):
        for cap in caps.values():
            if mesmo(cap, n) and (not r["confirmar"] or cap["id"] in minhas):
                return cap["id"]
        rotulo = str(x.get("nome") or "").strip()[:300] or (f"Capítulo {n.numero:g}" if n.numero is not None else "Sem nome")
        leitura = ("lido", "trazido") if n.numero is not None and not n.temporada and not r["confirmar"] and n.numero <= ate else ("nao_lido", None)
        novo = c.execute("INSERT INTO caps (serie, temporada, volume, numero, rotulo, leitura, leitura_de) VALUES (?,?,?,?,?,?,?)", (of["serie"], *n, rotulo, *leitura)).lastrowid
        caps[novo] = {"id": novo, "temporada": n.temporada, "volume": n.volume, "numero": n.numero, "leitura": leitura[0], "leitura_de": leitura[1]}
        minhas.add(novo)
        return novo

    for chave, (i, x, n) in vieram.items():
        dados = (x.get("nome"), *n, json.dumps(x.get("grupos") or [], ensure_ascii=False), x.get("idioma"), x["data"] / 1000 if x.get("data") else None, i,
                 "trancado" if x.get("trancado") else "livre", json.dumps(x.get("memo"), ensure_ascii=False))
        e = tem.get(chave)
        if not e:
            r["novos"].append(c.execute("INSERT INTO edicoes (nome, temporada, volume, numero, grupos, idioma, saiu_em, ordem, acesso, memo, cap, obra_fonte, chave, na_fonte, vista_em) "
                                        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'disponivel',?)", (*dados, cap_para(n, x), obra_fonte, chave, agora)).lastrowid)
            continue
        if e["na_fonte"] != "disponivel":
            r["voltaram"].append(e["id"])
        cap = e["cap"]
        if (e["temporada"], e["numero"]) != (n.temporada, n.numero):
            r["renumerados"].append(e["id"])
            usado = caps[cap]["leitura"] != "nao_lido" or c.execute("SELECT 1 FROM cap_posicoes WHERE cap=?", (cap,)).fetchone()
            if not usado:  # o que já foi lido fica onde foi lido; a edição guarda o número novo
                cap = cap_para(n, x)
        c.execute("UPDATE edicoes SET nome=?, temporada=?, volume=?, numero=?, grupos=?, idioma=?, saiu_em=?, ordem=?, acesso=?, memo=?, cap=?, na_fonte='disponivel', vista_em=?, sumiu_em=NULL WHERE id=?",
                  (*dados, cap, agora, e["id"]))
        if cap != e["cap"]:
            c.execute("UPDATE baixados SET cap=? WHERE edicao=?", (cap, e["id"]))

    havia = [k for k, e in tem.items() if e["na_fonte"] == "disponivel"]
    r["incompleta"] = bool(tem) and (not vieram or sum(k in vieram for k in havia) * 2 < len(havia))
    for chave, e in tem.items():
        if chave in vieram or e["na_fonte"] == "removido":
            continue
        # lista vazia quase sempre é falha da fonte: nunca confirma que algo saiu
        fica = "desconhecido" if not vieram or (r["incompleta"] and e["na_fonte"] == "disponivel") else "removido"
        if fica != e["na_fonte"]:
            c.execute("UPDATE edicoes SET na_fonte=?, sumiu_em=coalesce(sumiu_em, ?) WHERE id=?", (fica, agora, e["id"]))
            if fica == "removido":
                r["sumiram"].append(e["id"])
    c.execute("UPDATE obra_fontes SET vista_em=?, situacao=? WHERE id=?", (agora, "incompleta" if r["incompleta"] else "certa", obra_fonte))
    return r


def lista(c, serie):
    """Os capítulos que dá para mostrar: os que existem em alguma fonte e os que a pessoa leu ou marcou, mesmo que não estejam em nenhuma."""
    return [dict(x) for x in c.execute(
        "SELECT c.*, count(e.id) AS edicoes, coalesce(sum(e.na_fonte = 'disponivel'), 0) AS disponiveis FROM caps c LEFT JOIN edicoes e ON e.cap = c.id WHERE c.serie=? GROUP BY c.id "
        "HAVING edicoes OR c.leitura <> 'nao_lido' OR c.leitura_de = 'pessoa' OR EXISTS (SELECT 1 FROM cap_posicoes p WHERE p.cap = c.id) ORDER BY coalesce(c.temporada, 1), c.numero IS NULL, c.numero, c.id", (serie,))]


def marcar(c, serie, ids, leitura, agora, ate_aqui=False):
    """Um, vários, ou tudo até um capítulo (pela ordem dos números). Devolve como estava, para desfazer."""
    todos = lista(c, serie)
    if ate_aqui:
        fim = next((i for i, x in enumerate(todos) if x["id"] == ids[0]), -1)
        ids = [x["id"] for x in todos[:fim + 1] if x["numero"] is not None or x["id"] == ids[0]]
    ids, antes = set(ids), []
    for x in todos:
        if x["id"] in ids and x["leitura"] != leitura:
            antes.append((x["leitura"], x["leitura_de"], x["lido_em"], x["id"]))
            c.execute("UPDATE caps SET leitura=?, leitura_de='pessoa', lido_em=? WHERE id=?", (leitura, agora if leitura == "lido" else None, x["id"]))
    return antes


def por_ate(c, serie, n, agora):
    """Uma conta diz que a leitura está no capítulo n. O que a pessoa desmarcou antes dele continua desmarcado."""
    caps = c.execute("SELECT id, numero, leitura, leitura_de FROM caps WHERE serie=? AND numero IS NOT NULL AND temporada IS NULL", (serie,)).fetchall()
    for k in caps:
        if k["numero"] <= n and k["leitura"] != "lido" and (k["numero"] == n or k["leitura_de"] != "pessoa"):
            c.execute("UPDATE caps SET leitura='lido', leitura_de='servico', lido_em=? WHERE id=?", (agora, k["id"]))
        elif k["numero"] > n and k["leitura"] == "lido":  # só acontece quando a pessoa escolheu o valor menor
            c.execute("UPDATE caps SET leitura='nao_lido', leitura_de='pessoa', lido_em=NULL WHERE id=?", (k["id"],))
    if n and not any(k["numero"] == n for k in caps):
        c.execute("INSERT INTO caps (serie, numero, rotulo, leitura, leitura_de, lido_em) VALUES (?,?,?,'lido','servico',?)", (serie, n, f"Capítulo {n:g}", agora))
    resumir(c, serie)


def desfazer(c, antes):
    c.executemany("UPDATE caps SET leitura=?, leitura_de=?, lido_em=? WHERE id=?", antes)


def _maior(c, serie, onde):
    r = c.execute(f"SELECT c.numero FROM caps c WHERE c.serie=? AND c.numero IS NOT NULL AND {onde} ORDER BY coalesce(c.temporada, 1) DESC, c.numero DESC LIMIT 1", (serie,)).fetchone()
    return r[0] if r else None


def resumir(c, serie, agora=None):
    """O resumo que as listas mostram: até onde a pessoa leu e até onde a obra vai."""
    s = c.execute("SELECT lido, disponivel FROM series WHERE id=?", (serie,)).fetchone()
    lido, vai = _maior(c, serie, "c.leitura = 'lido'"), _maior(c, serie, "EXISTS (SELECT 1 FROM edicoes e WHERE e.cap = c.id AND e.na_fonte <> 'removido')")
    c.execute("UPDATE series SET lido=?, disponivel=? WHERE id=?", (0 if lido is None and s["lido"] == 0 else lido, max(vai or 0, s["disponivel"] or 0) or None, serie))
    if agora and lido is not None and lido > (s["lido"] or 0):
        c.execute("UPDATE series SET lido_em=? WHERE id=?", (agora, serie))

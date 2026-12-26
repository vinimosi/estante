"""Juntar duas obras que já estão na estante, e desfazer. Nada é apagado: a que sai fica escondida, e cada linha que mudou é anotada para poder voltar."""
import json

from . import capitulos as C
from .numeros import Numero
from .repositorios import NaoDa

CAMPOS = ("descricao", "tipo", "autor", "ano", "publicacao", "lista", "capa", "capa_de", "anilist_id", "mal_id", "mu_id", "pagina_anilist", "pagina_mu", "nota_mu", "votos_mu", "favorito",
          "lido", "lido_em", "disponivel", "novo_desde", "nota")
MAIORES = ("lido_em", "novo_desde", "disponivel")
PESO = {"nao_lido": 0, "andamento": 1, "lido": 2}
forca = lambda k: (k["leitura_de"] == "pessoa", PESO[k["leitura"]])  # o que a pessoa marcou vale mais que o "lido até" da Estante 2


def _serie(c, s):
    return c.execute("SELECT * FROM series WHERE id=? AND tirada_em IS NULL AND NOT guardada", (s,)).fetchone()


def _numero(k):
    return Numero(k["temporada"], k["volume"], k["numero"])


def unir(c, fica, sai, agora):
    """Quem chama abre a gravação. Devolve {id, separados}: separados quando as duas contam os capítulos de jeitos diferentes."""
    a, b = _serie(c, fica), _serie(c, sai)
    if not a or not b or fica == sai:
        raise NaoDa("Uma dessas obras não está mais na estante.")
    d = {"fontes": [], "edicoes": [], "caps": [], "pares": [], "posicoes": [], "registros": {}, "etiquetas": [], "nomes": [], "campos": {}, "baixados": []}
    por_temporada = lambda s: {bool(r[0]) for r in c.execute("SELECT DISTINCT temporada FROM caps WHERE serie=? AND numero IS NOT NULL", (s,))}
    ta, tb = por_temporada(fica), por_temporada(sai)
    separados = bool(ta and tb) and (True in ta) != (True in tb)

    tem, destino = {(r["fonte"], r["chave"]): r["id"] for r in c.execute("SELECT * FROM obra_fontes WHERE serie=?", (fica,))}, {}
    sem_principal = not c.execute("SELECT 1 FROM obra_fontes WHERE serie=? AND principal", (fica,)).fetchone()
    for o in c.execute("SELECT * FROM obra_fontes WHERE serie=? ORDER BY id", (sai,)).fetchall():
        destino[o["id"]] = tem.get((o["fonte"], o["chave"]), o["id"])
        if destino[o["id"]] == o["id"]:
            d["fontes"].append([o["id"], o["principal"]])
            c.execute("UPDATE obra_fontes SET serie=?, principal=? WHERE id=?", (fica, o["principal"] if sem_principal else 0, o["id"]))

    meus = [dict(k) for k in c.execute("SELECT * FROM caps WHERE serie=? ORDER BY id", (fica,))]
    for k in c.execute("SELECT * FROM caps WHERE serie=? ORDER BY id", (sai,)).fetchall():
        eds = c.execute("SELECT * FROM edicoes WHERE cap=?", (k["id"],)).fetchall()
        # a mesma edição nas duas, ou o mesmo número. Sem número, só a mesma edição
        ja = next((r[0] for e in eds for r in c.execute("SELECT cap FROM edicoes WHERE obra_fonte=? AND chave=? AND id<>?", (destino[e["obra_fonte"]], e["chave"], e["id"]))), None)
        par = next((m for m in meus if m["id"] == ja), None) or (None if separados else next((m for m in meus if C.mesmo(m, _numero(k))), None))
        if par:
            novo = k if forca(k) > forca(par) else par
            d["pares"].append([k["id"], par["id"], [par["leitura"], par["leitura_de"], par["lido_em"]], [novo["leitura"], novo["leitura_de"], novo["lido_em"]]])
            if novo is k:
                c.execute("UPDATE caps SET leitura=?, leitura_de=?, lido_em=? WHERE id=?", (k["leitura"], k["leitura_de"], k["lido_em"], par["id"]))
                par.update(leitura=k["leitura"], leitura_de=k["leitura_de"], lido_em=k["lido_em"])
            for r in c.execute("SELECT id FROM baixados WHERE cap=?", (k["id"],)).fetchall():
                d["baixados"].append([r[0], k["id"]])
                c.execute("UPDATE baixados SET cap=? WHERE id=?", (par["id"], r[0]))
            pk, pp = (c.execute("SELECT * FROM cap_posicoes WHERE cap=?", (x,)).fetchone() for x in (k["id"], par["id"]))
            if pk and (not pp or pk["em"] > pp["em"]):
                d["posicoes"].append([par["id"], list(pp) if pp else None, pk["em"]])
                c.execute("INSERT OR REPLACE INTO cap_posicoes VALUES (?,?,?,?,?,?)", (par["id"], *tuple(pk)[1:]))
        else:
            d["caps"].append(k["id"])
            c.execute("UPDATE caps SET serie=? WHERE id=?", (fica, k["id"]))
        for e in eds:
            of, cap = destino[e["obra_fonte"]], par["id"] if par else k["id"]
            if (of, cap) == (e["obra_fonte"], e["cap"]) or of != e["obra_fonte"] and c.execute("SELECT 1 FROM edicoes WHERE obra_fonte=? AND chave=?", (of, e["chave"])).fetchone():
                continue
            d["edicoes"].append([e["id"], e["cap"], e["obra_fonte"]])
            c.execute("UPDATE edicoes SET cap=?, obra_fonte=? WHERE id=?", (cap, of, e["id"]))

    for t in ("leituras", "novidades"):
        d["registros"][t] = [r[0] for r in c.execute(f"SELECT id FROM {t} WHERE serie=?", (sai,))]
        c.execute(f"UPDATE {t} SET serie=? WHERE serie=?", (fica, sai))
    tenho = [tuple(r) for r in c.execute("SELECT valor, ordem FROM etiquetas WHERE tipo='serie' AND obra=? AND grupo='etiqueta'", (fica,))]
    n = max((o for _, o in tenho), default=-1)
    for (v,) in c.execute("SELECT valor FROM etiquetas WHERE tipo='serie' AND obra=? AND grupo='etiqueta' ORDER BY ordem", (sai,)).fetchall():
        if v not in [x for x, _ in tenho]:
            n += 1
            c.execute("INSERT INTO etiquetas VALUES ('serie', ?, 'etiqueta', ?, ?)", (fica, n, v))
            d["etiquetas"].append(n)
    nomes = {a["nome"]} | {r[0] for r in c.execute("SELECT nome FROM serie_nomes WHERE serie=?", (fica,))}
    n = c.execute("SELECT coalesce(max(ordem), -1) FROM serie_nomes WHERE serie=?", (fica,)).fetchone()[0]
    for v in dict.fromkeys([b["nome"], *(r[0] for r in c.execute("SELECT nome FROM serie_nomes WHERE serie=? ORDER BY ordem", (sai,)))]):
        if v not in nomes:
            n += 1
            c.execute("INSERT INTO serie_nomes VALUES (?,?,?)", (fica, n, v))
            d["nomes"].append(n)

    novos = {k: b[k] for k in CAMPOS if a[k] in (None, "") and b[k] not in (None, "") and k != "lido"}
    novos |= {k: max(a[k] or 0, b[k] or 0) for k in MAIORES if a[k] or b[k]}
    if "capa" in novos or not a["capa"]:
        novos["capa_de"] = b["capa_de"]
    if novos:
        c.execute(f"UPDATE series SET {', '.join(f'{k}=?' for k in novos)} WHERE id=?", (*novos.values(), fica))
    C.resumir(c, fica)
    depois = c.execute("SELECT * FROM series WHERE id=?", (fica,)).fetchone()
    d["campos"] = {k: [a[k], depois[k]] for k in CAMPOS if a[k] != depois[k]}
    c.execute("UPDATE series SET tirada_em=? WHERE id=?", (agora, sai))
    i = c.execute("INSERT INTO unioes (fica, sai, situacao, em, dados) VALUES (?,?,'unida',?,?)", (fica, sai, agora, json.dumps(d))).lastrowid
    return {"id": i, "separados": separados}


def _na(c, serie, cap):
    """O capítulo igual a este na outra obra; cria se não há. Para o que chegou de uma fonte depois da união."""
    k = c.execute("SELECT * FROM caps WHERE id=?", (cap,)).fetchone()
    for m in c.execute("SELECT * FROM caps WHERE serie=? ORDER BY id", (serie,)).fetchall():
        if C.mesmo(m, _numero(k)):
            return m["id"]
    cs = ("temporada", "volume", "numero", "rotulo", "leitura", "leitura_de", "lido_em")
    return c.execute(f"INSERT INTO caps (serie, {', '.join(cs)}) VALUES (?,?,?,?,?,?,?,?)", (serie, *(k[x] for x in cs))).lastrowid


def desfazer(c, uniao, agora):
    """As duas voltam como eram. O que foi marcado depois da união fica nas duas."""
    u = c.execute("SELECT * FROM unioes WHERE id=? AND situacao='unida'", (uniao,)).fetchone()
    if not u:
        raise NaoDa("Essas obras já não estão juntas.")
    a, b, d = u["fica"], u["sai"], json.loads(u["dados"])
    if c.execute("SELECT 1 FROM unioes WHERE situacao='unida' AND sai=?", (a,)).fetchone():
        raise NaoDa("Esta obra foi juntada a outra depois. Desfaça a outra primeiro.")
    for i, principal in d["fontes"]:
        c.execute("UPDATE obra_fontes SET serie=?, principal=? WHERE id=?", (b, principal, i))
    for i, cap, of in d["edicoes"]:
        c.execute("UPDATE edicoes SET cap=?, obra_fonte=? WHERE id=?", (cap, of, i))
    c.executemany("UPDATE caps SET serie=? WHERE id=?", [(b, i) for i in d["caps"]])
    for e in c.execute("SELECT e.id, e.cap, o.serie FROM edicoes e JOIN obra_fontes o ON o.id = e.obra_fonte JOIN caps k ON k.id = e.cap WHERE o.serie IN (?,?) AND k.serie <> o.serie", (a, b)).fetchall():
        c.execute("UPDATE edicoes SET cap=? WHERE id=?", (_na(c, e["serie"], e["cap"]), e["id"]))
    c.executemany("UPDATE baixados SET cap=? WHERE id=?", [(cap, i) for i, cap in d.get("baixados", ())])
    c.execute("UPDATE baixados SET cap=(SELECT cap FROM edicoes e WHERE e.id = edicao) WHERE cap IN (SELECT id FROM caps WHERE serie IN (?,?)) AND EXISTS (SELECT 1 FROM edicoes e WHERE e.id = edicao)", (a, b))
    for kb, ka, antes, posto in reversed(d["pares"]):
        agora_ = list(c.execute("SELECT leitura, leitura_de, lido_em FROM caps WHERE id=?", (ka,)).fetchone())
        c.execute("UPDATE caps SET leitura=?, leitura_de=?, lido_em=? WHERE id=?", (*(antes if agora_ == posto else agora_), ka if agora_ == posto else kb))
    for cap, antes, em in d["posicoes"]:
        p = c.execute("SELECT em FROM cap_posicoes WHERE cap=?", (cap,)).fetchone()
        if p and p[0] == em:
            c.execute("DELETE FROM cap_posicoes WHERE cap=?", (cap,))
            if antes:
                c.execute("INSERT INTO cap_posicoes VALUES (?,?,?,?,?,?)", antes)
    for t, l in d["registros"].items():
        c.executemany(f"UPDATE {t} SET serie=? WHERE id=?", [(b, i) for i in l])
    c.executemany("DELETE FROM etiquetas WHERE tipo='serie' AND obra=? AND grupo='etiqueta' AND ordem=?", [(a, i) for i in d["etiquetas"]])
    c.executemany("DELETE FROM serie_nomes WHERE serie=? AND ordem=?", [(a, i) for i in d["nomes"]])
    s = c.execute("SELECT * FROM series WHERE id=?", (a,)).fetchone()
    volta = {k: x[0] for k, x in d["campos"].items() if s[k] == x[1]}
    if volta:
        c.execute(f"UPDATE series SET {', '.join(f'{k}=?' for k in volta)} WHERE id=?", (*volta.values(), a))
    c.execute("UPDATE series SET tirada_em=NULL WHERE id=?", (b,))
    c.execute("UPDATE unioes SET situacao='desfeita', desfeita_em=? WHERE id=?", (agora, uniao))
    C.resumir(c, a)
    C.resumir(c, b)
    return b


def nao_sao(c, ids, agora):
    """A pessoa disse que não são a mesma obra: a Estante para de sugerir."""
    for i, x in enumerate(ids):
        for y in ids[i + 1:]:
            c.execute("INSERT INTO unioes (fica, sai, situacao, em) VALUES (?,?,'negada',?)", (x, y, agora))


def repetidas(c, igual):
    """Grupos de obras que podem ser a mesma: o mesmo código num serviço, a mesma página na mesma fonte ou o mesmo nome. Só sugere."""
    ss = {r["id"]: dict(r) for r in c.execute("SELECT s.id, s.nome, s.lido, s.disponivel, s.lista, s.capa, s.mu_id, s.anilist_id, s.mal_id, s.ordem, c.largura, c.altura, c.matiz, c.forca FROM series s "
                                              "LEFT JOIN capas c ON c.arquivo = s.capa WHERE NOT s.guardada AND s.tirada_em IS NULL AND NOT coalesce(s.escondido, 0) ORDER BY s.ordem")}
    pistas = {}
    por = lambda chave, s: pistas.setdefault(chave, []).append(s)
    for s in ss.values():
        por(("nome", igual(s["nome"])), s["id"])
        for k in ("mu_id", "anilist_id", "mal_id"):
            if s[k]:
                por((k, s[k]), s["id"])
    for r in c.execute("SELECT serie, nome FROM serie_nomes"):
        if r["serie"] in ss and ("nome", igual(r["nome"])) in pistas:
            por(("nome", igual(r["nome"])), r["serie"])
    for r in c.execute("SELECT serie, fonte, chave FROM obra_fontes WHERE chave <> ''"):
        if r["serie"] in ss:
            por(("pagina", r["fonte"], r["chave"]), r["serie"])
    nao = {frozenset((r["fica"], r["sai"])) for r in c.execute("SELECT fica, sai FROM unioes WHERE situacao = 'negada'")}  # desfazer pode ser só um engano na escolha: continua sugerindo
    pai, porque = {s: s for s in ss}, {}

    def raiz(x):
        while pai[x] != x:
            x = pai[x]
        return x
    for (tipo, *_), l in pistas.items():
        l = list(dict.fromkeys(l))
        for i, x in enumerate(l):
            for y in l[i + 1:]:
                if frozenset((x, y)) not in nao:
                    pai[raiz(y)] = raiz(x)
                    for z in (x, y):
                        porque.setdefault(z, set()).add("nome" if tipo == "nome" else "pagina" if tipo == "pagina" else "codigo")
    grupos = {}
    for s in ss:
        if s in porque:
            grupos.setdefault(raiz(s), []).append(s)
    return [{"porque": sorted(set().union(*(porque[s] for s in g))), "obras": [ss[s] for s in g]} for g in grupos.values()]

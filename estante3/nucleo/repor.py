"""Trazer os dados da Estante 2 de novo não pode levar embora o que foi feito na Estante 3.

Depois da conferência, com os dados novos ainda fora de uso, passam do banco antigo para o novo: as sessões jogadas aqui, os
jogos que nasceram aqui, o que você mudou (campo por campo, em `mudancas`), as capas e dados que a Estante 3 achou e a música
(o que tocou, o que você tirou do histórico, letras com o acerto do tempo, discos e artistas).
Da Leitura: as obras guardadas aqui, as ligadas a uma fonte, os capítulos delas, o que você marcou, os baixados, a fila, as obras que você juntou,
a lista, a nota, as favoritas e as categorias que você mudou, e o que já estava combinado com as contas."""
import json
import sqlite3

from ..jogos import acervo as Ac
from ..jogos import pastas as P
from ..leitura import biblioteca as Bi
from ..leitura import capitulos as C
from ..leitura import unir as U

ACHADOS = ("capa", "capa_de", "descricao", "dados_de", "estudio", "ano", "pagina")


def _par(j, novos, por_id):
    """O mesmo jogo no banco novo: pela identificação, pela loja ou pelo arquivo."""
    if j["id"] in por_id:
        return por_id[j["id"]]
    for f in Ac.fontes(j):
        for n in novos:
            for g in Ac.fontes(n):
                if f["loja"] and Ac.chave_loja(f) == Ac.chave_loja(g) or f["exe"] and not f["loja"] and P.norm_path(f["exe"]) == P.norm_path(g["exe"]):
                    return n
    return None


def _capa(v, c, nome):
    r = nome and v.execute("SELECT * FROM capas WHERE arquivo=?", (nome,)).fetchone()
    if r:
        c.execute("INSERT OR IGNORE INTO capas VALUES (?,?,?,?,?,?,?)", tuple(r))


def repor(velho, novo):
    """Devolve quantas coisas de cada tipo voltaram."""
    v = velho.ler()
    conta = {"sessoes": 0, "jogos": 0, "mudancas": 0, "musicas": 0, "obras": 0}
    with novo.gravar() as c:
        antigos, novos = Ac.todos(v), Ac.todos(c)
        por_id, qual = {n["id"]: n for n in novos}, {}
        mudancas, sessoes = {}, {}
        for r in v.execute("SELECT * FROM mudancas"):
            mudancas.setdefault(r["jogo"], {})[r["campo"]] = r["em"]
        for r in v.execute("SELECT * FROM jogo_sessoes WHERE aqui"):
            sessoes.setdefault(r["jogo"], []).append(r)
        juntados = {r[0]: json.loads(r[1]) for r in v.execute("SELECT obra, valor FROM obra_dados WHERE tipo='jogo' AND chave='juntado_em'")}
        ordem = c.execute("SELECT coalesce(max(ordem), -1) + 1 FROM jogos").fetchone()[0]
        for j in antigos:
            n = _par(j, novos, por_id)
            if n is None:
                if not (j["aqui"] or mudancas.get(j["id"]) or sessoes.get(j["id"])):
                    continue  # veio da Estante 2 e saiu de lá: segue o que você decidiu lá (e continua no banco guardado)
                cols = {k: x for k, x in j.items() if k != "outras"} | {"ordem": ordem}
                ordem += 1
                c.execute(f"INSERT INTO jogos ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", tuple(cols.values()))
                for t, cs in (("etiquetas", "tipo, obra, grupo, ordem, valor"), ("obra_dados", "tipo, obra, chave, valor")):
                    for r in v.execute(f"SELECT {cs} FROM {t} WHERE tipo='jogo' AND obra=?", (j["id"],)):
                        c.execute(f"INSERT INTO {t} ({cs}) VALUES ({','.join('?' * len(r))})", tuple(r))
                for r in v.execute("SELECT * FROM jogo_sessoes WHERE jogo=?", (j["id"],)):
                    c.execute("INSERT INTO jogo_sessoes (jogo, inicio, segundos, aqui) VALUES (?,?,?,?)", (j["id"], r["inicio"], r["segundos"], r["aqui"]))
                for campo, em in mudancas.get(j["id"], {}).items():
                    c.execute("INSERT OR REPLACE INTO mudancas VALUES (?,?,?)", (j["id"], campo, em))
                _capa(v, c, j["capa"])
                novos.append(j)
                por_id[j["id"]] = j
                qual[j["id"]] = j["id"]
                conta["jogos"] += 1
                continue
            i = qual[j["id"]] = n["id"]
            tem = {r[0] for r in c.execute("SELECT inicio FROM jogo_sessoes WHERE jogo=?", (i,))}
            for r in sessoes.get(j["id"], []):
                if r["inicio"] not in tem:
                    c.execute("INSERT INTO jogo_sessoes (jogo, inicio, segundos, aqui) VALUES (?,?,?,1)", (i, r["inicio"], r["segundos"]))
                    c.execute("UPDATE jogos SET segundos = coalesce(segundos, 0) + ? WHERE id=?", (r["segundos"], i))
                    conta["sessoes"] += 1
            if j["jogado_em"]:
                c.execute("UPDATE jogos SET jogado_em = max(coalesce(jogado_em, 0), ?) WHERE id=?", (j["jogado_em"], i))
            for campo, em in mudancas.get(j["id"], {}).items():
                if campo == "etiquetas":
                    Ac.etiquetas(c, i, "etiqueta", Ac.ler_etiquetas(v, j["id"], "etiqueta"))
                elif campo == "fonte":
                    m = {**n, **{col: j[col] for col in Ac.FONTE.values()}, "outras": j["outras"]}
                    Ac.gravar_fontes(c, m)
                    n.update(m)  # os próximos jogos são comparados com o arquivo que vale agora
                elif campo == "nunca_steam":
                    Ac.guardar_dado(c, i, campo, Ac.dado(v, j["id"], campo))
                elif campo == "zerado":  # o tempo de antes continua fora da conta, e guardado
                    c.execute("DELETE FROM jogo_sessoes WHERE jogo=? AND inicio < ?", (i, em))
                    s, u = c.execute("SELECT coalesce(sum(segundos), 0), max(inicio + segundos) FROM jogo_sessoes WHERE jogo=?", (i,)).fetchone()
                    Ac.mudar(c, i, segundos=s, jogado_em=u)
                    Ac.guardar_dado(c, i, campo, Ac.dado(v, j["id"], campo))
                elif campo in j:
                    if campo == "capa":
                        _capa(v, c, j["capa"])
                    Ac.mudar(c, i, **{campo: j[campo]})
                c.execute("INSERT OR REPLACE INTO mudancas VALUES (?,?,?)", (i, campo, em))
                conta["mudancas"] += 1
            agora = Ac.pegar(c, i)
            if not agora["capa"] and j["capa"]:
                _capa(v, c, j["capa"])
            falta = {k: j[k] for k in ACHADOS if j[k] and not agora[k] and k not in mudancas.get(j["id"], {})}
            if falta:
                Ac.mudar(c, i, **falta)
            if not Ac.ler_etiquetas(c, i, "genero"):
                Ac.etiquetas(c, i, "genero", Ac.ler_etiquetas(v, j["id"], "genero"))
        for o, p in juntados.items():
            if o in qual and p in qual and qual[o] != qual[p] and not Ac.dado(c, qual[o], "juntado_em"):
                Ac.juntar(novo, [qual[p], qual[o]], qual[p])
        for campo, em in mudancas.get("", {}).items():
            if campo.startswith("segredo:"):  # uma chave posta ou tirada aqui
                k = campo[8:]
                c.execute("DELETE FROM segredos WHERE chave=?", (k,))
                for r in v.execute("SELECT valor FROM segredos WHERE chave=?", (k,)):
                    c.execute("INSERT INTO segredos VALUES (?,?)", (k, r[0]))
                c.execute("INSERT OR REPLACE INTO mudancas VALUES ('',?,?)", (campo, em))
                continue
            r = v.execute("SELECT valor FROM ajustes WHERE chave=?", (campo,)).fetchone()
            if r:
                c.execute("INSERT OR REPLACE INTO ajustes VALUES (?,?)", (campo, r[0]))
                c.execute("INSERT OR REPLACE INTO mudancas VALUES ('',?,?)", (campo, em))
                conta["mudancas"] += 1
        conta["musicas"] = _musica(v, c)
        conta["obras"] = _leitura(v, c)
    return conta


def _musica(v, c):
    voltaram = 0
    for r in v.execute("SELECT * FROM tocadas WHERE aqui OR tirada ORDER BY em").fetchall():
        # as duas Estantes abertas ao mesmo tempo anotam a mesma música: fica uma vez só
        mesma = c.execute("SELECT id FROM tocadas WHERE chave=? AND abs(em - ?) < 60 AND aqui IS NULL", (r["chave"], r["em"])).fetchone()
        if mesma:
            c.execute("UPDATE tocadas SET ouvida=?, album=?, tirada=? WHERE id=?", (r["ouvida"], r["album"], r["tirada"], mesma["id"]))
        else:
            cols = [k for k in r.keys() if k != "id"]
            c.execute(f"INSERT INTO tocadas ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", tuple(r[k] for k in cols))
            voltaram += 1
    ate = Ac.ajuste(v, "musica_apagada", 0.0)  # o histórico que você apagou de vez não volta com os dados da Estante 2
    if ate:
        c.execute("DELETE FROM tocadas WHERE em <= ? AND aqui IS NULL", (ate,))
    for t in ("faixas", "artistas"):
        for r in v.execute(f"SELECT * FROM {t}").fetchall():
            c.execute(f"INSERT OR REPLACE INTO {t} ({','.join(r.keys())}) VALUES ({','.join('?' * len(r))})", tuple(r))
    return voltaram


def _por(c, tabela, r, **troca):
    """Copia uma linha de outro banco. Devolve o número dela neste."""
    d = {k: r[k] for k in r.keys() if k != "id" or tabela == "series"} | troca
    return c.execute(f"INSERT INTO {tabela} ({','.join(d)}) VALUES ({','.join('?' * len(d))})", tuple(d.values())).lastrowid


def _leitura(velho, c):
    """As uniões são desfeitas numa cópia na memória, as obras voltam uma a uma e as uniões são refeitas com os dados novos."""
    v = sqlite3.connect(":memory:")
    velho.backup(v)
    v.row_factory = sqlite3.Row
    unidas = v.execute("SELECT * FROM unioes WHERE situacao='unida' ORDER BY id").fetchall()
    for u in reversed(unidas):
        U.desfazer(v, u["id"], u["em"])
    voltaram = _obras(v, c)
    _vistos(v, c)
    for r in v.execute("SELECT * FROM leituras WHERE aqui").fetchall():
        if not c.execute("SELECT 1 FROM leituras WHERE serie=? AND capitulo IS ? AND abs(em - ?) < 60", (r["serie"], r["capitulo"], r["em"])).fetchone():
            _por(c, "leituras", r)
    for r in v.execute("SELECT * FROM novidades WHERE aqui").fetchall():
        if not c.execute("SELECT 1 FROM novidades WHERE serie=? AND capitulo IS ?", (r["serie"], r["capitulo"])).fetchone():
            _por(c, "novidades", r)
    for u in unidas:
        U.unir(c, u["fica"], u["sai"], u["em"])
    for u in velho.execute("SELECT * FROM unioes WHERE situacao <> 'unida'"):
        _por(c, "unioes", u)
    for m in velho.execute("SELECT * FROM mudancas WHERE jogo LIKE 'serie:%'").fetchall():
        s, campo = m["jogo"][6:], m["campo"]
        r = velho.execute("SELECT * FROM series WHERE id=?", (s,)).fetchone()
        if not r or not c.execute("SELECT 1 FROM series WHERE id=?", (s,)).fetchone():
            continue
        if campo == "etiquetas":
            Bi.por_etiquetas(c, s, Bi.etiquetas(velho, s))
        else:
            c.execute(f"UPDATE series SET {campo}=? WHERE id=?", (r[campo], s))
        c.execute("INSERT OR REPLACE INTO mudancas VALUES (?,?,?)", tuple(m))
    for r in velho.execute("SELECT * FROM vinculos").fetchall():  # sem o último valor combinado, tudo voltaria a perguntar
        if c.execute("SELECT 1 FROM series WHERE id=?", (r["serie"],)).fetchone():
            _por(c, "vinculos", r)
    v.close()
    return voltaram


def _vistos(v, c):
    """Os capítulos que a extensão do navegador entregou só à Estante 3, nos sites que vieram da Estante 2: continuam, com o endereço e o aviso de novo."""
    for o in v.execute("SELECT * FROM obra_fontes WHERE origem='trazido'").fetchall():
        n = c.execute("SELECT id, vista_em FROM obra_fontes WHERE serie=? AND fonte=? AND chave=?", (o["serie"], o["fonte"], o["chave"])).fetchone()
        if not n:
            continue
        tem, maior = {r[0] for r in c.execute("SELECT chave FROM edicoes WHERE obra_fonte=?", (n["id"],))}, None
        for e in v.execute("SELECT * FROM edicoes WHERE obra_fonte=? ORDER BY id", (o["id"],)).fetchall():
            if e["chave"] in tem:
                continue
            k = v.execute("SELECT * FROM caps WHERE id=?", (e["cap"],)).fetchone()
            x = c.execute("SELECT id FROM caps WHERE serie=? AND numero IS ? AND temporada IS ? AND (? IS NOT NULL OR rotulo=?) ORDER BY volume IS NOT ?, id LIMIT 1",
                          (o["serie"], k["numero"], k["temporada"], k["numero"], k["rotulo"], k["volume"])).fetchone()
            _por(c, "edicoes", e, cap=x["id"] if x else _por(c, "caps", k), obra_fonte=n["id"])
            if e["na_fonte"] == "disponivel":
                maior = max(maior or 0, e["numero"] or 0)
        if (o["vista_em"] or 0) > (n["vista_em"] or 0):
            c.execute("UPDATE obra_fontes SET vista_em=? WHERE id=?", (o["vista_em"], n["id"]))
        if maior:
            c.execute("UPDATE series SET novo_desde=coalesce(?, novo_desde), disponivel=? WHERE id=? AND ? > coalesce(disponivel, 0)",
                      (v.execute("SELECT novo_desde FROM series WHERE id=?", (o["serie"],)).fetchone()[0], maior, o["serie"], maior))


def _obras(v, c):
    minhas = [r[0] for r in v.execute(
        "SELECT fica FROM unioes WHERE situacao <> 'negada' UNION SELECT sai FROM unioes WHERE situacao <> 'negada' UNION SELECT id FROM series WHERE aqui OR tirada_em UNION SELECT serie FROM obra_fontes WHERE origem <> 'trazido' UNION SELECT k.serie FROM baixados b JOIN caps k ON k.id = b.cap UNION SELECT serie FROM caps WHERE leitura_de IN ('pessoa', 'servico') UNION SELECT s.id FROM series s JOIN mudancas m ON m.jogo = 'serie:' || s.id "
        "UNION SELECT c.serie FROM cap_posicoes p JOIN caps c ON c.id = p.cap WHERE NOT EXISTS (SELECT 1 FROM posicoes q WHERE q.serie = c.serie AND q.capitulo = c.numero AND coalesce(q.em, 0) = p.em)")]
    for s in minhas:
        velha, nova = v.execute("SELECT * FROM series WHERE id=?", (s,)).fetchone(), c.execute("SELECT * FROM series WHERE id=?", (s,)).fetchone()
        sumiu = nova is None  # nasceu aqui, ou saiu da Estante 2 depois de você mexer nela aqui
        if sumiu:
            _por(c, "series", velha, ordem=c.execute("SELECT coalesce(max(ordem), -1) + 1 FROM series").fetchone()[0])
            for r in v.execute("SELECT * FROM serie_nomes WHERE serie=?", (s,)):
                _por(c, "serie_nomes", r)
            for t in ("etiquetas", "obra_dados"):
                for r in v.execute(f"SELECT * FROM {t} WHERE tipo='serie' AND obra=?", (s,)):
                    _por(c, t, r)
        else:
            c.execute("UPDATE series SET tirada_em=?, capa=coalesce(nullif(capa, ''), ?), descricao=coalesce(nullif(descricao, ''), ?), autor=coalesce(nullif(autor, ''), ?) WHERE id=?",
                      (velha["tirada_em"], velha["capa"], velha["descricao"], velha["autor"], s))
        _capa(v, c, velha["capa"])
        fontes, copiadas = {}, set()
        for o in v.execute("SELECT * FROM obra_fontes WHERE serie=?", (s,)).fetchall():
            n = c.execute("SELECT id FROM obra_fontes WHERE serie=? AND fonte=? AND chave=?", (s, o["fonte"], o["chave"])).fetchone()
            if n is None and (sumiu or o["origem"] != "trazido"):
                n = (_por(c, "obra_fontes", o),)
                copiadas.add(o["id"])
            if n:
                fontes[o["id"]] = n[0]
        mexi = False
        for k in v.execute("SELECT * FROM caps WHERE serie=? ORDER BY id", (s,)).fetchall():
            eds = v.execute("SELECT * FROM edicoes WHERE cap=?", (k["id"],)).fetchall()
            pos = v.execute("SELECT * FROM cap_posicoes WHERE cap=?", (k["id"],)).fetchone()
            baixados = v.execute("SELECT * FROM baixados WHERE cap=?", (k["id"],)).fetchall()
            if not (k["leitura_de"] in ("pessoa", "servico") or pos or baixados or any(e["obra_fonte"] in copiadas for e in eds) or sumiu):
                continue
            if k["numero"] is not None:
                x = next((x for x in c.execute("SELECT * FROM caps WHERE serie=? AND numero=? ORDER BY id", (s, k["numero"])) if x["temporada"] == k["temporada"] and None in (x["volume"], k["volume"]) or x["volume"] == k["volume"] and x["temporada"] == k["temporada"]), None)
            else:
                x = next((r for e in eds if e["obra_fonte"] in fontes for r in c.execute("SELECT c.* FROM caps c JOIN edicoes e ON e.cap = c.id WHERE e.obra_fonte=? AND e.chave=?", (fontes[e["obra_fonte"]], e["chave"]))), None)
            i = x["id"] if x else _por(c, "caps", k)
            if x and k["leitura_de"] == "pessoa":  # o que você marcou aqui vale mais que o "lido até" da Estante 2
                c.execute("UPDATE caps SET leitura=?, leitura_de=?, lido_em=? WHERE id=?", (k["leitura"], k["leitura_de"], k["lido_em"], i))
            elif x and k["leitura_de"] == "servico" and x["leitura"] != "lido":  # veio de uma conta, e a Estante 2 ainda não sabia
                c.execute("UPDATE caps SET leitura='lido', leitura_de='servico', lido_em=? WHERE id=?", (k["lido_em"], i))
            mexi = mexi or k["leitura_de"] in ("pessoa", "servico")
            de = {}
            for e in eds:
                if e["obra_fonte"] in copiadas:
                    de[e["id"]] = _por(c, "edicoes", e, cap=i, obra_fonte=fontes[e["obra_fonte"]])
            for b in baixados:
                n = _por(c, "baixados", b, cap=i, edicao=de.get(b["edicao"]))
                for p in v.execute("SELECT * FROM baixar_paginas WHERE baixado=?", (b["id"],)):
                    _por(c, "baixar_paginas", p, baixado=n)
            tem = c.execute("SELECT em FROM cap_posicoes WHERE cap=?", (i,)).fetchone()
            if pos and (tem is None or pos["em"] > tem["em"]):
                c.execute("DELETE FROM cap_posicoes WHERE cap=?", (i,))
                _por(c, "cap_posicoes", pos, cap=i, edicao=de.get(pos["edicao"]))
        if mexi or copiadas:
            C.resumir(c, s)
            if velha["lido_em"]:
                c.execute("UPDATE series SET lido_em = max(coalesce(lido_em, 0), ?) WHERE id=?", (velha["lido_em"], s))
    return len(minhas)

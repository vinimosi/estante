"""Juntar obras repetidas e desfazer: a leitura nunca se perde, e desfazer devolve o banco exatamente como era."""
import json

from apoio import RAIZ, check, fim, montar_antiga
from estante3.leitura import capitulos as C, unir as U
from estante3.leitura.obras import _igual
from estante3.leitura.repositorios import NaoDa
from estante3.nucleo import conversao
from estante3.nucleo.banco import Banco

banco = Banco(RAIZ / "u.db")
c = banco.ler()
TABELAS = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite%' AND name <> 'unioes'")]
tudo = lambda b=banco: {t: sorted(map(tuple, b.ler().execute(f"SELECT * FROM {t}")), key=repr) for t in TABELAS}


def obra(s, nome=None, fonte="f1", chave=None, caps=(), temporada=None, lidos=(), de="pessoa", **k):
    with banco.gravar() as g:
        g.execute("INSERT INTO series (id, ordem, nome) VALUES (?, 0, ?)", (s, nome or s))
        for x, v in k.items():
            g.execute(f"UPDATE series SET {x}=? WHERE id=?", (v, s))
        of = g.execute("INSERT INTO obra_fontes (serie, fonte, chave, titulo, origem, principal) VALUES (?,?,?,?,'pessoa',1)", (s, fonte, chave or "/" + s, s)).lastrowid
        C.aplicar(g, of, [lista(n, temporada) for n in caps], 1)
        for n in lidos:
            g.execute("UPDATE caps SET leitura='lido', leitura_de=?, lido_em=5 WHERE serie=? AND numero=?", (de, s, n))
            g.execute("INSERT INTO leituras (serie, capitulo, em) VALUES (?,?,5)", (s, n))
        C.resumir(g, s)
    return of


def lista(n, temporada=None):
    return {"url": f"/c{n}", "nome": n if isinstance(n, str) else f"{f'Season {temporada} ' if temporada else ''}Chapter {n}"}


def unir(a, b):
    with banco.gravar() as g:
        return U.unir(g, a, b, 100)


def desfazer(i):
    with banco.gravar() as g:
        U.desfazer(g, i, 200)


def nao_da(f, *a):
    try:
        f(*a)
    except NaoDa:
        return True


por = lambda s: {x["numero"] if x["numero"] is not None else x["rotulo"]: x for x in C.lista(c, s)}
um = lambda s, *a: c.execute(s, a).fetchone()[0]

print("Juntar")
obra("a", "Torre", caps=[1, 2, 3], lidos=[1], tipo="Mangá")
obra("b", "Tower", fonte="f2", caps=[2, 3, 4, 5], lidos=[2, 3], autor="Alguém", tipo="Manhwa", mu_id=7)
with banco.gravar() as g:
    g.execute("INSERT INTO cap_posicoes VALUES (?, NULL, 4, .5, 20, 9)", (por("b")[4]["id"],))
    g.execute("INSERT INTO etiquetas VALUES ('serie', 'a', 'etiqueta', 0, 'boa'), ('serie', 'b', 'etiqueta', 0, 'boa'), ('serie', 'b', 'etiqueta', 1, 'torre')")
antes = tudo()
r = unir("a", "b")
check([n for n, x in por("a").items()] == [1, 2, 3, 4, 5] and [n for n, x in por("a").items() if x["leitura"] == "lido"] == [1, 2, 3], "os capítulos se encontram pelo número, e a leitura das duas vale")
check(por("a")[2]["edicoes"] == 2 and um("SELECT pagina FROM cap_posicoes WHERE cap=?", por("a")[4]["id"]) == 4, "cada capítulo com as duas fontes, e a posição junto")
s = dict(c.execute("SELECT * FROM series WHERE id='a'").fetchone())
check((s["nome"], s["tipo"], s["autor"], s["mu_id"], s["lido"], s["disponivel"]) == ("Torre", "Mangá", "Alguém", 7, 3, 5), "o que a obra já tinha fica; o que faltava é preenchido")
check(um("SELECT count(*) FROM leituras WHERE serie='a'") == 3 and um("SELECT nome FROM serie_nomes WHERE serie='a'") == "Tower" and [x[0] for x in c.execute("SELECT valor FROM etiquetas WHERE obra='a' ORDER BY ordem")] == ["boa", "torre"], "histórico, outro nome e etiquetas vão junto")
check(um("SELECT tirada_em FROM series WHERE id='b'") and nao_da(unir, "a", "b") and nao_da(unir, "a", "a"), "a outra sai da vista, e não dá para juntar duas vezes")
desfazer(r["id"])
check(tudo() == antes, "desfazer devolve o banco exatamente como era")
check(nao_da(desfazer, r["id"]), "e só uma vez")

print("Mudanças depois de juntar")
r = unir("a", "b")
with banco.gravar() as g:
    C.marcar(g, "a", [por("a")[5]["id"], por("a")[1]["id"]], "lido", 50)
    C.marcar(g, "a", [por("a")[2]["id"]], "nao_lido", 50)
    C.aplicar(g, um("SELECT id FROM obra_fontes WHERE fonte='f1'"), [lista(n) for n in (1, 2, 3, 4)], 60)  # o 4 veio da b; a fonte da a passou a ter
    C.aplicar(g, um("SELECT id FROM obra_fontes WHERE fonte='f2'"), [lista(n) for n in (1, 2, 3, 4, 5, 6)], 60)
check(por("a")[4]["edicoes"] == 2 and por("a")[1]["edicoes"] == 2 and len(por("a")) == 6, "listas novas entram na obra junta")
desfazer(r["id"])
check(sorted(por("a")) == [1, 2, 3, 4] and sorted(por("b")) == [1, 2, 3, 4, 5, 6], "ao desfazer, o que chegou depois vai para a obra da fonte certa")
check(por("a")[2]["leitura"] == por("b")[2]["leitura"] == "nao_lido" and por("b")[5]["leitura"] == "lido" and por("a")[1]["leitura"] == por("b")[1]["leitura"] == "lido", "e o que foi marcado depois fica nas duas")
check(not um("SELECT count(*) FROM edicoes e JOIN obra_fontes o ON o.id=e.obra_fonte JOIN caps k ON k.id=e.cap WHERE k.serie<>o.serie"), "nenhum capítulo aponta para a obra errada")

print("Casos difíceis")
obra("d1", fonte="site:x", chave="torre", caps=[1, 2, "Especial"], lidos=[1], de="trazido")
obra("d2", fonte="site:x", chave="torre", caps=[1, 2, 3, "Especial"], lidos=[1, 2], de="trazido")
antes = tudo()
r = unir("d1", "d2")
check(list(por("d1")) == [1, 2, 3, "Especial"] and [x["edicoes"] for x in por("d1").values()] == [1, 1, 1, 1] and um("SELECT count(*) FROM obra_fontes WHERE serie='d1'") == 1, "a mesma página duas vezes: nada aparece repetido, nem o que não tem número")
desfazer(r["id"])
check(tudo() == antes, "e volta igual")
obra("e1", caps=[1, 2], lidos=[1, 2])
obra("e2", fonte="f2", caps=[1, 2], temporada=2, lidos=[1])
r = unir("e1", "e2")
check(r["separados"] and len(C.lista(c, "e1")) == 4, "uma conta por temporada e a outra não: os capítulos ficam separados")
desfazer(r["id"])
obra("g1", caps=[1], lidos=[1], de="trazido")
obra("g2", fonte="f2", caps=[1])
with banco.gravar() as g:
    C.marcar(g, "g2", [por("g2")[1]["id"]], "lido", 7)
    C.marcar(g, "g2", [por("g2")[1]["id"]], "nao_lido", 8)
r = unir("g1", "g2")
check(por("g1")[1]["leitura"] == "nao_lido", "o que você marcou vale mais que o “lido até” que veio da Estante 2")
desfazer(r["id"])
antes = tudo()
r1, r2 = unir("e1", "g1"), None
r2 = unir("a", "e1")
check(nao_da(desfazer, r1["id"]), "uma união dentro de outra: primeiro a de fora")
desfazer(r2["id"])
desfazer(r1["id"])
check(tudo() == antes, "e as duas voltam")
with banco.gravar() as g:
    g.execute("UPDATE series SET lido=0 WHERE id='e2'")
antes = tudo()
desfazer(unir("e2", "g2")["id"])
check(um("SELECT lido FROM series WHERE id='e2'") in (0, 1), "obra com lido zero não vira outra coisa")

print("Sugestões")
obra("r1", "Solo: Nível Máximo!", fonte="f9", mu_id=50)
obra("r2", "solo nivel maximo", fonte="f8")
obra("r3", "Outra", fonte="f7", mu_id=50)
obra("h1", fonte="site:x", chave="mesma")
obra("h2", fonte="site:x", chave="mesma")
achou = lambda: [sorted(x["id"] for x in g["obras"]) for g in U.repetidas(c, _igual)]
check(["r1", "r2", "r3"] in achou() and ["h1", "h2"] in achou() and ["d1", "d2"] in achou(), f"mesmo nome, mesmo código ou mesma página, também depois de desfazer: {achou()}")
with banco.gravar() as g:
    U.nao_sao(g, ["r1", "r2", "r3"], 1)
check(not any("r1" in g for g in achou()) and ["h1", "h2"] in achou(), "disse que não são: para de sugerir")

print("Trazer os dados de novo")
velha, nova = montar_antiga(), RAIZ / "nova"
conversao.trazer(velha, nova, lambda *a: None, lambda: None)
b = Banco(nova / "estante.db")
with b.gravar() as g:
    U.nao_sao(g, ["s010", "s011"], 1)
    U.unir(g, "s005", "s006", 100)
    U.unir(g, "s005", "s007", 100)
    of = g.execute("INSERT INTO obra_fontes (serie, fonte, chave, titulo, origem) VALUES ('s006', 'f1', '/x', 'x', 'pessoa')").lastrowid
    k = g.execute("SELECT id FROM caps WHERE serie='s005' AND numero=7").fetchone()[0]
    C.marcar(g, "s005", [k], "nao_lido", 3)
resumo = lambda b, s: [(x["numero"], x["leitura"], x["edicoes"]) for x in C.lista(b.ler(), s)]
antes = resumo(b, "s005")
b.fechar()
rel = conversao.trazer(velha, nova, lambda *a: None, lambda: None)
b = Banco(nova / "estante.db")
c = b.ler()
check(rel["certo"] and resumo(b, "s005") == antes and antes, f"a união continua, com a mesma leitura {antes} {resumo(b, 's005')}")
check(um("SELECT count(*) FROM unioes WHERE situacao='unida'") == 2 and um("SELECT count(*) FROM unioes WHERE situacao='negada'") == 1 and um("SELECT tirada_em FROM series WHERE id='s006'"), "e o que você disse que não é a mesma também")
with b.gravar() as g:
    for (i,) in g.execute("SELECT id FROM unioes WHERE situacao='unida' ORDER BY id DESC").fetchall():
        U.desfazer(g, i, 5)
check([um("SELECT lido FROM series WHERE id=?", s) for s in ("s005", "s006", "s007")][:2] == [5, 6], "e ainda dá para desfazer depois")
lei = json.loads((velha / "leitura.json").read_text("utf-8"))
with b.gravar() as g:
    U.unir(g, "s005", "s006", 100)
b.fechar()
lei["series"] = [x for x in lei["series"] if x["id"] != "s006"]
(velha / "leitura.json").write_text(json.dumps(lei), "utf-8")
rel = conversao.trazer(velha, nova, lambda *a: None, lambda: None)
c = Banco(nova / "estante.db").ler()
check(rel["certo"] and um("SELECT lido FROM series WHERE id='s005'") == 6, "apagar a repetida na Estante 2 não leva a leitura que já estava junta")
check(not c.execute("PRAGMA foreign_key_check").fetchall(), "nenhuma ligação solta")
fim()

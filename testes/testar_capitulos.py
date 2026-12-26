"""Capítulos: reconhecer números e aplicar listas que mudam sem perder o que foi lido."""
from apoio import RAIZ, check, fim
from estante3.leitura import capitulos as C
from estante3.leitura.numeros import reconhecer
from estante3.nucleo.banco import Banco

print("Números")
for nome, certo in (("Chapter 12", (None, None, 12)), ("Vol. 3 Ch. 12.5: O fim", (None, 3, 12.5)), ("Capítulo 7 - 2 anos depois", (None, None, 7)), ("Cap. 12,5", (None, None, 12.5)), ("12", (None, None, 12)),
                    ("Season 2 Episode 5", (2, None, 5)), ("S2 E05", (2, None, 5)), ("Temporada 1 Capítulo 5", (None, None, 5)), ("2ª temporada, cap 3", (2, None, 3)), ("第12话", (None, None, 12)), ("34화", (None, None, 34)),
                    ("Ch.10a", (None, None, 10.1)), ("Extra 3", (None, None, None)), ("Especial de Natal", (None, None, None)), ("O dia 3 e o dia 4", (None, None, None)), ("", (None, None, None)), ("Volume 2", (None, 2, None)), ("#8", (None, None, 8))):
    check(tuple(reconhecer(nome)) == certo, f"{nome or 'vazio'}: {tuple(reconhecer(nome))}")
check(reconhecer("Chapter 9", "9.5").numero == 9.5 and reconhecer("x", "-1").numero is None and reconhecer("Capítulo 4", "ruim").numero == 4, "vale o número que a fonte declara, se ele fizer sentido")
check(reconhecer("Rua 66 - 3", titulo="Rua 66").numero == 3, "o número que faz parte do título não conta")

banco = Banco(RAIZ / "caps.db")
c = banco.ler()


def obra(s, fonte="f1"):
    c.execute("INSERT OR IGNORE INTO series (id, ordem, nome) VALUES (?, 0, ?)", (s, s))
    return c.execute("INSERT INTO obra_fontes (serie, fonte, chave, origem) VALUES (?,?,?,'pessoa')", (s, fonte, s)).lastrowid


cap = lambda n, url=None, nome=None, **k: {"url": url or f"/c/{n}", "nome": nome or f"Capítulo {n}", "numero": str(n), **k}
leit = lambda s: [tuple(r) for r in c.execute("SELECT id, leitura, leitura_de, lido_em FROM caps WHERE serie=? AND leitura<>'nao_lido' ORDER BY id", (s,))] + [tuple(r) for r in c.execute("SELECT p.* FROM cap_posicoes p JOIN caps ON caps.id = p.cap WHERE serie=? ORDER BY p.cap", (s,))]
estados = lambda of: {r["chave"]: r["na_fonte"] for r in c.execute("SELECT * FROM edicoes WHERE obra_fonte=?", (of,))}
por = lambda s: {x["numero"]: x for x in C.lista(c, s)}

print("Uma lista que muda")
of = obra("a")
A = [cap(n) for n in range(10, 0, -1)] + [{"url": "/extra", "nome": "Extra de verão", "numero": None, "memo": {"k": [1]}}]
r = C.aplicar(c, of, A, 100)
check(len(r["novos"]) == 11 and len(C.lista(c, "a")) == 11 and not r["incompleta"], "primeira lista")
r = C.aplicar(c, of, A, 101)
check(not any(r[k] for k in ("novos", "voltaram", "sumiram", "renumerados")), "a mesma lista de novo não muda nada")
C.marcar(c, "a", [por("a")[4]["id"]], "lido", 200, ate_aqui=True)
extra = next(x for x in C.lista(c, "a") if x["numero"] is None)
C.marcar(c, "a", [extra["id"]], "lido", 201)
c.execute("INSERT INTO cap_posicoes VALUES (?,1,7,.5,20,202)", (por("a")[5]["id"],))
antes = leit("a")
check(len(antes) == 6, "lidos até o 4, mais o extra, e o 5 pela metade")
B = [cap(12), cap(11)] + [cap(n) for n in range(10, 5, -1)] + [cap(5, "/c/5", "Capítulo 5 (novo nome)"), cap(3)]
r = C.aplicar(c, of, B, 300)
check(len(r["novos"]) == 2 and len(r["sumiram"]) == 4 and leit("a") == antes, "saíram o 1, o 2, o 4 e o extra: o que foi lido continua igual")
check(len(C.lista(c, "a")) == 13, "e os capítulos que saíram continuam na obra")
D = [cap(n, f"/novo/{n}") for n in range(12, 0, -1)]
r = C.aplicar(c, of, D, 400)
check(r["incompleta"] and "removido" not in {estados(of)[f"/c/{n}"] for n in range(5, 13)} and leit("a") == antes, "todos os endereços mudaram: avisa, não dá nada como removido e a leitura fica")
check(por("a")[3]["leitura"] == "lido" and por("a")[3]["edicoes"] == 2 and len(C.lista(c, "a")) == 13, "o endereço novo do 3 é outra edição do mesmo capítulo, já lido")
r = C.aplicar(c, of, D, 401)
check(estados(of)["/c/12"] == "removido" and leit("a") == antes, "a lista seguinte confirma o que saiu")
r = C.aplicar(c, of, A, 500)
r = C.aplicar(c, of, A, 501)
check(estados(of)["/extra"] == "disponivel" and leit("a") == antes and len(C.lista(c, "a")) == 13, "voltou a lista do começo: tudo como estava")

print("Listas ruins")
e0 = estados(of)
r = C.aplicar(c, of, [], 600)
check(r["incompleta"] and not r["sumiram"] and "disponivel" not in estados(of).values(), "lista vazia: situação desconhecida")
r = C.aplicar(c, of, [], 601)
check(not r["sumiram"] and leit("a") == antes, "por mais que se repita, uma lista vazia nunca dá nada como removido")
C.aplicar(c, of, A, 602)
check(estados(of) == e0, "e tudo volta quando a fonte volta")
try:
    with banco.gravar():
        C.aplicar(c, of, [cap(20), {"url": "/x", "nome": "Capítulo 21", "data": "ruim"}], 700)
except TypeError:
    pass
check(20 not in por("a") and estados(of) == e0, "erro no meio da lista: nada entra")

print("Números que mudam")
of = obra("b")
C.aplicar(c, of, [cap(1), cap(2), cap(3)], 1)
C.marcar(c, "b", [por("b")[2]["id"]], "lido", 2)
antes = leit("b")
r = C.aplicar(c, of, [cap(1), cap(2.5, "/c/2"), cap(4, "/c/3")], 3)
check(len(r["renumerados"]) == 2 and leit("b") == antes and por("b")[2]["leitura"] == "lido", "o 2, já lido, virou 2.5 na fonte: a leitura fica no 2")
check(4 in por("b") and 3 not in por("b"), "o 3, que ninguém leu, passa a ser o 4")

print("Duas fontes")
o1, o2 = obra("c"), obra("c", "f2")
C.aplicar(c, o1, [cap(n) for n in range(1, 6)], 1)
C.marcar(c, "c", [por("c")[2]["id"]], "lido", 2, ate_aqui=True)
r = C.aplicar(c, o2, [cap(n, grupos=["Outro"]) for n in range(1, 8)], 3)
check(not r["confirmar"] and len(C.lista(c, "c")) == 7 and por("c")[2]["edicoes"] == 2 and por("c")[2]["leitura"] == "lido", "a segunda fonte completa a primeira, sem repetir capítulo")
o1, o2 = obra("d"), obra("d", "f2")
C.aplicar(c, o1, [cap(n) for n in range(1, 21)], 1)
C.marcar(c, "d", [por("d")[5]["id"]], "lido", 2, ate_aqui=True)
r = C.aplicar(c, o2, [cap(n, f"/s{t}/{n}", f"Temporada {t} Capítulo {n}") for t in (1, 2) for n in range(1, 11)], 3)
check(r["confirmar"] and len(C.lista(c, "d")) == 40 and sum(x["leitura"] == "lido" for x in C.lista(c, "d")) == 5, "uma conta por temporada e a outra não: não junta sozinha, e pede para confirmar")
of = obra("e")
C.aplicar(c, of, [cap(n, f"/v{v}/{n}", volume=str(v)) for v in (1, 2) for n in (1, 2)], 1)
check(len(C.lista(c, "e")) == 4, "numeração que recomeça a cada volume não junta capítulos diferentes")

of = obra("f")
c.execute("INSERT INTO caps (serie, numero, rotulo, leitura, leitura_de) VALUES ('f', 7, 'Capítulo 7', 'lido', 'trazido')")
C.aplicar(c, of, [cap(n) for n in range(1, 11)], 1)
check([x["numero"] for x in C.lista(c, "f") if x["leitura"] == "lido"] == [1, 2, 3, 4, 5, 6, 7], "a Estante 2 dizia lido até o 7: os que vêm da fonte até ali entram como lidos")
C.marcar(c, "f", [por("f")[10]["id"]], "lido", 5)
C.aplicar(c, obra("f", "f2"), [cap(8.5)], 6)
check(por("f")[8.5]["leitura"] == "nao_lido", "marcar só o 10 não dá os de antes como lidos")
C.resumir(c, "f", 7)
check(tuple(c.execute("SELECT lido, disponivel, lido_em FROM series WHERE id='f'").fetchone()) == (10, 10, 7), "o resumo da obra acompanha")

print("Marcar")
antes = leit("c")
volta = C.marcar(c, "c", [por("c")[5]["id"]], "lido", 9, ate_aqui=True)
check(len(volta) == 3 and all(por("c")[n]["leitura"] == "lido" for n in range(1, 6)), "até aqui: só muda o que ainda não estava lido")
C.desfazer(c, volta)
check(leit("c") == antes, "desfazer")
fim()

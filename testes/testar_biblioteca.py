"""A biblioteca por dentro: mudar uma ou várias obras e desfazer, histórico, capítulos novos no ritmo de cada obra, indicações e números."""
import json
import threading
import time

from apoio import RAIZ, check, esperar, fim, montar_antiga
from estante3 import numeros as Nu
from estante3.leitura import indicacoes as I, novos as N, obras as O
from estante3.nucleo import conversao
from estante3.servidor import criar

velha, nova = montar_antiga(), RAIZ / "nova"
conversao.trazer(velha, nova)
app = criar(nova, velha)
est, cl = app.estante, app.test_client()
ir = lambda m, c, corpo=None: cl.open(c, method=m, json=corpo, headers={"X-Estante": "1"}, base_url="http://127.0.0.1:8766")
um = lambda s, *p: est.banco.ler().execute(s, p).fetchone()
serie = lambda i: next(x for x in ir("GET", "/api/acervo").json["series"] if x["id"] == i)
mudar = lambda *l: ir("PUT", "/api/biblioteca", {"obras": list(l)})
DIA = 86400

print("Mudar e desfazer")
r = mudar({"id": "s005", "lista": "Pausado", "nota": 8.5, "favorito": True, "por": ["Para  o fim de semana", "Relendo"]}, {"id": "s006", "por": ["Relendo"]}).json["antes"]
x = serie("s005")
check((x["lista"], x["nota"], x["favorito"], x["categorias"]) == ("Pausado", 8.5, 1, ["Para o fim de semana", "Relendo"]) and serie("s006")["categorias"] == ["Relendo"], "lista, nota, favorita e categorias, em duas obras de uma vez")
check(mudar(*r).status_code == 200 and (lambda y: (y["lista"], y["nota"], y["favorito"], y["categorias"]))(serie("s005")) == ("Quero ler", None, 0, []) and not serie("s006")["categorias"], "e desfaz como estava")
check(mudar({"id": "s005", "lista": "Quero ler"}).json["antes"] == [], "mudar para o que já é não anota nada")
for ruim, por in (({"id": "s005", "nota": 11}, "nota fora da escala"), ({"id": "s005", "nota": True}, "nota que não é número"), ({"id": "s005", "lista": "Inventada"}, "lista que não existe"), ({"id": "nada", "lista": "Lendo"}, "obra que não existe"), ({"id": "s005", "por": "x"}, "categoria mal escrita")):
    check(mudar({"id": "s006", "favorito": True}, ruim).status_code == 409 and not serie("s006")["favorito"], f"{por}: recusa, e nenhuma das outras muda")
check(cl.put("/api/biblioteca", json={"obras": [{"id": "s006", "favorito": True}]}, base_url="http://127.0.0.1:8766").status_code == 403, "outro site não consegue mudar")
mudar({"id": "s001", "lista": "Larguei", "tirar": ["nada"], "por": ["Guardar"]}, {"id": "s007", "nota": 7})
est.sinc.segurar(5), est.novos.segurar(5)
est.sinc.soltar(), est.novos.soltar()
vistos, para = [], threading.Event()


def insiste(caminho):
    """A tela pedindo sem parar enquanto os dados são trocados."""
    meu = app.test_client()
    while not para.is_set():
        r = meu.get(caminho, base_url="http://127.0.0.1:8766")
        vistos.append((caminho, r.status_code, (r.get_json(silent=True) or {}).get("erro")))


linhas_ = [threading.Thread(target=insiste, args=(x,)) for x in ("/api/estado", "/api/acervo", "/api/serie/s001", "/")]
[x.start() for x in linhas_]
for _ in range(6):
    pediu = ir("POST", "/api/trazer")
    fim_ = esperar(lambda: (e := ir("GET", "/api/estado")).status_code == 200 and not e.json["trazendo"], 25)
    check(pediu.status_code == 202 and fim_ and not est.falha, f"trazer os dados de novo {pediu.json} {fim_} {est.falha}")
para.set()
[x.join() for x in linhas_]
maus = {x for x in vistos if x[1] >= 500 and x[1] != 503}
check(not maus and all(x[1] == 200 for x in vistos if x[0] == "/api/estado"), f"quem pede algo no meio da troca dos dados não recebe um erro de dentro ({len(vistos)} pedidos, {sum(x[1] == 503 for x in vistos)} pediram para esperar) {list(maus)[:2]}")
check((serie("s001")["lista"], serie("s001")["categorias"], serie("s007")["nota"]) == ("Larguei", ["Guardar"], 7), "mantém o que foi mudado aqui")

print("Histórico")
with est.banco.gravar() as c:
    c.executemany("INSERT INTO leituras (serie, capitulo, em) VALUES ('s005', ?, ?)", [(i, 1700000000 + i // 3) for i in range(1, 451)])
p, vistos = ir("GET", "/api/biblioteca/historico").json, []
while True:
    vistos += [x["id"] for x in p["lidos"]]
    if not p["mais"]:
        break
    u = p["lidos"][-1]
    p = ir("GET", f"/api/biblioteca/historico?antes={u['em']}&id={u['id']}").json
check(len(vistos) == len(set(vistos)) == um("SELECT count(*) FROM leituras")[0], "em partes, sem repetir nem pular, mesmo com horários iguais")

print("O ritmo de cada obra")
A = 1_800_000_000
semanal = [A - DIA * 7 * i for i in range(1, 8)]
check(N.ritmo(semanal) == (7 * DIA, A - 7 * DIA) and N.ritmo(semanal[:2])[0] is None, "aprende o intervalo com três lançamentos ou mais")
check(N.ritmo([t + k * 600 for t in semanal for k in range(5)])[0] == 7 * DIA, "vários capítulos no mesmo dia contam como um lançamento")
perto, longe = [t + DIA for t in semanal], [t + 5 * DIA for t in semanal]
check(N.na_hora(perto, A - DIA, A) and not N.na_hora(longe, A - DIA, A), "olha perto do próximo, e não olha logo depois de um")
check(N.na_hora(longe, A - 8 * DIA, A) and N.na_hora([], A - DIA, A), "olha ao menos uma vez por semana, e sempre quando não sabe o ritmo")
parada = [t - 60 * DIA for t in semanal]
check(not N.na_hora(parada, A - 2 * DIA, A) and N.na_hora(parada, A - 4 * DIA, A), "obra parada é olhada de três em três dias")
with est.banco.gravar() as c:
    for i, (lista, pub, f) in enumerate([("Lendo", "", "a"), ("Quero ler", "", "a"), ("Terminado", "", "a"), ("Larguei", "", "a"), ("Lendo", "Cancelada", "a"), ("Quero ler", "Completa", "a"), ("Lendo", "Completa", "b"), ("Lendo", "", "site:comix"), ("Quero ler", None, "a")]):
        c.execute("INSERT INTO series (id, ordem, nome, lista, publicacao, aqui, lido_em) VALUES (?,?,?,?,?,1,?)", (f"n{i}", 800 + i, f"Nova {i}", lista, pub, 100 - i))
        c.execute("INSERT INTO obra_fontes (serie, fonte, chave, origem, vista_em) VALUES (?,?,?,'pessoa',0)", (f"n{i}", f, f"/n{i}"))
fila = [x for x in N.vencidas(est.banco.ler(), 12, time.time()) if x[0] == "n"]
check(fila == ["n0", "n6", "n1", "n8"], "as que a pessoa lê primeiro; terminadas, largadas, canceladas, completas e de navegador ficam de fora; sem situação conhecida, entra")
olhadas, recados = [], []


def falso(est, s, pular=(), avisar=True):
    of = um("SELECT fonte FROM obra_fontes WHERE serie=? AND chave=?", s, f"/{s}")["fonte"] if s[0] == "n" else "z"
    if of not in pular:
        olhadas.append(s)
    return {"novos": int(s == "n0"), "incompletas": [], "falhas": [{"id": of, "fonte": of, "frase": "caiu", "codigo": "http"}] if of == "a" and of not in pular else [], "vistas": int(of != "a"), "puladas": [of] if of in pular else []}


de_verdade, O.atualizar, N.PAUSA = O.atualizar, falso, 0
mandar = est.avisos.mandar
est.avisos.mandar = lambda n, **k: recados.append((n, k)) or mandar(n, **k)
est.novos.agora()
check([x for x in olhadas if x[0] == "n"] == ["n0", "n6"] and ("recado", {"texto": "Uma obra tem capítulo novo."}) in recados, "a fonte que caiu é deixada em paz pelo resto da volta, e a pessoa é avisada do que saiu")
olhadas.clear()
est.novos.agora()
check(not olhadas, "quem acabou de ser olhado não é olhado de novo")
check(ir("PUT", "/api/biblioteca/novos", {"horas": 0}).status_code == 200 and ir("GET", "/api/biblioteca/novos").json["horas"] == 0, "dá para deixar só quando a pessoa pedir")
est.novos._tentadas.clear()
est.novos.agora()
check(not olhadas and ir("PUT", "/api/biblioteca/novos", {"horas": 5}).status_code == 409, "e aí nada é olhado sozinho")
O.atualizar, est.avisos.mandar = de_verdade, mandar

print("Indicações e números")
with est.banco.gravar() as c:
    c.execute("DELETE FROM etiquetas WHERE tipo='serie' AND obra IN ('s001','s005','s006','s008')")
    for o, g in (("s001", "Romance"), ("s005", "Romance"), ("s009", "Romance"), ("s006", "Horror")):
        c.execute("INSERT INTO etiquetas VALUES ('serie', ?, 'genero', 0, ?)", (o, g))
    c.execute("UPDATE series SET lista='Lendo' WHERE id='s001'")
    c.execute("UPDATE series SET lista='Quero ler', lido=NULL WHERE id IN ('s005', 's006')")
    c.execute("INSERT OR REPLACE INTO obra_dados VALUES ('serie', 's001', 'recs_mu', ?)", (json.dumps([{"mu_id": 5005, "nome": "Vizinha", "capa": "https://cdn.mangaupdates.com/image/i1.jpg"}, {"mu_id": 5006, "nome": "Série 5", "capa": ""}]),))
r = ir("GET", "/api/indicacoes").json
check(len(r["climas"]) == 9 and r["semana"], "nove climas e uma escolha da semana")
check(ir("GET", "/api/indicacoes").json["semana"] == r["semana"], "a escolha fica a mesma até a semana virar")
x = ir("GET", "/api/indicacoes/clima/romance").json
check(x["item"] and x["item"]["nome"] in ("Série 5", "Vizinha", "Outra") and x["item"]["motivo"], "o clima indica com o motivo")
check(ir("GET", f"/api/indicacoes/clima/romance?pular={x['item']['chave']}").json["item"] != x["item"] or x["total"] == 1, "e “Outra” traz outra")
check(ir("GET", "/api/indicacoes/clima/nada").status_code == 404, "clima que não existe")
check({"Vizinha", "Série 5"} <= {y["nome"] for y in ir("GET", "/api/indicacoes/parecidas/s001").json}, "as parecidas de uma obra, da estante e de fora")
r = ir("GET", "/api/indicacoes/retrospectiva?periodo=ano&ref=2023").json
check(r["capitulos"] == 450 and r["mais_lidas"][0]["nome"] == "Série 5", "a retrospectiva de um ano")
check(ir("GET", "/api/indicacoes/retrospectiva?ref=lixo").status_code in (200, 400, 404), "um período sem sentido não derruba")
seg = Nu.inicio_da_semana(time.time())
s = Nu.por_semana([(seg + 5, 2), (seg - 5, 3), (seg - 999 * DIA, 9)], time.time())
check(len(s) == 12 and s[-1]["valor"] == 2 and s[-2]["valor"] == 3 and sum(x["valor"] for x in s) == 5, "as semanas começam na segunda-feira, e o antigo fica de fora")
r = ir("GET", "/api/numeros").json
check(r["leitura"]["top"][0]["nome"] == "Série 5" and r["jogos"]["total"] == 5400 + 61, "os números das duas estantes")
est._fechar()
fim()

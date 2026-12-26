"""Guardar na estante obras achadas numa fonte: capítulos, marcação, ligação, falhas da fonte e trazer os dados de novo sem perder nada."""
import json
import sqlite3
import threading
import time
import urllib.parse

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from apoio import RAIZ, check, esperar, fim, montar_antiga
import fonte_falsa as FF
from estante3.leitura import repositorios as R, servico as S
from estante3.nucleo import conversao
from estante3.servidor import criar

velha, nova = montar_antiga(), RAIZ / "nova"
R.SO_INTERNET = False
S.pasta_motor = lambda: None
rep = FF.Repositorio()
rep.pacotes = {"um.jar": FF.pacote("um"), "dois.jar": FF.pacote("dois")}
F1, F2 = FF.fonte_id("um"), FF.fonte_id("dois")
conversao.trazer(velha, nova, lambda *a: None, lambda: None)
real = S.Fontes
S.Fontes = lambda d, a: real(d, a, lambda e: FF.Falso(nova / "extensoes/troca" / e[-60:]), (.05, .1, .15))
app = criar(nova, velha)
est, c, AQUI = app.estante, app.test_client(), "http://127.0.0.1:8766"


def ped(m, u, b=None):
    r = c.open(u, method=m, base_url=AQUI, headers={"X-Estante": "1"}, **({"json": b} if b is not None else {}))
    return r.status_code, r.get_json(silent=True)


ped("POST", "/api/fontes/repositorio", {"endereco": rep.url, "chave": FF.CHAVE})
for p in ("um", "dois"):
    ped("POST", "/api/fontes/extensao", {"endereco": rep.url, "pacote": f"ext.de.{p}"})
um = lambda s, *a: est.banco.ler().execute(s, a).fetchone()[0]
serie = lambda i: ped("GET", f"/api/serie/{i}")[1]
por = lambda i: {x["numero"]: x for x in serie(i)["caps"]}
obra = lambda n, **k: {"url": f"/obra/{n}", "titulo": f"Obra {n}", "capa": "https://capa/x.png", "memo": {"n": n, **k}}
guardar = lambda f, o, **k: ped("POST", "/api/leitura/obras", {"fonte": f, "obra": o, **k})

print("O que veio da Estante 2")
s = serie("s001")
check([(x["numero"], x["leitura"]) for x in s["caps"]] == [(72, "lido"), (73, "lido"), (74, "andamento"), (75.5, "nao_lido"), (None, "nao_lido")], "os links e o histórico viraram capítulos, com o que já foi lido")
check({f["nome"] for f in s["fontes"]} == {"Comix", "Asura"} and s["lido"] == 73, "com os sites como fontes")

print("Guardar")
total = um("SELECT count(*) FROM series")
st, r = guardar(F1, obra(1))
A = r["id"]
check(st == 200 and serie(A)["nome"] == "Obra 1" and [x["numero"] for x in serie(A)["caps"]] == [1, 2, 3] and "mal()" not in serie(A)["descricao"], "guarda a obra, com os capítulos e sem as marcas da fonte")
capa = serie(A)["capa"]
check(serie(A)["largura"] == 120 and ped("GET", f"/capas/{capa}")[0] == 200, "com a capa")
check(guardar(F1, obra(1))[1]["id"] == A and um("SELECT count(*) FROM series") == total + 1, "guardar de novo não repete")
check(ped("GET", f"/api/leitura/onde?fonte={F1}&chave=/obra/1")[1]["id"] == A and A in [x["id"] for x in ped("GET", "/api/acervo")[1]["series"]], "e ela aparece na estante")
st, r = guardar(F2, obra(1))
check([x["id"] for x in r["parecidas"]] == [A] and um("SELECT count(*) FROM series") == total + 1, "o mesmo nome em outra fonte: pergunta, e não junta sozinha")
check(guardar(F1, {"titulo": "x"})[0] == 409 and guardar("999", obra(9))[0] == 502 and guardar(F1, obra(1, ruim=1) | {"url": "/ruim"}, nova=True)[0] == 502 and um("SELECT count(*) FROM series") == total + 1, "resposta estranha ou fonte que não existe: nada entra")

print("Marcar")
ids = {n: x["id"] for n, x in por(A).items()}
marcar = lambda i, caps, l="lido", **k: ped("POST", f"/api/leitura/{i}/marcar", {"caps": caps, "leitura": l, **k})
st, r = marcar(A, [ids[2]], ate_aqui=True)
check(r["mudaram"] == 2 and [por(A)[n]["leitura"] for n in (1, 2, 3)] == ["lido", "lido", "nao_lido"] and serie(A)["lido"] == 2, "lido até aqui")
check(ped("POST", "/api/leitura/desfazer", {"volta": r["volta"]})[0] == 200 and serie(A)["lido"] is None and por(A)[1]["leitura"] == "nao_lido" and ped("POST", "/api/leitura/desfazer", {"volta": r["volta"]})[0] == 409, "desfazer, uma vez só")
marcar(A, [ids[1], ids[2]])
for ruim in ({"caps": "1", "leitura": "lido"}, {"caps": [], "leitura": "lido"}, {"caps": [1], "leitura": "x"}):
    check(ped("POST", f"/api/leitura/{A}/marcar", ruim)[0] == 409, f"pedido errado recusado: {ruim}")

print("A fonte muda")
def lista(modo):
    with est.banco.gravar() as g:
        g.execute("UPDATE obra_fontes SET memo=? WHERE serie=? AND fonte=?", (json.dumps({"n": 1, "modo": modo}), A, F1))
    return ped("POST", f"/api/leitura/{A}/atualizar")[1]


r = lista("mais")
check(r["novos"] == 2 and serie(A)["disponivel"] == 5 and serie(A)["novo_desde"] and serie(A)["lido"] == 2, "capítulos novos aparecem")
r = lista("vazia")
check(r["incompletas"] == ["Fonte um"] and len(por(A)) == 5 and {e["na_fonte"] for x in serie(A)["caps"] for e in x["edicoes"]} == {"desconhecido"}, "lista vazia: avisa e não tira nada")
r = lista("caiu")
check(r["falhas"] and len(por(A)) == 5 and serie(A)["lido"] == 2, "fonte fora do ar: a obra continua igual")
lista("mais")
r = lista("menos")
check(por(A)[1]["leitura"] == "lido" and por(A)[1]["edicoes"][0]["na_fonte"] == "removido", "um capítulo lido que saiu da fonte continua lido")
lista("mais")

print("Ligar e separar")
st, r = guardar(F2, obra(1), ligar=A)
check(r["id"] == A and len(serie(A)["fontes"]) == 2 and len(por(A)) == 5 and len(por(A)[2]["edicoes"]) == 2 and por(A)[2]["leitura"] == "lido", "ligar outra fonte não repete capítulo nem mexe na leitura")
of = next(f["id"] for f in serie(A)["fontes"] if f["fonte"] == F2)
antes = [(x["numero"], x["leitura"]) for x in serie(A)["caps"]]
st, r = ped("POST", "/api/leitura/separar", {"obra_fonte": of})
check(st == 200 and [(x["numero"], x["leitura"]) for x in serie(A)["caps"]] == antes and por(r["id"])[2]["leitura"] == "lido" and len(serie(A)["fontes"]) == 1, "separar desfaz a ligação, e as duas ficam com a leitura")
check(ped("POST", "/api/leitura/separar", {"obra_fonte": of})[0] == 409, "não separa a única fonte")
ped("POST", f"/api/leitura/{r['id']}/tirar", {})
st, r = guardar(F2, obra(2), ligar="s001")
check(serie("s001")["lido"] == 73 and por("s001")[1]["leitura"] == "lido" and por("s001")[74]["leitura"] == "andamento", "ligar a uma obra da Estante 2, lida até o 73: os capítulos até ali entram como lidos")
ped("DELETE", "/api/fontes/extensao", {"pacote": "ext.de.dois"})
check(len(por("s001")) == 8 and "não está instalada" in " ".join(f["nome"] for f in serie("s001")["fontes"]), "tirar a extensão não mexe na obra nem no que foi lido")

print("Tirar e trazer os dados de novo")
B2 = guardar(F1, obra(7))[1]["id"]
ped("POST", f"/api/leitura/{B2}/tirar", {})
check(B2 not in [x["id"] for x in ped("GET", "/api/acervo")[1]["series"]] and serie(B2)["tirada_em"], "tirar esconde, com tudo guardado")
marcar("s001", [por("s001")[75.5]["id"]])
marcar("s005", [por("s005")[5]["id"]], "nao_lido")
time.sleep(1.1)
lei = json.loads((velha / "leitura.json").read_text("utf-8"))
next(x for x in lei["series"] if x["id"] == "s001")["ultimo_lido"] = 74.0  # leu mais um na Estante 2
lei["series"] = [x for x in lei["series"] if x["id"] != "s006"]
(velha / "leitura.json").write_text(json.dumps(lei), "utf-8")
resumo = lambda i: [(x["numero"], x["rotulo"], x["leitura"], sorted((e["url"], e["na_fonte"]) for e in x["edicoes"])) for x in serie(i)["caps"]]
antes = {i: resumo(i) for i in (A, B2)}
rel = conversao.trazer(velha, nova, lambda *a: None, est._fechar)
est._abrir()
check(rel["certo"] and rel["voltaram"]["obras"] >= 4, f"traz de novo, e a conferência bate {rel['diferencas']}")
check({i: resumo(i) for i in (A, B2)} == antes and serie(A)["lido"] == 2 and serie(B2)["tirada_em"] , "as obras guardadas aqui voltam iguais")
s = por("s001")
check(s[74]["leitura"] == "lido" and s[75.5]["leitura"] == "lido" and s[1]["edicoes"] and serie("s001")["lido"] == 75.5, "numa obra das duas: vale o que foi lido lá e o que foi marcado aqui")
check(por("s005")[5]["leitura"] == "nao_lido", "o que você desmarcou aqui continua desmarcado")
check(not est.banco.ler().execute("PRAGMA foreign_key_check").fetchall(), "nenhuma ligação solta no banco")

print("Na tela")
srv = make_server("127.0.0.1", 0, app, threaded=True)
srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL, FOTOS = f"http://127.0.0.1:{srv.server_port}/", RAIZ.parent / "telas"
FOTOS.mkdir(exist_ok=True)
with sync_playwright() as p:
    nav = p.chromium.launch()
    pg = nav.new_context(viewport={"width": 1320, "height": 900}, color_scheme="light").new_page()
    pg.set_default_timeout(9000)
    erros = []
    pg.on("pageerror", lambda e: erros.append(str(e)))
    pg.on("console", lambda m: m.type == "error" and erros.append(m.text))
    pg.goto(URL + "#/fontes")
    pg.click("li >> a:text-is('Fonte um')")
    pg.click(".item >> nth=2")
    pg.click("text=Guardar na estante")
    pg.wait_for_selector(".abertura h1:text-is('Obra 2')")
    pg.wait_for_selector(".recado:has-text('guardada')")
    check(pg.locator(".o-cap").count() == 3 and "trancado" in pg.inner_text(".o-cap >> nth=0"), "guardar leva para a página da obra")
    pg.check(".o-cap:has-text('Capítulo 2') input")
    pg.click("text=Lido até aqui")
    pg.wait_for_selector(".o-cap.lido >> nth=1")
    pg.screenshot(path=str(FOTOS / "obra-1.png"))
    pg.click(".recado >> text=Desfazer")
    check(esperar(lambda: pg.wait_for_timeout(40) or not pg.locator(".o-cap.lido").count(), 8), "marcar até aqui, e desfazer")
    pg.click("text=Ver do primeiro")
    pg.wait_for_selector(".o-cap >> nth=0 >> text=Capítulo 1")
    pg.click(".o-cap a >> nth=0")
    pg.wait_for_selector(".leitor .fl img", state="attached")
    check("1 de 2" in pg.inner_text("#onde"), "o capítulo abre no leitor")
    pg.keyboard.press("Escape")
    pg.click("text=Procurar capítulos novos")
    pg.wait_for_selector(".recado:has-text('Nenhum capítulo novo')")
    pg.click("text=Tirar da estante")
    pg.wait_for_selector("text=Devolver à estante")
    pg.click("text=Devolver à estante")
    pg.wait_for_selector("text=Tirar da estante")
    check(True, "abrir um capítulo, voltar, procurar novos, tirar e devolver")
    with est.banco.gravar() as g:
        g.execute("UPDATE series SET nome='Obra 0' WHERE id='s007'")
    pg.goto(URL + "#/fontes")
    pg.click("li >> a:text-is('Fonte um')")
    pg.click(".item >> nth=0")
    pg.click("text=Guardar na estante")
    pg.click("text=É a mesma: ligar a Obra 0")
    pg.wait_for_selector(".recado:has-text('ligada')")
    pg.wait_for_selector(".abertura h1:text-is('Obra 0')")
    pg.wait_for_selector("aside >> text=Fonte um")
    check("s007" in pg.url and pg.locator("aside >> text=Fonte um").count() == 1, "mesmo nome: a pessoa escolhe ligar")

    def fecha():
        """Sai do leitor e espera a tela de trás: ele volta pela história, um instante depois da tecla."""
        pg.keyboard.press("Escape")
        esperar(lambda: pg.wait_for_timeout(40) or "#/ler/" not in pg.url and not pg.locator(".leitor").count(), 8)

    ver = lambda f, o: pg.goto(URL + "#/nafonte/" + urllib.parse.quote(json.dumps([f, o]), safe=""))
    ver(F1, obra(7))
    pg.click(".f-caps a >> nth=0")
    pg.wait_for_selector("text=Isto é só uma amostra")
    check("Página 1 de 2" in pg.inner_text("main") and "guarde a obra" in pg.inner_text("main") and pg.locator(".f-pagina").count() == 1, "a amostra diz que é só a primeira página, e o que fazer para ler o resto")
    pg.screenshot(path=str(FOTOS / "amostra.png"))
    pg.click("text=Guardar e ler")
    pg.wait_for_selector(".leitor .fl img", state="attached")
    achou = est.banco.ler().execute("SELECT s.nome, k.numero, e.chave FROM caps k JOIN series s ON s.id = k.serie JOIN edicoes e ON e.cap = k.id WHERE k.id=?", (int(pg.url.rpartition("/")[2]),)).fetchone()
    check(tuple(achou) == ("Obra 7", 2, "/cap/2") and "1 de 2" in pg.inner_text("#onde"), f"Guardar e ler guarda a obra e abre aquele capítulo inteiro {tuple(achou)}")
    fecha()
    ver(F1, obra(7))
    pg.wait_for_selector("text=Ver na estante")
    pg.click(".f-caps a >> nth=0")
    pg.click("text=Ler este capítulo")
    pg.wait_for_selector(".leitor .fl img", state="attached")
    check(um("SELECT count(*) FROM series WHERE nome='Obra 7'") == 1, "já guardada: a amostra leva direto ao leitor, sem guardar outra vez")
    fecha()
    ped("POST", "/api/fontes/extensao", {"endereco": rep.url, "pacote": "ext.de.dois"})  # saiu lá em cima
    ver(F2, obra(7))
    pg.click(".f-caps a >> nth=0")
    pg.click("text=Guardar e ler")
    pg.wait_for_selector("text=É a mesma: ligar a Obra 7")
    check(um("SELECT count(*) FROM series WHERE nome='Obra 7'") == 1 and pg.locator("text=Guardar e ler").count() == 0, "nome repetido: a amostra pergunta antes de guardar")
    pg.click("text=É a mesma: ligar a Obra 7")
    pg.wait_for_selector(".leitor .fl img", state="attached")
    check(um("SELECT count(*) FROM series WHERE nome='Obra 7'") == 1 and um("SELECT count(*) FROM obra_fontes o JOIN series s ON s.id = o.serie WHERE s.nome='Obra 7'") == 2, "e, depois da resposta, abre o capítulo")
    fecha()
    pg.set_viewport_size({"width": 380, "height": 800})
    ver(F1, obra(8))
    pg.click(".f-caps a >> nth=0")
    pg.wait_for_selector("text=Guardar e ler")
    check(pg.evaluate("document.querySelector('main').scrollWidth - document.querySelector('main').clientWidth") <= 0, "a amostra cabe numa janela estreita")
    for i in ("s001", A):
        for larg in (1320, 380):
            pg.set_viewport_size({"width": larg, "height": 800})
            pg.evaluate(f"location.hash = '#/serie/{i}'")
            pg.wait_for_timeout(300)
            check(pg.evaluate("document.querySelector('main').scrollWidth - document.querySelector('main').clientWidth") <= 0, f"a página da obra cabe em {larg}")
            pg.screenshot(path=str(FOTOS / f"obra-{'antiga' if i == 's001' else 'nova'}-{larg}.png"))
    check(not erros, f"nenhum erro na página {erros[:3]}")
    nav.close()
est.fontes.motores.fechar()
fim()

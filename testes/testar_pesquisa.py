"""Procurar em várias fontes ao mesmo tempo, guardar pelo MangaUpdates e juntar repetidas, no programa e na tela."""
import io
import json
import threading
import time
import zipfile

from PIL import Image
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from apoio import RAIZ, check, esperar, fim, montar_antiga
import fonte_falsa as FF
from estante3.jogos import servico as J
from estante3.leitura import catalogo as K, obras as O, pesquisa as Q, proprias as F, repositorios as R, servico as S
from estante3.nucleo import conversao
from estante3.servidor import criar

velha, nova = montar_antiga(), RAIZ / "nova"
cfg = json.loads((velha / "config.json").read_text("utf-8"))
cfg["leitura"].update(navegador="edge", sites=[{"chave": "comix", "nome": "Comix", "dominio": "comix.exemplo", "modelo_serie": "/title/{slug}"}])
(velha / "config.json").write_text(json.dumps(cfg), "utf-8")
R.SO_INTERNET, Q.PRAZO = False, 1.6
S.pasta_motor = lambda: None
rep = FF.Repositorio()
JEITOS = {"rapida": None, "lenta": "lenta", "errada": "erro", "muda": "muda", "apelido": "outro nome"}
rep.pacotes = {f"{n}.jar": FF.pacote(n, jeito=j) for n, j in JEITOS.items()}
IDS = {n: FF.fonte_id(n) for n in JEITOS}
conversao.trazer(velha, nova, lambda *a: None, lambda: None)
real = S.Fontes
S.Fontes = lambda d, a: real(d, a, lambda e: FF.Falso(nova / "extensoes/troca" / e[-60:]), (.05, .1, .15))
pedidos_fora = []
F.baixar = lambda url, prazo, cab=None: pedidos_fora.append(url) or (_ for _ in ()).throw(R.NaoDa("x"))
b = io.BytesIO()
Image.new("RGB", (120, 170), (150, 40, 60)).save(b, "PNG")
MU = lambda i, t: {"series_id": i, "title": t, "type": "Manhwa", "year": "2020", "image": {"url": {"original": "https://cdn.mangaupdates.com/image/i1.png"}}, "description": "Uma <b>história</b>.", "associated": [{"title": t + " 2"}], "genres": [{"genre": "Drama"}],
                   "authors": [{"name": "ALGUÉM", "type": "Author"}], "status": "Ongoing", "latest_chapter": 80, "bayesian_rating": 7.9, "rating_votes": 1200, "url": "https://www.mangaupdates.com/series/x"}
NOMES = {501: "Jardim de Vidro", 502: "Paper Tower"}
K.baixar = lambda url, corpo=None, prazo=20: b.getvalue() if "cdn" in url else json.dumps({"results": [{"record": MU(i, t)} for i, t in NOMES.items()], "total_hits": 2} if corpo else MU(int(url.split("/")[-1]), NOMES[int(url.split("/")[-1])])).encode()
abertos = []
O.abrir_no_navegador = lambda u, nav="": abertos.append((u, nav))
HQ = RAIZ / "hq"
(HQ / "Torre do PC").mkdir(parents=True)
for n in (1, 2):
    with zipfile.ZipFile(HQ / "Torre do PC" / f"Cap {n}.cbz", "w") as z:
        z.writestr("1.png", b.getvalue())
J.escolher = lambda tipo, diz="": str(HQ)
app = criar(nova, velha)
est, c, AQUI = app.estante, app.test_client(), "http://127.0.0.1:8766"


def ped(m, u, corpo=None):
    r = c.open("/api/leitura" + u if not u.startswith("/api") else u, method=m, base_url=AQUI, headers={"X-Estante": "1"}, **({"json": corpo} if corpo is not None else {}))
    return r.status_code, r.get_json(silent=True)


ped("POST", "/api/fontes/repositorio", {"endereco": rep.url, "chave": FF.CHAVE})
for p in JEITOS:
    check(ped("POST", "/api/fontes/extensao", {"endereco": rep.url, "pacote": f"ext.de.{p}"})[0] == 200, f"instala a fonte {p}")
ver = lambda: {f["nome"].split()[-1]: f for f in ped("GET", "/procura")[1]["procura"]["fontes"]}
sit = lambda: {k: f["situacao"] for k, f in ver().items()}

print("Cenário 4: uma rápida, uma lenta, uma com erro e uma muda")
f = ped("GET", "/procura")[1]
check(f["procura"] is None and {x["id"]: x["dentro"] for x in f["fontes"]} == {"weebcentral": False, **{i: True for i in IDS.values()}}, "procura nas fontes que a pessoa pôs; a WeebCentral só entra se ela escolher")
check(ped("POST", "/procura", {"texto": "  "})[0] == 409, "sem nome, não procura")
antes = {k: est.banco.ler().execute(f"SELECT count(*) FROM {k}").fetchone()[0] for k in ("series", "caps", "obra_fontes")}
t = time.time()
ped("POST", "/procura", {"texto": "torre"})
check(time.time() - t < .5 and esperar(lambda: sit()["rapida"] == "pronta" and sit()["errada"] == "falhou", 5) and sit()["lenta"] == sit()["muda"] == "procurando", "a rápida e a com erro aparecem antes das outras")
check(len(ver()["rapida"]["obras"]) == 3 and "<img" not in ver()["rapida"]["obras"][0]["titulo"] and ver()["errada"]["erro"], "com o que achou, limpo, e o motivo do erro")
check(esperar(lambda: sit()["lenta"] == "pronta", 5) and sit()["muda"] == "procurando", "a lenta chega depois")
check(esperar(lambda: sit()["muda"] == "falhou", 5) and time.time() - t < 6 and "demorou" in ver()["muda"]["erro"], "a muda é cortada no prazo")
check({k: est.banco.ler().execute(f"SELECT count(*) FROM {k}").fetchone()[0] for k in antes} == antes, "procurar não guarda nada")
ped("POST", "/procura", {"texto": "torre"})
check(sit()["rapida"] == "pronta" or esperar(lambda: sit()["rapida"] == sit()["lenta"] == "pronta", .5), "de novo o mesmo nome: a resposta já está guardada")
i1 = ped("POST", "/procura", {"texto": "outra"})[1]["id"]
i2 = ped("POST", "/procura", {"texto": "mais uma"})[1]["id"]
esperar(lambda: sit()["lenta"] == "pronta", 5)
check(i2 == i1 + 1 and ped("GET", "/procura")[1]["procura"]["texto"] == "mais uma" and all("mais uma" in o["titulo"] for o in ver()["lenta"]["obras"]), "uma procura nova abandona a anterior, sem misturar")
ped("POST", "/procura", {"texto": "parar"})
esperar(lambda: sit()["rapida"] == "pronta", 5)
ped("POST", "/procura/parar", {})
s1 = sit()
time.sleep(1.2)
check(s1["lenta"] == s1["muda"] == "parada" and sit() == s1 and not any(p._pedidos for p in est.fontes.motores._ps.values()), "parar para tudo, e nada continua por trás")
ped("POST", "/procura/de-novo", {"fonte": IDS["lenta"]})
check(esperar(lambda: sit()["lenta"] == "pronta", 5) and sit()["muda"] == "parada", "e dá para tentar só uma de novo")
ped("POST", "/procura", {"texto": "Torre de Papel", "serie": "s001"})
check(esperar(lambda: sit()["apelido"] == "pronta", 5) and ver()["apelido"]["com"] == "Paper Tower" and ver()["apelido"]["obras"], "procurando para uma obra: sem achar pelo nome, tenta o outro nome dela")
ped("PUT", "/procura/fontes", {"fonte": IDS["muda"], "dentro": False})
ped("POST", "/procura", {"texto": "x"})
check("muda" not in sit() and not pedidos_fora, "a pessoa escolhe onde procurar, e nada foi à WeebCentral")
ped("PUT", "/procura/fontes", {"fonte": "weebcentral", "dentro": True})
ped("POST", "/procura", {"texto": "y"})
check(esperar(lambda: sit().get("WeebCentral") == "falhou", 5) and pedidos_fora, "escolhida, ela entra")
ped("PUT", "/procura/fontes", {"fonte": "weebcentral", "dentro": False})

print("Quadrinhos do computador e sites")
check(ped("POST", "/pastas", {})[0] == 200 and ped("POST", "/pastas", {})[0] == 409, "acompanhar uma pasta, uma vez só")
o = ped("POST", "/api/fontes/pc/buscar", {"texto": "torre"})[1]["obras"][0]
st, r = ped("POST", "/obras", {"fonte": "pc", "obra": o})
s = ped("GET", f"/api/serie/{r['id']}")[1]
check([x["numero"] for x in s["caps"]] == [1, 2] and s["largura"] == 120 and s["fontes"][0]["nome"] == "Quadrinhos do computador", "guarda uma obra do computador, com capa e capítulos")
e = s["caps"][0]["edicoes"][0]
pgs = ped("POST", "/api/fontes/pc/paginas", {"capitulo": {"url": e["url"], "memo": e["memo"]}})[1]
im = c.get("/api/fontes/pc/imagem", base_url=AQUI, query_string={"url": "", "imagem": pgs[0]["imagem"]})
check(len(pgs) == 1 and im.data == b.getvalue(), "e abre a página")
HQ.rename(RAIZ / "sumiu")
r2 = ped("POST", f"/{r['id']}/atualizar", {})[1]
check(r2["falhas"] and len(ped("GET", f"/api/serie/{r['id']}")[1]["caps"]) == 2, "disco desligado: avisa, e a obra continua igual")
(RAIZ / "sumiu").rename(HQ)
s = ped("GET", "/api/serie/s001")[1]
of = next(f for f in s["fontes"] if f["nome"] == "Comix")
ed = next(x for x in s["caps"] if x["numero"] == 74)["edicoes"][0]
ped("POST", "/abrir", {"obra_fonte": of["id"], "edicao": ed["id"]})
ped("POST", "/abrir", {"obra_fonte": of["id"]})
check(abertos == [("https://comix.exemplo/a/74", "edge"), ("https://comix.exemplo/title/torre", "edge")] and of["sabe"] == ["endereco"], "um site do navegador: abre o capítulo no navegador onde está a extensão")
check(ped("POST", "/abrir", {"obra_fonte": of["id"], "edicao": 10 ** 6})[0] == 409 and len(abertos) == 2, "o que não existe não abre")

print("Na tela")
srv = make_server("127.0.0.1", 0, app, threaded=True)
srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL, FOTOS = f"http://127.0.0.1:{srv.server_port}/", RAIZ.parent / "telas"
FOTOS.mkdir(exist_ok=True)
with est.banco.gravar() as g:
    g.execute("UPDATE series SET nome='Jardim Fechado', mu_id=77 WHERE id IN ('s010', 's011')")
    g.execute("UPDATE series SET mu_id=NULL WHERE id='s001'")
with sync_playwright() as p:
    nav = p.chromium.launch()
    pg = nav.new_context(viewport={"width": 1320, "height": 900}, color_scheme="light").new_page()
    pg.set_default_timeout(9000)
    erros = []
    pg.on("pageerror", lambda e: erros.append(str(e)))
    pg.on("console", lambda m: m.type == "error" and "502" not in m.text and erros.append(m.text))
    foto = lambda n: pg.screenshot(path=str(FOTOS / f"{n}.png"))
    cabe = lambda: pg.evaluate("document.querySelector('main').scrollWidth - document.querySelector('main').clientWidth") <= 0
    pg.goto(URL + "#/leitura")
    pg.click("text=Procurar uma obra")
    pg.fill("#p-q", "castelo")
    pg.keyboard.press("Enter")
    pg.wait_for_selector(".p-fonte:has-text('rapida') .item")
    check("Procurando" in pg.inner_text(".p-fonte:has-text('lenta')"), "os resultados aparecem conforme chegam")
    pg.wait_for_selector(".p-fonte:has-text('lenta') .item")
    pg.wait_for_selector("text=Todas as fontes responderam")
    foto("procurar-1320")
    pg.click(".p-fonte:has-text('rapida') .item >> nth=1")
    pg.click("text=Guardar na estante")
    pg.wait_for_selector(".abertura h1:text-is('Obra 1')")
    pg.go_back()
    pg.go_back()
    pg.wait_for_selector(".p-fonte:has-text('rapida') .item:has-text('Na estante')")
    check(pg.input_value("#p-q") == "castelo", "guardar leva para a obra; voltar mostra a mesma procura, com ela marcada")
    pg.evaluate("location.hash = '#/serie/s001'")
    pg.click("text=Procurar nas fontes")
    pg.click(".p-fonte:has-text('lenta') .item >> nth=2")
    pg.click("text=É a mesma: ligar a Torre de Papel")
    pg.wait_for_selector(".abertura h1:text-is('Torre de Papel')")
    pg.wait_for_selector("aside >> text=Fonte lenta")
    check(pg.locator(".o-cap.lido").count() >= 5, "da obra, procurar e ligar uma fonte a ela")
    pg.click(".o-cap:has-text('Capítulo 74') .o-abre")
    pg.wait_for_selector(".recado:has-text('Aberto no navegador')")
    check(abertos[-1][0] == "https://comix.exemplo/a/74", "o capítulo de um site abre no navegador")
    for larg in (1320, 380):
        pg.set_viewport_size({"width": larg, "height": 800})
        pg.evaluate("location.hash = '#/procurar/' + encodeURIComponent(JSON.stringify(['castelo']))")
        pg.wait_for_selector(".p-fonte .item")
        check(cabe(), f"a procura cabe em {larg}")
        foto(f"procurar-{larg}")
    pg.set_viewport_size({"width": 1320, "height": 900})
    pg.click("text=No MangaUpdates")
    pg.wait_for_selector(".item:has-text('Jardim de Vidro')")
    foto("catalogo")
    pg.click(".item:has-text('Jardim de Vidro')")
    pg.wait_for_selector("text=7,9, com 1.200 votos")
    foto("catalogo-obra")
    pg.click("text=Guardar na estante")
    pg.wait_for_selector(".abertura h1:text-is('Jardim de Vidro')")
    s = est.banco.ler().execute("SELECT * FROM series WHERE mu_id=501").fetchone()
    check((s["disponivel"], s["tipo"], s["aqui"], s["capa_de"]) == (80, "Manhwa", 1, "MangaUpdates") and s["capa"] and s["lido"] is None, "guarda uma obra do MangaUpdates")
    pg.evaluate("location.hash = '#/nomu/' + encodeURIComponent('[502]')")
    pg.click("text=Guardar na estante")
    pg.click("text=É a mesma: ligar a Torre de Papel")
    pg.wait_for_selector(".abertura h1:text-is('Torre de Papel')")
    check([r[0] for r in est.banco.ler().execute("SELECT id FROM series WHERE mu_id=502")] == ["s001"], "o mesmo nome: pergunta antes, e liga à que já existe")
    pg.evaluate("location.hash = '#/repetidas'")
    pg.wait_for_selector(".p-rep:has-text('Jardim Fechado')")
    foto("repetidas")
    q = pg.locator(".p-rep").count()
    pg.click(".p-rep:has-text('Jardim Fechado') >> text=Juntar na escolhida")
    check(esperar(lambda: pg.wait_for_timeout(40) or pg.locator(".p-rep").count() == q - 1, 8), "juntar tira da lista")
    pg.click(".recado >> text=Desfazer")
    check(esperar(lambda: pg.wait_for_timeout(40) or pg.locator(".p-rep").count() == q, 8), "e desfazer traz de volta")
    pg.click(".p-rep:has-text('Jardim Fechado') >> text=Não são a mesma")
    check(esperar(lambda: pg.wait_for_timeout(40) or pg.locator(".p-rep").count() == q - 1, 8), "dizer que não são a mesma também")
    pg.evaluate("location.hash = '#/serie/s012'")
    pg.click("text=Juntar com outra obra")
    pg.fill("#o-q", "série 13")
    pg.click(".o-ache button")
    pg.wait_for_selector("aside >> text=Juntas nesta")
    foto("obra-juntas")
    check(cabe(), "juntar pela página da obra")
    pg.click("aside >> text=Série 13")
    pg.click("aside li:has-text('Série 13') >> text=Separar")
    check(esperar(lambda: pg.wait_for_timeout(40) or not pg.locator("text=Juntas nesta").count(), 8), "e separar")
    pg.evaluate("location.hash = '#/fontes'")
    pg.wait_for_selector("text=Quadrinhos do computador")
    foto("fontes-proprias")
    pg.click("text=Quadrinhos do computador")
    pg.click(".item:has-text('Torre do PC')")
    pg.wait_for_selector("text=Ver na estante")
    check(True, "as pastas de quadrinhos entre as fontes")
    check(not erros, f"nenhum erro na página {erros[:3]}")
    nav.close()
est.fontes.motores.fechar()
fim()

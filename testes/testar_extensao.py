"""A extensão de verdade num Chromium, com sites de mentira, falando com a Estante 3."""
import io
import json
import re
import shutil
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from apoio import PROGRAMA, RAIZ, check, esperar, fim, montar_antiga, porta_livre
from estante3.leitura import navegador as N
from estante3.nucleo import conversao
from estante3.servidor import criar

P3, PS = porta_livre(), porta_livre()
# uma cópia que aponta para as portas do teste: a Estante de verdade nunca recebe nada daqui
EXT = RAIZ / "extensao"
shutil.copytree(PROGRAMA / "extensao", EXT)
for a in EXT.glob("*.js*"):
    a.write_text(a.read_text("utf-8").replace("127.0.0.1:8766", f"127.0.0.1:{P3}"), "utf-8")

velha, nova = montar_antiga(series=10), RAIZ / "nova"
conversao.trazer(velha, nova)
app = criar(nova, velha)
est = app.estante
with est.banco.gravar() as c:
    N.Ac.guardar_ajuste(c, N.SITES, [])
    N.por_site(c, "asurascans.com")
    N.por_site(c, "comix.to")
um = lambda s, *p: est.banco.ler().execute(s, p).fetchone()
cabecalhos = []


@app.before_request
def ver():
    from flask import request
    if request.path.startswith("/api/leitura/"):
        cabecalhos.append((request.method, request.path, request.headers.get("Origin"), request.headers.get("Sec-Fetch-Site"), request.headers.get("Sec-Fetch-Mode")))


app.before_request_funcs[None].insert(0, app.before_request_funcs[None].pop())


def abrir(porta, o_app):
    s = make_server("127.0.0.1", porta, o_app, threaded=True)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


class Sites(BaseHTTPRequestHandler):
    def do_GET(self):
        host, cam = self.headers["Host"].split(":")[0], self.path.split("?")[0]
        tipo, m = "text/html; charset=utf-8", re.fullmatch(r"/comics/obra-de-teste-3ebcc5a9/chapter/(\d+)", cam)
        if cam == "/p.png":
            b = io.BytesIO()
            Image.new("RGB", (800, 1200), (60, 90, 140)).save(b, "PNG")
            b, tipo = b.getvalue(), "image/png"
        elif host == "asurascans.com" and m:
            n = int(m[1])
            b = (f"<title>Obra de Teste Chapter {n} - Read Online | Asura Scans</title><header style='height:80px'>Menu</header><a href='/comics/obra-de-teste-3ebcc5a9'>Obra de Teste</a>"
                 f"<a href='/comics/obra-de-teste-3ebcc5a9/chapter/{n - 1}'>Prev</a><a href='/comics/obra-de-teste-3ebcc5a9/chapter/{n + 1}'>Next</a><div>" + "<img src='/p.png' width=800 height=1200 style='display:block'>" * 8 + "</div>").encode()
        elif host == "asurascans.com" and cam == "/":  # últimas atualizações
            b = "<a href='/comics/obra-de-teste-3ebcc5a9'>Obra de Teste</a><a href='/comics/obra-de-teste-3ebcc5a9/chapter/30'>30</a>".encode()
        elif host == "comix.ws" and cam == "/user":
            b = ("<main id=c></main><button aria-label='Next page' disabled>&gt;</button><span class='npager__num is-active'>1</span><script>c.innerHTML = "
                 "`<a class=card href='/title/ca1-serie-3'><span class=card__ch>2 / 9</span><div class=card__title>NOME</div></a>`</script>").replace("NOME", um("SELECT nome FROM series WHERE id='s003'")[0]).encode()
        else:
            b = b"<title>nada</title>ok"
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass


threading.Thread(target=ThreadingHTTPServer(("127.0.0.1", PS), Sites).serve_forever, daemon=True).start()
s3 = abrir(P3, app)
CAP = "http://asurascans.com/comics/obra-de-teste-3ebcc5a9/chapter/"
obra = lambda: um("SELECT * FROM series WHERE nome='Obra de Teste'")
cap = lambda n: (um("SELECT leitura FROM caps WHERE serie=? AND numero=?", obra()["id"], n) or [None])[0] if obra() else None

parou = lambda: um("SELECT p.* FROM cap_posicoes p JOIN caps k ON k.id = p.cap WHERE k.serie=? AND k.numero=20", obra()["id"])
with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(str(RAIZ / "perfil"), channel="chromium", headless=True, viewport={"width": 1100, "height": 800}, args=[
        f"--disable-extensions-except={EXT}", f"--load-extension={EXT}", "--host-resolver-rules=" + ", ".join(f"MAP {h} 127.0.0.1:{PS}" for h in ("asurascans.com", "comix.to", "comix.ws"))])
    sw = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker", timeout=15000)
    print("Ligação")
    check(sw.url.split("/")[2] == N.ID, "o navegador dá à extensão o número que a Estante espera")
    guarda = lambda k: sw.evaluate(f"chrome.storage.local.get('{k}').then(v => v['{k}'])")
    check(esperar(lambda: guarda("sites")), "ela pegou a lista de sites")
    ss = guarda("sites")
    check([(s["chave"], s["nome"]) for s in ss] == [("asura", "Asura Scans"), ("comix", "Comix")], "os que a Estante tem")
    padrao = sw.evaluate("PADRAO")
    check(all(x[k] == s.get(k, "") for x, s in zip(padrao, N.CONHECIDOS) for k in x) and len(padrao) == len(N.CONHECIDOS), "as regras de reserva dela são iguais às da Estante")
    check(sw.evaluate("GENERICO") == N.GENERICO, "e a regra geral também")
    check(cabecalhos and all(x[0] == "POST" and x[2] == "chrome-extension://" + N.ID for x in cabecalhos), "e em todo pedido o navegador diz que é ela: é assim que a Estante recusa as outras")
    esperar(lambda: sw.evaluate("chrome.scripting.getRegisteredContentScripts().then(l => l.length)"))
    pg = ctx.new_page()

    print("Ler num site")
    pg.goto(CAP + "20")
    check(esperar(lambda: cap(20) == "andamento"), "abrir o capítulo põe a obra na Estante 3")
    check(cap(19) == "lido" and cap(21) == "nao_lido", "o de antes lido, o próximo conhecido")
    pg.mouse.move(500, 400)
    pg.mouse.wheel(0, 3700)
    check(esperar(lambda: parou() and parou()["pagina"] >= 2, 20), "a página onde parou foi guardada")
    check(parou()["paginas"] == 8, "com o total de páginas")
    pg.goto("http://asurascans.com/comics")
    pg.goto(CAP + "20")
    check(esperar(lambda: pg.evaluate("scrollY") > 1800, 12), "voltando ao capítulo, a página rola até lá")
    pg.wait_for_timeout(4500)
    pg.mouse.wheel(0, 20000)
    check(esperar(lambda: cap(20) == "lido", 20), "no fim, ele fica lido")

    print("Com a Estante fechada")
    s3.shutdown(); s3.server_close()
    antes = time.time()
    pg.goto(CAP + "22")
    check(esperar(lambda: any(x["url"] == CAP + "22" for x in guarda("fila3") or [])), "a leitura fica guardada na fila")
    modelo = next(x for x in guarda("fila3") if x["url"] == CAP + "22")
    quando = modelo["quando"]
    s3 = abrir(P3, app)
    check(esperar(lambda: sw.evaluate("esvaziar()")["pendentes"] == 0 and not guarda("fila3")) and cap(22) == "andamento" and cap(21) == "lido", "aberta de novo, ela recebe o que faltou")
    check(abs(um("SELECT em FROM leituras WHERE serie=? AND capitulo=22", obra()["id"])[0] - quando / 1000) < .01 and quando / 1000 >= antes, "com a hora em que foi lido")
    est.trazendo = {"etapa": "x"}
    pg.goto(CAP + "23")
    check(esperar(lambda: any(x["url"] == CAP + "23" for x in guarda("fila3") or [])), "trazendo os dados, nada se perde: fica na fila")
    est.trazendo = None
    sw.evaluate("esvaziar()")
    check(cap(23) == "andamento", "e chega depois")

    print("Capítulos novos e lista")
    sw.evaluate("chrome.storage.local.set({bases: {asura: 'http://asurascans.com/'}})")  # o site de mentira não tem https
    sw.evaluate("pegarMinhas().then(() => verificarAtualizacoes(true))")
    check(esperar(lambda: um("SELECT 1 FROM novidades WHERE capitulo=30 AND aqui")), "a página de atualizações do site traz o capítulo novo")
    pg.goto("http://comix.ws/user?tab=titles")
    check(esperar(lambda: um("SELECT 1 FROM obra_fontes WHERE serie='s003' AND fonte='site:comix' AND chave='ca1-serie-3'"), 20), "a lista da pessoa no site liga a obra")

    print("Quem vem da Estante 2")
    s3.shutdown(); s3.server_close()
    item = lambda n, q: json.dumps({**modelo, "url": CAP + str(n), "capitulo": n, "proximo": "", "quando": q})
    pg.goto("http://asurascans.com/comics")
    agora = int(time.time() * 1000)
    sw.evaluate(f"chrome.storage.local.set({{fila: [{item(24, agora)}, {item(25, agora + 1)}], fila3: [{item(25, agora + 1)}], listas: [{{x: 1}}]}}).then(herdar)")
    check([x["quando"] for x in guarda("fila3")] == [agora, agora + 1] and guarda("listas3") == [{"x": 1}], "o que a 2 não recebeu passa para a 3, sem repetir")
    check(not guarda("fila") and not guarda("listas"), "e a fila antiga sai")
    sw.evaluate("chrome.storage.local.set({listas3: []})")
    s3 = abrir(P3, app)
    sw.evaluate("esvaziar()")
    check(cap(24) == "lido" and cap(25) == "andamento" and not guarda("fila3"), "e chega quando ela abre")
    sw.evaluate(f"chrome.storage.local.set({{vistas: {{[BASE]: 1}}, fila: [{item(40, agora)}]}}).then(herdar)")
    check(not guarda("fila3") and not guarda("fila") and not guarda("vistas"), "se a 3 já respondia, a fila da 2 é repetida e não vai de novo")
    check(len(guarda("sites")) == 2, "os sites continuam")
    pop = ctx.new_page()
    pop.goto(f"chrome-extension://{N.ID}/popup.html")
    pop.wait_for_selector("text=Conectada à Estante")
    check("Obra de Teste" in pop.inner_text("#ultimo"), "a janelinha mostra o último registrado")
    ctx.close()
est._fechar()
fim()
sys.stdout.flush()

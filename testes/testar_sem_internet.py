"""A Estante sem internet: cada pedido que sai para fora dá um aviso que se entende, nunca um erro de dentro, e o que está no computador continua funcionando.
As situações: sem internet; a conexão cai no meio da resposta; a resposta chega pela metade; e uma rede que se põe no lugar do site, como a de um hotel."""
import contextlib
import http.client
import http.server
import io
import json
import re
import socket
import ssl
import sys
import threading
import time

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

import apoio
from apoio import RAIZ, check, esperar, fim, montar_antiga
from estante3.jogos import capas
from estante3.leitura import catalogo, novos, proprias, repositorios, servicos
from estante3.leitura.motor import Falha
from estante3.leitura.servicos import mal, mangaupdates
from estante3.nucleo import atualizar, conversao
from estante3.servidor import criar

MODO, PEDIDOS = ["fora"], []
FOTO = b"\xff\xd8\xff" + b"\0" * 400


class Fora(http.server.BaseHTTPRequestHandler):
    """O lado de fora, de mentira: corta, entrega pela metade ou manda a página do hotel."""
    protocol_version = "HTTP/1.1"

    def responde(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.send_response(200)
        if MODO[0] == "cai":
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            self.wfile.write(b'1000\r\n{"data": [')
        elif MODO[0] == "metade":
            self.send_header("Content-Length", "90000")
            self.end_headers()
            self.wfile.write(FOTO if "image" in self.path or "jpg" in self.path else b"[]")
        else:  # "torto": inteira, mas não é o que se esperava
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"[]")
        self.close_connection = True
    do_GET = do_POST = do_PUT = do_PATCH = responde

    def log_message(self, *a):
        pass


fora = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fora)
fora.daemon_threads = True
threading.Thread(target=fora.serve_forever, daemon=True).start()
_liga = http.client.HTTPSConnection.connect


def liga(self):
    PEDIDOS.append(self.host)
    if MODO[0] == "fora":
        return _liga(self)  # o nome do site não é achado: é o que o Windows responde sem internet
    if MODO[0] == "hotel":  # quem responde não consegue provar que é o site
        raise ssl.SSLCertVerificationError(1, "certificate verify failed: self-signed certificate")
    self.sock = socket.create_connection(("127.0.0.1", fora.server_port), 5)


http.client.HTTPSConnection.connect = liga
for x in (mangaupdates.MangaUpdates, mal.MyAnimeList):
    x.PAUSA = 0
mangaupdates.ESPERA = 0
novos.PAUSA = capas.PAUSA = 0

velha, nova = montar_antiga(), RAIZ / "nova"
conversao.trazer(velha, nova)
app = criar(nova, velha)
est = app.estante
est.catalogo._ritmo.pausa = est.catalogo._capas.pausa = 0
wc = est.fontes.proprias["weebcentral"]
wc._site.pausa = wc._fotos.pausa = 0
c = app.test_client()
um = lambda s, *p: est.banco.ler().execute(s, p).fetchone()
with est.banco.gravar() as b:
    b.execute("UPDATE series SET mu_id=NULL, mal_id=NULL")
    for i in range(10, 16):
        b.execute("UPDATE series SET mu_id=?, mal_id=?, lido=12, lista='Lendo' WHERE id=?", (1000 + i, 2000 + i, f"s{i:03}"))
    for i in (20, 21, 22):
        b.execute("INSERT INTO obra_fontes (serie, fonte, chave, titulo, dados, origem, principal, vista_em) VALUES (?, 'weebcentral', ?, 'Obra', '{}', 'pessoa', 1, 1)", (f"s{i:03}", f"01J76XYZ{i}"))
        b.execute("UPDATE series SET lista='Lendo' WHERE id=?", (f"s{i:03}",))
for k, d in (("mu", {"acesso": "mentira"}), ("mal", {"acesso": "mentira", "renova": "mentira", "ate": time.time() + 9e6, "cliente": "a" * 32})):
    est.sinc.servicos[k].cofre.guardar(k, d)
    est.sinc.anotar(k, usuario="leitora", desde=1, fora=[{"codigo": 9000 + i, "titulo": f"Só lá {i}", "lista": "Lendo", "cap": 3, "nota": None, "parecidas": []} for i in range(12)])

PEDE = [  # o que a pessoa clica e sai para fora; o que precisa estar no aviso
    ("POST", "/api/contas/mu/entrar", {"usuario": "leitora", "senha": "mentira"}, "internet"),
    ("GET", "/api/contas/mal/procurar?texto=torre", None, "internet"),
    ("POST", "/api/atualizacao/ver", {}, "GitHub.*internet"),
    ("GET", "/api/leitura/catalogo?texto=torre", None, "MangaUpdates.*internet"),
    ("GET", "/api/leitura/catalogo/555", None, "MangaUpdates.*internet"),
    ("POST", "/api/leitura/catalogo/555", {"nova": True}, "MangaUpdates.*internet"),
    ("POST", "/api/leitura/s010/dados", {}, "MangaUpdates.*internet"),
    ("POST", "/api/leitura/s010/atualizar", {}, "MangaUpdates.*internet"),
    ("POST", "/api/contas/mu/ligar", {"pares": [["s030", 7777]]}, "internet"),
    ("POST", "/api/fontes/repositorio/olhar", {"endereco": "https://exemplo.com/index.json"}, "endereço|internet"),
    ("POST", "/api/fontes/weebcentral/buscar", {"texto": "torre"}, "internet"),
]
print("O que a pessoa pede e sai para fora")
FEIO = re.compile(r"Traceback|Error\b|Errno|None|\bIncomplete|registro da Estante|urlopen")


def pede(metodo, url, corpo):
    antes, saiu = len(PEDIDOS), io.StringIO()
    with contextlib.redirect_stdout(saiu), contextlib.redirect_stderr(saiu):
        r = c.open(url, method=metodo, base_url="http://127.0.0.1:8766", headers={"X-Estante": "1"}, json=corpo)
    return r.status_code, (r.get_json(silent=True) or {}), len(PEDIDOS) - antes, saiu.getvalue()


ruins, NOMES = [], {"fora": "sem internet", "cai": "a conexão cai no meio", "metade": "a resposta chega pela metade", "hotel": "a rede se põe no lugar do site", "torto": "o site responde outra coisa"}
for MODO[0] in NOMES:
    for metodo, url, corpo, precisa in PEDE:
        codigo, j, saiu, registro = pede(metodo, url, corpo)
        erro = str(j.get("erro") or "")
        certo = 400 <= codigo < 500 or codigo == 502
        if MODO[0] == "torto":
            if "/repositorio/" in url or "weebcentral" in url:
                continue  # nestes, uma lista vazia é uma resposta possível
            precisa = "."
        if not saiu:
            ruins.append(f"{NOMES[MODO[0]]}: {url} nem tentou sair ({codigo} {str(j)[:120]})")
        elif not certo or not re.search(precisa, erro, re.S) or FEIO.search(erro) or "Traceback" in registro:
            ruins.append(f"{NOMES[MODO[0]]}: {url} -> {codigo} {erro or str(j)[:160]!r}{'  [erro no registro: ' + registro.strip().splitlines()[-1][:120] + ']' if 'Traceback' in registro else ''}")
for x in ruins:
    print("   ruim:", x)
if "--ver" in sys.argv:
    raise SystemExit
check(not ruins, f"{len(PEDE)} pedidos nas {len(NOMES)} situações: um aviso claro, nada no registro")

MODO[0] = "metade"
for f, oque in ((lambda: est.catalogo.capa("image/a.jpg"), "capa do MangaUpdates"), (lambda: capas.baixar("https://exemplo.com/a.jpg"), "capa de jogo"),
                (lambda: repositorios.buscar("https://exemplo.com/a.jpg", 1 << 20), "página de capítulo"), (lambda: servicos.baixar("GET", "https://exemplo.com/x"), "lista de uma conta")):
    try:
        f()
        veio = True
    except (Falha, repositorios.NaoDa, OSError):
        veio = False
    check(not veio, f"{oque} pela metade não passa por inteira")
try:
    atualizar.baixar("https://exemplo.com/a.zip", RAIZ / "a.zip", "0" * 64)
except OSError as e:
    check("metade" in str(e), "uma versão nova que veio pela metade é falta de internet, e não um arquivo trocado")

print("O que anda sozinho")
RECADOS, manda = [], est.avisos.mandar


def anota(tipo, **k):
    if tipo == "recado":
        RECADOS.append(k["texto"])
    manda(tipo, **k)


est.avisos.mandar = anota
est.jogos.capas.mandar = anota
MODO[0] = "fora"
r = c.get("/api/atualizacao", base_url="http://127.0.0.1:8766").get_json()
check(r["ultima"] is None, "sem resposta do GitHub, a tela não diz que olhou se havia versão nova")
saiu = io.StringIO()
with contextlib.redirect_stdout(saiu), contextlib.redirect_stderr(saiu):
    est.novos.agora()
    n1, tentou = len(PEDIDOS), dict(est.novos._tentadas)
    calados = len(RECADOS)
    est.novos.agora()
    n2 = len(PEDIDOS)
    est.novos.pediu = est.lancamentos.pediu = True
    est.novos.agora()
    est.lancamentos.agora()
check(not tentou and n2 > n1, "capítulos novos: sem internet a obra não conta como olhada, e a volta seguinte tenta de novo")
check(not calados and len(RECADOS) == 2 and all("Não deu para procurar" in x for x in RECADOS), "sozinha, ela tenta calada; quando você pede, ela diz que não deu")
check(not FEIO.search(" ".join(RECADOS)) and not re.search(r"Traceback", saiu.getvalue()), "os recados se entendem, e nada de erro no registro")
print("   ", RECADOS)
for MODO[0] in ("fora", "cai"):
    with contextlib.redirect_stdout(saiu), contextlib.redirect_stderr(saiu):
        est.sinc.volta(ler=True)
    s = {x["chave"]: x for x in est.sinc.situacao()}
    check(all("não respondeu" in s[k]["erro"] and not s[k]["fazendo"] and not s[k]["vencida"] and s[k]["ligada"] for k in s), f"{NOMES[MODO[0]]}: as contas continuam ligadas e dizem que tentam de novo")
    RECADOS.clear()
    with contextlib.redirect_stdout(saiu), contextlib.redirect_stderr(saiu):
        r = c.post("/api/contas/mu/trazer", base_url="http://127.0.0.1:8766", headers={"X-Estante": "1"}, json={"codigos": [9000 + i for i in range(12)]})
        esperar(lambda: RECADOS)
    check(r.status_code == 200 and RECADOS[0].startswith("12 obras não vieram") and len(est.sinc.conta("mu")["fora"]) == 12, f"{NOMES[MODO[0]]}: trazer obras conta todas as que faltaram, e elas continuam na lista")
    RECADOS.clear()
    with contextlib.redirect_stdout(saiu), contextlib.redirect_stderr(saiu):
        q = c.post("/api/procurar", base_url="http://127.0.0.1:8766", headers={"X-Estante": "1"}, json={"capas": True}).get_json()["fila"]
        esperar(lambda: RECADOS, 40)
    check(q and RECADOS and "não responderam" in RECADOS[0], f"{NOMES[MODO[0]]}: procurar capas e dados de {q} jogos avisa no fim que não deu")
check("Traceback" not in saiu.getvalue(), "nenhum erro de dentro no registro")

print("Nas telas, sem internet")
MODO[0] = "fora"
srv = make_server("127.0.0.1", 0, app, threaded=True)
srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
FOTOS = RAIZ.parent / "telas"
FOTOS.mkdir(exist_ok=True)
with sync_playwright() as p:
    nav = p.chromium.launch()
    pg = nav.new_page(viewport={"width": 1320, "height": 900})
    pg.set_default_timeout(9000)
    erros, internos = [], []
    pg.on("pageerror", lambda e: erros.append(str(e)))
    pg.on("response", lambda r: internos.append(r.url) if r.status >= 500 and r.status != 502 else None)
    with contextlib.redirect_stderr(io.StringIO()):
        pg.goto(f"http://127.0.0.1:{srv.server_port}/")
        pg.wait_for_selector("h1")
        for h in ("hoje", "jogos", "jogo/j001", "origens", "leitura", "serie/s001", "serie/s010", "serie/s020", "lidos", "contas", "perguntas/mu", "sola/mu", "indicacoes", "numeros", "downloads", "fontes", "procurar", "repetidas", "listas", "musica", "arquivo", "dados"):
            pg.evaluate(f"location.hash = '#/{h}'")
            pg.wait_for_timeout(350)
            pg.wait_for_function("() => document.querySelector('main').innerText.length > 20")
            texto = pg.inner_text("main")
            check(len(texto) > 20 and "Isto não abriu" not in texto and not FEIO.search(texto), f"{h} abre")

        def aviso(tela, botao, diz, foto):
            pg.evaluate("document.querySelector('#avisos').innerHTML = ''")
            pg.evaluate(f"location.hash = '#/{tela}'")
            pg.wait_for_timeout(400)
            pg.click(botao)
            pg.wait_for_selector(f"text=/{diz}/")
            pg.wait_for_timeout(300)
            pg.screenshot(path=str(FOTOS / f"n-{foto}.png"))
            check(True, f"{tela}: “{diz}”")
        aviso("contas", "[data-c-ja=mu]", "MangaUpdates não respondeu", "contas")
        aviso("dados", "[data-ver-versao]", "Não consegui falar com o GitHub agora", "versao")
        est.novos.ligar()
        est.lancamentos.ligar()
        aviso("fontes", "[data-f-ja]", "Não deu para procurar capítulos novos", "novos")
        pg.evaluate("location.hash = '#/jogo/j002'")
        pg.click("text=Trocar a capa")
        pg.wait_for_selector("text=A Steam não respondeu")
        pg.screenshot(path=str(FOTOS / "n-capas.png"))
        check(True, "trocar a capa diz que a Steam não respondeu, e a imagem do computador continua podendo entrar")
        check(pg.locator("#folha input[type=file]").count() == 1, "dá para pôr uma imagem sua")
        nav.close()
check(not erros and not internos, f"nenhum erro nas páginas {erros[:2]} {internos[:3]}")
check(PEDIDOS and set(apoio.PARA_FORA) <= {h for h in PEDIDOS} | {b.encode() for b in PEDIDOS}, "tudo o que tentou sair passou pelo caminho conferido aqui")
apoio.PARA_FORA.clear()
est._fechar()
fim()

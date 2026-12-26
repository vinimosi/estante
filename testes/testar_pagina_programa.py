"""O navegador invisível dentro do programa de verdade: só liga quando precisa, fecha com a Estante, e nada sobra quando o navegador trava ou cai,
nem quando a Estante é morta no meio. Navegador de verdade; sites de mentira, neste computador."""
import atexit
import http.server
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import psutil

from apoio import PROGRAMA, RAIZ, check, esperar, fim, ler_ja, montar_antiga, porta_livre
from estante3.leitura import isolamento
from estante3.leitura.pagina import ponte as P, sessoes as SE
from estante3.leitura.pagina.edge import Edge
from estante3.nucleo import lugares, unica

if not lugares.navegador():
    print("Sem Edge nem Chrome neste computador: nada para testar aqui.")
    fim()
    raise SystemExit


class Site(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        b = ("<title>t</title><p id=a></p><script>a.textContent='escrito pela página'</script>" + ("<script>localStorage.setItem('ficha','local')</script>" if "entrar" in self.path else "")).encode()
        self.send_response(200)
        for c in (("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(b))), *([("Set-Cookie", "conta=abc; Path=/; Max-Age=9999")] if "entrar" in self.path else [])):
            self.send_header(*c)
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
threading.Thread(target=srv.serve_forever, daemon=True).start()
SITE = f"http://site.exemplo:{srv.server_port}/"
velha, nova, porta = montar_antiga(), RAIZ / "nova", porta_livre()
nova.mkdir(parents=True, exist_ok=True)
URL, NAVEGA = f"http://127.0.0.1:{porta}/", nova / "extensoes" / "navegador"
amb = {**os.environ, "ESTANTE3_DATA": str(nova), "ESTANTE3_PORTA": str(porta), "ESTANTE3_SEM_JANELA": "1", "PYTHONDONTWRITEBYTECODE": "1", "ESTANTE3_SOZINHA": "600"}
abertos = []


def pede(c, corpo=None):
    r = urllib.request.Request(URL + c, json.dumps(corpo).encode() if corpo is not None else None, {"X-Estante": "1", "Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=60) as x:
        return json.loads(x.read() or b"null")


def abrir(**mais):
    abertos.append(subprocess.Popen([sys.executable, str(PROGRAMA / "testes/programa_paginas.py")], env={**amb, **mais}, creationflags=0x08000000))
    check(esperar(lambda: unica.quem_usa(porta, nova) == "estante", 40), "a Estante 3 abriu")
    return abertos[-1]


def do_navegador(pasta=RAIZ):
    """Os programas do navegador que usam uma pasta deste teste."""
    l = []
    for p in psutil.process_iter(["name", "cmdline"]):
        try:
            if p.info["name"] in ("msedge.exe", "chrome.exe") and str(pasta).lower() in " ".join(p.info["cmdline"] or []).lower():
                l.append(p.pid)
        except psutil.Error:
            pass
    return l


def familia(pid):
    try:
        p = psutil.Process(pid)
        return [p, *p.children(recursive=True)]
    except psutil.Error:
        return []


def quieto(f):
    try:
        f()
    except (P.Fechou, OSError):
        pass


vivos = lambda ps: [p for p in ps if p.is_running()]
sobras = lambda: [p.name for p in NAVEGA.iterdir()] if NAVEGA.exists() else []
registro = lambda: ler_ja(nova / "estante.log").decode("utf-8", "replace")
atexit.register(lambda: [p.kill() for p in abertos if p.poll() is None])


def mata(p):
    """Como no Gerenciador de Tarefas: a Estante não tem chance de arrumar nada. O programa de verdade é o filho, quando o Python da loja põe um na frente."""
    for x in reversed(familia(p.pid)):
        if x.name().startswith("python"):
            x.kill()
    p.wait(10)


print("O programa aberto")
prog = abrir(ESTANTE3_OCIOSO="3")
check(pede("api/teste/navegador")["pid"] is None and not do_navegador() and not sobras(), "abrir a Estante não abre navegador nenhum")
r = pede("api/teste/pagina", {"url": SITE + "entrar"})
check(r["texto"] == "escrito pela página|conta=abc", f"uma página invisível abre, o script dela roda e o cookie chega {r}")
fam = familia(r["navegador"])
check(len(fam) > 2 and NAVEGA in Path(r["perfil"]).parents, f"num navegador só da Estante ({len(fam)} programas)")
check(pede("api/quem") and esperar(lambda: not vivos(fam) and not sobras(), 25), "parado, ele fecha sozinho e a pasta dele sai; a Estante continua")
r = pede("api/teste/pagina", {"url": SITE + "volta"})
check(r["texto"] == "escrito pela página|conta=abc", "outro navegador abre depois, e a sessão do site continua")

print("O navegador cai")
r = pede("api/teste/pagina", {"url": SITE + "caindo", "fica": True})
fam = familia(r["navegador"])
fam[0].kill()
check(esperar(lambda: SITE + "caindo" in pede("api/teste/navegador")["caiu"], 10), "a extensão fica sabendo")
r2 = pede("api/teste/pagina", {"url": SITE + "depois"})
check(r2["texto"].startswith("escrito") and r2["navegador"] != r["navegador"], "a página seguinte abre em outro")
check(esperar(lambda: not vivos(fam), 10) and len(sobras()) <= 1, "e nada do que caiu fica aberto")

print("Fechar a Estante com uma página aberta")
r = pede("api/teste/pagina", {"url": SITE + "entrar", "fica": True, "grupo": "outra"})
fam, t = familia(r["navegador"]), time.time()
pede("api/teste/sair", {})
check(esperar(lambda: prog.poll() is not None, 25), f"a Estante fecha ({time.time() - t:.1f} s)")
check("Fechada." in registro() and "Traceback" not in registro(), "pelo caminho inteiro, sem erro no registro")
check(not vivos(fam) and not do_navegador() and not sobras(), "o navegador fechou junto, e a pasta dele saiu")
check(b"conta" not in b"".join(ler_ja(x) for x in (nova / "extensoes" / "sessoes").iterdir()), "as sessões ficam protegidas pelo Windows")

print("Fechar com o navegador congelado")
prog = abrir()
r = pede("api/teste/pagina", {"url": SITE + "outra", "fica": True, "grupo": "outra"})
check(r["texto"].endswith("conta=abc"), "a sessão de antes de fechar voltou")
fam, t = familia(r["navegador"]), time.time()
fam[0].suspend()
pede("api/teste/sair", {})
check(esperar(lambda: prog.poll() is not None, 40), f"a Estante fecha mesmo assim ({time.time() - t:.1f} s)")
check("Fechada." in registro().rpartition("abriu")[2] and esperar(lambda: not vivos(fam) and not do_navegador(), 5), "e o navegador vai junto")

print("A Estante é morta no meio")
prog = abrir()
r = pede("api/teste/pagina", {"url": SITE + "no-meio", "fica": True})
j = pede("api/teste/janela", {})
fam = familia(r["navegador"]) + familia(j["pid"])
check(len(sobras()) == 1 and len(vivos(fam)) > 4, "com uma página invisível e a janela do site abertas")
mata(prog)
check(esperar(lambda: not vivos(fam) and not do_navegador(), 10), "nenhum navegador fica aberto, nem a janela do site")
print("   sobrou no disco:", len(sobras()), "pasta")
prog = abrir()
check(esperar(lambda: not sobras() and not list((nova / "extensoes" / "janelas").glob("*")), 15), "ao abrir de novo, a Estante apaga o que sobrou")
r = pede("api/teste/pagina", {"url": SITE + "de-novo"})
check(r["texto"] == "escrito pela página|conta=abc", "e as páginas voltam a funcionar, com a sessão guardada")
mata(prog)
check(esperar(lambda: not do_navegador(), 10), "de novo, nada fica aberto")

print("Falhas ao fechar")
pasta = RAIZ / "falhas"
s = SE.Sessoes(RAIZ / "sessoes2")
e = Edge(pasta)
psutil.Process(e.cano.p.pid).suspend()
threading.Thread(target=lambda: quieto(lambda: e.cano._escrever(b" " * (1 << 22))), daemon=True).start()  # enche o cano: escrever nele não volta mais
time.sleep(.5)
preso = threading.Thread(target=lambda: quieto(lambda: e.cano.mandar("Browser.getVersion")), daemon=True)
preso.start()
time.sleep(.5)
check(preso.is_alive(), "o cano está cheio: quem escreve fica esperando")
t = time.time()
e.fechar()
check(time.time() - t < 15 and not do_navegador(pasta) and not e.vivo, f"congelado e com o cano cheio, fechar volta ({time.time() - t:.1f} s) e o navegador some")


class Ruim:
    """Um navegador que dá erro ao fechar."""
    def __init__(self, pasta):
        self.perfil, self.vivo = pasta / "0123456789ab", True
        self.perfil.mkdir(parents=True, exist_ok=True)

    def fechar(self):
        raise RuntimeError("não fechou")


P.OLHAR, P.OCIOSO = .2, .1
todas = P.Paginas(pasta, s, Ruim)
a = todas.navegador()
check(esperar(lambda: todas.edge is None and not a.perfil.exists(), 5), "um erro ao fechar não segura o navegador, e a pasta sai na olhada seguinte")
check(todas.navegador() is not a and esperar(lambda: todas.edge is None, 5), "e a rotina que fecha o navegador parado continua viva")
todas.fechar()
try:
    todas.navegador()
    check(False, "depois de fechar, nenhuma página abre navegador")
except P.Fechou:
    check(True, "depois de fechar, nenhuma página abre navegador")
(pasta / "ffffffffffff").mkdir(parents=True)
(pasta / "guardar isto").mkdir()
outra = P.Paginas(pasta, s, Ruim)
check(esperar(lambda: not (pasta / "ffffffffffff").exists(), 5) and (pasta / "guardar isto").exists(), "a limpeza só tira as pastas que a Estante fez")
outra.fechar()
(pasta / "arquivo").write_text("não é pasta")
check(P.Paginas(pasta / "arquivo", s, Ruim)._sobras == [], "uma pasta que não dá para ler não impede a Estante de abrir")

print("Sem navegador")
onde, lugares.navegador = lugares.navegador, lambda: ""
veio = []
sem = P.Paginas(RAIZ / "sem", s)
lado = sem.lado("comum", veio.append, lambda b: "", lambda n: b"")
lado.chegou({"pagina": 1, "faz": "abrir"})
check(esperar(lambda: veio, 5) and veio[0]["chegou"] == "caiu" and veio[0]["porque"] == "sem navegador" and not veio[0]["travou"], "sem Edge nem Chrome, a extensão recebe o motivo")
sem.fechar()
check(not list((RAIZ / "sem").glob("*")), "e nenhuma pasta fica")
lugares.navegador = onde

print("O grupo do Windows")
p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], creationflags=0x08000000)
grupo = isolamento.prender(p.pid)
isolamento.soltar(grupo)
check(esperar(lambda: p.poll() is not None, 5), "o que está preso à Estante fecha quando ela solta")
try:
    isolamento.prender(p.pid)
    check(False, "prender um programa que já saiu avisa")
except OSError:
    check(True, "prender um programa que já saiu avisa")
srv.shutdown()
fim()

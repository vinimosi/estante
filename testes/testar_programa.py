"""O servidor e o programa de verdade: quem pode falar com a Estante, uma de cada vez, e abrir e fechar sem perder nada."""
import http.server
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

from apoio import CHAVE, PROGRAMA, RAIZ, check, esperar, fim, foto, montar_antiga, porta_livre
from estante3.nucleo import unica
from estante3.servidor import criar

velha, nova = montar_antiga(), RAIZ / "nova"
(velha / "covers" / "mau.png").write_bytes(b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>")
app = criar(nova, velha)
c = app.test_client()
BASE = "http://127.0.0.1:8766"


def pede(caminho, metodo="GET", host=BASE, **h):
    h = {k.replace("_", "-"): v for k, v in h.items()}
    return c.open(caminho, method=metodo, base_url=host, headers={"X-Estante": "1", **h.pop("cab", {}), **h}, **({"json": {"tema": "escuro"}} if metodo == "PUT" else {}))


print("Estante vazia")
e = pede("/api/estado").get_json()
check(e["situacao"] == "vazia" and e["tem_antiga"], "sem dados, a Estante diz que está vazia e que achou a atual")
check(pede("/api/acervo").status_code == 409 and "ainda não tem dados" in pede("/api/acervo").get_json()["erro"], "o acervo explica que não há dados")
check(pede("/api/trazer", "POST").status_code == 202 and esperar(lambda: not app.estante.trazendo), "traz os dados")
e = pede("/api/estado").get_json()
check(e["situacao"] == "pronta" and e["conferencia"]["certo"], "e fica pronta, com a conferência")
a = pede("/api/acervo").get_json()
check(len(a["jogos"]) == 4 and len(a["series"]) == 59 and a["jogos"][0]["nome"] == "ValeEncantado-0.5-pc" and "종이탑" in a["series"][0]["nomes"], "o acervo vem na ordem, sem os escondidos e com os outros nomes")
check(pede("/api/serie/s001").get_json()["etiquetas"]["tema"] == ["Torre"] and pede("/api/jogo/j001").get_json()["sessoes"][0]["segundos"] == 1800, "página de uma série e de um jogo")
check(pede("/api/jogo/nada").status_code == 404 and len(pede("/api/arquivo").get_json()["ouviu"]) == 2, "obra que não existe e o arquivo dos dias")
check(all(CHAVE not in pede(x).get_data(as_text=True) for x in ("/api/estado", "/api/acervo", "/api/arquivo", "/")), "nenhuma resposta leva as chaves de serviço")

print("Quem pode falar com a Estante")
check(pede("/api/estado", host="http://site-qualquer.com:8766").status_code == 403, "endereço de outro site apontado para cá é recusado")
check(pede("/api/estado", Origin="https://site.com").status_code == 403 and pede("/api/estado", Origin="chrome-extension://abc").status_code == 403, "outro site e extensões são recusados")
check(pede("/api/estado", Sec_Fetch_Site="cross-site").status_code == 403, "página de fora embutindo a Estante é recusada")
check(pede("/api/trazer", "POST", cab={"X-Estante": "0"}).status_code == 403, "formulário de fora não consegue mandar ordens")
r = pede("/")
check("script-src" not in r.headers["Content-Security-Policy"] and "default-src 'self'" in r.headers["Content-Security-Policy"] and r.headers["X-Content-Type-Options"] == "nosniff", "a página só roda o que é da Estante")
check(pede("/capas/j001.jpg").mimetype == "image/jpeg" and pede("/capas/mau.png").status_code == 404 and pede("/capas/sem-uso.jpg").status_code == 404, "capa boa aparece; um SVG disfarçado e um arquivo que não é imagem, não")
check(all(pede(x).status_code == 404 for x in ("/capas/..%2Festante.db", "/capas/..%5Cestante.db", "/capas/estante.db", "/tela/../servidor.py", "/tela/..%2Fservidor.py")), "não dá para sair da pasta das capas nem da tela")
check(pede("/api/tela", "PUT").status_code == 200 and 'data-escolha="escuro"' in pede("/").get_data(as_text=True), "o tema fica guardado e já vai escrito na página")
app.estante._fechar()

print("Banco estragado")
bom = (nova / "estante.db").read_bytes()
(nova / "estante.db").write_bytes(b"x" * 9000)
app2 = criar(nova, velha)
e = app2.test_client().get("/api/estado", base_url=BASE).get_json()
check(e["situacao"] == "problema" and "não abre" in e["problema"] and (nova / "estante.db").read_bytes() == b"x" * 9000, "a tela é avisada e o arquivo não é tocado")
(nova / "estante.db").write_bytes(bom)

print("O programa de verdade, uma vez só")
porta = porta_livre()
amb = {**os.environ, "ESTANTE3_PORTA": str(porta), "ESTANTE3_SEM_JANELA": "1", "ESTANTE3_SOZINHA": "4", "PYTHONDONTWRITEBYTECODE": "1"}
pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
abrir = lambda **k: subprocess.Popen([pyw if os.path.exists(pyw) else sys.executable, str(PROGRAMA / "Estante3.pyw")], env={**amb, **k})
antes = foto(velha)
ps = [abrir() for _ in range(3)]
quem = lambda: json.loads(urllib.request.urlopen(f"http://127.0.0.1:{porta}/api/quem", timeout=2).read())
check(esperar(lambda: sum(p.poll() is None for p in ps) == 1 and unica.quem_usa(porta, nova) == "estante", 25), "abrindo três ao mesmo tempo, fica uma")
check(quem()["dados"] == unica.marca(nova), "e ela responde com os dados certos")
log = (nova / "estante.log").read_text("utf-8")
check(log.count("[janela] abriria") == 3 and "Traceback" not in log, "as outras duas só pediram a janela")
viva = next(p for p in ps if p.poll() is None)
canal = urllib.request.urlopen(f"http://127.0.0.1:{porta}/api/avisos", timeout=30)
check(b"event: oi" in canal.readline() + canal.readline() + canal.readline(), "a tela se liga no canal de avisos")
time.sleep(7)
check(viva.poll() is None, "com a janela aberta, continua aberta")
canal.close()
check(esperar(lambda: viva.poll() is not None, 30), "fechada a janela, o programa fecha sozinho")
check("Fechada." in (nova / "estante.log").read_text("utf-8") and foto(velha) == antes, "fechou direito, sem tocar nos dados da Estante 2")
BAIXANDO = f"""import runpy, sys, threading, time
sys.path.insert(0, {str(PROGRAMA)!r})
from estante3.nucleo import atualizar as A
init = A.Atualizacao.__init__
def novo(self, *a, **k):
    init(self, *a, **k)
    self.agora = "programa"
    threading.Timer(14, lambda: setattr(self, "agora", None)).start()
A.Atualizacao.__init__ = novo
runpy.run_path({str(PROGRAMA / "Estante3.pyw")!r}, run_name="__main__")"""
p = subprocess.Popen([sys.executable, "-c", BAIXANDO], env={**amb, "ESTANTE3_SO_LOCAL": "1"}, creationflags=subprocess.CREATE_NO_WINDOW)
check(esperar(lambda: unica.quem_usa(porta, nova) == "estante", 25), "(abre no meio de uma atualização)")
time.sleep(8)
check(p.poll() is None, "baixando uma versão nova, ela não fecha sozinha quando a janela fecha")
check(esperar(lambda: p.poll() is not None, 30), "e fecha quando o download termina")
p = abrir()
check(esperar(lambda: unica.quem_usa(porta, nova) == "estante", 25), "abre de novo")
d = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{porta}/api/estado", timeout=5).read())
check(d["situacao"] == "pronta" and d["tela"]["tema"] == "escuro", "com os dados e o tema no lugar")
p.kill()
p.wait()
p = abrir()
check(esperar(lambda: unica.quem_usa(porta, nova) == "estante", 25), "depois de morrer de repente, abre normalmente")
check(unica.quem_usa(porta, velha) == "outra_pessoa", "e percebe quando a porta é de outra conta do Windows")
p.kill()
p.wait()

print("Com um jogo aberto")
jogo = RAIZ / "jogo de verdade" / "jogo.exe"
jogo.parent.mkdir()
shutil.copy(os.path.join(os.environ["SystemRoot"], "System32", "PING.EXE"), jogo)
b = sqlite3.connect(nova / "estante.db")
b.execute("UPDATE jogos SET exe=?, argumentos='-n 14 127.0.0.1', pasta_trabalho='', fora_desde=NULL WHERE id='j001'", (str(jogo),))
b.commit()
b.close()
p = abrir()
check(esperar(lambda: unica.quem_usa(porta, nova) == "estante", 25), "abre")
r = urllib.request.Request(f"http://127.0.0.1:{porta}/api/jogo/j001/abrir", b"{}", {"X-Estante": "1", "Content-Type": "application/json"})
check(json.loads(urllib.request.urlopen(r, timeout=10).read())["conta"], "o programa de verdade abre um jogo")
time.sleep(9)
estado = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{porta}/api/estado", timeout=5).read())
check(p.poll() is None and estado["abertos"][0]["segundos"] >= 6, f"sem janela, mas com o jogo aberto, continua contando em vez de se fechar {estado['abertos']}")
p.kill()
p.wait()


class Outro(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ola")

    def log_message(self, *a):
        pass


outro = http.server.HTTPServer(("127.0.0.1", porta), Outro)
threading.Thread(target=outro.serve_forever, daemon=True).start()
p = abrir()
check(esperar(lambda: p.poll() is not None, 25) and f"Outro programa está usando a porta {porta}" in (nova / "estante.log").read_text("utf-8"), "com a porta ocupada por outro programa, explica e não abre")
fim()

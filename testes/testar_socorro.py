"""Nada se perde e ninguém de fora manda: jogos e séries que saem do lugar, tempo jogado interrompido, arquivos de dados
estragados, uma Estante de cada vez, imagens e pedidos de fora, desinstalador. Rode: python3 testar_socorro.py"""
import os as _os
import tempfile as _tf
from pathlib import Path as _P
_PROJ = str(_P(__file__).resolve().parent.parent)
_SAIDA = _os.environ.get("ESTANTE_TESTES_SAIDA") or str(_P(_tf.gettempdir()) / "estante-testes")
import io
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from PIL import Image

S = Path(_SAIDA)
T = S / "socorro"
shutil.rmtree(T, ignore_errors=True)
T.mkdir(parents=True)
os.environ["ESTANTE_DATA"] = str(T / "dados")
sys.path.insert(0, _PROJ)
sys.path.insert(0, os.path.dirname(__file__))
import sem_janelas  # noqa: E402
import app  # noqa: E402
import caminhos  # noqa: E402
import copias  # noqa: E402
import instancia  # noqa: E402
import leitura  # noqa: E402
import quadrinhos  # noqa: E402

leitura.enfileirar = lambda *a, **k: None
app._completar_loja = lambda *a, **k: None
c = app.app.test_client()
DADOS = app.DATA
ok = 0


def check(cond, msg):
    global ok
    if not cond:
        print("FALHOU:", msg)
        raise SystemExit(1)
    ok += 1
    print("  ok -", msg)


def jogo(gid):
    return next((g for g in c.get("/api/games").get_json()["games"] if g["id"] == gid), None)


def por_jogo(nome, exe, **kw):
    with app.lock:
        lib = app.get_lib()
        g = app.new_game(nome, str(exe))
        g.update(kw)
        lib["games"].append(g)
        app.save_lib(lib)
    return g["id"]


def arquivo(p, conteudo=b"MZ"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(conteudo)
    return p


print("Isolamento dos testes")
try:
    urllib.request.urlopen("https://example.com/", timeout=3)
    saiu = True
except OSError:
    saiu = False
check(not saiu and "example.com" in sem_janelas.PARA_FORA, "nenhum teste chega na internet")
sem_janelas.PARA_FORA.clear()
import lojas  # noqa: E402
check(all(lojas.ler(k) == {"encontrada": False, "jogos": []} for k in lojas.ORDEM) and not lojas.unidades(), "nem nas lojas deste computador")
check(c.post("/api/sync").get_json()["ok"] and not c.get("/api/games").get_json()["games"], "sincronizar não traz os jogos de verdade")
r = subprocess.run([sys.executable, "-c", "import sem_janelas"], cwd=os.path.dirname(os.path.abspath(__file__)), capture_output=True,
                   env={**os.environ, "ESTANTE_DATA": str(Path(_PROJ) / "nao-existe"), "PYTHONPATH": _PROJ})
check(r.returncode != 0 and not (Path(_PROJ) / "nao-existe").exists(), "um teste apontado para fora da pasta de testes nem começa")

check(not c.get("/api/tocando").get_json().get("faixa"), "nem o que está tocando agora")

print("Jogo que saiu do lugar")
exe = arquivo(T / "Jogos" / "Vale" / "Vale.exe")
capa = DADOS / "covers" / "vale.jpg"
capa.write_bytes(b"capa")
gid = por_jogo("Vale", exe, playtime=7200, sessoes=[[1700000000, 7200]], cover="vale.jpg", nota="parei no inverno", tags=["Fazenda"])
check(not c.get("/api/games").get_json()["fora"], "com o arquivo no lugar, nenhum aviso")
os.rename(exe.parent, T / "Jogos" / "Vale (guardado)")
r = c.get("/api/games").get_json()
g = next((x for x in r["games"] if x["id"] == gid), None)
check(g and g["missing"] and r["fora"] == ["Vale"], "o jogo continua na estante, marcado, e a tela avisa")
check(g["playtime"] == 7200 and g["sessoes_n"] == 1 and g["nota"] == "parei no inverno" and g["tags"] == ["Fazenda"] and capa.exists(),
      "com tempo jogado, vezes jogadas, anotação, coleção e capa")
check(not c.get("/api/games").get_json()["fora"], "o aviso aparece uma vez só")
varreduras = []
real_sync, app.sync_folders = app.sync_folders, lambda: varreduras.append(1)
c.get("/api/games")
check(not varreduras, "e as pastas não são procuradas de novo a cada olhada na lista")
app.sync_folders = real_sync
os.rename(T / "Jogos" / "Vale (guardado)", exe.parent)
g = jogo(gid)
check(not g["missing"] and not g["fora_desde"], "o arquivo voltou: a marca sai")
steam = {"loja": "steam", "loja_id": "1", "abrir": "steam://rungameid/1", "exe": "", "args": "", "workdir": "", "pasta_jogo": "", "nome": "Dois"}
exe2 = arquivo(T / "Jogos" / "Dois" / "Dois.exe")
gid2 = por_jogo("Dois", exe2, playtime=600, outras_fontes=[steam])
exe2.unlink()
g = jogo(gid2)
check(g["loja"] == "steam" and g["playtime"] == 600 and not g["missing"], "jogo que também está numa loja passa a abrir por ela")
check(g["outras_fontes"][0]["exe"] == str(exe2) and g["fontes"][1]["fora"], "e o caminho antigo fica anotado, como fora do lugar")
with app.lock:
    lib = app.get_lib()
    lib["guardados"] = [dict(app.new_game(f"g{i}", ""), loja="gog", loja_id=str(i), guardado_em=i) for i in range(620)]
    app.save_lib(lib)
app._aplicar_loja("gog", [{"loja": "gog", "loja_id": "novo", "nome": "Novo"}], app.get_cfg())
check(len(app.get_lib()["guardados"]) == 620, "o histórico dos jogos desinstalados das lojas não tem mais limite")
for x in [g["id"] for g in c.get("/api/games").get_json()["games"] if g["name"] == "Novo"]:
    c.delete(f"/api/games/{x}")

print("Série do PC que saiu do lugar")


def cbz(p, n=2):
    b = io.BytesIO()
    Image.new("RGB", (60, 90), (90, 40, 40)).save(b, "JPEG")
    p.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(p, "w") as z:
        for i in range(n):
            z.writestr(f"{i}.jpg", b.getvalue())


Q = T / "Quadrinhos"
for n in (1, 2, 3):
    cbz(Q / "Torre" / f"Torre {n:03d}.cbz")
    cbz(Q / "Lua" / f"Lua {n:03d}.cbz")
c.post("/api/leitura/pastas", json={"acrescentar": str(Q)})


def serie(nome):
    return next((s for s in c.get("/api/leitura").get_json()["series"] if s["name"] == nome), None)


torre = serie("Torre")["id"]
c.post(f"/api/leitura/local/{torre}/0/progresso", json={"pagina": 1, "fim": True})
os.rename(Q / "Torre", Q / "Torre Negra [scan]")
quadrinhos.sincronizar()
s = serie("Torre")
check(s and s["id"] == torre and s["lido_txt"] == "1" and s["local"]["pasta"].endswith("Torre Negra [scan]") and not s["local"]["fora"],
      "pasta renomeada: continua a mesma série, com o progresso")
check(serie("Torre Negra") is None and len(c.get("/api/leitura").get_json()["series"]) == 2, "e não vira uma série repetida")
os.rename(Q / "Torre Negra [scan]", T / "Torre longe")
quadrinhos.sincronizar()
s = serie("Torre")
check(s and s["local"]["fora"] and s["lido_txt"] == "1", "pasta que saiu dali: a série fica, marcada, com o progresso")
r = c.get(f"/api/leitura/local/{torre}/1")
check(r.status_code == 400 and "progresso continua guardado" in r.get_json()["error"], "abrir um capítulo dela explica o que houve")
shutil.copytree(T / "Torre longe", Q / "Torre")  # voltou como cópia: para o Windows é outra pasta
quadrinhos.sincronizar()
s = serie("Torre")
check(s["id"] == torre and not s["local"]["fora"] and s["lido_txt"] == "1", "a pasta voltou: tudo como antes")

lua = serie("Lua")["id"]
real_serie_em = quadrinhos._serie_em


def sem_acesso(item):
    if item.name == "Lua":
        raise PermissionError(13, "Acesso negado", str(item))
    return real_serie_em(item)


quadrinhos._serie_em = sem_acesso
quadrinhos.sincronizar()
check(serie("Lua")["local"]["fora"] and not serie("Torre")["local"]["fora"], "uma subpasta sem permissão não derruba as outras nem some")
quadrinhos._serie_em = real_serie_em
quadrinhos.sincronizar()
check(not serie("Lua")["local"]["fora"], "a permissão voltou: a série volta ao normal")

c.post(f"/api/leitura/local/{lua}/1/progresso", json={"pagina": 1, "fim": True})
with app.lock:  # a mesma obra também num site
    d = leitura._load()
    x = leitura.nova_serie("Lua online")
    x["por_site"] = {"asura": {"slug": "lua-1a2b", "serie": "", "caps": {"5": "/comics/lua-1a2b/chapter/5"}, "ultimo": 5, "visto": None}}
    x["ultimo_disponivel"] = 5
    d["series"].append(x)
    leitura._save(d)
c.post("/api/leitura/juntar", json={"ids": [lua, x["id"]], "principal": x["id"]})
os.rename(Q / "Lua", T / "Lua longe")
quadrinhos.sincronizar()
s = serie("Lua online")
check(s and s["lido_txt"] == "2" and s["local"] is None and s["local_fora"], "série juntada a um site: continua, com o progresso, e passa a valer o site")
check(s["proximo_cap"].get("site") != "local" and x["id"] in [y["id"] for y in leitura._series_ativas(leitura._load())],
      "e a Estante volta a procurar capítulos novos dela")
r = c.post("/api/leitura/pastas", json={"tirar": str(Q)})
check(r.status_code == 200 and serie("Torre") is None and serie("Lua online"), "parar de acompanhar a pasta tira da tela só o que era só do PC")
c.post("/api/leitura/pastas", json={"acrescentar": str(Q)})
s = serie("Torre")
check(s and s["id"] == torre and s["lido_txt"] == "1", "acrescentou a pasta de novo: a série volta com o progresso")

print("Tempo jogado que não se perde")
app.MARCAR_A_CADA = 0.2
abertas = lambda: json.loads(app.ABERTAS.read_text("utf-8")) if app.ABERTAS.exists() else {}
proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
app.running[gid] = time.time() - 600  # começou há 10 minutos
fio = threading.Thread(target=app._track, args=(gid, proc, ""), daemon=True)
fio.start()
fim = time.time() + 5
while time.time() < fim and not abertas():
    time.sleep(0.05)
e = next(iter(abertas().values()))
check(e["id"] == gid and e["ate"] - e["inicio"] >= 599, "com o jogo aberto, o tempo já está anotado no disco")
a1 = e["ate"]
time.sleep(0.8)
check(next(iter(abertas().values()))["ate"] > a1, "e a anotação anda junto com o jogo")
check(app.ABERTAS.name not in [p.name for p in copias.arquivos_de_dados()], "ela não entra nas cópias de segurança")
real_save = app.save_lib


def disco_cheio(lib):
    raise OSError(28, "disco cheio")


app.save_lib = disco_cheio
proc.kill()
fio.join(10)
check(not fio.is_alive() and gid not in app.running, "sem conseguir gravar no fim, o jogo não fica aberto para sempre")
check([x["fim"] for x in abertas().values()] == [True] and jogo(gid)["playtime"] == 7200, "e o tempo continua anotado")
app.save_lib = real_save
app.recuperar_sessoes()
g = jogo(gid)
check(7795 <= g["playtime"] <= 7830 and g["sessoes_n"] == 2 and not abertas(), "na vez seguinte ele entra na biblioteca")
app.recuperar_sessoes()
check(jogo(gid)["playtime"] == g["playtime"], "uma vez só")

ini = time.time() - 4000  # a Estante morreu no meio: só ficou o arquivo
app.ABERTAS.write_text(json.dumps({f"{gid}:{int(ini)}": {"id": gid, "inicio": ini, "ate": ini + 1800, "pasta": str(T / "nada"), "fim": False}}), "utf-8")
antes = g["playtime"]
app.recuperar_sessoes()
g = jogo(gid)
check(g["playtime"] == antes + 1800 and [int(ini), 1800] in g["sessoes_recentes"], "computador desligou no meio: conta até a última anotação")
real_procs = app._procs_in_folder
vivo = {"sim": True}
app._procs_in_folder = lambda pasta, ate=None: vivo["sim"]
ini = time.time() - 900
app.ABERTAS.write_text(json.dumps({f"{gid}:{int(ini)}": {"id": gid, "inicio": ini, "ate": ini + 300, "pasta": str(T / "x"), "fim": False}}), "utf-8")
real_sleep, app.time.sleep = time.sleep, lambda s: real_sleep(min(s, 0.05))
app.recuperar_sessoes()
check(app.running.get(gid) == ini and jogo(gid)["running"], "o jogo continuou aberto enquanto a Estante estava fechada: ela volta a acompanhar")
app.anotar_abertas()
check(next(iter(abertas().values()))["ate"] - ini >= 899, "ao fechar a Estante, o tempo até ali é anotado")
antes = jogo(gid)["playtime"]
real_sleep(0.5)  # a Estante chega a ver o jogo aberto
vivo["sim"] = False
fim = time.time() + 20
while time.time() < fim and gid in app.running:
    real_sleep(0.05)
app.time.sleep = real_sleep
app._procs_in_folder = real_procs
veio = jogo(gid)["playtime"] - antes
check(gid not in app.running and 899 <= veio <= 915 and not abertas(), f"e a sessão inteira entra quando ele fecha ({veio} s, {abertas()})")

print("Arquivo de dados estragado")
nome_boa = c.post("/api/copias").get_json()["nome"]
antes_lib = app.LIB.read_bytes()
app.LIB.write_bytes(b"\x00" * 400)  # o que uma queda de luz costuma deixar
r = c.get("/api/games")
check(r.status_code == 409 and r.get_json()["estragado"] == "library.json", "a lista não vem vazia: vem o aviso")
for metodo, rota, corpo in (("post", "/api/games", {"games": [{"name": "X", "exe": str(exe)}]}), ("post", "/api/sync", {}),
                            ("patch", f"/api/games/{gid}", {"nota": "y"})):
    getattr(c, metodo)(rota, json=corpo)
check(app.LIB.read_bytes() == b"\x00" * 400, "nada é gravado por cima do arquivo estragado")
check(len(list(DADOS.glob("library-estragado-*.json"))) == 1, "ele é guardado uma vez, não a cada leitura")
autos = len(copias.lista())
check(c.post("/api/copias").status_code == 409, "cópia nova não é feita com ele")
try:
    copias.guardar("auto")
    fez = True
except caminhos.DadosEstragados:
    fez = False
check(not fez and len(copias.lista()) == autos and not list(copias.pasta().glob("*.tmp")), "e as cópias boas não saem para dar lugar a uma ruim")
e = c.get("/api/dados/estragados").get_json()["estragados"]
check(len(e) == 1 and e[0]["arquivo"] == "library.json" and e[0]["quando"], "a tela sabe qual é e de quando é a cópia que serve")
check(c.get("/api/leitura").status_code == 200, "a Leitura continua funcionando")
check(c.post("/api/dados/consertar", json={"arquivo": "../x.json"}).status_code == 400, "só os arquivos da Estante")
check(c.post("/api/dados/consertar", json={"arquivo": "library.json"}).get_json()["ok"] and app.LIB.read_bytes() == antes_lib,
      "voltar a cópia traz os jogos de volta")
check(c.post("/api/dados/consertar", json={"arquivo": "library.json", "do_zero": True}).get_json()["ok"] and app.LIB.read_bytes() == antes_lib,
      "num arquivo inteiro, o conserto não mexe")
leit = DADOS / "leitura.json"
bom = leit.read_bytes()
leit.write_bytes(bom[: len(bom) // 2])
check(c.get("/api/leitura").status_code == 409, "o mesmo com as séries, num arquivo pela metade")
quadrinhos_antes = leit.read_bytes()
try:
    quadrinhos.sincronizar()
except caminhos.DadosEstragados:
    pass
check(leit.read_bytes() == quadrinhos_antes, "as tarefas de segundo plano também não gravam por cima")
r = c.post("/api/copias/restaurar", json={"nome": nome_boa})
check(r.status_code == 200 and serie("Torre")["id"] == torre, "restaurar uma cópia inteira também funciona com um arquivo estragado")
(DADOS / "musicas.json").write_text('{"nao": "lista"}', "utf-8")
check([x["arquivo"] for x in copias.estragados()] == ["musicas.json"] and copias.estragados()[0]["quando"] is None, "sem cópia que sirva, a tela diz")
c.post("/api/dados/consertar", json={"arquivo": "musicas.json", "do_zero": True})
check(not (DADOS / "musicas.json").exists() and list(DADOS.glob("musicas-estragado-*.json")), "começar do zero guarda o estragado ao lado")
(DADOS / "wand.json").write_text("{", "utf-8")
check(caminhos.ler_json(DADOS / "wand.json", {}) == {}, "o que dá para buscar de novo segue sem parar a Estante")
(DADOS / "wand.json").unlink()
script = "import sys; sys.path[:0] = [r'%s', r'%s']; import sem_janelas, app; c = app.app.test_client(); " \
         "print(c.get('/').status_code, c.get('/api/config').status_code, len(c.get('/api/dados/estragados').get_json()['estragados']))" % (
             _PROJ, os.path.dirname(os.path.abspath(__file__)))
D2 = T / "dados2"
D2.mkdir()
for a in ("library.json", "config.json", "leitura.json"):
    (D2 / a).write_text("{estragado", "utf-8")
r = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, env={**os.environ, "ESTANTE_DATA": str(D2)})
check(r.stdout.strip().endswith("200 409 3"), f"com tudo estragado, a Estante ainda abre para mostrar o aviso {r.stdout[-200:]}{r.stderr[-300:]}")

print("Pedidos de fora")
EXT = {"Origin": "chrome-extension://abcdefghijklmnop"}
FORA = {"Origin": "https://site-qualquer.com"}
check(c.get("/api/games", headers={"Host": "site-qualquer.com:8765"}).status_code == 403
      and c.post("/api/sync", headers={"Host": "site-qualquer.com:8765", "Origin": "http://site-qualquer.com:8765"}).status_code == 403,
      "um site que aponta o endereço dele para este computador não lê nem manda nada")
check(c.get("/api/running", headers={"Host": "127.0.0.1:8765"}).status_code == 200, "a janela da Estante continua funcionando")
check(c.post("/api/ping", headers=EXT).status_code == 200 and c.get("/api/leitura/minhas", headers=EXT).status_code == 200,
      "a extensão usa o que é dela")
proibidas = [c.post(f"/api/games/{gid}/launch", headers=EXT), c.delete(f"/api/games/{gid}", headers=EXT), c.post("/api/config", json={}, headers=EXT),
             c.post("/api/copias/restaurar", json={"nome": nome_boa}, headers=EXT), c.get("/api/games", headers=EXT), c.get("/api/config", headers=EXT)]
check([r.status_code for r in proibidas] == [403] * 6 and jogo(gid), "mas nenhuma extensão abre jogos, apaga, restaura ou lê o resto")
check(c.post("/api/ping", headers=FORA).status_code == 403, "e sites não mandam nada")
fonte = (Path(_PROJ) / "extensao" / "background.js").read_text("utf-8")
import re  # noqa: E402
usa = set(re.findall(r"ESTANTE \+ '(/api/[\w/-]+)", fonte))
check(usa == app.ROTAS_DA_EXTENSAO["GET"] | app.ROTAS_DA_EXTENSAO["POST"], f"a lista de permissões é a do que a extensão usa mesmo {usa}")


def imagem(fmt):
    b = io.BytesIO()
    Image.new("RGB", (8, 8), (10, 200, 90)).save(b, fmt)
    return b.getvalue()


SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>fetch("/api/sync",{method:"POST"})</script></svg>'
PAG = {"/a.png": ("image/png", imagem("PNG")), "/a.jpg": ("image/jpeg", imagem("JPEG")), "/a.webp": ("image/webp", imagem("WEBP")),
       "/a.gif": ("image/gif", imagem("GIF")), "/a.svg": ("image/svg+xml", SVG), "/falsa.png": ("image/png", SVG), "/a.html": ("text/html", b"<b>oi")}


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        t, corpo = PAG.get(self.path, ("text/plain", b""))
        self.send_response(200 if corpo else 404)
        self.send_header("Content-Type", t)
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *a):
        pass


site = HTTPServer(("127.0.0.1", 0), Site)
threading.Thread(target=site.serve_forever, daemon=True).start()
ver = lambda p: c.get("/api/img", query_string={"u": f"http://127.0.0.1:{site.server_port}{p}"})
check([ver(p).mimetype for p in ("/a.png", "/a.jpg", "/a.webp", "/a.gif")] == ["image/png", "image/jpeg", "image/webp", "image/gif"], "imagens de verdade passam")
check([ver(p).status_code for p in ("/a.svg", "/falsa.png", "/a.html")] == [415] * 3, "SVG, SVG disfarçado e página não passam")
h = ver("/a.png").headers
check(h["X-Content-Type-Options"] == "nosniff" and "sandbox" in h["Content-Security-Policy"], "e o navegador nunca trata a imagem como página")

print("Uma Estante de cada vez")
porta = site.server_port
check(instancia.quem_usa(porta, DADOS) == "outro_programa" and instancia.decidir(porta, DADOS, f"Local\\TesteA{os.getpid()}", 1) == "outro_programa",
      "outro programa na porta: avisa, em vez de abrir a página dele")
site.shutdown()
site.server_close()
from werkzeug.serving import make_server  # noqa: E402
srv = make_server("127.0.0.1", 0, app.app, threaded=True)
threading.Thread(target=srv.serve_forever, daemon=True).start()
check(instancia.decidir(srv.server_port, DADOS, f"Local\\TesteB{os.getpid()}", 1) == "aberta", "a Estante já está aberta: mostra a janela dela")
check(instancia.decidir(srv.server_port, T / "outra pessoa", f"Local\\TesteC{os.getpid()}", 1) == "outra_pessoa", "a de outra conta do Windows não é aberta por engano")
if os.name == "nt":
    livre = porta  # ninguém usa mais
    outra = subprocess.Popen([sys.executable, "-c", f"import sys, time; sys.path.insert(0, r'{_PROJ}'); import instancia; "
                              f"print(instancia.pegar_trava('Local\\\\TesteD{os.getpid()}'), flush=True); time.sleep(60)"], stdout=subprocess.PIPE, text=True)
    check(outra.stdout.readline().strip() == "True" and not instancia.pegar_trava(f"Local\\TesteD{os.getpid()}"), "a segunda não pega a trava da primeira")
    check(instancia.decidir(livre, DADOS, f"Local\\TesteD{os.getpid()}", 1) == "travada", "a primeira ainda está abrindo: a segunda não abre por cima")
    outra.kill()
    outra.wait()
    check(instancia.decidir(livre, DADOS, f"Local\\TesteD{os.getpid()}", 5) == "livre", "a primeira fechou (ou travou e morreu): a trava se solta sozinha")

    print("Desinstalador")
    ps = (Path(_PROJ) / "desinstalar.ps1").read_text("utf-8-sig")
    funcoes = ps[ps.index("function EhInstalacao"):ps.index("if (-not (EhInstalacao $base $PSCommandPath))")]
    resto = ps[ps.index("if (-not (EhInstalacao $base $PSCommandPath))"):]
    check("Remove-Item $base" not in ps and "exit 1" in resto[:resto.index("Remove-Item")], "confere a pasta antes de tirar qualquer coisa")
    projeto, instalada = T / "projeto", T / "inst" / "Estante"
    for a in ("Estante/Estante.pyw", "Estante/desinstalar.ps1", "Estante/.git/x", "Nova/proposta.md"):
        arquivo(projeto / a, b"x")
    for a in ("app/Estante.pyw", "app/desinstalar.ps1", "python/pythonw.exe", "app-anterior/x", "atualizacao.log"):
        arquivo(instalada / a, b"x")
    arquivo(T / "inst" / "vizinho.txt", b"x")
    teste = T / "teste.ps1"
    teste.write_text(funcoes + f"""
"$(EhInstalacao '{projeto}' '{projeto}\\Estante\\desinstalar.ps1') $(EhInstalacao '{instalada}' '{instalada}\\app\\desinstalar.ps1')"
ApagarPrograma '{instalada}'
""", "utf-8-sig")
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(teste)], capture_output=True, text=True)
    check(r.stdout.strip() == "False True", f"a pasta do projeto é recusada e a instalada é aceita {r.stdout}{r.stderr}")
    check(not instalada.exists() and (T / "inst" / "vizinho.txt").exists() and (projeto / "Nova" / "proposta.md").exists(),
          "desinstalar tira só a pasta da Estante")

print("Na tela")
from playwright.sync_api import sync_playwright  # noqa: E402
OUT = S / "telas"
OUT.mkdir(exist_ok=True)
os.rename(exe.parent, T / "Jogos" / "Vale longe")
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1320, "height": 860})
    erros = []
    pg.on("pageerror", lambda e: erros.append(str(e)))
    pg.goto(f"http://127.0.0.1:{srv.server_port}/")
    pg.wait_for_selector(".toast:has-text('continua na estante')")
    check(pg.locator(".card:has-text('Vale') .badge.miss").count() == 1, "o jogo fora do lugar aparece com a marca que já existia")
    pg.click(".card:has-text('Vale') .meta")
    pg.wait_for_selector("#drawer.show >> text=continuam guardados")
    pg.screenshot(path=str(OUT / "socorro1_jogo_fora.png"))
    boa = app.LIB.read_bytes()
    copias.guardar("manual")
    app.LIB.write_bytes(b"")
    pg.reload()
    pg.wait_for_selector("#modal >> text=Um arquivo de dados está estragado")
    pg.wait_for_timeout(300)
    pg.screenshot(path=str(OUT / "socorro2_estragado.png"))
    pg.click("#modal >> text=Voltar a cópia")
    pg.wait_for_selector(".card:has-text('Vale')")
    check(json.loads(app.LIB.read_text("utf-8")) == json.loads(boa) and not pg.locator("#modalWrap.show").count(), "o aviso aparece e a cópia volta com um clique")
    check(not erros, f"nenhum erro na página {erros}")
    b.close()
srv.shutdown()

check(not sem_janelas.PARA_FORA, "nada tentou sair para a internet")
print(f"\nTudo certo: {ok} verificações.")

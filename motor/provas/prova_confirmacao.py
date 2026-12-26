"""O motor de verdade, com a extensão da Komga sem mudança, na frente de um site que pede a confirmação da pessoa. Tudo neste computador; o motor roda fora da caixa, que tem as provas dela."""
import base64, http.server, json, os, pathlib, subprocess, sys, tempfile, threading, time
R = pathlib.Path(__file__).parents[1]; J = next(p for p in (R, R.parent / "Motor") if (p / "ferramentas/java").exists()) / "ferramentas"
sys.path.insert(0, os.environ.get("ESTANTE3_CODIGO") or str(R.parent / "Estante3")); sys.dont_write_bytecode = True
from estante3.leitura import motor as M
vistos, modo = [], ""
BARREIRAS = {"aws": (202, {"x-amzn-waf-action": "challenge"}, b"", "verificacao"), "bunny": (403, {}, b"<title>Establishing a secure connection ...</title>", "verificacao"), "sucuri": (503, {}, b"<script>sucuri_cloudproxy_js=''</script>", "verificacao"),
             "bloqueio": (403, {}, b"<title>Attention Required! | Cloudflare</title>", "bloqueou"), "negado": (503, {}, b"<title>Access Denied</title>", "bloqueou"), "comum": (403, {}, b"<title>403 Forbidden</title>", "http")}
class Site(http.server.BaseHTTPRequestHandler):
    def do_POST(s): s.rfile.read(int(s.headers["Content-Length"] or 0)); s.do_GET()
    def do_GET(s):
        if modo:  # outra barreira, ou uma recusa que ninguém confirma
            cod, extra, b = BARREIRAS[modo][:3]; s.send_response(cod); s.send_header("Content-Type", "text/html"); s.send_header("Content-Length", str(len(b)))
            for k, v in extra.items(): s.send_header(k, v)
            s.end_headers(); return s.wfile.write(b)
        ua, ck = s.headers["User-Agent"] or "", s.headers["Cookie"] or ""; vistos.append((s.path, ua, ck)); ok = "cf_clearance=sim" in ck and ua == NOME
        b = json.dumps({"content": [], "last": True, "first": True, "empty": True, "number": 0, "numberOfElements": 0, "size": 20, "totalElements": 0, "totalPages": 0}).encode() if ok else b"<h1>confirme</h1>"
        s.send_response(200 if ok else 403); s.send_header("Content-Type", "application/json" if ok else "text/html"); s.send_header("Content-Length", str(len(b)))
        if not ok: s.send_header("cf-mitigated", "challenge")
        s.end_headers(); s.wfile.write(b)
    def log_message(s, *a): pass
NOME = "Mozilla/5.0 (prova) Estante/3"; srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site); srv.daemon_threads = True; threading.Thread(target=srv.serve_forever, daemon=True).start()
U, t = f"http://127.0.0.1:{srv.server_port}", pathlib.Path(tempfile.mkdtemp(prefix="estante-conf-"))
class Solto:
    def __init__(s):
        s.p = subprocess.Popen([J / "java/bin/java.exe", "-Xmx256m", "-Dfile.encoding=UTF-8", f"-Djava.io.tmpdir={t}", "-cp", f"{R / 'dist/motor'}{os.sep}*", "estante.MotorKt", str(t)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        s.entrada, s.saida, s.erros = s.p.stdin, s.p.stdout, s.p.stderr
    def matar(s): s.p.kill()
p = M.Processo(Solto, [f"127.0.0.1:{srv.server_port}"]); arq = str(J / "extensoes/all.komga.jar"); ruim = 0
def check(c, d):
    global ruim; ruim += not c; print("  ok -" if c else "  FALHOU -", d)
def tenta(faz, **k):
    try: return p.pedir(faz, k, 25)
    except M.Falha as f: return f
v = p.pedir("verificar", {"arquivo": arq}); fs = p.pedir("carregar", {"arquivo": arq, "chave": v["chaves"][0]}); f = fs[0]["id"]
for c in p.pedir("campos", {"fonte": f}):
    if "ddress" in c["chave"] or "ddress" in (c["titulo"] or ""): p.pedir("preencher", {"fonte": f, "chave": c["chave"], "valor": U})
p.pedir("descarregar", {"pacote": v["pacote"]}); prefs = json.loads(json.dumps({}))
r = tenta("carregar", arquivo=arq, chave=v["chaves"][0]); r = tenta("populares", fonte=f, pagina=1)
check(isinstance(r, M.Falha) and r.codigo == "verificacao" and r.detalhe.startswith(U + "/"), f"o motor reconhece o pedido e diz onde foi: {getattr(r, 'detalhe', r)}")
antes = len(vistos); passe = {"nome": "cf_clearance", "valor": "sim", "dominio": "127.0.0.1", "caminho": "/", "ate": time.time() + 600}
p.pedir("confirmado", {"pacote": v["pacote"], "nome": NOME, "passes": [passe, {"nome": "x", "valor": "ruim\n", "dominio": "a b", "caminho": "/", "ate": 1}]})
r = tenta("populares", fonte=f, pagina=1); check(isinstance(r, dict), f"com a confirmação da pessoa, a mesma extensão recebe a resposta: {r}")
check(all(x[1] == NOME for x in vistos[antes:]), "com o mesmo nome da janela, que diz ser a Estante")
p.pedir("confirmado", {"pacote": v["pacote"], "nome": "", "passes": []}); r = tenta("populares", fonte=f, pagina=2)
check(isinstance(r, M.Falha) and r.codigo == "verificacao" and "cf_clearance" not in vistos[-1][2] and vistos[-1][1] != NOME, "retirada a confirmação, o motor para de mandar e volta ao nome que a extensão usa")
p.pedir("confirmado", {"pacote": v["pacote"], "nome": NOME, "passes": [], "hosts": ["127.0.0.1"]}); tenta("populares", fonte=f, pagina=3); check(vistos[-1][1] == NOME, "num site com uma confirmação só dele, o nome também é o da janela")
p.pedir("confirmado", {"pacote": v["pacote"], "nome": "", "passes": []})
for modo, x in BARREIRAS.items():
    r = tenta("populares", fonte=f, pagina=1); check(isinstance(r, M.Falha) and r.codigo == x[3], f"{modo}: {getattr(r, 'codigo', r)}")
    if modo == "comum": check([y["codigo"] for y in r.prova["passos"] if "codigo" in y][-1] == 403 and any(y.get("titulo") == "403 Forbidden" for y in r.prova["passos"]) and "cf_clearance" not in json.dumps(r.prova), f"a prova diz o que o site respondeu, sem cookies {r.prova['passos']}")
p.matar(); print("Tudo certo" if not ruim else "FALHOU"); sys.exit(bool(ruim))

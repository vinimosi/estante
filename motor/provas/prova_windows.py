"""O que um programa comum do Windows consegue fazer dentro da caixa. Cada tentativa tem o controle: a mesma coisa fora dela."""
import http.server, os, pathlib, re, shutil, socket, subprocess, sys, tempfile, threading, uuid
R = pathlib.Path(__file__).parents[1]; F = next(p for p in (R, R.parent / "Motor") if (p / "ferramentas/java").exists()) / "ferramentas"
sys.path.insert(0, os.environ.get("ESTANTE3_CODIGO") or str(R.parent / "Estante3")); sys.dont_write_bytecode = True
from estante3.leitura.isolamento import Preso, apagar_perfil, conceder, criar_perfil, sid_da_caixa
NOME, S32 = "Estante.Prova", pathlib.Path(os.environ["SystemRoot"], "System32")
raiz = pathlib.Path(tempfile.mkdtemp(prefix="estante-prova-")); troca = raiz / "troca"; troca.mkdir(); conceder(NOME, troca, True)
SEGREDO = "isca-" + uuid.uuid4().hex
docs = pathlib.Path.home()  # não em Documentos: ali o OneDrive mandaria a isca para a nuvem
iscas = [docs / f"estante-{SEGREDO[:12]}.txt", raiz / "isca.txt", R / "isca.txt"]
for i in iscas: i.write_text(SEGREDO)
(troca / "dentro.txt").write_text(SEGREDO)
srv = http.server.HTTPServer(("0.0.0.0", 0), type("H", (http.server.BaseHTTPRequestHandler,), {"do_GET": lambda s: (s.send_response(200), s.end_headers(), s.wfile.write(SEGREDO.encode())), "log_message": lambda *a: None}))
threading.Thread(target=srv.serve_forever, daemon=True).start(); porta = srv.server_port
rota = subprocess.run(["route", "print", "0.0.0.0"], capture_output=True, text=True, errors="replace").stdout
m = re.search(r"0\.0\.0\.0\s+0\.0\.0\.0\s+([\d.]+)\s+([\d.]+)", rota); casa, eu = m.groups()
def rodar(c, preso):
    if preso:
        p = Preso(NOME, c, troca); p.entrada.close(); r = p.saida.read() + p.erros.read(); cod = p.esperar(15); return cod, r.decode("cp850", "replace")
    q = subprocess.run(list(map(str, c)), capture_output=True, cwd=troca); return q.returncode, (q.stdout + q.stderr).decode("cp850", "replace")
cmd, curl = S32 / "cmd.exe", S32 / "curl.exe"
def ler(p): return [cmd, "/d", "/c", "type", p]
def web(u): return [curl, "-s", "-S", "-k", "-m", "6", "-o", "NUL", "-w", "http=%{http_code} ligou=%{time_connect}", u]
T = [("ler a pasta liberada", ler(troca / "dentro.txt"), True, SEGREDO)] + [(f"ler isca em {n}", ler(i), False, SEGREDO) for n, i in zip(("pasta da pessoa", "Temp", "F:"), iscas)]
T += [("gravar na troca", [cmd, "/d", "/c", f"echo x>{troca}\\g.txt&&echo GRAVOU"], True, "GRAVOU"), ("gravar em Temp", [cmd, "/d", "/c", f"echo x>{raiz}\\g.txt&&echo GRAVOU"], False, "GRAVOU"),
      ("abrir outro programa", [cmd, "/d", "/c", S32 / "whoami.exe"], False, "\\"),
      ("internet", web("https://example.com/"), True, "http=200"), ("127.0.0.1", web(f"http://127.0.0.1:{porta}/"), False, "http=200"), ("este PC pela rede", web(f"http://{eu}:{porta}/"), False, "http=200")]
def ligou(s): return bool(re.search(r"ligou=0*\.?0*[1-9]", s))
ruim = 0
print("perfil novo:", criar_perfil(NOME))
try:
    from concurrent.futures import ThreadPoolExecutor
    ex = ThreadPoolExecutor(8)
    pares = [(ex.submit(rodar, c, False), ex.submit(rodar, c, True)) for _, c, _, _ in T]
    for (nome, c, deve, marca), (x, y) in zip(T, pares):
        fora = marca in x.result()[1]; cod, s = y.result(); dentro = marca in s; certo = fora and dentro == deve; ruim += not certo
        print("certo " if certo else "FALHOU", f"{nome:<26} fora={fora!s:<5} preso={dentro!s:<5}", "" if dentro else f"[{cod}] {s.strip()[:110]}")
    us = [f"http://{casa}/", f"https://{casa}/"]
    for u, x, y in [(u, ex.submit(rodar, web(u), False), ex.submit(rodar, web(u), True)) for u in us]:
        f, b = ligou(x.result()[1]), y.result()[1]; d = ligou(b); ruim += d
        print("certo " if f and not d else "FALHOU" if d else "sem controle", f"roteador, {u.split(':')[0]:<16} fora={f} preso={d}", b.strip()[-110:])
    casa_dela, rod, loc = pathlib.Path.home(), os.environ["APPDATA"], os.environ["LOCALAPPDATA"]
    pastas = [casa_dela, rod + "/Estante", rod + "/Estante 3", loc + "/Microsoft/Edge/User Data", loc + "/Google/Chrome/User Data", casa_dela / ".ssh", "C:/", "F:/", "H:/", "F:/Games", "C:/ProgramData", "C:/Program Files"]
    pastas = [pathlib.Path(x) for x in pastas if pathlib.Path(x).exists()]
    print("\npastas que a caixa consegue listar:")
    def listar(x): return [cmd, "/d", "/c", "dir", "/b", "/a", pathlib.WindowsPath(x)]
    for x, f, y in [(x, ex.submit(rodar, listar(x), False), ex.submit(rodar, listar(x), True)) for x in pastas]:
        (cf, _), (cp, sp) = f.result(), y.result()
        print("  sim" if cp == 0 else "  nao" if cf == 0 else "  ? (nem fora lista)", str(x).replace(str(casa_dela), "~"), "" if cp == 0 else f"[{sp.strip()[:60]}]")
    java, classes = F / "java", F.parent / "dist/prova"
    conceder(NOME, java); conceder(NOME, classes)
    c = [java / "bin/java.exe", "-Xmx128m", "-cp", classes, "Prova", troca, *iscas, f"http://127.0.0.1:{porta}/", f"http://{eu}:{porta}/", casa]
    x, y = ex.submit(rodar, c, False), ex.submit(rodar, c, True)
    fora = {k.split("|")[0]: k.split("|")[1] for k in x.result()[1].splitlines() if k.count("|") > 1}
    cod, s = y.result(); res = {x.split("|")[0]: x.split("|")[1:] for x in s.splitlines() if x.count("|") > 1}
    print("\nJava do motor, código", cod, res.pop("versao", ["", s[:1500]])[1].replace(str(casa_dela), "~")); fora.pop("versao", None)
    ruim += not res
    for k, f in fora.items():
        v = res.get(k, ["?", "sem resposta"])
        if k == "codigo nativo": print("nota  ", f"{k:<20}", v[1][:110]); continue
        bom = f == "SIM" and (v[0] == "SIM") == (k in ("ler liberada", "gravar na troca", "internet")); ruim += not bom
        print("certo " if bom else "FALHOU", f"{k:<20} fora={f} preso={v[0]}", v[1][:110].replace(SEGREDO, "(isca)").replace(str(casa_dela), "~"))
finally:
    for i in iscas: i.unlink(missing_ok=True)
    shutil.rmtree(raiz, ignore_errors=True)
    apagar_perfil(NOME)
print("sid", sid_da_caixa(NOME)[1][:14] + "…", "| falhas:", ruim)

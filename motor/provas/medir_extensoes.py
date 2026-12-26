"""Carrega as extensões sorteadas no motor de verdade, preso, e mede. Com --rede, faz um pedido só a cada fonte."""
import base64, json, os, pathlib, sys, tempfile, time, shutil, ctypes, hashlib
from concurrent.futures import ThreadPoolExecutor
R = pathlib.Path(__file__).parents[1]; sys.path.insert(0, str(R.parent / "Estante3")); sys.dont_write_bytecode = True
from estante3.leitura.motor import Caixa, Falha, Processo
from estante3.leitura.servico import pasta_motor
D = pathlib.Path(tempfile.mkdtemp(prefix="estante-medir-")); cx = Caixa(*pasta_motor(), D); (D / "pacotes").mkdir()
L = json.load(open(R / "ferramentas/extensoes/sorteadas.json", encoding="utf-8")); CH = "9add655a78e96c4ec7a53ef89dccb557cb5d767489fac5e785d671a5a75d4da2"
cx.preparar(); log = open(D / "log.txt", "w", encoding="utf-8")
t = time.time(); p = Processo(lambda: cx.abrir("comum"), registro=lambda *a: print(*a, file=log, flush=True)); print(f"motor abriu em {time.time()-t:.2f} s; pico {p.p.pico()/1e6:.0f} MB")
boas, fontes = 0, {}
for i, e in enumerate(L):
    n = e["packageName"].split("extension.")[1]; a = D / "pacotes" / (n + ".jar"); shutil.copyfile(R / "ferramentas/extensoes" / (n + ".jar"), a); t = time.time()
    try:
        v = p.pedir("verificar", {"arquivo": str(a)}); fs = p.pedir("carregar", {"arquivo": str(a), "chave": CH})
        certo = {f["id"] for f in fs} == {s["id"] for s in e["sources"]} and v["pacote"] == e["packageName"] and str(v["codigo"]) == e["versionCode"]; boas += certo and i > 0
        fontes[n] = (fs[0], v["faltam"]); print("ok  " if certo else "DIFERE", f"{n:<26} {time.time()-t:.2f} s, {len(fs)} fonte(s)", *v["faltam"])
    except Falha as f: print("FALHOU", n, f.codigo, f.detalhe[:200])
    if i == 5: m = p.pedir("medir"); print(f"   com {i+1} extensões: pico do processo {p.p.pico()/1e6:.0f} MB, Java usando {m['usada']/1e6:.0f} MB")
m = p.pedir("medir"); print(f"carregaram {boas} de {len(L)-1}, mais a Komga; pico {p.p.pico()/1e6:.0f} MB; Java usando {m['usada']/1e6:.0f} MB")
if "--rede" in sys.argv:
    def um(x):
        n, (f, falta) = x
        if n == "all.komga": return
        try: r = p.pedir("populares", {"fonte": f["id"]}, 25); o = r["obras"]; return f"ok    {n:<26} {len(o)} obras" + (", com título e capa" if o and o[0]["titulo"] and o[0]["capa"] else "")
        except Falha as e: return f"{e.codigo:<13} {n:<26} {e.detalhe[:110]} {falta or ''}"
    with ThreadPoolExecutor(6) as ex: print(*[x for x in ex.map(um, list(fontes.items())[:int(os.environ.get('SO', 99))]) if x], sep="\n")
    print(f"pico no fim {p.p.pico()/1e6:.0f} MB")
time.sleep(0 if p.vivo else 3)
q = cx.troca('comum') / 'tmp/java.log'
if q.exists(): shutil.copyfile(q, R / 'dist/queda.txt'); print('QUEDA do Java guardada em dist/queda.txt')
p.matar(); log.close(); s = open(D / "log.txt", encoding="utf-8").read(); print("registro:", len(s.splitlines()), "linhas"); print(*[x for x in s.splitlines() if "[extensoes] \t" not in x][:int(os.environ.get("CAB", 0))], sep="\n"); print(s[:int(os.environ.get("LOG", 0))])
time.sleep(.5); shutil.rmtree(D, ignore_errors=True)

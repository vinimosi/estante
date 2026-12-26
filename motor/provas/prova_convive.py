"""O motor novo com uma Estante que não conhece as páginas (a 3.0.2) e com a nova: nunca falar o que a outra não entende, soltar o arquivo da extensão e aguentar resposta estragada.
Roda com o código que ESTANTE3_CODIGO disser; com o de antes, confere que ele continua de pé e que o motivo sai certo."""
import os, pathlib, shutil, sys, time
R = pathlib.Path(__file__).parents[1]
CODIGO = pathlib.Path(os.environ.get("ESTANTE3_CODIGO") or R.parent / "Estante3"); sys.path.insert(0, str(CODIGO)); sys.dont_write_bytecode = True; sys.stdout.reconfigure(encoding="utf-8")
from falsa import F, P, jar, t
from estante3.leitura import motor as M, servico as S
from estante3.nucleo.avisos import Avisos
ruim = n = 0
def check(c, d):
    global ruim, n; n += 1; ruim += not c; print("  ok -" if c else "  FALHOU -", d)
NOVA = "sem_navegador" in M.FRASES
S.pasta_motor = lambda: (F / "java", R / "dist/motor")
F1 = S.Fontes(t / "dados", Avisos()); onde = t / "dados/extensoes/pacotes"; onde.mkdir(parents=True, exist_ok=True); x = onde / "x.jar"; shutil.copyfile(jar, x)
def ligar(escopo, lado=None): return M.Processo(lambda: F1._abrir(escopo), [f"127.0.0.1:{P}"], registro=lambda *a: None, **({"troca": F1.troca(escopo), "lado": lado} if lado else {}))
def faz(p, o, prazo=20):
    t0 = time.time()
    try: r = p.pedir("paginas", {"fonte": fid, "capitulo": {"url": o, "nome": o}}, prazo)[0]["url"]
    except M.Falha as f: r = f"{f.codigo} ({f.detalhe})"
    return r, time.time() - t0
def carregar(p): return p.pedir("carregar", {"arquivo": str(x), "chave": chave, "preferencias": {}})[0]["id"]
p = ligar("prova-chave"); chave = p.pedir("verificar", {"arquivo": str(x)})["chaves"][0]; p.matar()
print("A conferência antes de instalar"); d, fs = F1._provar(x, chave); fid = fs[0]["id"]; check(fs[0]["nome"] == "Prova das páginas", "a extensão entra")
print("Uma Estante que conhece as páginas, sem página nenhuma" if NOVA else "Uma Estante que não conhece as páginas"); p = ligar("antes"); fid = carregar(p)
r, _ = faz(p, "entra"); check("dosite=1" in r, f"o cookie do site vale no pedido seguinte: {r}")
for o, oque in (("js", "abrir uma página"), ("quickjs", "executar um script"), ("webp", "abrir uma imagem WebP"), ("pdf", "abrir um PDF"), ("setpixels", "montar ponto por ponto")):
    r, s = faz(p, o); check(p.vivo and (NOVA or s < 5 and r.startswith("incompativel")), f"{oque}: {r} em {s:.1f} s, e o motor continua de pé")
r, _ = faz(p, "png"); check(r.startswith("120x160"), f"o que o motor desenha sozinho continua: {r}"); r, _ = faz(p, "entra"); check(p.vivo and "dosite=1" in r, "depois de tudo, ele ainda responde")
r, _ = faz(p, "barrado"); check(r.startswith("bloqueou (") if NOVA else r.startswith("http ("), f"o site não deixa entrar: {r}")
print("Trocar a extensão com o motor ligado"); p.pedir("descarregar", {"pacote": "prova.paginas"})
try: x.unlink(); foi = True
except OSError as e: foi = False; print("   ", e)
check(foi, "solta, o arquivo dela pode ser apagado"); shutil.copyfile(jar, x)
if p.vivo: fid = carregar(p); r, _ = faz(p, "entra"); check("dosite=1" in r, f"e ela entra de novo: {r}")
p.matar()
if NOVA:
    print("Resposta estragada")
    class Torto:
        """Diz que o resultado está num arquivo que não existe."""
        sessao = type("S", (), {"lista": staticmethod(lambda: [])})
        def __init__(s, falar, deixar, recolher): s.falar = falar
        def chegou(s, m):
            if m.get("faz") == "executar": s.falar({"pagina": m["pagina"], "chegou": "valor", "n": m["n"], "certo": True, "arquivo": "sumiu"})
        def morreu(s): pass
        navegador = staticmethod(lambda: ("Prova/1.0", "1"))
    p = ligar("torto", Torto); fid = carregar(p); r, s = faz(p, "quickjs", 10); check(s < 5 and p.vivo, f"o pedido falha logo: {r} em {s:.1f} s")
    r, s = faz(p, "entra", 5); check("dosite=1" in r, f"e o motor continua ouvindo: {r}")
    sobra = F1.troca("torto") / "tarde"; sobra.write_bytes(b"x"); p._mandar({"imagem": 999, "arquivo": "tarde", "largura": 1, "altura": 1}); faz(p, "entra", 5); check(not sobra.exists(), "imagem que chega tarde não fica no disco"); p.matar()
getattr(F1, "fechar", lambda: [y.matar() for y in F1.motores._ps.values()])(); time.sleep(.3); shutil.rmtree(t, ignore_errors=True); print(f"Tudo certo: {n} verificações." if not ruim else f"FALHOU: {ruim} de {n}"); sys.stdout.flush(); os._exit(bool(ruim))

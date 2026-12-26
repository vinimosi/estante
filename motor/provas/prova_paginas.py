"""O motor de verdade (dentro da caixa do Windows), o navegador de verdade e uma extensão que usa cada parte do Android. O site é de mentira, neste computador."""
import io, os, pathlib, shutil, sys, time
R = pathlib.Path(__file__).parents[1]
CODIGO = pathlib.Path(os.environ.get("ESTANTE3_CODIGO") or R.parent / "Estante3"); sys.path.insert(0, str(CODIGO)); sys.dont_write_bytecode = True; sys.stdout.reconfigure(encoding="utf-8")
from falsa import ARQ, F, P, VIU, jar, t
from estante3.leitura import motor as M, servico as S
from estante3.leitura.pagina import ponte, porteiro as PO
from estante3.leitura.pagina.edge import Edge
from estante3.nucleo.avisos import Avisos
ruim = n = 0
def check(c, d):
    global ruim, n; n += 1; ruim += not c; print("  ok -" if c else "  FALHOU -", d)
# o motor montado aqui, com o Java de ferramentas/, como fica no programa instalado
S.pasta_motor = lambda: (F / "java", R / "dist/motor")
nomes = lambda host, porta: ["127.0.0.1"] if (host, porta) == ("127.0.0.1", P) else PO.resolver(host, porta)
Pag = ponte.Paginas; ponte.Paginas = lambda pasta, ses: Pag(pasta, ses, lambda p: Edge(p, nomes))
dados = t / "dados"
def nova(): return S.Fontes(dados, Avisos())
F1 = nova(); onde = dados / "extensoes/pacotes"; onde.mkdir(parents=True, exist_ok=True); shutil.copyfile(jar, onde / "x.jar")
chave = None
try: F1._provar(onde / "x.jar", "nenhuma")
except M.Falha as f: check(f.codigo == "recusado", "chave errada: a extensão nem roda")
p = M.Processo(lambda: F1._abrir("prova-chave")); chave = p.pedir("verificar", {"arquivo": str(onde / "x.jar")})["chaves"][0]; p.matar()
info, fs = F1._provar(onde / "x.jar", chave); fid = fs[0]["id"]
F1.rep.e["extensoes"]["prova.paginas"] = {"arquivo": "x.jar", "chave": chave, "fontes": fs, "nome": "Prova", "versao": "1.6.1", "codigo": 1, "locais": [f"127.0.0.1:{P}"], "faltam": info["faltam"]}
F1.rep._guardar()
def faz(o, F=None, prazo=30):
    try: return (F or F1).pedir(fid, "paginas", {"capitulo": {"url": o, "nome": o}}, prazo)[0]["url"]
    except M.Falha as f: return f
def cod(x): return getattr(x, "codigo", x)
print("WebView"); x = faz("js"); check(x == '"título Prova/1.0 2,4,6"', f"abre a página, roda o JavaScript e devolve o valor, com o nome que a extensão deu: {x!r} {getattr(x, 'detalhe', '')}")
x = faz("ponte"); check(x == "oi da página", f"a página fala com a extensão: {x}")
x = faz("intercepta"); check(x == '"da extensao"', f"a extensão responde no lugar do site: {x}")
x = faz("referer"); check(x == '"http://de.exemplo/caminho"', f"o Referer que ela pediu chega ao site: {x}")
x = faz("principal"); check(x == "truefalse", f"a linha principal existe e é uma só: {x}")
print("Cookies e sessão"); x = faz("biscoitos"); check(isinstance(x, str) and x.count("dosite=1") == 3 and x.count("dapagina=2") == 2, f"pedido e página usam os mesmos, nos dois sentidos: {x}")
x = faz("guarda"); check(x == '"valor"', f"armazenamento local: {x}"); check(faz("guardado") == '"valor"', "continua na página seguinte")
F1.fechar(); cofre = b"".join(a.read_bytes() for a in (dados / "extensoes/sessoes").glob("*")); check(cofre and b"dosite" not in cofre and b"valor" not in cofre, "no disco, só protegido")
F1 = nova(); x = faz("quem"); check(isinstance(x, str) and "dosite=1" in x, f"depois de fechar tudo, a sessão volta: {x}")
x = faz("guardado"); check(x == '"valor"', f"e o armazenamento também: {x}")
print("Desenho"); x = faz("desenho"); check(isinstance(x, str) and x.startswith("#ff0000ff #ffff0000 linhas=") and x.endswith("letras=true") and "linhas=1 " not in x, f"cores, formas e texto em linhas: {x}")
for f in ("png", "webp", "avif"):
    if f"/i.{f}" in ARQ: x = faz(f); check(isinstance(x, str) and x.startswith("120x160 120x160 #ff"), f"{f}: {x} {getattr(x, 'detalhe', '')}")
x = faz("pdf"); check(isinstance(x, str) and x.startswith("1 ") and "#ff" in x, f"PDF: {x} {getattr(x, 'detalhe', '')}")
x = faz("quickjs"); check(x == "5 aundefinedQuickJsException", f"QuickJs: {x} {getattr(x, 'detalhe', '')}")
print("Limites"); x = faz("desafio"); check(cod(x) == "verificacao", f"página de verificação: para na hora, sem esperar a extensão desistir: {cod(x)}")
x = faz("widget"); check(cod(x) == "verificacao" and not any("turnstile" in v[0] for v in VIU), f"verificação dentro da página: não carrega, e o motivo sai certo: {cod(x)}")
x = faz("setpixels"); check(cod(x) == "recortada", f"montar ponto por ponto: recusado mesmo com o erro escondido: {cod(x)}")
x = faz("tela"); check(cod(x) == "incompativel", f"tela do Android: diz que não há: {cod(x)}"); x = faz("site"); check(cod(x) == "abrir_site", f"a extensão manda abrir o site: vira um botão: {cod(x)}")
def img(cam):
    try: return F1.imagem(fid, "", f"http://127.0.0.1:{P}{cam}")[1]
    except M.Falha as f: return f.codigo
check(img("/p.png") == "image/png", "imagem comum"); check(img("/p.png#borda") == "image/png", "cortar a borda pode")
check(img("/p.png#recorta") == "recortada", "página em pedaços: não remonta, mesmo com o erro escondido"); check(img("/c.bin#decifra") == "cifrada", "imagem cifrada: não entrega")
print("Registro"); fora, sys.stdout = sys.stdout, io.StringIO(); faz("registro"); time.sleep(.5); reg, sys.stdout = sys.stdout.getvalue(), fora
check("ERRO-DA-EXTENSAO" in reg and "SEGREDO" not in reg, "o erro da extensão aparece; o que o site escreve no console dele, não"); check("dosite" not in reg, "nem cookies")
print("Prazo"); pids = lambda: [x.p.pid for x in F1.motores._ps.values()]; antes = pids(); t0 = time.time(); x = faz("teimosa", prazo=2); levou = time.time() - t0
check(cod(x) == "prazo" and levou < 4, f"uma extensão demorada: a resposta vem no prazo ({levou:.1f} s)"); time.sleep(1); q = sum("devagar" in v[0] for v in VIU); time.sleep(1.5)
check(q == sum("devagar" in v[0] for v in VIU) < 10, f"e ela para de pedir ao site ({q} pedidos)"); check(faz("quem") and pids() == antes, "o motor continua o mesmo, com as outras extensões dentro")
x = faz("laco", prazo=1); check(cod(x) == "prazo", "presa num laço: a resposta também vem"); t0 = time.time()
while time.time() - t0 < 32 and any(p.vivo for p in F1.motores._ps.values()): time.sleep(.2)
check(20 < time.time() - t0 < 31 and faz("quem"), f"se não larga em 25 s, o motor fecha ({time.time() - t0:.0f} s) e outro abre")
print("Isolamento"); check(F1.motores.escopo("prova.paginas") == "prova.paginas" and not F1.sessoes.tem("comum"), "com endereço da casa, a sessão é só dela")
pico = max(x.p.pico() for x in F1.motores._ps.values()) / 1e6; check(pico < 500, f"memória do motor: {pico:.0f} MB")
x = F1.pedir(fid, "endereco"); check(x == f"http://127.0.0.1:{P}", "a extensão diz qual é o site dela")
F1.tirar("prova.paginas"); check(not list((dados / "extensoes/sessoes").glob("*")) or not F1.sessoes.tem("prova.paginas"), "tirar a extensão apaga a sessão dela")
F1.fechar(); time.sleep(.3); shutil.rmtree(t, ignore_errors=True); print(f"Tudo certo: {n} verificações." if not ruim else f"FALHOU: {ruim} de {n}"); sys.stdout.flush(); os._exit(bool(ruim))

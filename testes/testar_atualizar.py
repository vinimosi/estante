"""Versão nova e motor: um GitHub de mentira, uma instalação de mentira numa pasta temporária, e a troca de verdade pelo PowerShell do Windows."""
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile

from apoio import PROGRAMA, RAIZ, check, esperar, fim, montar_antiga
from estante3.nucleo import assinatura as S
from estante3.nucleo import atualizar as A
from estante3.nucleo import conversao
from estante3.servidor import criar


def zipe(d):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for k, v in d.items():
            z.writestr(k, v)
    return b.getvalue()


sha = lambda b: hashlib.sha256(b).hexdigest()
motor = lambda v: zipe({"motor/VERSAO.txt": v, "motor/java/bin/java.exe": "java " + v, "motor/motor/motor.jar": "jar"})
info = lambda v, b: json.dumps({"versao": v, "url": "https://github.com/motor.zip", "sha256": sha(b), "bytes": len(b)})
M1, M2 = motor("m1"), motor("m2")
versao = lambda m, extra={}: zipe({"app/Estante3.pyw": "# nova", "app/VERSAO.txt": "99.0.0", "app/motor.json": m, "python/pythonw.exe": "py novo", **extra})
REDE, CAIU, pedidos = {}, [False], []


def rede(url, prazo=30):
    pedidos.append(url)
    if CAIU[0]:
        raise OSError("sem internet")
    return io.BytesIO(REDE[url])


A_abrir, A.abrir = A.abrir, rede
A_CHAVE, (MINHA, A.CHAVE) = A.CHAVE, S.criar()


def publica(tag, z, digest=None, assina=lambda *a: S.assinar(MINHA, *a)):
    REDE["https://github.com/nova.zip"] = z
    digest = digest if digest is not None else "sha256:" + sha(z)
    a = assina(tag[1:], digest.removeprefix("sha256:"), len(z))
    REDE["https://github.com/nova.assinatura"] = (a or "").encode() + b"\n"
    REDE[f"https://api.github.com/repos/{A.REPOSITORIO}/releases/latest"] = json.dumps({"tag_name": tag, "body": "Notas <b>", "assets": [
        {"name": "Instalar-Estante-3.exe", "browser_download_url": "https://x/i.exe"}, {"name": f"Estante-Motor-{tag}.zip", "browser_download_url": "https://x/m.zip"},
        {"name": f"Estante-{tag[1:]}.zip", "browser_download_url": "https://github.com/nova.zip", "size": len(z), "digest": digest}] + (
        [{"name": f"Estante-{tag[1:]}.zip.assinatura", "browser_download_url": "https://github.com/nova.assinatura"}] if a else [])}).encode()


velha, nova = montar_antiga(series=5), RAIZ / "nova"
conversao.trazer(velha, nova)
app = criar(nova, velha)
est, cl = app.estante, app.test_client()
B = "http://127.0.0.1:8766"
manda = lambda c: cl.post("/api/atualizacao" + c, headers={"X-Estante": "1"}, base_url=B)
ve = lambda: cl.get("/api/atualizacao", base_url=B).json
at = est.atualizacao
parou = lambda: esperar(lambda: not at.agora)

print("Saber da versão nova")
check(A.tupla("v3.0.10") > A.tupla("3.0.9") > A.tupla("3.0.0") > A.tupla("3.0.0-etapa5") > A.tupla("2.2.3"), "3.0.10 vem depois da 3.0.9, e a de ensaio vem antes da pronta")
publica("v99.0.0", versao(info("m1", M1)))
r = manda("/ver").json
check(r["nova"]["versao"] == "99.0.0" and "url" not in r["nova"], "achou a versão nova, pelo zip certo")
publica("v2.2.3", versao(info("m1", M1)))
check(manda("/ver").json["nova"] is None, "a Estante 2 publicada no mesmo lugar não conta como nova")
publica("v99.0.0", versao(info("m1", M1)))
manda("/ver")
CAIU[0] = True
check(manda("/ver").status_code == 409 and ve()["nova"]["versao"] == "99.0.0", "sem internet, diz isso e não esquece o que já sabia")
CAIU[0] = False
check(manda("").status_code == 409 and manda("/motor").status_code == 409, "pela pasta do código, não troca nada")
try:
    A_abrir("http://github.com/x")
    check(False, "só https")
except A.NaoDeu:
    check(True, "endereço sem https é recusado")

print("Uma instalação de mentira")
L = RAIZ / "Programas é" / "Estante 3"
for p, t in {"app/Estante3.pyw": "# velha", "app/VERSAO.txt": "3.0.0", "app/motor.json": info("m1", M1), "python/pythonw.exe": "py velho", "motor/VERSAO.txt": "m1", "motor/java/bin/java.exe": "java m1", "motor/motor/motor.jar": "jar"}.items():
    (L / p).parent.mkdir(parents=True, exist_ok=True)
    (L / p).write_text(t)
A.APP, A.LUGAR, at.lugar = L / "app", L, L
check(A.instalada() and ve()["instalada"], "ela se reconhece instalada")
fechou, trocas = [], []
at.sair = lambda: fechou.append(1)
troca, at.abrir_troca = at.abrir_troca, lambda **k: trocas.append(1)
est.jogos.sessoes.ids = lambda: {"j001"}
check(manda("").status_code == 409, "com um jogo aberto, pede para fechar antes")
est.jogos.sessoes.ids = lambda: set()
est.trazendo = {"etapa": "x"}
check(manda("").status_code == 409, "trazendo os dados, também espera")
est.trazendo = None


def tenta(z, digest=None, motor_=None, **k):
    """Publica, manda atualizar e devolve o erro (ou None)."""
    publica("v99.0.0", z, digest, **k)
    if motor_:
        REDE["https://github.com/motor.zip"] = motor_
    manda("/ver")
    trocas.clear()
    assert manda("").status_code == 202
    parou()
    return at.erro


print("Só vale assinada")
n = len(pedidos)
check("não veio assinada" in tenta(versao(info("m1", M1)), assina=lambda *a: None) and not trocas, "alguém entrou na conta do GitHub e publicou sem assinar: não troca")
check("assinatura" in tenta(versao(info("m1", M1)), assina=lambda *a: S.assinar(S.criar()[0], *a)) and not trocas, "assinada com outra chave: não troca")
check("assinatura" in tenta(versao(info("m1", M1)), assina=lambda v, *a: S.assinar(MINHA, "3.0.0", *a)) and not trocas, "um arquivo antigo, assinado, publicado como se fosse novo: não troca")
check("assinatura" in tenta(versao(info("m1", M1)), assina=lambda v, h, n: S.assinar(MINHA, v, "0" * 64, n)) and not trocas, "a assinatura de outro arquivo: não troca")
check("assinatura" in tenta(versao(info("m1", M1)), assina=lambda *a: "<html>") and not trocas and "https://github.com/nova.zip" not in pedidos[n:], "assinatura que não é assinatura: não troca. E em nenhum destes casos o arquivo chega a ser baixado")
sys.path.insert(0, str(PROGRAMA / "empacotar"))
import assinar  # noqa: E402

assinar.CHAVE = A_CHAVE
if assinar.ARQ.exists():
    z = RAIZ / "x.zip"
    z.write_bytes(b"oi")
    check(len(assinar.assinar(z, "3.0.0", sha(b"oi")).read_text().strip()) == 128, "a chave guardada neste computador é a que o programa espera")

print("Baixar e conferir")
check(tenta(versao(info("m1", M1)), "sha256:" + "0" * 64) and not trocas, "arquivo diferente do publicado: não troca")
check("impressão digital" in tenta(versao(info("m1", M1)), "") and not trocas, "publicação sem impressão digital: não troca")
for ruim in ("../fora.txt", "app/../../fora.txt", "C:/fora.txt", "motor/x.txt", "app\\..\\..\\fora.txt"):
    check(tenta(versao(info("m1", M1), {ruim: "x"})) and not trocas and not list(L.parent.glob("fora.txt")), f"{ruim}: fora do lugar, não troca")
check(tenta(zipe({"app/x": "1"})) and not trocas, "versão incompleta: não troca")
n = len(pedidos)
check(tenta(versao(info("m1", M1))) is None and trocas and fechou and "https://github.com/motor.zip" not in pedidos[n:], "certa: prepara, troca e fecha, sem baixar de novo o motor que não mudou")
check(tenta(versao(info("m2", M2)), motor_=M2 + b"x") and not trocas, "motor diferente do que a versão espera: não troca nada")
check(tenta(versao(info("m2", M2)), motor_=M2) is None and (L / "nova/motor/VERSAO.txt").read_text() == "m2", "motor novo vem junto quando mudou")

print("Trocar de verdade")


def troca_ja(quebra=False):
    """A troca acontece quando este outro processo, que faz o papel da Estante, fecha."""
    cod = ("import sys, os; sys.path.insert(0, sys.argv[1]); from estante3.nucleo import atualizar as A; from types import SimpleNamespace as N;"
           "a = A.Atualizacao(N(dados=None), sys.argv[2]); a.abrir_troca(sem_abrir=True); os._exit(0)")
    preso = open(L / "motor/motor/motor.jar") if quebra else None
    subprocess.run([sys.executable, "-c", cod, str(PROGRAMA), str(L)], check=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    ok = esperar(lambda: not (L / "atualizar.comecou").exists(), 45)
    if preso:
        preso.close()
    return ok


check(troca_ja(), "o PowerShell fez a troca depois que o programa fechou")
le = lambda p: (L / p).read_text()
check(le("app/Estante3.pyw") == "# nova" and le("python/pythonw.exe") == "py novo" and le("motor/VERSAO.txt") == "m2", "programa, Python e motor são os novos")
check(le("app-anterior/Estante3.pyw") == "# velha" and le("motor-anterior/VERSAO.txt") == "m1" and not (L / "nova").exists(), "os de antes ficaram ao lado")
at.preparar({"url": "https://github.com/nova.zip", "versao": "99.0.0", "assinatura": "https://github.com/nova.assinatura", "sha256": sha(REDE["https://github.com/nova.zip"]), "bytes": len(REDE["https://github.com/nova.zip"])}, RAIZ)
(L / "nova/motor").mkdir(exist_ok=True)
(L / "nova/motor/VERSAO.txt").write_text("m3")
(L / "nova/app/Estante3.pyw").write_text("# outra")
check(troca_ja(quebra=True) and le("app/Estante3.pyw") == "# nova" and le("motor/VERSAO.txt") == "m2" and le("python/pythonw.exe") == "py novo", "uma pasta presa por outro programa: volta tudo, nada fica pela metade")
check("Não deu para atualizar" in (L / "atualizacao.log").read_text("utf-8-sig"), "e o motivo fica anotado")

print("O motor que falta")
shutil.rmtree(L / "motor")
(L / "app/motor.json").write_text(info("m2", M2))
os.environ["ESTANTE3_MOTOR"] = str(L / "motor")
est.fontes.achar_motor()
check(est.fontes.caixa is None and ve()["motor"] == len(M2), "sem o motor, a tela oferece baixar, com o tamanho")
REDE["https://github.com/motor.zip"] = M1
manda("/motor"); parou()
check(at.erro and not (L / "motor").exists(), "o arquivo errado é recusado")
REDE["https://github.com/motor.zip"] = M2
manda("/motor"); parou()
check(not at.erro and le("motor/VERSAO.txt") == "m2" and est.fontes.caixa is not None, "o certo entra no lugar e vale na hora, sem reabrir")
shutil.rmtree(L / "motor")
n = len(pedidos)
check(tenta(versao(info("m1", M1))) is None and "https://github.com/motor.zip" not in pedidos[n:], "quem não tem o motor atualiza sem ele")

print("Desinstalar")
t = (PROGRAMA / "empacotar/desinstalar.ps1").read_text("utf-8-sig")
fun = t[t.index("function EhInstalacao"):t.index("if (-not (EhInstalacao")]
(L / "app/desinstalar.ps1").write_text(fun + "\nif (EhInstalacao $args[0] $PSCommandPath) { ApagarPrograma $args[0]; 'apagou' } else { 'não é' }", "utf-8-sig")
(L / "python/pythonw.exe").write_text("x")
(L / "da pessoa.txt").write_text("x")
sozinho = RAIZ / "solto"
sozinho.mkdir()
shutil.copy2(L / "app/desinstalar.ps1", sozinho)
ps = lambda s, b: subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(s), str(b)], capture_output=True, text=True, errors="replace", cwd=RAIZ).stdout
check("apagou" not in ps(sozinho / "desinstalar.ps1", RAIZ) and L.exists(), "fora de uma instalação, não apaga nada")
check("apagou" in ps(L / "app/desinstalar.ps1", L) and [p.name for p in L.iterdir()] == ["da pessoa.txt"], "na instalação, tira só o que a Estante pôs")

print("O dia da troca: a Estante 2 recebendo a 3")
e2 = PROGRAMA.parent / "Estante" / "atualizar.py"
z3 = PROGRAMA / "dist"
if e2.exists() and list(z3.glob("Estante-3*.zip")):
    sys.path.insert(0, str(e2.parent))
    sp = importlib.util.spec_from_file_location("atualizar2", e2)
    a2 = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(a2)
    z = next(z3.glob("Estante-3*.zip"))
    a2.INSTALACAO, a2.CTX = RAIZ / "e2", {"DATA": RAIZ / "e2dados"}
    a2._baixar = lambda url, destino, p=None: shutil.copy2(z, destino)
    p = a2.preparar({"versao": "3.0.0", "url": "x", "sha256": sha(z.read_bytes()), "tamanho": z.stat().st_size})
    check((p / "app/Estante.pyw").read_bytes() == (p / "app/Estante3.pyw").read_bytes(), "a atualização da Estante 2 aceita o arquivo da 3 e acha o que abrir")
est._fechar()
fim()

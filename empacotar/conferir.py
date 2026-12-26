"""Instala o que está em dist/ numa pasta vazia, como num computador sem Python e sem Java, e prova que tudo abre.

    python empacotar/conferir.py

O programa instalado roda com o ambiente vazio: só as pastas do próprio Windows no caminho, e pastas de dados temporárias. A Estante instalada de
verdade, os dados dela e o Java do computador não são tocados; as marcas do Java são comparadas antes e depois."""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import winreg
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from estante3 import VERSAO  # noqa: E402
PROVA = Path(tempfile.gettempdir()) / "estante3-instalação de prova"  # com acento e espaço, de propósito
DENTRO = r"""
import json, sys, os
from pathlib import Path
app = Path(sys.argv[1]); sys.path.insert(0, str(app))
import pystray, psutil, PIL.Image
from estante3.leitura import arquivos, servico
from estante3.leitura.motor import Processo
from estante3.musica import painel
from estante3.nucleo import atualizar
r = {"python": sys.executable, "prefixo": sys.prefix, "caminhos": [p for p in sys.path if p]}
java, jars = servico.pasta_motor(); r["java"] = str(java); r["paginas"] = servico.abre_paginas(jars)
f = servico.Fontes(Path(os.environ["ESTANTE3_DATA"]), None)
import time; t = time.time(); p = Processo(lambda: f._abrir("prova")); r["motor"] = p.vivo; r["levou"] = time.time() - t
r["versao_java"] = (java / "release").read_text().split('JAVA_VERSION="')[1].split('"')[0]
p.matar()
r["pdf"] = arquivos.Pdf(Path(sys.argv[2])).ler(0)[:4] in (b"\x89PNG", b"\xff\xd8\xff\xe0")
r["instalada"], r["motor_json"] = atualizar.instalada(), atualizar.motor_certo()["versao"] == atualizar.versao_do_motor(atualizar.LUGAR)
print("RESULTADO" + json.dumps(r))
"""
certo = 0


def abertos(lugar):
    """Os programas que ainda rodam de dentro de uma pasta: o Python, o Java e o que eles abriram com arquivos dali."""
    import psutil
    r = []
    for p in psutil.process_iter(["exe", "cmdline"]):
        if any(str(lugar).casefold() in str(x).casefold() for x in [p.info["exe"], *(p.info["cmdline"] or [])]) and p.pid != os.getpid():
            r.append(f"{p.pid} {p.info['exe']}")
    return r


def check(c, m):
    global certo
    print("  ok -" if c else "FALHOU:", m, flush=True)
    if not c:
        sys.exit(1)
    certo += 1


def chave(raiz, nome):
    """Tudo o que há numa chave do registro."""
    try:
        with winreg.OpenKey(raiz, nome) as k:
            n, v, _ = winreg.QueryInfoKey(k)
            return {"valores": [winreg.EnumValue(k, i) for i in range(v)], "dentro": {s: chave(raiz, f"{nome}\\{s}") for s in (winreg.EnumKey(k, i) for i in range(n))}}
    except OSError:
        return None


def do_java():
    """O que diz ao Windows e aos programas do trabalho qual Java usar."""
    L, U, C = winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER, winreg.HKEY_CLASSES_ROOT
    def valor(raiz, onde, nome):
        try:
            with winreg.OpenKey(raiz, onde) as k:
                return winreg.QueryValueEx(k, nome)
        except OSError:
            return None
    amb = r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"
    return {"JavaSoft": chave(L, r"SOFTWARE\JavaSoft"), "JavaSoft 32": chave(L, r"SOFTWARE\WOW6432Node\JavaSoft"), "do usuário": chave(U, r"SOFTWARE\JavaSoft"), ".jar": chave(C, ".jar"), "jarfile": chave(C, "jarfile"),
            "escolha": chave(U, r"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.jar"),
            "PATH": [valor(L, amb, "Path"), valor(U, "Environment", "Path")], "JAVA_HOME": [valor(L, amb, "JAVA_HOME"), valor(U, "Environment", "JAVA_HOME")],
            "pastas": sorted((str(p), p.stat().st_mtime_ns) for d in (r"C:\Program Files\Java", r"C:\Program Files (x86)\Common Files\Oracle\Java") for p in Path(d).rglob("*.exe"))}


# a Estante 2 de verdade (a última publicada), com o Python dela, recebe a 3 pelo botão Atualizar. Só o caminho até o GitHub é trocado
TROCA = r"""
import hashlib, os, shutil, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import atualizar as a
z = Path(sys.argv[2])
a.CTX = {"DATA": Path(os.environ["APPDATA"]) / "Estante"}
a._baixar = lambda url, destino, p=None: shutil.copy2(z, destino)
assert a.instalada()
a.preparar({"versao": "9.9.9", "url": "x", "sha256": hashlib.sha256(z.read_bytes()).hexdigest(), "tamanho": z.stat().st_size})
a._abrir_troca()
os._exit(0)
"""


def dia_da_troca(limpo, porta, pega):
    dela = sorted((RAIZ.parent / "Estante/dist").glob("Estante-2*.zip"))
    if not dela:
        return print("O dia da troca: sem o pacote da Estante 2 para ensaiar")
    print(f"O dia da troca, com a {dela[-1].stem}")
    lugar, dados = PROVA / "Estante", Path(limpo["APPDATA"]) / "Estante"
    dados.mkdir()
    (dados / "library.json").write_text('{"versao": 3, "games": []}')
    with zipfile.ZipFile(dela[-1]) as z:
        z.extractall(lugar)
    amb = {**limpo, "ESTANTE3_PORTA": str(porta), "ESTANTE3_SOZINHA": "6", "ESTANTE3_DATA": str(PROVA / "dados novos"), "ESTANTE3_ANTIGA": str(dados), "PATH": limpo["PATH"] + rf";{limpo['WINDIR']}\System32\WindowsPowerShell\v1.0"}
    r = subprocess.run([str(lugar / "python/python.exe"), "-c", TROCA, str(lugar / "app"), str(next((RAIZ / "dist").glob("Estante-3*.zip")))], env=amb, cwd=PROVA, capture_output=True, text=True, encoding="utf-8")
    check(r.returncode == 0, "a Estante 2 aceita o arquivo e começa a troca " + r.stderr[-600:])
    t, d = time.time(), None
    while time.time() - t < 60 and not d:
        try:
            d = json.loads(pega("/api/estado"))
        except OSError:
            time.sleep(.3)
    check(d and d["atualizacao"]["versao"] == VERSAO and d["atualizacao"]["instalada"], f"ela fecha, troca o programa no mesmo lugar e abre a Estante {VERSAO} ({time.time() - t:.0f} s)")
    check(d["situacao"] == "vazia" and d["tem_antiga"] and (dados / "library.json").read_text() == '{"versao": 3, "games": []}', "que oferece trazer os dados, sem mexer nos da Estante 2")
    check(d["atualizacao"]["motor"] and (lugar / "app-anterior/app.py").exists(), "o motor das extensões fica para baixar quando a pessoa quiser, e a Estante 2 fica guardada ao lado")
    while time.time() - t < 90:  # sem janela, ela se fecha sozinha
        try:
            pega("/api/quem")
            time.sleep(.5)
        except OSError:
            break
    time.sleep(1.5)


# o instalador de verdade, com um registro só da prova: onde ele põe a Estante 3?
ONDE = r"""
param($Exe, $Lista, $Pasta)
$t = [Reflection.Assembly]::LoadFile($Exe).GetType('Instalador')
$chama = { param($nome, $com) $t.GetMethod($nome, [Reflection.BindingFlags]'NonPublic,Static').Invoke($null, $com) }
function Poe($nome, $lugar) { New-Item "HKCU:\$Lista\$nome" -Force | Set-ItemProperty -Name InstallLocation -Value $lugar }
function Arquivo($p) { New-Item $p -ItemType File -Force | Out-Null }
$l = "$Pasta\Estante"
try {
  "nada=" + (& $chama 'Lugar' @($Lista, $Pasta)) + "|" + (& $chama 'TemEstante2' @(,$Lista))
  Arquivo "$l\app\app.py"; Poe 'Estante' $l
  "dois=" + (& $chama 'Lugar' @($Lista, $Pasta)) + "|" + (& $chama 'TemEstante2' @(,$Lista))
  Arquivo "$l\app\Estante3.pyw"
  "veio=" + (& $chama 'Lugar' @($Lista, $Pasta)) + "|" + (& $chama 'TemEstante2' @(,$Lista))
} finally { Remove-Item "HKCU:\$Lista" -Recurse -ErrorAction SilentlyContinue }
"""


def onde_instala(exe):
    print("Onde o instalador põe a Estante 3")
    pasta, script = PROVA / "onde", PROVA / "onde.ps1"
    pasta.mkdir()
    script.write_text(ONDE, "utf-8-sig")
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), str(exe), f"Software\\Estante-prova-{os.getpid()}", str(pasta)], capture_output=True, text=True, encoding="oem", errors="replace")
    d = dict(x.split("=", 1) for x in r.stdout.split("\n") if "=" in x)
    d = {k: v.strip() for k, v in d.items()}
    check(d.get("nada") == rf"{pasta}\Estante 3|False" and d.get("dois") == rf"{pasta}\Estante 3|True", "sem nada, ou com a Estante 2, vai para a pasta da 3 " + r.stderr[-400:])
    check(d.get("veio") == rf"{pasta}\Estante|False", "e quem veio da 2 pelo botão Atualizar tem essa mesma atualizada, sem ficar com duas")


def main():
    antes = do_java()
    exe = next((RAIZ / "dist").glob("Instalar-Estante-3.exe"))
    shutil.rmtree(PROVA, ignore_errors=True)
    lugar, dados = PROVA / "Estante 3", PROVA / "dados"
    dados.mkdir(parents=True)
    onde_instala(exe)
    win = os.environ["WINDIR"]
    limpo = {"SystemRoot": win, "WINDIR": win, "PATH": rf"{win}\System32;{win}", "TEMP": str(PROVA), "TMP": str(PROVA), "APPDATA": str(dados), "LOCALAPPDATA": str(dados), "USERPROFILE": str(dados), "ESTANTE3_DATA": str(dados / "Estante 3"),
             "ESTANTE3_ANTIGA": str(dados / "não há"), "ESTANTE3_SO_LOCAL": "1", "ESTANTE3_SEM_JANELA": "1", "PYTHONIOENCODING": "utf-8", "COMPUTERNAME": "PROVA"}
    print("Instalar")
    t = time.time()
    r = subprocess.run([str(exe), "/pasta", str(lugar)], env={**os.environ, "TEMP": str(PROVA)})
    check(r.returncode == 0 and {p.name for p in lugar.iterdir()} == {"app", "python", "motor"}, f"o instalador pôs o programa, o Python e o motor ({time.time() - t:.0f} s)")
    pdf = PROVA / "prova.pdf"
    from PIL import Image
    Image.new("RGB", (400, 600), "white").save(pdf)
    print("Rodar sem Python e sem Java no computador")
    r = subprocess.run([str(lugar / "python/python.exe"), "-c", DENTRO, str(lugar / "app"), str(pdf)], env=limpo, cwd=PROVA, capture_output=True, text=True, encoding="utf-8")
    if "RESULTADO" not in r.stdout:
        print(r.stdout[-1500:], r.stderr[-3000:])
    d = json.loads(r.stdout.split("RESULTADO")[1])
    check(all(Path(p).is_relative_to(lugar) for p in [d["python"], d["java"], *d["caminhos"]]), "só usa o Python, os componentes e o Java que vieram com ela")
    check(d["motor"], f"o motor das extensões abriu, preso, com o Java {d['versao_java']} dela ({d['levou']:.1f} s)")
    check(d["paginas"], "e é o motor que abre páginas e usa a entrada dos sites")
    check(d["pdf"], "a parte que abre PDF veio junto")
    check(d["instalada"] and d["motor_json"], "ela se reconhece como instalada, com o motor certo para a versão")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
    p = subprocess.Popen([str(lugar / "python/pythonw.exe"), str(lugar / "app/Estante3.pyw")], env={**limpo, "ESTANTE3_PORTA": str(porta), "ESTANTE3_SOZINHA": "5"}, cwd=lugar / "app")
    try:
        def pega(c):
            with urllib.request.urlopen(f"http://127.0.0.1:{porta}{c}", timeout=5) as r:
                return r.read()
        t, resposta = time.time(), None
        while time.time() - t < 30 and not resposta:
            try:
                resposta = json.loads(pega("/api/quem"))
            except OSError:
                time.sleep(.2)
        check(resposta and resposta["programa"], f"o programa abriu ({time.time() - t:.1f} s)")
        check(json.loads(pega("/api/estado"))["situacao"] == "vazia" and b"<html" in pega("/"), "num computador sem a Estante 2, começa vazia, com a tela no ar")
        check((lugar / "app/extensao/manifest.json").exists() and (lugar / "app/LICENCAS.md").exists() and pega("/tela/letras/Archivo.ttf")[:4] == b"\0\1\0\0" and (lugar / "motor/java/legal/java.base/LICENSE").exists(), "com a extensão do navegador, as letras e as licenças")
        check(p.wait(40) == 0, "e se fecha sozinha sem janela")
        time.sleep(1)
        check(not (sobra := abertos(PROVA)), f"sem deixar nada aberto {sobra or ''}")
    finally:
        if p.poll() is None:
            p.kill()
    print("Instalar por cima")
    (lugar / "app/marca.txt").write_text("antiga")
    r = subprocess.run([str(exe), "/pasta", str(lugar)], env={**os.environ, "TEMP": str(PROVA)})
    check(r.returncode == 0 and not (lugar / "app/marca.txt").exists() and (lugar / "app-anterior/marca.txt").exists(), "a de antes fica guardada ao lado")
    check((dados / "Estante 3").exists(), "e os dados continuam")
    preso = open(lugar / "motor/motor/motor.jar", "rb")  # aberto por outro programa: a pasta não pode mudar de nome
    (lugar / "app/marca2.txt").write_text("a que estava em uso")
    meia = PROVA / "primeira"
    meia.mkdir()
    (meia / "motor").write_text("um arquivo no lugar da pasta")  # a primeira instalação falha na última parte
    ao_lado = subprocess.Popen([str(exe), "/pasta", str(meia)], env={**os.environ, "TEMP": str(PROVA)})
    r = subprocess.run([str(exe), "/pasta", str(lugar)], env={**os.environ, "TEMP": str(PROVA)})
    preso.close()
    check(r.returncode == 1 and (lugar / "app/marca2.txt").exists() and (lugar / "python/python.exe").exists() and (lugar / "motor/motor/motor.jar").exists(), "se falhar no meio, volta tudo como estava")
    check(ao_lado.wait(60) == 1 and not any((meia / x).exists() for x in ("app", "python", "instalando")), "e uma primeira instalação que falha não fica pela metade")
    preso = open(lugar / "motor/motor/motor.jar", "rb")
    threading.Timer(4, preso.close).start()
    r = subprocess.run([str(exe), "/pasta", str(lugar)], env={**os.environ, "TEMP": str(PROVA)})
    check(r.returncode == 0 and not (lugar / "app/marca2.txt").exists(), "uma pasta presa por alguns segundos não impede a instalação")
    dia_da_troca(limpo, porta, pega)
    print("O Java do trabalho")
    agora = do_java()
    check(antes["pastas"] and antes == agora, "os arquivos, o registro, o PATH, o JAVA_HOME e os .jar do Java do computador não mudaram")
    shutil.rmtree(PROVA, ignore_errors=True)
    print(f"\nTudo certo: {certo} verificações.")


if __name__ == "__main__":
    main()

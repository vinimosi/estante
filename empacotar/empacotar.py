"""Monta a Estante 3 para quem não tem Python nem Java, e faz o instalador. Rode na pasta Estante3:

    python empacotar/empacotar.py

Sai em dist/:
    Estante-<versão>.zip            app/ e python/ (o Python portátil oficial, com os componentes): é o que a atualização baixa
    Estante-<versão>.zip.assinatura a assinatura dele: sem ela, a Estante instalada recusa a versão
    Estante-Motor-<código>.zip      motor/ (o Java próprio e o motor das extensões): só é baixado quando muda
    Instalar-Estante-3.exe          o instalador, com tudo dentro, feito pelo compilador de C# que já vem no Windows

O motor é o da pasta que faz par com esta: Estante3 usa Motor, Estante3-integracao usa Motor-integracao. Ele precisa ter saído do código que está em
empacotar/motor-fonte.txt: outro motor, ou um montado antes da última mudança, é recusado antes de começar.
O Java é o de Motor/ferramentas/java, só da Estante. O Java do computador não é usado, copiado nem mexido."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ), str(Path(__file__).parent)]
from assinar import assinar  # noqa: E402
from estante3 import VERSAO as COMPLETA  # noqa: E402
from estante3.leitura.servico import abre_paginas  # noqa: E402
from estante3.nucleo.atualizar import REPOSITORIO  # noqa: E402

VERSAO = re.match(r"[\d.]+", COMPLETA)[0].rstrip(".")
FONTE = RAIZ / "empacotar/motor-fonte.txt"
SAIDA, CACHE = RAIZ / "dist", Path(os.environ["TEMP"]) / "estante-empacotar"
PY, PY_CURTO = ".".join(map(str, sys.version_info[:3])), "".join(map(str, sys.version_info[:2]))
COMPONENTES = ["flask", "psutil", "pillow", "pystray", "winrt-runtime", *(f"winrt-Windows.{x}" for x in ("Media.Control", "Foundation", "Foundation.Collections", "Storage.Streams", "Data.Pdf"))]
VAI = ["Estante3.pyw", "estante3", "extensao", "PRIVACIDADE.md", "LEIA-ME.txt", "LICENCAS.md", "LICENSE"]
CSC = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
SO_CODIGO = shutil.ignore_patterns("__pycache__", "*.pyc")


def passo(t):
    print(f"\n== {t}", flush=True)


def icone(arq):
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, 255, 255], 40, fill="#1f1e1b")
    for x, cor in ((48, "#ece9e0"), (108, "#ece9e0"), (168, "#f7d63c")):
        d.rectangle([x, 48, x + 40, 208], fill=cor)
    im.save(arq, sizes=[(n, n) for n in (16, 24, 32, 48, 64, 256)])


def pasta_do_motor(raiz):
    dentro = raiz / "motor"
    if (dentro / "src").is_dir():
        return dentro
    return raiz.parent / raiz.name.replace("Estante3", "Motor", 1)


MOTOR = pasta_do_motor(RAIZ)


def fonte_do_motor(m):
    """A impressão digital do código do motor. O montar.py dele faz a mesma conta e a guarda em dist/motor/FONTE.txt."""
    h = hashlib.sha256()
    for p in sorted((m / "src").rglob("*.kt"), key=lambda p: p.relative_to(m).as_posix()):
        h.update(p.relative_to(m).as_posix().encode() + b"\0" + p.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()


def conferir_motor(m, certa):
    jars = m / "dist/motor"
    if not (jars / "motor.jar").exists():
        raise SystemExit(f"Não achei o motor montado em {m}. Rode o montar.py de lá.")
    if not abre_paginas(jars):
        raise SystemExit(f"O motor de {m} é o de antes: não abre páginas nem usa a entrada dos sites. Esta Estante precisa do novo.")
    agora = fonte_do_motor(m)
    if agora != certa:
        raise SystemExit(f"O motor de {m} não é o desta Estante. Se a mudança nele é de propósito e já foi testada, ponha {agora} em {FONTE.name}.")
    dele = jars / "FONTE.txt"
    if not dele.exists() or dele.read_text("ascii").strip() != agora:
        raise SystemExit(f"O código do motor mudou depois da montagem. Rode o montar.py de {m}.")
    return agora


def programa(pasta):
    app, py = pasta / "app", pasta / "python"
    passo("o programa")
    app.mkdir(parents=True)
    for nome in VAI:
        p = RAIZ / nome
        if p.is_dir():
            shutil.copytree(p, app / nome, ignore=SO_CODIGO)
        else:
            shutil.copy2(p, app / nome)
    shutil.copy2(RAIZ / "Estante3.pyw", app / "Estante.pyw")  # é o nome que a Estante 2 abre depois de se atualizar, no dia da troca
    shutil.copy2(RAIZ / "empacotar/desinstalar.ps1", app)
    icone(app / "estante.ico")
    (app / "VERSAO.txt").write_text(VERSAO, "utf-8")
    passo(f"o Python portátil {PY}")
    CACHE.mkdir(parents=True, exist_ok=True)
    z = CACHE / f"python-{PY}-embed-amd64.zip"
    if not z.exists():
        urllib.request.urlretrieve(f"https://www.python.org/ftp/python/{PY}/{z.name}", z)
    with zipfile.ZipFile(z) as f:
        f.extractall(py)
    passo("os componentes")
    sp = py / "Lib/site-packages"
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--no-warn-script-location", "--target", str(sp), "--platform", "win_amd64",
                    "--python-version", PY_CURTO, "--only-binary=:all:", *COMPONENTES], check=True)
    shutil.rmtree(sp / "bin", ignore_errors=True)
    # o Python portátil só enxerga o que está neste arquivo, e nada do Python que houver no computador
    next(py.glob("python*._pth")).write_text(f"python{PY_CURTO}.zip\n.\nLib\\site-packages\nimport site\n", "utf-8")


def motor(pasta):
    """Só muda de código quando o conteúdo muda: aí a atualização baixa de novo."""
    passo("o motor das extensões")
    m = pasta / "motor"
    com_java = next(p for p in (MOTOR, RAIZ.parent / "Motor") if (p / "ferramentas/java/bin/java.exe").exists())
    shutil.copytree(com_java / "ferramentas/java", m / "java")
    shutil.copytree(MOTOR / "dist/motor", m / "motor")
    shutil.copytree(MOTOR / "licencas", m / "licencas")
    shutil.copy2(MOTOR / "LICENCAS.md", m)
    h = hashlib.sha256()
    for p in sorted(x for x in m.rglob("*") if x.is_file()):
        h.update(p.relative_to(m).as_posix().encode() + b"\0" + hashlib.sha256(p.read_bytes()).digest())
    codigo = h.hexdigest()[:12]
    (m / "VERSAO.txt").write_text(codigo, "utf-8")
    z = zipar(pasta, SAIDA / f"Estante-Motor-{codigo}.zip", ("motor",))
    guardado = RAIZ / "empacotar/motor.json"
    antes = json.loads(guardado.read_text("utf-8")) if guardado.exists() else {}
    if antes.get("versao") == codigo and antes.get("sha256") != sha256(z):
        raise SystemExit("o mesmo motor saiu num arquivo diferente: o que já foi publicado não seria aceito")
    if antes.get("versao") != codigo:
        antes = {"versao": codigo, "url": f"https://github.com/{REPOSITORIO}/releases/download/v{VERSAO}/{z.name}", "sha256": sha256(z), "bytes": z.stat().st_size}
        guardado.write_text(json.dumps(antes, indent=1) + "\n", "utf-8")
    shutil.copy2(guardado, pasta / "app/motor.json")
    return z


def zipar(pasta, arq, partes):
    """Sempre igual para o mesmo conteúdo: ordem e data fixas."""
    with zipfile.ZipFile(arq, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for parte in partes:
            for p in sorted((pasta / parte).rglob("*")):
                if p.is_file() and "__pycache__" not in p.parts:
                    i = zipfile.ZipInfo(p.relative_to(pasta).as_posix(), (2026, 1, 1, 0, 0, 0))
                    i.compress_type = zipfile.ZIP_DEFLATED
                    z.writestr(i, p.read_bytes(), compresslevel=9)
    return arq


def instalador(tudo):
    passo("o instalador")
    exe = SAIDA / "Instalar-Estante-3.exe"
    subprocess.run([str(CSC), "/nologo", "/target:winexe", "/optimize+", f"/out:{exe}", f"/win32icon:{SAIDA / 'montagem/app/estante.ico'}", f"/resource:{tudo},estante.zip", "/r:System.IO.Compression.dll",
                    "/r:System.IO.Compression.FileSystem.dll", "/r:System.Windows.Forms.dll", str(Path(__file__).with_name("instalador.cs"))], check=True)
    return exe


def sha256(p):
    with open(p, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main():
    fonte = conferir_motor(MOTOR, FONTE.read_text("ascii").strip())
    print(f"Estante {VERSAO}, com o motor de {MOTOR} (código {fonte[:12]})")
    shutil.rmtree(SAIDA, ignore_errors=True)
    SAIDA.mkdir()
    pasta = SAIDA / "montagem"
    programa(pasta)
    m = motor(pasta)
    passo("o zip da atualização")
    z = zipar(pasta, SAIDA / f"Estante-{VERSAO}.zip", ("app", "python"))
    a = assinar(z, VERSAO, sha256(z))
    tudo = zipar(pasta, SAIDA / "tudo.zip", ("app", "python", "motor"))
    exe = instalador(tudo)
    tudo.unlink()
    shutil.rmtree(pasta)
    passo("pronto. Falta conferir: python empacotar/conferir.py")
    print(f"motor: {MOTOR.name}, código {fonte[:12]}, pacote {m.stem.removeprefix('Estante-Motor-')}")
    for p in (z, a, m, exe):
        print(f"{p.name}  {p.stat().st_size / 1e6:.1f} MB  sha256 {sha256(p)}")


if __name__ == "__main__":
    main()

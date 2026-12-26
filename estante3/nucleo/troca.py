"""A passagem da Estante 2 para a 3 no computador de cada pessoa, para sobrar uma Estante só.

Pelo botão Atualizar da 2, o programa é trocado no mesmo lugar: aqui os atalhos e o nome em Aplicativos passam a ser "Estante 3" (`acertar`).
Pelo instalador, a 3 entra ao lado da 2: aqui a pessoa pode tirar o programa da 2 (`tirar`), pelo desinstalador da própria 2, que pergunta antes.
Os dados da 2 nunca são tocados. O registro é só o do usuário, e só o que aponta para uma Estante."""
import os
import subprocess
import threading
import winreg
from pathlib import Path

from ..jogos.acervo import NaoDa

LISTA = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
SEM_JANELA = 0x08000000

ATALHOS = r"""
param([string]$Lugar, [string[]]$Pastas)
$ErrorActionPreference = 'Stop'
if (-not $Pastas) { $Pastas = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs')) }
$sh = New-Object -ComObject WScript.Shell
$python = Join-Path $Lugar 'python\pythonw.exe'; $app = Join-Path $Lugar 'app'
foreach ($pasta in $Pastas) {
  $velho = Join-Path $pasta 'Estante.lnk'; $novo = Join-Path $pasta 'Estante 3.lnk'
  if (-not (Test-Path -LiteralPath $velho) -or $sh.CreateShortcut($velho).TargetPath -ne $python) { continue }  # só o desta instalação
  if (-not (Test-Path -LiteralPath $novo)) {
    $l = $sh.CreateShortcut($novo)
    $l.TargetPath = $python; $l.Arguments = '"' + (Join-Path $app 'Estante3.pyw') + '"'; $l.WorkingDirectory = $app
    $l.IconLocation = Join-Path $app 'estante.ico'; $l.Description = 'Estante 3'; $l.Save()
  }
  Remove-Item -LiteralPath $velho
}
"""


def _ler(nome):
    """O que o Windows sabe de uma instalação, ou {}."""
    d = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"{LISTA}\{nome}") as k:
            for i in range(winreg.QueryInfoKey(k)[1]):
                n, v, tipo = winreg.EnumValue(k, i)
                d[n] = (v, tipo)
    except OSError:
        return {}
    return d


def _lugar(nome):
    v = (_ler(nome).get("InstallLocation") or ("",))[0]
    return Path(v) if isinstance(v, str) and v else None


def _tipo(lugar):
    """"3", "2" ou None: o que está mesmo na pasta, e não o que o nome diz."""
    app = lugar / "app"
    return "3" if (app / "Estante3.pyw").exists() else "2" if (app / "app.py").exists() and (app / "Estante.pyw").exists() else None


def _igual(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def outra(lugar):
    """Outra Estante instalada neste computador: {"tipo", "nome", "lugar"}, ou None."""
    for nome in ("Estante", "Estante3"):
        l = _lugar(nome)
        if l and not _igual(l, lugar) and (t := _tipo(l)):
            return {"tipo": t, "nome": (_ler(nome).get("DisplayName") or (nome,))[0], "lugar": str(l)}
    return None


def acertar(lugar, pastas=()):
    """Quem veio da 2 pelo botão Atualizar: atalhos e nome em Aplicativos viram "Estante 3". True se mudou.
    O registro muda por último: se algo falhar antes, tenta de novo na próxima vez que abrir."""
    velho = _ler("Estante")
    if not velho or not (l := _lugar("Estante")) or not _igual(l, lugar) or _tipo(l) != "3":
        return False
    if (o := _lugar("Estante3")) and not _igual(o, lugar) and _tipo(o) == "3":
        return False  # já há outra Estante 3 com esse nome: a pessoa decide qual sai
    script = Path(lugar) / "atalhos.ps1"
    script.write_text(ATALHOS, "utf-8-sig")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", _chamada(script, lugar, pastas)], creationflags=SEM_JANELA, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    finally:
        script.unlink(missing_ok=True)
    if r.returncode:
        raise OSError("os atalhos não mudaram")
    velho["DisplayName"] = ("Estante 3", winreg.REG_SZ)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"{LISTA}\Estante3") as k:
        for n, (v, tipo) in velho.items():
            winreg.SetValueEx(k, n, 0, tipo, v)
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, rf"{LISTA}\Estante")
    return True


def _chamada(script, lugar, pastas):
    aspas = lambda t: "'" + str(t).replace("'", "''") + "'"
    return f"& {aspas(script)} -Lugar {aspas(lugar)}" + (f" -Pastas {','.join(map(aspas, pastas))}" if pastas else "") + "; if (-not $?) { exit 1 }"


def usada_depois(antiga, quando):
    """A Estante 2 gravou jogos, leitura ou músicas depois de os dados terem sido trazidos?"""
    for nome in ("library.json", "leitura.json", "musicas.json"):
        try:
            if (Path(antiga) / nome).stat().st_mtime > quando:
                return True
        except OSError:
            pass
    return False


def tirar(lugar, acabou=lambda: None):
    """Abre o desinstalador da Estante 2, o mesmo de Configurações, Aplicativos. Ele pergunta antes, e deixa os dados."""
    o = outra(lugar)
    if not o or o["tipo"] != "2":
        raise NaoDa("O programa da Estante 2 não está mais neste computador.")
    script = Path(o["lugar"]) / "app" / "desinstalar.ps1"
    if not script.exists():
        raise NaoDa("Não achei o desinstalador da Estante 2. Tire ela em Configurações do Windows, Aplicativos.")
    p = _abrir(script)

    def esperar():
        p.wait()
        acabou()
    threading.Thread(target=esperar, daemon=True).start()


def _abrir(script):
    return subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", str(script)],
                            creationflags=SEM_JANELA, cwd=os.environ.get("TEMP") or None, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

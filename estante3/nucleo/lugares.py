"""Onde ficam as coisas. A Estante 3 só grava na pasta dela; a da Estante 2 é só lida."""
import os
import time
from pathlib import Path

TELA = Path(__file__).resolve().parent.parent / "tela"


def _perfil():
    return Path(os.environ.get("APPDATA") or Path.home())


def pasta_dados():
    d = Path(os.environ.get("ESTANTE3_DATA") or _perfil() / "Estante 3")
    d.mkdir(parents=True, exist_ok=True)
    return d


def pasta_antiga():
    """Os dados da Estante 2 (2.x). Nunca é criada nem gravada por aqui."""
    return Path(os.environ.get("ESTANTE3_ANTIGA") or _perfil() / "Estante")


def navegador():
    """Edge (ou Chrome), para abrir a janela sem barra de endereço."""
    for c in (r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe", r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
              r"%ProgramFiles%\Google\Chrome\Application\chrome.exe", r"%LocalAppData%\Google\Chrome\Application\chrome.exe"):
        c = os.path.expandvars(c)
        if os.path.exists(c):
            return c
    return ""


def trocar(de, para):
    """Dá a um arquivo o nome de outro, de uma vez só. No Windows outro programa (o antivírus, por exemplo) pode segurar
    um arquivo por um instante: espera até 5 segundos."""
    for i in range(100):
        try:
            os.replace(de, para)
            return
        except PermissionError:
            if i == 99:
                raise
            time.sleep(0.05)

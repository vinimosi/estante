"""Uma Estante 3 de cada vez para cada pasta de dados. A primeira pega uma trava do Windows, que se solta sozinha
quando o programa fecha ou trava; a segunda só mostra a janela da primeira. A trava e a porta não são as da Estante 2:
as duas podem ficar abertas juntas."""
import hashlib
import json
import os
import socket
import time
import urllib.request

PROGRAMA = "estante3"
AVISOS = {
    "travada": "A Estante 3 já está aberta, mas não respondeu. Espere um pouco e abra de novo.",
    "outra_pessoa": "A Estante 3 já está aberta com os dados de outra conta do Windows. Feche ela lá para abrir aqui.",
    "outro_programa": "Outro programa está usando a porta {porta}, que é a da Estante 3. Feche esse programa e abra de novo.",
}
_guardadas = []


def marca(pasta):
    return hashlib.sha1(os.path.normcase(os.path.abspath(str(pasta))).encode()).hexdigest()[:12]


def pegar_trava(nome):
    if os.name != "nt":
        return True
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype, k.CreateMutexW.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    h = k.CreateMutexW(None, False, nome)
    if ctypes.get_last_error() == 183:  # já existe
        if h:
            k.CloseHandle(h)
        return False
    _guardadas.append(h)
    return bool(h)


def quem_usa(porta, pasta):
    """Quem atende na porta: "ninguem", "estante", "outra_pessoa" ou "outro_programa"."""
    with socket.socket() as s:
        s.settimeout(0.5)
        if s.connect_ex(("127.0.0.1", porta)) != 0:
            return "ninguem"
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{porta}/api/quem", timeout=2) as r:
            d = json.loads(r.read(10_000))
        if d.get("programa") == PROGRAMA:
            return "estante" if d.get("dados") == marca(pasta) else "outra_pessoa"
    except Exception:
        pass
    return "outro_programa"


def decidir(porta, pasta, espera=20):
    """"livre", "aberta" (mostrar a janela da que já está) ou um dos AVISOS."""
    fim, minha, desde = time.time() + espera, False, time.time()
    while True:
        minha = minha or pegar_trava(f"Local\\Estante3-{marca(pasta)}")
        quem = quem_usa(porta, pasta)
        if quem == "ninguem" and minha:
            return "livre"
        if quem in ("estante", "outra_pessoa"):
            return "aberta" if quem == "estante" else quem
        if time.time() > fim or (minha and quem == "outro_programa" and time.time() - desde > 3):
            return "outro_programa" if quem == "outro_programa" else "travada"
        time.sleep(0.3)

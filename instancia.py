"""Uma Estante de cada vez.

Duas Estantes abertas ao mesmo tempo gravariam os mesmos arquivos, uma por cima da outra. A primeira que abre pega uma
trava do Windows (que se solta sozinha quando o programa fecha, mesmo se ele travar); a segunda só mostra a janela da
primeira. Aqui também se confere quem está usando a porta da Estante, que pode ser outro programa."""
import hashlib
import json
import os
import socket
import time
import urllib.request

TRAVA = "Local\\EstanteAberta"
ESPERA = 20  # segundos esperando a outra Estante responder (ela pode estar abrindo) ou terminar de fechar
AVISOS = {
    "travada": "A Estante já está aberta, mas não respondeu. Espere um pouco e abra de novo. Se continuar assim, feche a "
               "Estante pelo ícone perto do relógio ou reinicie o computador.",
    "outra_pessoa": "A Estante já está aberta em outra conta do Windows neste computador. Feche ela lá para abrir aqui.",
    "outro_programa": "Outro programa está usando a porta 8765, que é a da Estante. Feche esse programa e abra a Estante de novo.",
}
_trava = None  # guardada enquanto o programa vive


def marca_dos_dados(pasta):
    """Um resumo do lugar dos dados, para saber se a outra Estante é desta mesma pessoa."""
    return hashlib.sha1(os.path.normcase(os.path.abspath(str(pasta))).encode()).hexdigest()[:12]


def pegar_trava(nome=TRAVA):
    """True se esta é a única Estante aberta."""
    global _trava
    if os.name != "nt":
        return True
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype = ctypes.c_void_p
    k.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    h = k.CreateMutexW(None, False, nome)
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        if h:
            k.CloseHandle(h)
        return False
    _trava = h
    return True


def _perguntar(porta, caminho):
    abrir = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # nunca por um proxy
    with abrir.open(f"http://127.0.0.1:{porta}{caminho}", timeout=2) as r:
        return json.loads(r.read(200_000).decode("utf-8"))


def quem_usa(porta, pasta):
    """Quem atende na porta: "ninguem", "estante", "outra_pessoa" ou "outro_programa"."""
    with socket.socket() as s:
        s.settimeout(0.5)
        if s.connect_ex(("127.0.0.1", porta)) != 0:
            return "ninguem"
    try:
        r = _perguntar(porta, "/api/quem")
        if isinstance(r, dict) and r.get("programa") == "estante":
            return "estante" if r.get("dados") == marca_dos_dados(pasta) else "outra_pessoa"
    except Exception:
        pass
    try:  # a Estante até a 2.2.0 não conhecia a pergunta acima
        r = _perguntar(porta, "/api/config")
        if isinstance(r, dict) and "versao" in r and "extensao_dir" in r:
            return "estante"
    except Exception:
        pass
    return "outro_programa"


def decidir(porta, pasta, trava=TRAVA, espera=ESPERA):
    """"livre" (pode abrir), "aberta" (mostrar a janela da que já está) ou um dos AVISOS."""
    ate = time.time() + espera
    minha = False
    while True:
        minha = minha or pegar_trava(trava)
        quem = quem_usa(porta, pasta)
        if quem == "ninguem" and minha:
            return "livre"
        if quem == "estante":
            return "aberta"
        if quem == "outra_pessoa":
            return quem
        # sem resposta: a outra ainda está abrindo ou fechando; ou a porta é de outro programa
        if time.time() > ate or (minha and quem == "outro_programa" and espera - (ate - time.time()) > 3):
            return "outro_programa" if quem == "outro_programa" else "travada"
        time.sleep(0.4)

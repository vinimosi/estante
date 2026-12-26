"""Chaves de serviços (SteamGridDB, Genius) protegidas pelo Windows: só esta conta, neste computador, consegue abrir.
Na Estante 2 elas ficavam em texto comum no config.json e iam junto nas cópias."""
import ctypes
import json
import os
from pathlib import Path

from .lugares import trocar

CAMPOS = {"sgdb_key", "genius_key"}


class _Blob(ctypes.Structure):
    _fields_ = [("n", ctypes.c_uint32), ("p", ctypes.POINTER(ctypes.c_char))]


def _dpapi(dados, proteger):
    if os.name != "nt":
        raise RuntimeError("A proteção de dados só existe no Windows.")
    crypt, kernel = ctypes.WinDLL("crypt32"), ctypes.WinDLL("kernel32")
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    buf = ctypes.create_string_buffer(dados, len(dados))
    entra, sai = _Blob(len(dados), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), _Blob()
    f = crypt.CryptProtectData if proteger else crypt.CryptUnprotectData
    if not f(ctypes.byref(entra), None, None, None, None, 0x1, ctypes.byref(sai)):  # 0x1: nunca abre janela
        raise RuntimeError("A proteção de dados do Windows recusou uma chave guardada.")
    try:
        return ctypes.string_at(sai.p, sai.n)
    finally:
        kernel.LocalFree(ctypes.cast(sai.p, ctypes.c_void_p))


def proteger(texto):
    return _dpapi(texto.encode("utf-8"), True)


def abrir(blob):
    return _dpapi(blob, False).decode("utf-8")


class Cofre:
    """O acesso das contas (nunca a senha): um arquivo protegido por conta, fora do banco e das cópias."""

    def __init__(self, pasta):
        self.pasta = Path(pasta)

    def _arq(self, conta):
        return self.pasta / f"{conta}.acesso"

    def guardar(self, conta, dados):
        self.pasta.mkdir(parents=True, exist_ok=True)
        tmp = self._arq(conta).with_suffix(".tmp")
        tmp.write_bytes(proteger(json.dumps(dados)))
        trocar(tmp, self._arq(conta))

    def ler(self, conta):
        """None se a conta não está ligada, ou se o Windows não abre mais o que está guardado (outro usuário ou outro computador)."""
        try:
            return json.loads(abrir(self._arq(conta).read_bytes()))
        except (OSError, RuntimeError, ValueError):
            return None

    def apagar(self, conta):
        self._arq(conta).unlink(missing_ok=True)


def separar(d, caminho=()):
    """Tira as chaves de dentro de uma configuração. Devolve (configuração sem elas, {"parte.nome": texto})."""
    if not isinstance(d, dict):
        return d, {}
    limpo, achados = {}, {}
    for k, v in d.items():
        if k in CAMPOS and isinstance(v, str) and v:
            achados[".".join((*caminho, k))] = v
        else:
            limpo[k], dentro = separar(v, (*caminho, k))
            achados.update(dentro)
    return limpo, achados

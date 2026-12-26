"""A assinatura das versões novas (ECDSA P-256 com SHA-256), feita pela criptografia que já vem no Windows (bcrypt.dll).
O programa só confere, com a chave pública que está em atualizar.py. Quem assina é empacotar/assinar.py, com a chave que só existe no computador de quem publica."""
import ctypes
import hashlib
import re
import struct
from contextlib import contextmanager

PUBLICA, PRIVADA = (0x31534345, "ECCPUBLICBLOB"), (0x32534345, "ECCPRIVATEBLOB")
_p = ctypes.c_void_p


def _faz(nome, *a, pode=()):
    f = getattr(ctypes.WinDLL("bcrypt"), nome)
    f.restype = ctypes.c_uint32
    r = f(*a)
    if r and r not in pode:
        raise RuntimeError(f"a criptografia do Windows recusou ({nome}, {r:#x})")
    return r


@contextmanager
def _chave(corpo=None, tipo=PUBLICA):
    """Uma chave aberta: a que está em `corpo`, ou uma nova."""
    alg, k = _p(), _p()
    _faz("BCryptOpenAlgorithmProvider", ctypes.byref(alg), ctypes.c_wchar_p("ECDSA_P256"), None, 0)
    try:
        if corpo is None:
            _faz("BCryptGenerateKeyPair", alg, ctypes.byref(k), 256, 0)
            _faz("BCryptFinalizeKeyPair", k, 0)
        else:
            b = struct.pack("<II", tipo[0], 32) + corpo
            _faz("BCryptImportKeyPair", alg, None, ctypes.c_wchar_p(tipo[1]), ctypes.byref(k), b, len(b), 0)
        yield k
    finally:
        if k:
            _faz("BCryptDestroyKey", k)
        _faz("BCryptCloseAlgorithmProvider", alg, 0)


def criar():
    """(privada, pública), em hexadecimal. A privada começa com a pública."""
    with _chave() as k:
        b, n = ctypes.create_string_buffer(200), ctypes.c_uint32()
        _faz("BCryptExportKey", k, None, ctypes.c_wchar_p(PRIVADA[1]), b, 200, ctypes.byref(n), 0)
    corpo = b.raw[8:n.value]
    return corpo.hex(), corpo[:64].hex()


def _resumo(versao, sha256, tamanho):
    """A versão entra junto: um arquivo antigo, mesmo assinado, não passa por versão nova."""
    return hashlib.sha256(f"estante {versao} {sha256} {tamanho}".encode()).digest()


def assinar(privada, versao, sha256, tamanho):
    h, s, n = _resumo(versao, sha256, tamanho), ctypes.create_string_buffer(64), ctypes.c_uint32()
    with _chave(bytes.fromhex(privada), PRIVADA) as k:
        _faz("BCryptSignHash", k, None, h, 32, s, 64, ctypes.byref(n), 0)
    return s.raw.hex()


def confere(publica, assinatura, versao, sha256, tamanho):
    if not re.fullmatch(r"[0-9a-f]{128}", assinatura or "") or not re.fullmatch(r"[0-9a-f]{128}", publica or ""):
        return False
    with _chave(bytes.fromhex(publica)) as k:
        return _faz("BCryptVerifySignature", k, None, _resumo(versao, sha256, tamanho), 32, bytes.fromhex(assinatura), 64, 0, pode=(0xC000A000, 0xC000000D)) == 0

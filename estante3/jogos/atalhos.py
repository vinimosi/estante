"""O que um atalho abre. Sem isto, a Estante contaria o tempo de um .lnk, .url ou .bat que ela não sabe para onde vai."""
import os
import re
import struct
from pathlib import Path

ABRIVEIS = (".exe", ".lnk", ".url", ".bat", ".cmd")


def _zero(b, i, largo=False):
    if largo:
        j = i
        while b[j:j + 2] not in (b"\0\0", b""):
            j += 2
        return b[i:j].decode("utf-16-le", "replace")
    return b[i:b.index(b"\0", i)].decode("mbcs" if os.name == "nt" else "latin-1", "replace")


def ler_lnk(arq):
    """{"exe", "pasta_trabalho", "argumentos"} de um atalho do Windows ([MS-SHLLINK]). {} se ele não aponta para um arquivo deste PC."""
    b = Path(arq).read_bytes()
    if len(b) < 76 or b[:4] != b"L\0\0\0":
        return {}
    sinais, i = struct.unpack_from("<I", b, 20)[0], 76
    try:
        if sinais & 1:  # lista de identificadores
            i += 2 + struct.unpack_from("<H", b, i)[0]
        alvo = ""
        if sinais & 2:  # onde o arquivo está
            tam, cab, tipo, _, local, _, resto = struct.unpack_from("<7I", b, i)
            if tipo & 1:
                largo = cab >= 0x24
                loc, res = struct.unpack_from("<2I", b, i + 28) if largo else (local, resto)
                alvo = _zero(b, i + loc, largo) + _zero(b, i + res, largo)
            i += tam
        textos = {}
        for bit, nome in ((4, "nome"), (8, "relativo"), (16, "pasta_trabalho"), (32, "argumentos"), (64, "icone")):
            if sinais & bit:
                n = struct.unpack_from("<H", b, i)[0]
                largo = bool(sinais & 128)
                textos[nome] = b[i + 2:i + 2 + n * (2 if largo else 1)].decode("utf-16-le" if largo else "latin-1", "replace")
                i += 2 + n * (2 if largo else 1)
    except (struct.error, ValueError):
        return {}
    alvo = os.path.expandvars(alvo)
    if not alvo and textos.get("relativo"):
        alvo = os.path.normpath(os.path.join(os.path.dirname(arq), textos["relativo"]))
    return {"exe": alvo, "pasta_trabalho": os.path.expandvars(textos.get("pasta_trabalho", "")), "argumentos": textos.get("argumentos", "")} if alvo else {}


def ler_url(arq):
    """O endereço de um atalho de internet (é assim que a Steam e a Epic criam os da área de trabalho)."""
    m = re.search(r"(?mi)^\s*URL\s*=\s*(\S.*?)\s*$", Path(arq).read_text("utf-8", "ignore"))
    return m[1] if m else ""


# só endereços de loja: um .url qualquer não pode fazer a Estante abrir outro tipo de coisa
DE_LOJA = re.compile(r"^(steam|com\.epicgames\.launcher|uplay|origin2?|goggalaxy)://", re.I)


def alvo(arq):
    """O que vale a pena guardar no lugar do atalho: o executável dele, ou o endereço da loja. {} se é para abrir o atalho mesmo."""
    ext = Path(arq).suffix.lower()
    try:
        if ext == ".lnk":
            r = ler_lnk(arq)
            if r and Path(r["exe"]).suffix.lower() == ".exe" and os.path.isfile(r["exe"]):
                return r
        elif ext == ".url":
            u = ler_url(arq)
            if DE_LOJA.match(u):
                return {"abrir": u}
    except OSError:
        pass
    return {}

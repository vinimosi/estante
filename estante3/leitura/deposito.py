"""Onde os capítulos baixados ficam: nomes de arquivo, CBZ com ComicInfo.xml, conferência e Lixeira.

<pasta>/Baixados/Nome da obra [código]/Cap. 0012,5 - Título [código].cbz
<pasta>/.temporario/<código>/0001.jpg    só enquanto o capítulo está incompleto"""
import ctypes
import hashlib
import os
import re
import shutil
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from ..nucleo.lugares import trocar
from .motor import Falha

BAIXADOS, TEMP = "Baixados", ".temporario"
RESERVADOS = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\.|$)", re.I)
SIMPLES = re.compile(r"\s*(?:(?:vol(?:ume)?\.?|season|temporada)\s*\d+\s*)?(?:chapter|chap|cap[ií]tulo|cap|ch|episode|episódio|ep)?\.?\s*[\d.,]+\s*[:.\-–]*\s*", re.I)


def codigo(*partes, n=6):
    return hashlib.sha256("|".join(map(str, partes)).encode()).hexdigest()[:n]


def nome_seguro(t, n=80):
    """Um nome que serve no Windows, no macOS e no Linux."""
    t = re.sub(r"\s+", " ", re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', " ", str(t or ""))).strip()[:n]
    while len(t.encode("utf-8", "replace")) > 200:
        t = t[:-1]
    t = re.sub(r"[. ]+$", "", t.encode("utf-8", "ignore").decode()).lstrip(". ") or "Sem nome"
    return "_" + t if RESERVADOS.match(t) else t


def pasta_da_obra(serie, nome):
    return f"{nome_seguro(nome)} [{codigo(serie)}]"


def arquivo_do_capitulo(cap, nome, chave):
    """cap: temporada, volume, numero e rotulo. nome: como a fonte chama o capítulo."""
    if cap["numero"] is None:
        base = nome_seguro(cap["rotulo"])
    else:
        inteiro, _, resto = f"{cap['numero']:.10g}".partition(".")
        base = (f"T{cap['temporada']} " if cap["temporada"] else "") + (f"Vol. {cap['volume']:g} " if cap["volume"] else "") + f"Cap. {inteiro:0>4}" + (f",{resto}" if resto else "")
        titulo = SIMPLES.sub("", nome or "", count=1).strip(" -–:.")
        if titulo:
            base = nome_seguro(f"{base} - {titulo}")
    return f"{base} [{codigo(chave, n=4)}].cbz"


def caber(base, obra, arq):
    """O Windows recusa caminhos com mais de 259 letras: o que sobra sai dos nomes, nunca do código no fim."""
    sobra = len(str(base / BAIXADOS / obra / arq)) - 250
    for i, minimo in ((1, 24), (0, 24)):
        if sobra > 0:
            t = [obra, arq][i]
            fim = re.search(r" \[\w+\](\.cbz)?$", t)[0]
            corta = min(sobra, max(0, len(t) - len(fim) - minimo))
            novo = nome_seguro(t[:len(t) - len(fim) - corta]) + fim
            obra, arq = (novo, arq) if i == 0 else (obra, novo)
            sobra -= corta
    if sobra > 0:
        raise Falha("pasta", "caminho comprido demais")
    return obra, arq


def comic_info(d):
    """O padrão que outros leitores de quadrinhos entendem. O que a Estante não sabe não é escrito."""
    r = ET.Element("ComicInfo", {"xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance", "xmlns:xsd": "http://www.w3.org/2001/XMLSchema"})
    for k, v in d.items():
        if v not in (None, ""):
            ET.SubElement(r, k).text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", "", str(v))
    return b'<?xml version="1.0" encoding="utf-8"?>\n' + ET.tostring(r, encoding="utf-8")


def resumo(bruto):
    return hashlib.sha256(bruto).hexdigest()


def resumo_do_arquivo(p):
    with open(p, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fechar_cbz(temp, paginas, info, destino):
    """paginas: [(nome do arquivo na pasta temporária, sha256)]. Escreve, reabre, confere e só então dá o nome certo."""
    parte = temp / "capitulo.cbz.parte"
    with open(parte, "wb") as f:
        with zipfile.ZipFile(f, "w", zipfile.ZIP_STORED) as z:  # as imagens já vêm comprimidas
            z.writestr("ComicInfo.xml", info)
            for nome, _ in paginas:
                z.write(temp / nome, nome)
        f.flush()
        os.fsync(f.fileno())
    if paginas_do_cbz(parte) != {n: s for n, s in paginas}:
        parte.unlink(missing_ok=True)
        raise Falha("arquivo", "o CBZ não conferiu")
    destino.parent.mkdir(parents=True, exist_ok=True)
    tamanho = parte.stat().st_size
    trocar(parte, destino)
    return tamanho


FOTO = re.compile(r"\.(jpe?g|png|webp|gif|avif)$", re.I)


def paginas_do_cbz(p):
    """{página: sha256}, lendo tudo (o que confere também o CRC). None se o arquivo não abre."""
    try:
        with zipfile.ZipFile(p) as z:
            return {n: resumo(z.read(n)) for n in z.namelist() if FOTO.search(n)}
    except (OSError, zipfile.BadZipFile, RuntimeError, EOFError, ValueError):
        return None


def olhar_cbz(p, bytes_):
    """Olhada rápida, sem ler as páginas: "ausente", "estragado" ou None."""
    try:
        if p.stat().st_size != bytes_:
            return "estragado"
        with zipfile.ZipFile(p) as z:
            return None if any(FOTO.search(n) for n in z.namelist()) else "estragado"
    except FileNotFoundError:
        return "ausente"
    except (OSError, zipfile.BadZipFile, ValueError):
        return "estragado"


def livre(p):
    """Bytes livres no disco desta pasta, mesmo que ela ainda não exista."""
    p = Path(p)
    while not p.exists() and p != p.parent:
        p = p.parent
    return shutil.disk_usage(p).free


class _Op(ctypes.Structure):
    _fields_ = [("hwnd", ctypes.c_void_p), ("wFunc", ctypes.c_uint), ("pFrom", ctypes.c_void_p), ("pTo", ctypes.c_wchar_p), ("fFlags", ctypes.c_ushort), ("falhou", ctypes.c_int), ("mapa", ctypes.c_void_p), ("titulo", ctypes.c_wchar_p)]


def para_lixeira(caminhos):
    """Manda para a Lixeira do Windows. Num disco sem Lixeira, é o Windows que pergunta antes de apagar."""
    l = [str(Path(c)) for c in caminhos if Path(c).exists()]
    if l:
        nomes = ctypes.create_unicode_buffer("\0".join(l) + "\0")  # a lista acaba com dois zeros
        op = _Op(None, 3, ctypes.addressof(nomes), None, 0x40 | 0x10 | 0x4 | 0x400 | 0x4000, 0, None, None)
        if ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) or op.falhou:
            raise OSError("o Windows não moveu para a Lixeira")

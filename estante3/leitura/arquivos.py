"""As páginas de um arquivo ou pasta: imagens soltas, CBZ, CBR (RAR e 7z) e PDF. Só lê: o que precisa ser descompactado vai para o cache.

abrir(caminho, cache) devolve um objeto com `nomes`, `ler(i)` e `medidas()`."""
import asyncio
import hashlib
import io
import os
import re
import shutil
import subprocess
import threading
import time
import zipfile
from pathlib import Path

from PIL import Image

from .motor import IMAGEM, Falha

FOTOS = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif")
QUADRINHOS = (".cbz", ".zip", ".cbr", ".rar", ".cb7", ".pdf")
ABERTO, ENTRADAS, PDF = 3 << 30, 20_000, 500 << 20  # limites: o que um arquivo pode ocupar aberto, quantos itens, e o maior PDF
TAR = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/tar.exe"  # vem no Windows e lê RAR e 7z


def natural(t):
    return [(0, int(x), "") if x.isdigit() else (1, 0, x.casefold()) for x in re.split(r"(\d+)", str(t)) if x]


def medir(f):
    """(largura, altura) só pelo começo da imagem, ou None. Foto deitada pelo celular vem de pé, como o navegador mostra."""
    try:
        with Image.open(f) as im:
            l, a = im.size
            return (a, l) if im.getexif().get(274, 1) in (5, 6, 7, 8) else (l, a)
    except Exception:  # cada formato tem os erros dele
        return None


class Pasta:
    def __init__(self, p, fundo=False):
        """fundo: olha também as pastas de dentro (arquivo descompactado)."""
        self.p = Path(p)
        if fundo:
            l = [Path(d, n) for d, _, ns in os.walk(p) for n in ns]
            l = [x.relative_to(p).as_posix() for x in l if not x.is_symlink()]
        else:
            l = [x.name for x in os.scandir(p) if x.is_file() and not x.is_symlink()]
        self.nomes = _fotos(l)

    def ler(self, i):
        f = self.p / self.nomes[i]
        if f.stat().st_size > IMAGEM:
            raise Falha("arquivo")
        return f.read_bytes()

    def medidas(self):
        return [medir(self.p / n) for n in self.nomes]


class Zip:
    """Abre e fecha a cada pedido: o arquivo nunca fica preso, e a pessoa pode mover ou apagar."""

    def __init__(self, p):
        self.p = p
        with zipfile.ZipFile(p) as z:
            if len(z.infolist()) > ENTRADAS:
                raise Falha("arquivo", "grande demais")
            self.nomes = _fotos(x.filename for x in z.infolist() if not x.is_dir())

    def ler(self, i):
        with zipfile.ZipFile(self.p) as z:
            if z.getinfo(self.nomes[i]).file_size > IMAGEM:
                raise Falha("arquivo")
            return z.read(self.nomes[i])

    def medidas(self):
        l = []
        with zipfile.ZipFile(self.p) as z:
            for n in self.nomes:
                try:
                    with z.open(n) as f:
                        l.append(medir(f) if z.getinfo(n).file_size <= IMAGEM else None)
                except (zipfile.BadZipFile, RuntimeError, OSError, NotImplementedError):
                    l.append(None)
        return l


class Pdf:
    """Pelo leitor de PDF do próprio Windows. As páginas viram imagens na hora de mostrar."""

    def __init__(self, p):
        try:
            from winrt.windows.data.pdf import PdfDocument, PdfPageRenderOptions
            from winrt.windows.storage.streams import DataReader, DataWriter, InMemoryRandomAccessStream
        except ImportError:
            raise Falha("pdf") from None
        if Path(p).stat().st_size > PDF:
            raise Falha("arquivo", "PDF grande demais")
        self._opcoes, self._leitor, self._memoria, self._trava = PdfPageRenderOptions, DataReader, InMemoryRandomAccessStream, threading.Lock()

        async def abre():
            m = InMemoryRandomAccessStream()
            w = DataWriter(m)
            w.write_bytes(Path(p).read_bytes())
            await w.store_async()
            w.detach_stream()
            m.seek(0)
            return await PdfDocument.load_from_stream_async(m)
        try:
            self.doc = asyncio.run(abre())
        except OSError as e:  # estragado ou com senha
            raise Falha("arquivo", type(e).__name__) from None
        self.nomes = [str(i + 1) for i in range(self.doc.page_count)]

    def _largura(self, s):
        """Letra pequena precisa de resolução; página enorme não pode encher a memória."""
        l = min(max(1600, s.width * 2), 2600)
        return int(l * min(1, (40e6 / max(1, l * l * s.height / max(1, s.width))) ** .5)) or 1

    def ler(self, i, largura=None):
        async def desenha():
            pg, op, m = self.doc.get_page(i), self._opcoes(), self._memoria()
            op.destination_width = largura or self._largura(pg.size)
            await pg.render_with_options_to_stream_async(m, op)
            r = self._leitor(m.get_input_stream_at(0))
            await r.load_async(m.size)
            b = bytearray(m.size)
            r.read_bytes(b)
            return bytes(b)
        with self._trava:
            try:
                return asyncio.run(desenha())
            except OSError as e:
                raise Falha("arquivo", type(e).__name__) from None

    def medidas(self):
        l = []
        for i in range(self.doc.page_count):
            s = self.doc.get_page(i).size
            n = self._largura(s)
            l.append((n, max(1, round(n * s.height / max(1, s.width)))))
        return l


def _fotos(nomes):
    return sorted((n for n in nomes if Path(n).suffix.lower() in FOTOS and "__MACOSX" not in n and not Path(n).name.startswith("._")), key=natural)


def sete_zip():
    return next((c for c in map(os.path.expandvars, (r"%ProgramFiles%\7-Zip\7z.exe", r"%ProgramFiles(x86)%\7-Zip\7z.exe")) if os.path.exists(c)), None) or shutil.which("7z")


def _rodar(*a):
    try:
        r = subprocess.run([str(x) for x in a], capture_output=True, timeout=180, creationflags=0x08000000, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None


def _abrir_em(pasta, *a):
    """Descompacta olhando o que sai: a lista do arquivo pode mentir sobre os tamanhos. None quando o programa não conseguiu."""
    def cabe():
        n = t = 0
        for d, ds, fs in os.walk(pasta):
            n += len(ds) + len(fs)
            for f in fs:
                try:
                    t += os.lstat(os.path.join(d, f)).st_size
                except OSError:
                    pass
        return n <= ENTRADAS and t <= ABERTO
    try:
        pr = subprocess.Popen([str(x) for x in a], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000)
    except OSError:
        return None
    try:
        ate = time.time() + 180
        while pr.poll() is None:
            try:
                pr.wait(.3)
            except subprocess.TimeoutExpired:
                pass
            if not cabe():
                raise Falha("arquivo", "grande demais")
            if time.time() > ate:
                return None
        if not cabe():
            raise Falha("arquivo", "grande demais")
        return True if pr.returncode == 0 else None
    finally:
        if pr.poll() is None:
            pr.kill()
            pr.wait(10)


def _descompactar(p, cache):
    """RAR e 7z: tudo de uma vez para o cache, porque tirar uma página por vez relê o arquivo inteiro."""
    s = p.stat()
    casa = Path(cache) / ("arquivo-" + hashlib.sha256(f"{p}|{s.st_size}|{s.st_mtime_ns}".encode()).hexdigest()[:24])
    if casa.is_dir():
        os.utime(casa)
        return casa
    parte = casa.with_name(f"{casa.name}.{os.getpid()}-{threading.get_ident()}.parte")
    parte.mkdir(parents=True)
    try:
        certo = False
        l = _rodar(TAR, "-tvf", p) if TAR.exists() else None
        if l is not None:
            itens = [x.split(None, 5) for x in l.splitlines() if x[:1] == "-"]
            if len(itens) > ENTRADAS or sum(int(x[4]) for x in itens if len(x) > 4 and x[4].isdigit()) > ABERTO:
                raise Falha("arquivo", "grande demais")
            certo = _abrir_em(parte, TAR, "-xf", p, "-C", parte) is not None
        if not certo and sete_zip():
            shutil.rmtree(parte)
            parte.mkdir()
            l = _rodar(sete_zip(), "l", "-slt", "-ba", "-p", "--", p)
            tam = [int(x) for x in re.findall(r"^Size = (\d+)$", l or "", re.M)]
            if l is None or len(tam) > ENTRADAS or sum(tam) > ABERTO:
                raise Falha("arquivo")
            certo = _abrir_em(parte, sete_zip(), "x", "-y", "-p", f"-o{parte}", "--", p) is not None
        if not certo:
            raise Falha("arquivo" if sete_zip() else "sete_zip")
        try:
            os.replace(parte, casa)
        except OSError:
            if not casa.is_dir():  # outro pedido chegou antes
                raise Falha("arquivo") from None
        return casa
    finally:
        shutil.rmtree(parte, ignore_errors=True)


def abrir(p, cache):
    p = Path(p)
    try:
        if p.is_dir():
            return Pasta(p)
        if p.suffix.lower() == ".pdf":
            return Pdf(p)
        if zipfile.is_zipfile(p):  # pelo conteúdo: há .cbr que é um zip
            return Zip(p)
        return Pasta(_descompactar(p, cache), fundo=True)
    except FileNotFoundError:
        raise Falha("lugar") from None
    except (OSError, zipfile.BadZipFile, ValueError):
        raise Falha("arquivo") from None

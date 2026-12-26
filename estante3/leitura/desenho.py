"""O que o motor das extensões não abre sozinho: WebP, AVIF e PDF. A imagem chega e sai pela pasta de troca, e quem abre é o que a
Estante já usa para as páginas (Pillow e o leitor de PDF do Windows)."""
import io
import os
import tempfile
import warnings
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

from .motor import Falha, nome_de_troca, recolher, tipo_da_imagem

PONTOS = 24_000_000  # o mesmo limite do motor (Desenho.kt): 96 MB na memória
_fila = ThreadPoolExecutor(2, "desenho")


def deixar(pasta, b):
    """Um arquivo para o motor pegar. O nome é novo e não pode existir: um atalho posto ali por uma extensão não é seguido."""
    nome = nome_de_troca()
    with open(pasta / nome, "xb") as f:
        f.write(b)
    return nome


def pedido(pasta, m, responder):
    """Uma mensagem {"imagem": n, "faz": …} do motor. Não espera: quem responde é a fila."""
    _fila.submit(_fazer, pasta, m, responder)


def _fazer(pasta, m, responder):
    r = {"imagem": m.get("imagem")}
    try:
        nome = str(m["arquivo"])
        if not nome.isalnum():
            raise Falha("extensao", "nome de arquivo")
        r.update(FAZ[m["faz"]](pasta, recolher(pasta / nome), m))
    except Exception as e:  # cada formato tem os erros dele
        r["erro"] = (e.detalhe or str(e)) if isinstance(e, Falha) else type(e).__name__
    try:
        responder(r)
    except Falha:
        pass  # o motor fechou no meio


def _aberta(b, so_medir=False):
    if not tipo_da_imagem(b):
        raise Falha("imagem", "o que veio não é uma imagem")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", Image.DecompressionBombWarning)
        with Image.open(io.BytesIO(b)) as im:
            if im.width * im.height > PONTOS:
                raise Falha("imagem", f"grande demais: {im.width} por {im.height}")
            return im.size if so_medir else im.convert("RGBA")


def _pontos(pasta, im):
    return {"largura": im.width, "altura": im.height, "arquivo": deixar(pasta, im.tobytes())}


def _medir(pasta, b, m):
    l, a = _aberta(b, True)
    return {"largura": l, "altura": a}


def _pdf(b, f):
    from .arquivos import Pdf
    fd, p = tempfile.mkstemp(".pdf", "estante-")  # fora da pasta de troca: as extensões não alcançam
    try:
        with open(fd, "wb") as a:
            a.write(b)
        return f(Pdf(p))
    finally:
        os.unlink(p)


def _paginas(pasta, b, m):
    # o Windows conta em 96 por polegada, e o Android em 72
    return _pdf(b, lambda d: {"paginas": [[max(1, round(s.width * .75)), max(1, round(s.height * .75))] for s in (d.doc.get_page(i).size for i in range(min(d.doc.page_count, 5000)))]})


def _pagina(pasta, b, m):
    l, a, i = int(m["largura"]), int(m["altura"]), int(m["pagina_pdf"])
    if l < 1 or a < 1 or l * a > PONTOS:
        raise Falha("imagem", "medidas estranhas")
    im = _aberta(_pdf(b, lambda d: d.ler(i, l)))
    return _pontos(pasta, im if im.size == (l, a) else im.resize((l, a)))


FAZ = {"medir": _medir, "abrir": lambda pasta, b, m: _pontos(pasta, _aberta(b)), "pdf": _paginas, "pagina": _pagina}

"""Ler uma resposta da internet inteira, ou não ler. Usado por todas as partes que saem para fora.
Quando a conexão cai no meio, o Python às vezes dá um erro que não é de rede e às vezes entrega metade como se fosse tudo. Aqui os dois viram ConnectionError, que é um OSError como os outros."""
import http.client
import urllib.request
from contextlib import contextmanager


@contextmanager
def caiu():
    try:
        yield
    except http.client.HTTPException as e:
        raise ConnectionError(f"a resposta veio cortada ({type(e).__name__})") from e


def conferir(r):
    """Depois da última leitura: falta algo do tamanho que ele prometeu?"""
    if getattr(r, "length", None):
        raise ConnectionError("a resposta veio pela metade")


def ler(pedido, prazo, limite, abre=None):
    """O corpo, até limite + 1 bytes."""
    with caiu(), (abre or urllib.request.urlopen)(pedido, timeout=prazo) as r:
        b = r.read(limite + 1)
        if len(b) <= limite:
            conferir(r)
    return b

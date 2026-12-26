"""Uma página só conta depois de aberta de verdade, do começo ao fim. Fonte que manda um aviso, um HTML ou meia imagem não engana a fila."""
import io
import warnings

from PIL import Image

from .motor import IMAGEM, Falha, tipo_da_imagem

PONTOS = 150_000_000  # uma tira de 1.600 por 60.000 tem 96 milhões
TIPOS = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif", "image/avif": ".avif"}


def conferir(bruto):
    """Devolve (extensão, largura, altura) ou dá Falha("imagem")."""
    tipo = tipo_da_imagem(bruto)
    if not tipo:
        raise Falha("imagem", "o que veio não é uma imagem")
    if len(bruto) > IMAGEM:
        raise Falha("imagem", "grande demais")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)  # o limite daqui é conferido antes de abrir tudo
            with Image.open(io.BytesIO(bruto)) as im:
                l, a = im.size
                if not l or not a or l * a > PONTOS:
                    raise Falha("imagem", f"medidas estranhas: {l} por {a}")
                im.load()
    except Falha:
        raise
    except Exception as e:  # cada formato tem os erros dele
        raise Falha("imagem", type(e).__name__) from None
    return TIPOS[tipo], l, a

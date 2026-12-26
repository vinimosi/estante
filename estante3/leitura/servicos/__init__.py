"""As contas onde a pessoa guarda a lista dela. Cada serviço fala o mesmo contrato, e quem decide o que vale é o `sinc.py`.

Um item é {"lista", "cap", "nota", "volume", "titulo"}: o que está lá, nas palavras da Estante. Nota None: sem nota."""
import json
import math
import urllib.error
import urllib.request

from ... import VERSAO
from ...nucleo import internet
from ..proprias import Passa, Ritmo


class Vencido(Exception):
    """O serviço não aceita mais o acesso: a pessoa precisa entrar de novo."""


class ForaDoAr(Exception):
    """Sem internet, serviço fora do ar ou pedido demais. espera: segundos até valer tentar de novo."""

    def __init__(self, porque, espera=300):
        super().__init__(porque)
        self.espera = espera


class Recusou(Exception):
    """O serviço entendeu e disse não. O texto é o motivo que ele deu."""

    def __init__(self, motivo, codigo=0):
        super().__init__(motivo)
        self.codigo = codigo


class _SemDesvio(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None  # o acesso nunca segue para outro endereço


_abre = urllib.request.build_opener(_SemDesvio)


def baixar(metodo, url, corpo=None, cabecalhos=None, prazo=30):
    """O ponto único de internet das contas. Devolve os bytes."""
    r = urllib.request.Request(url, data=corpo, method=metodo, headers={"User-Agent": f"Estante/{VERSAO}", "Accept": "application/json", **(cabecalhos or {})})
    return internet.ler(r, prazo, 20_000_000, _abre.open)


class Servico:
    chave = nome = coluna = ""
    PAUSA = 1.0

    def __init__(self, cofre):
        self.cofre, self.ritmo = cofre, Ritmo(self.PAUSA)

    def ligado(self):
        return self.cofre.ler(self.chave) is not None

    def _pedir(self, metodo, url, corpo=None, cabecalhos=None):
        """Um pedido, com os problemas traduzidos. Nunca escreve no registro o que foi nem o que veio."""
        with self.ritmo.vez(Passa(180)):
            try:
                b = baixar(metodo, url, corpo, cabecalhos)
            except urllib.error.HTTPError as e:
                if e.code == 401:
                    raise Vencido() from None
                if e.code in (403, 429) or e.code >= 500:
                    espera = str(e.headers.get("Retry-After") or "")
                    raise ForaDoAr(f"erro {e.code}", min(int(espera), 86400) if espera.isdigit() else 900 if e.code < 500 else 300) from None
                raise Recusou(_motivo(e), e.code) from None
            except OSError as e:  # sem internet, tempo esgotado, conexão cortada
                raise ForaDoAr(type(e).__name__) from None
        try:
            r = json.loads(b) if b.strip() else {}
        except ValueError:
            r = None
        if not isinstance(r, dict):
            raise ForaDoAr("resposta estranha")
        return r

    # o que o serviço consegue guardar: capítulo inteiro, e a nota no passo dele
    def cap(self, x):
        return int(math.floor(x or 0))

    def nota(self, x):
        return x or None


def _motivo(e):
    try:
        d = json.loads(e.read(100_000).decode("utf-8", "replace") or "{}")
    except (OSError, ValueError):
        return ""
    if not isinstance(d, dict):
        return ""
    return str(d.get("reason") or d.get("message") or d.get("error") or "")[:300]


def numero(x):
    return x if type(x) in (int, float) and x >= 0 else 0

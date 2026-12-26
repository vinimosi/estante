"""Pedidos ao LRCLIB e ao MusicBrainz: um de cada vez, com pausa, dizendo quem pergunta e esperando quando eles pedem."""
import json
import threading
import time
import urllib.error
import urllib.request

from .. import VERSAO
from ..nucleo import internet

CONTATO = "https://github.com/vinimosi/estante"  # os dois serviços pedem uma página do programa; a usuária autorizou esta
AGENTE = f"Estante/{VERSAO} ( {CONTATO} )"  # o formato que o MusicBrainz pede


DE_NOVO = (2, 5, 10, 20)


class SemRede(Exception):
    pass


class _Cheio(Exception):
    pass


def baixar(url):
    """Separado para os testes trocarem."""
    return internet.ler(urllib.request.Request(url, headers={"User-Agent": AGENTE, "Accept": "application/json"}), 15, 5_000_000)


class Lugar:
    def __init__(self, nome, pausa):
        self.nome, self.pausa, self.livre_em, self._trava = nome, pausa, 0.0, threading.Lock()

    def pedir(self, url):
        """O que o serviço respondeu, ou None se ele disse que não tem."""
        for depois in (*DE_NOVO, None):
            try:
                return self._um(url)
            except _Cheio as e:  # o servidor deles está cheio agora: insiste poucas vezes, esperando cada vez mais
                if depois is None:
                    raise SemRede(f"{self.nome} está cheio agora.") from e
                time.sleep(depois)

    def _um(self, url):
        with self._trava:
            falta = self.livre_em - time.time()
            if falta > 5:
                raise SemRede(f"{self.nome} pediu para esperar um pouco.")
            if falta > 0:
                time.sleep(falta)
            espera = self.pausa
            try:
                return json.loads(baixar(url).decode("utf-8"))
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return None
                if e.code in (429, 503):
                    try:
                        espera = min(3600.0, max(self.pausa, float(e.headers.get("Retry-After"))))
                    except (TypeError, ValueError, AttributeError):
                        espera = 60.0
                    if e.code == 503 and espera <= 5:
                        raise _Cheio from e
                raise SemRede(f"{self.nome} não respondeu agora.") from e
            except (OSError, ValueError) as e:
                raise SemRede(f"{self.nome} não respondeu agora.") from e
            finally:
                self.livre_em = time.time() + espera

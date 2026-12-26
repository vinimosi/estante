"""O programa de verdade (Estante3.pyw), com o mundo de fora de mentira: o painel de música do Windows, a letra, o disco e a conta do MangaUpdates.
Aberto por testar_fluxos.py. O que "toca" e o que está na conta ficam em arquivos, para sobreviver ao fechar e abrir."""
import json
import os
import runpy
import sys
import threading
import time
import urllib.error
import urllib.parse
from pathlib import Path

PROGRAMA = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(PROGRAMA), str(Path(__file__).parent)]
import socket  # noqa: E402

_real = socket.getaddrinfo


def so_aqui(host, *a, **k):
    if (host.decode() if isinstance(host, bytes) else host) not in (None, "", "127.0.0.1", "localhost", "::1"):
        raise socket.gaierror("os testes não usam a internet")
    return _real(host, *a, **k)


socket.getaddrinfo = so_aqui
from contas_falsas import Falsos  # noqa: E402
from estante3 import servidor  # noqa: E402
from estante3.jogos import lojas, servico as jogos, wand  # noqa: E402
from estante3.leitura.servicos import mangaupdates as M  # noqa: E402
from estante3.musica import discos, letras, painel, rede  # noqa: E402
from estante3.nucleo import lugares  # noqa: E402

FORA = Path(os.environ["ESTANTE3_FORA"])
CONTA, TOCA = FORA / "conta.json", FORA / "tocando.json"


class Conta(Falsos):
    def __call__(self, *a, **k):
        if CONTA.exists():
            self.mu = {int(i): v for i, v in json.loads(CONTA.read_text("utf-8")).items()}
        try:
            return super().__call__(*a, **k)
        finally:
            novo = CONTA.with_suffix(f".{threading.get_ident()}")
            novo.write_text(json.dumps(self.mu), "utf-8")
            lugares.trocar(novo, CONTA)  # quem lê nunca vê o arquivo pela metade


def ler(quer=lambda s: False):
    try:
        t = json.loads(TOCA.read_text("utf-8"))
    except (OSError, ValueError):
        return []
    return [{"app": "Spotify.exe", "titulo": "Maré", "artista": "Aurora Sul", "album": "Cartas ao Litoral", "atual": True, "tipo": "", "status": t["status"], "posicao": 0.0, "duracao": 200.0,
             "atualizado": t["desde"], "ritmo": 1.0, "botoes": {"tocar": True, "pausar": True, "anterior": True, "proximo": True, "posicao": True}}]


def baixar(url):
    u = urllib.parse.urlparse(url)
    artista = [{"name": "Aurora Sul", "artist": {"id": "0a1b2c3d-1111-2222-3333-444455556666"}}]
    if u.path in ("/api/get", "/api/search"):
        r = {"id": 1, "trackName": "Maré", "artistName": "Aurora Sul", "albumName": "Cartas ao Litoral", "duration": 200, "plainLyrics": "\n".join(f"Verso de teste número {i}" for i in range(12)), "instrumental": False,
             "syncedLyrics": "\n".join(f"[00:{i * 5:02d}.00] Verso de teste número {i}" for i in range(12))}
        r = r if u.path == "/api/get" else [r]
    elif u.path == "/ws/2/recording":
        r = {"recordings": [{"title": "Maré", "length": 200000, "artist-credit": artista, "releases": [{"title": "Cartas ao Litoral", "date": "2022", "status": "Official",
             "release-group": {"id": "9a1b2c3d-1111-2222-3333-444455556666", "primary-type": "Album", "secondary-types": []}}]}]}
    elif u.path.startswith("/ws/2/artist/"):
        r = {"name": "Aurora Sul", "type": "Group", "country": "BR", "life-span": {"begin": "2012"}, "relations": []}
    elif u.path.startswith("/ws/2/release-group/"):
        r = {"first-release-date": "2022-05-02"}
    else:
        raise urllib.error.HTTPError(url, 404, "não", {}, None)
    return json.dumps(r).encode()


Conta()
jogos.escolher = lambda *_: (FORA / "escolha.txt").read_text("utf-8")  # nunca a janela de escolher do Windows
M.MangaUpdates.PAUSA = M.ESPERA = 0
painel.ler, painel.comando, painel.motivo = ler, lambda *_: False, lambda: ""
lojas.ler, lojas.steam_pasta, wand.vigiar_passo = lambda loja: {"encontrada": False, "jogos": []}, lambda: "", lambda js: None  # nada das lojas deste PC
ligar, jogos.Jogos.ligar = jogos.Jogos.ligar, lambda self, olhar=True: ligar(self)
rede.baixar, letras.LRCLIB.pausa, discos.MB.pausa = baixar, 0, 0
criar_ = servidor.criar


def criar(*a, **k):
    app = criar_(*a, **k)
    app.estante.musica.ligar()
    app.estante.sinc.ligar()
    return app


servidor.criar = criar
sys.argv = [str(PROGRAMA / "Estante3.pyw")]
runpy.run_path(sys.argv[0], run_name="__main__")

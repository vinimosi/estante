"""Importado antes do app em todos os testes: nada abre de verdade no computador.
No Linux isso já não acontecia (não existe os.startfile), mas no Windows o "Jogar" abria a loja de verdade,
"Abrir pasta" abria o Explorer e a janela de leitura abria o Edge. Aqui tudo isso só é anotado em ABERTOS."""
import atexit
import os
import socket
import tempfile
import webbrowser
from pathlib import Path

import caminhos

# ---- os testes nunca usam os dados de verdade
_dados = os.environ.get("ESTANTE_DATA") or os.path.join(os.environ.get("APPDATA") or str(Path.home()), "Estante")
_pode = [os.environ.get("ESTANTE_TESTES_SAIDA") or os.path.join(tempfile.gettempdir(), "estante-testes"), tempfile.gettempdir()]
if not any(Path(p).resolve() in Path(_dados).resolve().parents for p in _pode):
    raise SystemExit(f"FALHOU: este teste usaria os dados de verdade ({_dados}). Defina ESTANTE_DATA antes de importar.")

# ---- nem a internet: só este computador. O que tentar sair fica em PARA_FORA e aparece no fim do teste
PARA_FORA = []
_getaddrinfo = socket.getaddrinfo


def _so_aqui(host, *a, **k):
    nome = host.decode() if isinstance(host, bytes) else host
    if nome not in (None, "", "127.0.0.1", "localhost", "::1", "0.0.0.0"):
        PARA_FORA.append(nome)
        raise socket.gaierror(f"os testes não usam a internet ({nome})")
    return _getaddrinfo(host, *a, **k)


socket.getaddrinfo = _so_aqui
atexit.register(lambda: PARA_FORA and print(f"[rede] {len(PARA_FORA)} pedido(s) barrado(s): {', '.join(sorted(set(PARA_FORA)))}"))

# ---- nem as lojas e os programas deste PC: quem precisa de lojas monta um PC de mentira antes (falso_pc.aplicar)
import lojas  # noqa: E402

if type(lojas.REG).__module__ == "lojas":
    lojas.REG = lojas.SemRegistro()
    lojas.unidades = lambda: []
    lojas.env = lambda nome, padrao="": ""
    lojas.LEITORES = {k: (lambda: {"encontrada": False, "jogos": []}) for k in lojas.LEITORES}

ABERTOS = []

os.startfile = lambda alvo, *a, **k: ABERTOS.append(str(alvo))
webbrowser.open = lambda url, *a, **k: ABERTOS.append(url)
caminhos.navegador_app = lambda *a, **k: ""  # sem Edge/Chrome no modo app: cai no webbrowser.open acima

# ---- nem o que está tocando neste PC: o painel de mídia do Windows começa vazio, e nenhum teste mexe na música
import tocando  # noqa: E402
tocando._ler_sessoes = lambda querem_capa: []
tocando._comando = lambda *a, **k: False

# A tela de boas-vindas da instalação nova atrapalharia os testes da tela. O testar_boas_vindas.py tira isto.
os.environ.setdefault("ESTANTE_SEM_BOAS_VINDAS", "1")
os.environ.setdefault("ESTANTE_SEM_VIGIA_MUSICA", "1")
os.environ.setdefault("ESTANTE_SEM_VIGIA_ATUALIZACAO", "1")  # nada de perguntar ao GitHub nos testes  # o histórico de músicas não lê o painel por trás nos testes

# Instalação nova começa sem sites de leitura. Nos testes, a pessoa de mentira já lê nos três sites conhecidos
# (o testar_config.py confere a instalação nova de verdade, sem nenhum).
import leitura  # noqa: E402
leitura.SITES_INICIAIS = tuple(s["chave"] for s in leitura.SITES_PADRAO)

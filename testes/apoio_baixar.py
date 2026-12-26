"""O que as duas suítes dos downloads usam: uma Estante nova com fontes de mentira, a Lixeira de mentira e os pedidos à tela."""
import errno
import json
import os
import random
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import zipfile
from collections import Counter
from pathlib import Path

from apoio import RAIZ, check, esperar, fim, montar_antiga
import baixador as BX
import fonte_falsa as FF
from estante3.leitura import deposito as D, downloads as B, imagens, repositorios as R, servico as S, unir as U
from estante3.leitura.motor import Falha
from estante3.nucleo import conversao
from estante3.nucleo.banco import Banco
from estante3.servidor import criar

AQUI = Path(__file__).parent
velha = montar_antiga()
REG, LIXO = RAIZ / "pedidos.txt", RAIZ / "lixeira"
LIXO.mkdir()
S.pasta_motor, R.SO_INTERNET = lambda: None, False


def lixeira(l):
    for x in map(Path, l):
        if x.exists():
            shutil.move(x, LIXO / f"{time.time_ns()}-{x.name}")


D.para_lixeira = lixeira
abriu = []
B.mostrar_no_explorador = abriu.append


def nova(nome, caps, fontes=None, demora=.0, trazer=True):
    p = RAIZ / nome
    conversao.trazer(velha, p) if trazer else p.mkdir()
    if not trazer:
        Banco(p / "estante.db").fechar()
    app = criar(p, velha)
    d = app.estante.downloads
    d.esperas = d.esperas_limite = (.02, .03, .04)
    fs = [BX.Paginas(k, RAIZ / f"{nome}.txt", demora) for k in caps]
    return app, app.estante, d, {f.id: f for f in fs}, BX.por(app.estante, fs, caps)


def pedidos(nome):
    p = RAIZ / f"{nome}.txt"
    return [x.split(" ", 1)[1] for x in p.read_text("utf-8").splitlines()] if p.exists() else []


def linhas(est, q="", *a):
    return [dict(r) for r in est.banco.ler().execute("SELECT * FROM baixados " + q, a)]


calmo = lambda est, d: esperar(lambda: not d.ativos and not linhas(est, "WHERE situacao IN ('fila','baixando')"), 20)
cliente = [None]


def usar(app):
    cliente[0] = app.test_client()


def ped(m, u, corpo=None):
    r = cliente[0].open("/api/downloads" + u if not u.startswith("/api") else u, method=m, base_url="http://127.0.0.1:8766", headers={"X-Estante": "1"}, **({"json": corpo} if corpo is not None else {}))
    return r.status_code, r.get_json(silent=True)

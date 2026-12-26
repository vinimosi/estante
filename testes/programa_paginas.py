"""O programa de verdade (Estante3.pyw), com uma porta a mais só para o teste: pede uma página invisível como uma extensão pediria.
Aberto por testar_pagina_programa.py. Os sites são de mentira, neste computador."""
import json
import os
import runpy
import sys
import threading
import time
from pathlib import Path

PROGRAMA = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(PROGRAMA)]
from flask import jsonify, request  # noqa: E402

from estante3 import servidor  # noqa: E402
from estante3.leitura import confirmar  # noqa: E402
from estante3.leitura.pagina import ponte  # noqa: E402
from estante3.leitura.pagina.edge import Edge  # noqa: E402

ponte.OCIOSO, ponte.OLHAR = float(os.environ.get("ESTANTE3_OCIOSO", 60)), .5
inicio = ponte.Paginas.__init__
ponte.Paginas.__init__ = lambda s, pasta, sessoes: inicio(s, pasta, sessoes, lambda p: Edge(p, lambda h, porta: ["127.0.0.1"] if h.endswith(".exemplo") else []))
criar_ = servidor.criar


def criar(*a, **k):
    app = criar_(*a, **k)
    F, abertas = app.estante.fontes, {}

    @app.post("/api/teste/pagina")
    def pagina():
        """Abre, carrega, lê o que está escrito e o cookie. Com fica, deixa aberta."""
        d, veio, chegou = request.get_json(), [], threading.Condition()

        def falar(m):
            with chegou:
                veio.append(m)
                chegou.notify_all()
            if m.get("chegou") == "pedido":
                lado.chegou({"pagina": 1, "faz": "responder", "n": m["n"], "segue": True})

        def espera(o_que, seg=30):
            acha = lambda: next((m for m in veio if m.get("chegou") in (o_que, "caiu")), None)
            with chegou:
                chegou.wait_for(acha, seg)
                return acha() or {}
        lado = F.paginas.lado(d.get("grupo", "comum"), falar, lambda b: "", lambda n: b"")
        lado.chegou({"pagina": 1, "faz": "abrir"})
        lado.chegou({"pagina": 1, "faz": "carregar", "url": d["url"]})
        r = espera("terminou")
        if r.get("chegou") == "terminou":
            lado.chegou({"pagina": 1, "faz": "executar", "n": 1, "js": "document.body.innerText+'|'+document.cookie"})
            r = espera("valor")
        abertas[d["url"]] = lado, veio
        if not d.get("fica"):
            lado.chegou({"pagina": 1, "faz": "fechar"})
        e = F.paginas.edge
        return jsonify({"chegou": r.get("chegou"), "porque": r.get("porque"), "texto": json.loads(r.get("json") or '""'), "navegador": e and e.cano.p.pid, "perfil": str(e.perfil) if e else ""})

    @app.get("/api/teste/navegador")
    def navegador():
        e = F.paginas.edge
        return jsonify({"pid": e.cano.p.pid if e else None, "caiu": [u for u, (l, v) in abertas.items() if any(m.get("chegou") == "caiu" for m in v)]})

    @app.post("/api/teste/sair")
    def sair():
        app.estante.atualizacao.sair()  # o mesmo caminho do "Fechar" do ícone
        return jsonify(True)

    @app.post("/api/teste/janela")
    def janela():
        """A janela do site (a de confirmar), sem aparecer na tela."""
        j = confirmar.Janela("about:blank", F.pasta / "janelas", ("--headless=new",))
        app.config["janela"] = j
        return jsonify({"pid": j.p.pid})
    return app


servidor.criar = criar
sys.argv = [str(PROGRAMA / "Estante3.pyw")]
runpy.run_path(sys.argv[0], run_name="__main__")

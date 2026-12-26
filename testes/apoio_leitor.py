"""O que as suítes do leitor usam: quadrinhos no computador, uma fonte da internet que cai, e o navegador."""
import base64
import io
import json
import os
import subprocess
import tempfile
import threading
import time
import zipfile
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from apoio import RAIZ, check, esperar, fim, montar_antiga  # noqa: F401
from estante3.leitura import arquivos as A, paginas as P, repositorios as R, servico as S
from estante3.leitura.motor import Falha
from estante3.nucleo import conversao
from estante3.servidor import criar

S.pasta_motor, R.SO_INTERNET = lambda: None, False  # sem motor nenhum
TELAS = Path(tempfile.gettempdir()) / "estante3-testes/telas"
TELAS.mkdir(parents=True, exist_ok=True)
velha, nova, HQ = montar_antiga(), RAIZ / "nova", RAIZ / "hq"
conversao.trazer(velha, nova)


def foto(l, a, cor, tipo="JPEG"):
    b = io.BytesIO()
    Image.new("RGB", (l, a), cor).save(b, tipo)
    return b.getvalue()


# a altura diz qual página é: 900 + número
pag = lambda i, larga=False: foto(1400 if larga else 600, 900 + i, (i * 20 % 255, 90, 120))
def cbz(p, fotos):
    p.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(p, "w") as z:
        for i, b in enumerate(fotos, 1):
            z.writestr(f"{i}.jpg", b)


M, W = HQ / "Papel", HQ / "Torre"
cbz(M / "Capítulo 10.cbz", [pag(i, i == 6) for i in range(1, 11)])
cbz(M / "Capítulo 11.cbz", [pag(i) for i in range(1, 5)])
cbz(M / "Capítulo 12.cbz", [pag(i) for i in range(1, 4)])
cbz(M / "Capítulo 15.cbz", [pag(i) for i in range(1, 4)])
cbz(W / "Capítulo 1.cbz", [foto(800, 5000 + i, (i * 25, 60, 90)) for i in range(1, 9)])
alta = Image.new("RGB", (400, 41000))
for y in range(0, 41000, 1000):
    alta.paste((y // 1000 * 6, 100, 0), (0, y, 400, y + 1000))
b = io.BytesIO()
alta.save(b, "PNG")
cbz(W / "Capítulo 2.cbz", [b.getvalue(), pag(2)])
cbz(W / "Capítulo 3.cbz", [pag(1), b"isto nao e imagem", pag(3)])
Image.new("RGB", (600, 900), "red").save(W / "Capítulo 4.pdf", save_all=True, append_images=[Image.new("RGB", (900, 600), "blue")])
(W / "Capítulo 5.cbz").write_bytes(b"estragado")
subprocess.run([str(A.TAR), "-a", "-cf", str(RAIZ / "x.7z"), "-C", str(RAIZ), "hq/Papel/Capítulo 11.cbz"], check=True)


class Online:
    """Uma fonte da internet: não diz as medidas, e pode cair."""
    idioma, sabe, id, nome = "pt-BR", frozenset(("buscar", "obra", "paginas", "imagem")), "rede", "Fonte de longe"

    def __init__(self):
        self.pedidos, self.falha, self.demora, self.agora, self.maximo, self.trava = [], None, 0, 0, 0, threading.Lock()

    def pedir(self, faz, dados=None, prazo=30, cancela=None):
        self.pedidos.append("lista")
        if self.falha:
            raise Falha(self.falha)
        return [{"url": str(i), "imagem": None} for i in range(1, 13)]

    def imagem(self, url, imagem, prazo):
        with self.trava:
            self.agora += 1
            self.maximo = max(self.maximo, self.agora)
        try:
            self.pedidos.append(url)
            time.sleep(self.demora)
            if self.falha:
                raise Falha(self.falha)
            return pag(int(url))
        finally:
            with self.trava:
                self.agora -= 1


app = criar(nova, velha)
est, c = app.estante, app.test_client()
longe = est.fontes.proprias["rede"] = Online()
est.fontes.propria("pc").pastas = lambda: [str(HQ)]


def ped(m, u, corpo=None):
    r = c.open(u, method=m, base_url="http://127.0.0.1:8766", headers={"X-Estante": "1"}, **({"json": corpo} if corpo is not None else {}))
    return r.status_code, r.get_json(silent=True) if r.is_json else r.data


um = lambda s, *a: est.banco.ler().execute(s, a).fetchone()[0]
obras = {o["titulo"]: o for o in est.fontes.propria("pc").pedir("buscar", {})["obras"]}
ids = {n: ped("POST", "/api/leitura/obras", {"fonte": "pc", "obra": obras[n], "nova": True})[1]["id"] for n in obras}
with est.banco.gravar() as g:
    g.execute("UPDATE series SET tipo='Mangá' WHERE id=?", (ids["Papel"],))
    g.execute("UPDATE series SET tipo='Manhwa' WHERE id=?", (ids["Torre"],))
    g.execute("INSERT INTO series (id, ordem, nome, aqui, disponivel) VALUES ('longe', 901, 'Longe', 1, 3)")
    of = g.execute("INSERT INTO obra_fontes (serie, fonte, chave, origem, principal) VALUES ('longe','rede','/o','pessoa',1)").lastrowid
    L = [g.execute("INSERT INTO caps (serie, numero, rotulo) VALUES ('longe',?,?)", (i, f"Capítulo {i}")).lastrowid for i in (1, 2)]
    for i, k in enumerate(L):
        g.execute("INSERT INTO edicoes (cap, obra_fonte, chave, nome, numero, ordem, acesso, na_fonte) VALUES (?,?,?,?,?,?,'livre','disponivel')", (k, of, f"/c{i}", f"c{i}", i + 1, i))
caps = {n: {int(x["numero"]): x["id"] for x in ped("GET", f"/api/serie/{ids[n]}")[1]["caps"]} for n in ids}
MG, TO = caps["Papel"], caps["Torre"]
ler = lambda k, q="": ped("GET", f"/api/ler/{k}{q}")
leitura = lambda k: um("SELECT leitura FROM caps WHERE id=?", k)
fora, erros = [], []
# páginas visíveis pela altura da imagem
NA_TELA = """() => { const c = document.querySelector('.pg')?.getBoundingClientRect(); if (!c) return []; return [...document.querySelectorAll('.fl img')].filter(i => { const r = i.getBoundingClientRect(); return r.bottom > c.top + 2 && r.top < c.bottom - 2; }).sort((a, b) => a.getBoundingClientRect().left - b.getBoundingClientRect().left).map(i => i.naturalHeight - 900); }"""


class Tela:
    """O navegador aberto na Estante, sem nenhum pedido para fora."""

    def __enter__(self):
        self.srv = make_server("127.0.0.1", 0, app, threaded=True)
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_port}/"
        self.p = sync_playwright().start()
        self.nav = self.p.chromium.launch()
        cx = self.nav.new_context(viewport={"width": 1200, "height": 800}, color_scheme="light", reduced_motion="reduce")
        cx.route("**/*", lambda r: r.continue_() if r.request.url.startswith((self.url, "data:")) else (fora.append(r.request.url), r.abort()))
        pg = self.pg = cx.new_page()
        pg.set_default_timeout(6000)
        pg.on("pageerror", lambda e: erros.append(str(e)))
        pg.on("console", lambda m: erros.append(m.text) if m.type == "error" and "502" not in m.text and "404" not in m.text else None)
        return self

    def __exit__(self, *a):
        if not a[0]:
            check(not fora and not erros, f"nenhum pedido para fora, e sem erros na página {erros[:3]} {fora[:2]}")
        self.nav.close()
        self.p.stop()
        self.srv.shutdown()

    def ate(self, f):
        return bool(self.pg.wait_for_function("() => " + f))

    def esperar(self, cond, seg=6):
        """Espera sem prender o navegador: os pedidos da página passam por este mesmo fio."""
        ate = time.time() + seg
        while time.time() < ate:
            if cond():
                return True
            self.pg.wait_for_timeout(50)
        return False

    def vejo(self, *n):
        """As páginas que estão na tela, da esquerda para a direita."""
        try:
            self.pg.wait_for_function(f"n => JSON.stringify(({NA_TELA})()) === n", arg=json.dumps(list(n), separators=(",", ":")), timeout=2500)
            return True
        except Exception:
            print("   esperava", n, "e vi", self.pg.evaluate(NA_TELA), self.pg.inner_text("#onde") if self.pg.locator("#onde").count() else "")
            return False

    def abre(self, k):
        self.pg.goto(self.url + f"#/ler/{k}")
        self.pg.wait_for_function("t => document.title.startsWith(t) && document.querySelector('.leitor .barra-l')", arg=um("SELECT rotulo FROM caps WHERE id=?", k))

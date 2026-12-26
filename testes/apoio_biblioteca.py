"""O começo das suítes de tela da biblioteca e das contas: 2.000 obras, os serviços de mentira e o navegador."""
import threading

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from apoio import RAIZ, check, esperar, fim, montar_antiga  # noqa: F401  (as suítes pegam daqui)
from contas_falsas import Falsos
from estante3.leitura import obras as O
from estante3.leitura.servicos import mal as A, mangaupdates as M
from estante3.nucleo import conversao
from estante3.servidor import criar

for x in (M.MangaUpdates, A.MyAnimeList):
    x.PAUSA = 0
M.ESPERA = 0
abertos, falsos = [], Falsos()
O.abrir_no_navegador = lambda u, *_: abertos.append(u)
velha, nova = montar_antiga(series=2001), RAIZ / "nova"
conversao.trazer(velha, nova)
app = criar(nova, velha)
est = app.estante
srv = make_server("127.0.0.1", 0, app, threaded=True)
srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL, FOTOS = f"http://127.0.0.1:{srv.server_port}/", RAIZ.parent / "telas"
FOTOS.mkdir(exist_ok=True)
est.catalogo = type("C", (), {"obra": lambda s, i: {"mu_id": i, "titulo": f"Obra {i}", "outros_nomes": [], "descricao": "Um resumo.", "generos": ["Action"], "autor": None, "situacao": None, "tipo": "Mangá", "ano": 2020, "nota": 7.1, "votos": 3, "pagina": None, "capa": None, "ultimo": 80}})()
est.sinc.ligar()
um = lambda s, *p: est.banco.ler().execute(s, p).fetchone()
with est.banco.gravar() as c:
    c.execute("UPDATE series SET mu_id=NULL, mal_id=NULL")
    for i in range(10, 22):
        c.execute("UPDATE series SET mu_id=?, lido=12, lista='Lendo' WHERE id=?", (1000 + i, f"s{i:03}"))
    c.execute("INSERT OR REPLACE INTO obra_dados VALUES ('serie', 's001', 'recs_mu', '[{\"mu_id\": 5005, \"nome\": \"Vizinha\", \"capa\": \"https://cdn.mangaupdates.com/image/i1.jpg\"}]')")
    c.executemany("INSERT INTO leituras (serie, capitulo, em) VALUES ('s012', ?, strftime('%s','now') - ?)", [(i, i * 40000) for i in range(1, 230)])
falsos.mu = {1000 + i: {"titulo": f"Série {i}", "cap": 12 + (i > 13) * 3, "lista": "Lendo", "nota": 8 if i == 10 else None} for i in range(10, 18)}
falsos.mu |= {7001: {"titulo": "Só Lá", "cap": 4, "lista": "Lendo", "nota": None}, 7002: {"titulo": "Série 30", "cap": 2, "lista": "Lendo", "nota": None}, 7003: {"titulo": "Série 31", "cap": 2, "lista": "Lendo", "nota": None}}

p = sync_playwright().start()
nav = p.chromium.launch()
ctx = nav.new_context(viewport={"width": 1320, "height": 900}, color_scheme="light")
pg = ctx.new_page()
pg.set_default_timeout(9000)
erros = []
pg.on("pageerror", lambda e: erros.append(str(e)))
largo = lambda: pg.evaluate("document.documentElement.scrollWidth - innerWidth")

def foto(nome):
    pg.wait_for_timeout(350)
    pg.screenshot(path=str(FOTOS / f"b-{nome}.png"))
    check(largo() <= 0, f"{nome}: nada passa da largura")

vai = lambda h, sel: (pg.evaluate(f"location.hash = '{h}'"), pg.wait_for_selector(sel))
diz = lambda t: pg.wait_for_selector(f"text={t}")


def estreito(*telas):
    """As telas no escuro e numa janela de 390 pontos; depois, fecha tudo."""
    print("Escuro e estreito")
    vai("#/ajustes", "#tema")
    pg.select_option("#tema", "escuro")
    pg.set_viewport_size({"width": 390, "height": 800})
    for h, sel, nome in telas:
        vai(h, sel)
        foto("14-estreito-" + nome)
    check(not erros, f"nenhum erro na página {erros[:3]}")
    nav.close()
    p.stop()
    est._fechar()
    fim()


pg.goto(URL + "#/leitura")
pg.wait_for_selector(".b-grade .item")

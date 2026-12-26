"""As telas dos downloads: baixar pela página da obra, a fila, o que precisa de atenção, apagar e copiar."""
from apoio_baixar import *  # noqa: F403
import tempfile
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

TELAS = Path(tempfile.gettempdir()) / "estante3-testes/telas"
TELAS.mkdir(parents=True, exist_ok=True)
lei = json.loads((velha / "leitura.json").read_text("utf-8"))
sid = lei["series"][0]["id"]
lei["series"][0]["baixados"] = {"1": {"nome": "Chapter 1"}, "2": {"nome": "Chapter 2"}}
(velha / "leitura.json").write_text(json.dumps(lei), "utf-8")
(velha / "baixados" / sid).mkdir(parents=True, exist_ok=True)
for x in (1, 2):
    with zipfile.ZipFile(velha / "baixados" / sid / f"{x}.cbz", "w") as z:
        z.writestr("001.png", BX.foto(x, "PNG"))
app, est, d, F, tem = nova("tela", {"um": ["c20 trava7", "c4 falta sempre"] + [f"c3-{i}" for i in range(7)] + ["c3 pago"]}, demora=.01)
usar(app)
s, caps = tem["um"]
porta = make_server("127.0.0.1", 0, app, threaded=True)
threading.Thread(target=porta.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{porta.server_port}/"
F["um"].preso = 5
d.ligar()
with sync_playwright() as p:
    nav = p.chromium.launch()
    pg = nav.new_page(viewport={"width": 1320, "height": 900}, color_scheme="light")
    pg.set_default_timeout(8000)
    erros = []
    pg.on("pageerror", lambda e: erros.append(str(e)))
    pg.on("console", lambda m: erros.append(m.text) if m.type == "error" else None)
    pg.goto(URL + f"#/serie/{s}")
    pg.click("text=Baixar os não lidos")
    pg.wait_for_selector("text=9 capítulos entraram na fila")
    check(esperar(lambda: pg.locator(".b-tem:has-text('baixando')").count() == 1 and pg.locator(".b-tem:has-text('na fila')").count() == 8), "baixar os não lidos: a página da obra mostra o que está baixando")
    pg.click("button:text-is('Ver a fila')")
    pg.wait_for_selector("h1:text-is('Downloads')")
    pg.wait_for_selector(".b-um:has-text('6 de 20 páginas')")
    check(pg.locator(".b-fila > li").count() == 9 and pg.locator(".b-um progress").first.get_attribute("value") == "6", "a fila mostra cada capítulo e quantas páginas já vieram")
    pg.screenshot(path=TELAS / "downloads.png")
    pg.click("button[aria-label^='Descer Capítulo 2 ']")
    check(esperar(lambda: "Capítulo 3" in pg.locator(".b-fila > li").nth(1).inner_text()), "mudar a ordem")
    pg.click("button:text-is('Pausar tudo')")
    pg.wait_for_selector("text=tudo pausado")
    F["um"].preso, F["um"].muda = 0, False
    F["um"].registro.with_suffix(".livre").touch()
    pg.locator(".sec .cab >> text=Continuar").click()
    pg.wait_for_selector("text=Não deu certo", timeout=20000)
    check(calmo(est, d) and esperar(lambda: pg.locator(".b-fila > li").count() == 1) and "não" in pg.locator(".b-fila .erro").inner_text().lower() or "recusou" in pg.locator(".b-fila .erro").inner_text(), "o que não deu certo fica na fila, com o motivo")
    F["um"].muda = True
    pg.click("button:text-is('Tentar de novo')")
    pg.wait_for_selector("text=Nada na fila")
    check("9 capítulos guardados" in pg.inner_text("main") or "9 capítulos, " in pg.inner_text("main"), "tentar de novo termina o capítulo")
    pg.click("button:text-is('Copiar para cá')")
    pg.wait_for_selector("text=2 capítulos copiados")
    check(esperar(lambda: not pg.locator("button:text-is('Copiar para cá')").count() and "11 capítulos guardados" in pg.inner_text(".cab-pag")), "copiar os da Estante 2")
    b = linhas(est, "WHERE situacao='completo' ORDER BY id")
    d.caminho(b[1]).unlink()
    (d.pasta() / D.BAIXADOS / "meu.cbz").write_bytes(b"x")
    pg.click("button:text-is('Conferir os arquivos')")
    pg.wait_for_selector("text=Precisa de atenção")
    check("O arquivo não está mais na pasta." in pg.inner_text("main") and "não conhece" in pg.inner_text("main"), "o que sumiu e o que a Estante não conhece aparecem")
    pg.screenshot(path=TELAS / "downloads-atencao.png", full_page=True)
    pg.click("button:text-is('Baixar de novo')")
    check(esperar(lambda: not pg.locator("text=O arquivo não está mais na pasta.").count()) and calmo(est, d), "baixar de novo")
    pg.click(f"[data-b-certeza='todos {sid}']")
    pg.wait_for_selector("text=Clique de novo: 2 para a Lixeira")
    check(not list(LIXO.iterdir()), "apagar pede um segundo clique")
    pg.click(f"[data-b-certeza='todos {sid}']")
    pg.wait_for_selector("text=2 capítulos foram para a Lixeira")
    pg.goto(URL + f"#/serie/{s}")
    pg.wait_for_selector(".o-cap >> text=baixado")
    for i in (0, 1):
        pg.locator(".o-cap:has(.b-tem:text('baixado')) input").nth(i).check()
    pg.screenshot(path=TELAS / "obra-baixados.png", full_page=True)
    pg.click("button:text-is('Apagar os baixados')")
    pg.click("button:text-is('Mandar')")
    pg.wait_for_selector("text=2 capítulos foram para a Lixeira")
    check(esperar(lambda: pg.locator(".b-tem:text('baixado')").count() == 7), "apagar os escolhidos pela página da obra")
    pg.emulate_media(color_scheme="dark")
    pg.set_viewport_size({"width": 380, "height": 800})
    d.pausar()
    d.pedir(s, caps)
    pg.goto(URL + "#/downloads")
    pg.wait_for_selector(".b-fila > li")
    check(pg.evaluate("document.querySelector('main').scrollWidth <= document.querySelector('main').clientWidth"), "cabe numa janela estreita")
    pg.screenshot(path=TELAS / "downloads-380-escuro.png", full_page=True)
    check(not erros, "sem erros na página " + str(erros[:3]))
    nav.close()
d.fechar()
fim()

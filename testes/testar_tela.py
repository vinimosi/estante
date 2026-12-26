"""A casca da tela num navegador de verdade: trazer os dados, navegar, achar, temas, larguras e teclado."""
import json
import re
import sys
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from apoio import esperar, RAIZ, check, fim, montar_antiga
from estante3.jogos import acervo as Ac
from estante3.nucleo import conversao
from estante3.servidor import criar

velha, nova = montar_antiga(series=1200), RAIZ / "nova"
app = criar(nova, velha)
srv = make_server("127.0.0.1", 0, app, threaded=True)
srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_port}/"
FOTOS = RAIZ.parent / "telas"
FOTOS.mkdir(exist_ok=True)



def ate(pagina, js):
    """Espera uma condição na página. (O wait_for_function do robô usa eval, que a proteção da Estante bloqueia.)"""
    for _ in range(400):
        if pagina.evaluate(js):
            return
        pagina.wait_for_timeout(40)
    print("na tela:", pagina.inner_text("main")[:400], "| recado:", pagina.inner_text("#avisos"), "| foco:", pagina.evaluate("document.activeElement.outerHTML.slice(0, 150)"))
    check(False, f"esperava: {js}")


with sync_playwright() as p:
    nav = p.chromium.launch()
    ctx = nav.new_context(viewport={"width": 1320, "height": 860}, color_scheme="light")
    pg = ctx.new_page()
    erros, fora = [], []
    pg.on("pageerror", lambda e: erros.append(str(e)))
    pg.on("console", lambda m: m.type == "error" and erros.append(m.text))
    pg.on("request", lambda r: r.url.startswith(URL) or r.url.startswith("data:") or fora.append(r.url))
    foto = lambda n: pg.screenshot(path=str(FOTOS / f"{n}.png"))
    respostas = []
    pg.on("response", lambda r: respostas.append((r.status, r.url.split("/", 3)[3])))
    aba = lambda t: pg.click(f".topo nav >> text={t}")

    print("Primeira vez")
    pg.goto(URL)
    pg.wait_for_selector("text=Sua estante ainda está em branco.")
    check(not pg.locator(".topo nav").is_visible(), "sem dados, só aparece o que dá para fazer")
    foto("1-em-branco")
    lento = conversao.trazer_capas
    solta = threading.Event()
    conversao.trazer_capas = lambda b, o, d, avisar: (avisar("capas", .4), solta.wait(20), lento(b, o, d, avisar))[2]
    pg.click("text=Trazer os dados")
    pg.wait_for_selector("[aria-current=step]:has-text('Trazendo as capas 40%')")
    foto("2-trazendo")
    pg.reload()
    pg.wait_for_selector("[aria-current=step]:has-text('Trazendo as capas')")
    check(True, "mostra cada passo, e continua mostrando se a janela for recarregada")
    solta.set()
    pg.wait_for_selector("h1:has-text('Os seus dados')")
    conversao.trazer_capas = lento
    check(pg.locator(".conta .certo").count() == 19 and not pg.locator(".conta .erro").count(), "no fim, a conferência mostra os 19 itens iguais")
    foto("3-conferencia")

    print("Navegar")
    for t, h in (("Hoje", None), ("Jogos", "Jogos"), ("Leitura", "Leitura"), ("Música", "Música"), ("Arquivo", "Arquivo")):
        aba(t)
        pg.wait_for_selector(f".topo nav [aria-current=page]:has-text('{t}')")
        h and pg.wait_for_selector(f"main h1:has-text('{h}')")
        pg.wait_for_timeout(120)
        foto(f"4-{t.lower()}")
    check(True, "as cinco partes abrem")
    aba("Jogos")
    pg.wait_for_selector(".destaque")
    check(pg.locator(".destaque .bt").inner_text() == "Jogar" and pg.locator(".item").count() == 3, "Jogos abre na Vitrine: o último jogado em destaque, com Jogar, e o resto")
    foto("4-vitrine")
    pg.click("text=Lombadas")
    pg.wait_for_selector(".prat .lom")
    foto("4-lombadas")
    pg.click("text=Índice")
    pg.wait_for_selector("td a")
    check(pg.evaluate("document.activeElement.textContent") == "Índice", "trocar a vista mantém o foco no botão")
    check(pg.locator("tbody tr").count() == 4 and pg.locator("td .erro:has-text('fora do lugar')").count() == 1, "os jogos, com o que está fora do lugar marcado")
    check(pg.locator("td a:has-text('Loja <b>Teste</b> & Cia')").count() == 1 and pg.locator("td a:has-text('Vale Encantado')").count() == 1, "nomes com sinais aparecem como texto, e o nome da pasta fica legível")
    pg.click("th >> text=Tempo")
    pg.wait_for_selector("th[aria-sort=descending]:has-text('Tempo')")
    check(pg.locator("tbody tr a").first.inner_text() == "Vale Encantado", "ordenar pelo tempo")
    pg.click("tbody a >> text=Vale Encantado")
    pg.wait_for_selector(".abertura h1")
    check(pg.locator(".poucas li").count() == 2 and "Parei na ponte" in pg.input_value("#nt") and "RPG › Ação" in pg.inner_text(".ficha"), "página do jogo com sessões, notas e ficha")
    ate(pg, "document.querySelector('.abertura .capa img').naturalWidth === 300")
    pg.wait_for_timeout(400)
    foto("5-jogo")
    ler = lambda sql: app.estante.banco.ler().execute(sql).fetchone()[0]
    pg.fill("#nt", "Nota nova <b>com sinais</b>")
    ate(pg, "document.activeElement.id === 'nt'")
    check(esperar(lambda: ler("SELECT nota FROM jogos WHERE id='j001'") == "Nota nova <b>com sinais</b>", 8) and pg.wait_for_timeout(400) is None and pg.evaluate("document.activeElement.id") == "nt", "as notas se guardam enquanto você escreve, sem tirar o cursor do lugar")
    pg.select_option("[data-sit]", "zerei")
    pg.wait_for_selector(".recado:has-text('Guardado')")
    pg.click("text=Editar")
    pg.fill("#folha [name=ano]", "20")
    pg.click("#folha .bt")
    check(pg.locator("#folha[open]").count() == 1, "ano errado: a folha não fecha")
    pg.fill("#folha [name=ano]", "2025")
    pg.fill("#folha [name=nome]", "Vale <i>Novo</i>")
    foto("5-editar")
    pg.click("#folha .bt")
    pg.wait_for_selector(".abertura h1:text-is('Vale <i>Novo</i>')")
    check("2025" in pg.inner_text(".ficha") and pg.input_value("[data-sit]") == "zerei", "editar guarda e a página se atualiza sozinha")
    app.estante.jogos.capas.opcoes = lambda jid, busca="": {"termo": busca or "Vale", "avisos": [], "opcoes": [{"n": 0, "de": "Steam: Vale"}, {"n": 1, "de": "Steam: Sem capa"}]}
    app.estante.jogos.capas.olhar = lambda jid, i: (velha / "covers" / "s001.png").read_bytes() if i == 0 else None
    pg.click("text=Trocar a capa")
    pg.wait_for_selector(".ops img")
    ate(pg, "document.querySelectorAll('.ops button').length === 1")
    foto("5-capas")
    check(True, "trocar a capa: a opção sem imagem sai da lista")
    pg.set_input_files("#folha input[type=file]", str(velha / "covers" / "s001.png"))
    pg.wait_for_selector(".recado:has-text('Capa trocada')")
    img = "(i => [i.src, i.naturalWidth, i.complete])(document.querySelector('.abertura .capa img'))"
    esperar(lambda: pg.wait_for_timeout(40) or pg.evaluate(img)[1] == 210, 8) or print("imagem:", pg.evaluate(img), "no banco:", ler("SELECT capa FROM jogos WHERE id='j001'"), "respostas:", respostas[-6:])
    ate(pg, "document.querySelector('.abertura .capa img').naturalWidth === 210")
    check(True, "imagem sua vira a capa na hora")
    ss = app.estante.jogos.sessoes

    def abre_de_mentira(jid, fonte=0, pelo_wand=None):
        ss.abertos[jid] = {"nome": "Vale", "visto": True, "inicio": 1, "base": 725.0}
        ss.mandar("abertos", lista=ss.lista())
        return {"conta": True}
    ss.abrir = abre_de_mentira
    pg.wait_for_timeout(500)
    b = pg.locator(".abertura >> text=Jogar").bounding_box()
    pg.mouse.move(b["x"] + 9, b["y"] + 9)
    pg.mouse.down()
    ss.mandar("mudou")  # a tela se atualiza com o botão do mouse apertado
    pg.wait_for_timeout(700)
    pg.mouse.up()
    ate(pg, "!!document.querySelector('.ja-aberto')")
    pg.wait_for_selector(".ja-aberto:text-is('Aberto há 12 min')")
    check(True, "uma atualização da tela no meio de um clique não engole o clique")
    foto("5-aberto")
    aba("Hoje")
    pg.wait_for_selector("h2:has-text('está aberto agora')")
    foto("4-hoje-aberto")
    ss.abertos.clear()
    ss.mandar("abertos", lista=[])
    ss.mandar("fechou", id="j001", nome="Vale", segundos=725, visto=True)
    pg.wait_for_selector(".recado:has-text('Vale: 12 min nesta sessão.')")
    ate(pg, "!document.querySelector('main').innerText.includes('está aberto agora')")
    pg.evaluate("location.hash = '#/jogo/j001'")
    try:
        pg.wait_for_selector(".abertura .bt:text-is('Jogar')", timeout=9000)
    except Exception:
        print("A página mostrava:", pg.evaluate("[location.hash, document.querySelector('main').className, document.querySelector('main').innerText.slice(0,500), document.querySelector('main').innerHTML.slice(0,900)]"), flush=True)
        raise
    check(True, "Jogar vira o tempo aberto em todas as telas, e volta quando o jogo fecha")
    pg.evaluate("location.hash = '#/jogo/j003'")
    pg.wait_for_selector(".aviso:has-text('não está mais em')")
    check(pg.locator(".abertura >> text=Mostrar onde o jogo está").count() == 1 and not pg.locator("[data-jogar]").count(), "jogo fora do lugar: explica e oferece o que fazer, em vez de Jogar")
    pg.click(".abertura >> text=Tirar da estante")
    pg.wait_for_selector(".recado >> text=Desfazer")
    check(ler("SELECT tirado_em IS NOT NULL FROM jogos WHERE id='j003'") == 1, "tirar")
    pg.click(".recado >> text=Desfazer")
    pg.wait_for_selector("td .erro:has-text('fora do lugar')")
    check(esperar(lambda: ler("SELECT tirado_em IS NULL FROM jogos WHERE id='j003'") == 1, 8), "e desfazer")
    pg.click("text=Lojas e pastas")
    pg.wait_for_selector("h1:has-text('Lojas e pastas')")
    pg.click("[data-loja=steam]")
    pg.wait_for_selector("[data-loja=steam][aria-checked=false]")
    check("Escondido" in pg.inner_text("main"), "lojas e pastas: ligar, desligar e devolver os escondidos")
    foto("4-origens")
    pg.click("[data-loja=steam]")
    pg.wait_for_selector("[data-loja=steam][aria-checked=true]")
    trocados, app.estante.jogos.capas.pedir = [], lambda itens: len(itens)
    with app.estante.banco.gravar() as cc:
        for i, nome in enumerate(("Nuvem", "Pedra", "Vento")):
            for v in ("v1", "v2"):
                (RAIZ / f"pc/{nome} {v}").mkdir(parents=True)
                (RAIZ / f"pc/{nome} {v}/{nome}.exe").write_bytes(b"MZ")
            de, para = (str(RAIZ / f"pc/{nome} {v}") for v in ("v1", "v2"))
            trocados.append(Ac.novo(cc, nome, {"exe": f"{para}/{nome}.exe", "pasta_jogo": para})["id"])
            Ac.guardar_dado(cc, trocados[-1], "mudou_de_pasta", {"exe": f"{de}/{nome}.exe", "pasta": de, "versao": None, "jogado_em": None, "em": time.time() - 60, "para": f"{para}/{nome}.exe"})
    onde = lambda i: ler(f"SELECT exe FROM jogos WHERE id='{trocados[i]}'")
    app.estante.avisos.mandar("procurando", agora=False)
    pg.wait_for_selector("h2:has-text('Versões novas nas pastas')")
    foto("4-trocas")
    pg.click(f"[data-outro-jogo='{trocados[0]}']")
    pg.wait_for_selector(".recado:has-text('Agora são dois jogos')")
    check("v1" in onde(0) and not pg.url.endswith(trocados[0]), "Lojas e pastas mostra a versão nova, e \"É outro jogo\" separa e abre o novo")
    pg.evaluate(f"location.hash = '#/jogo/{trocados[1]}'")
    pg.wait_for_selector(".aviso:has-text('parece uma versão nova')")
    pg.wait_for_timeout(300)
    foto("5-jogo-trocado")
    pg.click(".aviso [data-outro-jogo]")
    ate(pg, f"!location.hash.endsWith('{trocados[1]}')")
    check("v1" in onde(1), "a página do jogo também avisa e separa")
    app.estante.avisos.mandar("recado", texto="Vento passou para uma pasta com versão nova.", jogo=trocados[2])
    pg.click(".recado:has-text('Vento') >> text=É outro jogo")
    check(esperar(lambda: "v1" in onde(2), 8), "e dá para dizer no próprio recado")
    pg.evaluate("location.hash = '#/jogos'")
    pg.wait_for_selector("td a")
    pg.click("tbody a >> text=Vale <i>Novo</i>")
    pg.wait_for_selector(".abertura h1")
    pg.keyboard.press("Escape")
    pg.wait_for_selector("th[aria-sort=descending]:has-text('Tempo')")
    check(pg.url.endswith("#/jogos"), "Esc volta para a lista, como ela estava")
    aba("Leitura")
    pg.wait_for_selector("#mais")
    linhas = pg.locator(".b-grade .item").count()
    pg.evaluate("document.querySelector('main').scrollTop = 1e6")
    ate(pg, f"document.querySelectorAll('.b-grade .item').length > {linhas}")
    check(linhas == 100, "1.199 séries: desenha 100 e o resto conforme a rolagem")
    pg.click("[data-b='visao:concluidas']")
    pg.wait_for_selector("[data-b='visao:concluidas'][aria-pressed=true]")
    check(pg.evaluate("document.activeElement.dataset.b") == "visao:concluidas", "filtrar mantém o foco no botão")
    pg.click("[data-b='visao:']")
    pg.click(".b-grade a >> text=Torre de Papel")
    pg.wait_for_selector(".abertura h1:has-text('Torre de Papel')")
    check("2 novos depois do 73" in pg.inner_text(".abertura") and all(x in pg.inner_text("aside") for x in ("Comix", "Asura")) and pg.locator(".o-cap").count() == 5, "página da série")
    pg.wait_for_timeout(400)
    foto("6-serie")
    pg.goto(URL + "#/jogo/naoexiste")
    pg.wait_for_selector("text=A Estante não achou isso.")
    check(pg.locator("[data-de-novo]").count() == 1, "obra que não existe: explica e oferece tentar de novo")
    erros[:] = [e for e in erros if "404" not in e]
    pg.goto(URL + "#/constructor")
    pg.wait_for_selector(".topo nav [aria-current=page]:has-text('Hoje')")
    check(True, "endereço desconhecido cai em Hoje")

    print("Achar")
    pg.keyboard.press("Control+k")
    pg.wait_for_selector("dialog[open]")
    pg.keyboard.type("종이")
    check(pg.locator(".res a:has(.capa)").count() == 1 and "Torre de Papel" in pg.inner_text(".res"), "acha pelo outro nome da série")
    pg.fill("dialog input", "serie 1")
    check(pg.locator(".res a:has(.capa)").count() == 30, "sem acento também acha")
    foto("7-achar")
    pg.keyboard.press("ArrowDown")
    alvo = pg.locator(".res a.on .n").inner_text()
    pg.keyboard.press("Enter")
    pg.wait_for_selector(f".abertura h1:text-is('{alvo}')")
    check(not pg.locator("dialog[open]").count(), "setas e Enter abrem o escolhido")
    pg.keyboard.press("/")
    pg.wait_for_selector("dialog[open]")
    pg.fill("dialog input", "<img src=x onerror=alert(1)>")
    check("Nada com “<img" in pg.inner_text(".res"), "não achou: diz o que foi procurado, como texto")
    pg.keyboard.press("Escape")

    print("Temas")
    pg.click(".conf")
    pg.wait_for_selector("#tema")
    fundo = lambda: pg.evaluate("getComputedStyle(document.body).backgroundColor")
    claro = fundo()
    with pg.expect_response("**/api/tela"):
        pg.select_option("#tema", "escuro")
    escuro = fundo()
    pg.reload()
    pg.wait_for_selector("#tema")
    check(claro != escuro and fundo() == escuro and pg.input_value("#tema") == "escuro", "o tema escolhido fica guardado")
    for t in ("Jogos", "Leitura", "Arquivo"):
        aba(t)
        pg.wait_for_selector(f"main h1:has-text('{t}')")
        foto(f"8-escuro-{t.lower()}")
    pg.click(".conf")
    with pg.expect_response("**/api/tela"):
        pg.select_option("#tema", "sistema")
    check(fundo() == claro, "Igual ao Windows segue o Windows")
    pg.emulate_media(color_scheme="dark")
    ate(pg, "document.documentElement.dataset.tema === 'escuro'")
    pg.emulate_media(color_scheme="light")
    check(True, "e muda junto com ele, sem recarregar")

    print("Larguras e teclado")
    ruins = []
    for larg in (320, 400, 641, 940, 1180, 1920, 2560):
        pg.set_viewport_size({"width": larg, "height": 800})
        for r in ("hoje", "dados", "jogos", "origens", "leitura", "musica", "arquivo", "ajustes", "comeco", "numeros", "jogo/j001", "serie/s001"):
            pg.evaluate(f"location.hash = '#/{r}'")
            ate(pg, f"document.querySelector('main h1') && location.hash === '#/{r}'")
            pg.wait_for_timeout(60)
            passa = pg.evaluate("(() => {const m = document.querySelector('main'); return Math.max(document.documentElement.scrollWidth - innerWidth, m.scrollWidth - m.clientWidth)})()")
            nav_ok = pg.locator(".topo nav a").last.is_visible() and pg.evaluate("[...document.querySelectorAll('.topo nav a, .achar-b, .conf')].every(a => {const r = a.getBoundingClientRect(); return r.left >= 0 && r.right <= innerWidth + 1})")
            if passa > 1 or not nav_ok:
                ruins.append((larg, r, passa, nav_ok))
        if larg in (320, 641):
            foto(f"9-largura-{larg}")
    check(not ruins, f"de 320 a 2560 px nada sai da tela e a navegação está sempre à mão {ruins}")
    pg.set_viewport_size({"width": 1320, "height": 860})
    pg.evaluate("location.hash = '#/jogos'")
    pg.wait_for_selector("main h1:has-text('Jogos')")
    pg.wait_for_selector("tbody a")
    pg.focus("tbody a")
    pg.keyboard.press("Enter")
    pg.wait_for_selector(".abertura h1")
    pg.keyboard.press("Tab")
    check(pg.evaluate("document.activeElement.matches('.volta')") and pg.evaluate("getComputedStyle(document.activeElement).outlineStyle") == "solid", "só com o teclado: abre a obra, e o Tab cai no Voltar, com o contorno à vista")
    semnome = pg.evaluate("[...document.querySelectorAll('button, a, select, input, textarea')].filter(e => !(e.getAttribute('aria-label') || e.innerText || e.labels?.[0]?.innerText || '').trim()).length")
    check(semnome == 0, "todo controle tem nome para o leitor de tela")

    print("Mudar e fechar em seguida")
    ok_ = []
    pg.click(".conf")
    pg.wait_for_selector("#tema")
    for tema in ("escuro", "claro") * 6:
        # outros pedidos demorados ocupam as ligações do navegador, e a página fecha logo depois da mudança
        pg.evaluate("t => { const s = document.querySelector('#tema'); for (let i = 0; i < 12; i++) fetch('/api/acervo?' + i); s.value = t; s.dispatchEvent(new Event('change', {bubbles: true})); location.reload(); }", tema)
        pg.wait_for_load_state()
        pg.wait_for_selector("#tema")
        ok_.append(esperar(lambda: json.loads(ler("SELECT valor FROM ajustes WHERE chave='estante3.tela'"))["tema"] == tema, 2))
    check(all(ok_), f"uma mudança feita logo antes de fechar a janela não se perde ({sum(ok_)} de {len(ok_)})")

    print("O programa fecha e volta")
    check(not erros and not fora, f"nenhum erro na página e nenhum pedido para fora {erros[:3]} {fora[:3]}")
    app.estante.avisos.mandar("trouxe", certo=False)
    pg.wait_for_timeout(300)
    porta = srv.server_port
    ctx2 = nav.new_context()
    pg2 = ctx2.new_page()
    pg2.goto(URL)
    pg2.wait_for_selector("main h1")
    ctx2.route("**/api/avisos", lambda r: r.abort())
    pg2.reload()
    pg2.wait_for_selector("#sem-programa:not([hidden])")
    check("Abra de novo pelo atalho" in pg2.inner_text("#sem-programa"), "se o programa fechar, a janela avisa")
    ctx2.unroute("**/api/avisos")
    pg2.wait_for_selector("#sem-programa[hidden]", state="attached", timeout=15000)
    check(True, "e volta sozinha quando ele abre de novo")
    pg2.close()
    pg.close()
    nav.close()
srv.shutdown()
fim()

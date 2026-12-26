"""As telas que juntam as partes: começar do zero, Hoje, Arquivo, busca, Ajustes, modo TV com controle, vários jogos de uma vez e a página do jogo."""
import json
import threading
import time

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from apoio import RAIZ, check, esperar, fim, montar_antiga
from estante3 import conjunto
from estante3.jogos import acervo as Ac
from estante3.jogos import pagina, servico
from estante3.leitura import obras
from estante3.nucleo import conversao
from estante3.servidor import criar

velha, nova = montar_antiga(series=60), RAIZ / "nova"
conversao.trazer(velha, nova)
abertos = []
obras.abrir_no_navegador = lambda u, *_: abertos.append(u)
servico.wand.abrir = lambda u: abertos.append(u)
conjunto.testar_chave = lambda *a: True
FOTOS = RAIZ.parent / "telas"
FOTOS.mkdir(exist_ok=True)


def subir(app):
    srv = make_server("127.0.0.1", 0, app, threaded=True)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_port}/"


app, vazia = criar(nova, velha), criar(RAIZ / "do-zero", RAIZ / "nao-ha")
est, URL, URL0 = app.estante, subir(app), subir(vazia)
um = lambda sql, *a: est.banco.ler().execute(sql, a).fetchone()
DIA, meio = 86400, conjunto._entre(time.strftime("%Y-%m-%d"), "dia")[0] + 12 * 3600
with est.banco.gravar() as c:
    Ac.guardar_ajuste(c, "estante3.sites", [{"chave": "comix", "nome": "Comix", "dominio": "comix.to"}])
    c.execute("UPDATE series SET lido_em=? WHERE id='s001'", (meio - DIA,))
    for d, cap in ((1, 72), (1, 73)):
        c.execute("INSERT INTO leituras (serie, capitulo, em, aqui) VALUES ('s001',?,?,1)", (cap, meio - d * DIA))
    for i in range(12):
        c.execute("INSERT INTO tocadas (em, chave, titulo, artista, fonte, duracao, aqui) VALUES (?,?,?,?,'Spotify',200,1)", (meio - DIA - i * 200, f"faixa {i}|coro", f"Faixa {i}", "Coro da Tarde"))
    c.execute("INSERT INTO jogo_sessoes (jogo, inicio, segundos, aqui) VALUES ('j001', ?, 4000, 1)", (meio - DIA,))
    c.execute("INSERT INTO etiquetas (tipo, obra, grupo, valor, ordem) VALUES ('serie', 's002', 'etiqueta', 'Curtas', 0)")
    c.execute("UPDATE jogos SET descricao='Uma aventura comprida, com um rio no meio.' WHERE id IN ('j002','j005')")
CONTROLE = """window.pad = {index: 0, axes: [0, 0], buttons: Array.from({length: 16}, () => ({pressed: false}))}; window.pads = [];
navigator.getGamepads = () => window.pads;
window.ligar = () => { pads = [pad]; dispatchEvent(new Event('gamepadconnected')); };
window.apertar = async i => { pad.buttons[i].pressed = true; await new Promise(r => setTimeout(r, 90)); pad.buttons[i].pressed = false; await new Promise(r => setTimeout(r, 90)); };"""

with sync_playwright() as p:
    nav = p.chromium.launch()
    ctx = nav.new_context(viewport={"width": 1320, "height": 860}, color_scheme="light")
    ctx.add_init_script(CONTROLE)
    pg = ctx.new_page()
    pg.set_default_timeout(5000)
    erros = []
    pg.on("pageerror", lambda e: erros.append(str(e)))
    pg.on("console", lambda m: m.type == "error" and "409" not in m.text and "400" not in m.text and "404" not in m.text and erros.append(m.text))
    largo = lambda: pg.evaluate("Math.max(document.documentElement.scrollWidth - innerWidth, document.querySelector('main').scrollWidth - document.querySelector('main').clientWidth)")

    def foto(nome):
        pg.wait_for_timeout(300)
        pg.screenshot(path=str(FOTOS / f"c-{nome}.png"))
        check(largo() <= 0, f"{nome}: nada passa da largura")
    vai = lambda h, sel: (pg.evaluate(f"location.hash = {json.dumps(h)}"), pg.wait_for_selector(sel))
    diz = lambda t: pg.wait_for_selector(f".recado:has-text({json.dumps(t, ensure_ascii=False)})")

    print("Começar do zero")
    pg.goto(URL0)
    pg.wait_for_selector("[data-do-zero]")
    foto("1-vazia")
    pg.click("[data-do-zero]")
    pg.wait_for_selector(".a-passos")
    check(pg.locator(".a-passos li").count() == 4 and pg.locator(".topo nav").is_visible(), "a estante nova abre nos primeiros passos")
    foto("2-primeiros-passos")
    vai("#/hoje", ".h-prepara")
    check("em branco" in pg.inner_text("main"), "sair no meio não perde: Hoje oferece continuar")
    foto("3-hoje-vazia")
    for r in ("jogos", "leitura", "musica", "arquivo", "ajustes", "numeros", "indicacoes", "dados"):
        vai("#/" + r, "main h1")
        check("Isto não abriu" not in pg.inner_text("main"), f"{r} abre numa estante vazia")
    vai("#/comeco", "[data-a-pronto]")
    pg.click("[data-a-pronto]")
    pg.wait_for_selector(".branco")
    check(not pg.locator(".h-prepara").count(), "Pronto encerra a preparação")

    print("Hoje")
    pg.goto(URL)
    pg.wait_for_selector(".h-abre")
    foto("4-hoje")
    t = pg.inner_text(".h-abre")
    check("Você parou no meio do 74" in t.replace("\xa0", " ") and "Continuar o 74" in t, "um capítulo pela metade é a manchete")
    with est.banco.gravar() as c:
        c.execute("UPDATE caps SET leitura='nao_lido' WHERE serie='s001' AND leitura='andamento'")
    pg.reload()
    pg.wait_for_selector(".h-abre")
    foto("4-hoje-novo")
    t = pg.inner_text(".h-abre").replace("\xa0", " ")
    check("Você parou no 73" in t and "já saiu" in t.lower() or "Já saíram" in t, "senão, ela diz onde a leitura parou e o que saiu")
    check(pg.locator(".h-lado .h-jogo").count() == 1 and "Jogou" not in pg.inner_text(".h-dias") and "ouviu 12 músicas" in pg.inner_text(".h-dias") and "leu 2 capítulos" in pg.inner_text(".h-dias"), "o jogo ao lado, e os últimos dias em uma linha cada")
    pg.click(".h-abre [data-o-abrir]")
    diz("Aberto no navegador")
    check(abertos[-1].endswith("/a/74") or "74" in abertos[-1], "um clique abre o próximo capítulo")

    print("Arquivo")
    pg.click(".h-dias a >> nth=0")
    pg.wait_for_selector(".edicao[data-ir]")
    foto("5-arquivo")
    check("Mais 6" in pg.inner_text(".edicao[data-ir]") and pg.locator(".edicao[data-ir] li").count() < 14, "um dia cheio mostra o começo e diz quanto falta")
    pg.click(".edicao[data-ir] [data-h-mais]")
    pg.wait_for_selector("text=Faixa 11")
    check(True, "e abre inteiro")
    antes = pg.input_value("[data-h-mes]")
    outro = pg.evaluate("[...document.querySelectorAll('[data-h-mes] option')].at(-1).value")
    pg.select_option("[data-h-mes]", outro)
    pg.wait_for_selector(f"[data-h-mes] option[value='{outro}'][selected]", state="attached")
    check(outro < antes and pg.locator(".edicao").count() > 0 and pg.locator("text=Mês seguinte").count() == 1, "um mês de cada vez, até o mais antigo")

    print("Achar")
    pg.keyboard.press("Control+k")
    pg.fill("#achar input", "faixa 1")
    pg.wait_for_selector("#achar [data-mus] a")
    check("Coro da Tarde" in pg.inner_text("#achar [data-mus]") and "nas fontes" in pg.inner_text("#achar .res a >> nth=-1"), "acha músicas que já tocaram, e oferece procurar nas fontes")
    foto("6-achar")
    pg.fill("#achar input", "tema")
    pg.wait_for_selector("#achar a[href='#/ajustes']")
    pg.keyboard.press("Enter")
    pg.wait_for_selector("#tema")
    check(True, "escrever “tema” leva aos Ajustes")

    print("Ajustes")
    foto("7-ajustes")
    pg.fill("#k-sgdb_key", "uma-chave-longa")
    pg.click("[data-a-chave=sgdb_key] .bt")
    diz("o serviço aceitou")
    pg.wait_for_selector("[data-a-tirar=sgdb_key]")
    check("uma-chave-longa" not in pg.content() and pg.input_value("#k-sgdb_key") == "", "a chave entra e não volta para a tela")
    pg.click("[data-a-tirar=sgdb_key]")
    pg.wait_for_selector("[data-a-tirar=sgdb_key]", state="detached")
    check(um("SELECT count(*) FROM segredos WHERE chave='sgdb_key'")[0] == 0, "e sai quando a pessoa quer")
    pg.click("[data-a-limpar]")
    diz("do histórico")
    n = um("SELECT count(*) FROM tocadas WHERE tirada IS NULL")[0]
    pg.click(".recado button")
    check(n == 0 and esperar(lambda: um("SELECT count(*) FROM tocadas WHERE tirada IS NULL")[0] > 12, 5), "limpar o histórico de música dá para desfazer")
    pg.wait_for_selector("[data-a-limpar]")
    liga = pg.locator("[data-mu-liga=internet]")
    era = liga.get_attribute("aria-checked")
    liga.click()
    check(esperar(lambda: pg.wait_for_timeout(40) or pg.locator("[data-mu-liga=internet]").get_attribute("aria-checked") != era, 5), "os interruptores da música também ficam aqui")
    pg.click(".a-priv summary")
    check(len(pg.inner_text(".a-priv")) > 500, "o texto de privacidade abre no lugar")

    print("Modo TV")
    vai("#/jogos", ".b-cantos")
    pg.click("[data-tv-abrir]")
    pg.wait_for_selector("#tv [aria-selected=true]")
    foto("8-tv")
    qual = lambda: pg.evaluate("+document.querySelector('#tv [aria-selected=true]').dataset.tv")
    pg.keyboard.press("ArrowRight")
    check(qual() == 1 and pg.evaluate("document.activeElement.dataset.tv") == "1", "as setas escolhem, e o foco vai junto")
    pg.keyboard.press("Tab")
    pg.wait_for_selector("#tv h1:has-text('Leitura')")
    pg.evaluate("ligar()")
    pg.evaluate("apertar(15)")
    check(qual() == 1, "o direcional do controle escolhe")
    pg.evaluate("apertar(5)")
    pg.wait_for_selector("#tv h1:has-text('Jogos')")
    era = qual()
    pg.evaluate("apertar(2)")
    check(qual() != era, "LB e RB trocam de lista, e X sorteia outro")
    pg.evaluate("apertar(1)")
    pg.wait_for_selector("#tv", state="hidden")
    check(pg.locator("main h1:has-text('Jogos')").is_visible(), "B sai, e a tela de antes continua lá")
    pg.evaluate("apertar(9)")
    pg.wait_for_selector("#tv [aria-selected=true]")
    pg.keyboard.press("Tab")
    pg.wait_for_selector("#tv h1:has-text('Leitura')")
    while "Torre de Papel" not in pg.inner_text(".tv-pe"):
        pg.keyboard.press("ArrowRight")
    q = len(abertos)
    pg.evaluate("apertar(0)")
    check(esperar(lambda: pg.wait_for_timeout(40) or len(abertos) > q, 5), "Start abre, e A continua a leitura de onde parou")
    pg.keyboard.press("Escape")
    pg.wait_for_selector("#tv", state="hidden")
    pg.evaluate("window.pads = []")

    print("Vários jogos e coleções")
    pg.click("[data-j-escolher]")
    pg.wait_for_selector("[data-j-sel]")
    for i in ("j001", "j002"):
        pg.check(f"[data-j-sel={i}]")
    check("2 jogos escolhidos" in pg.inner_text(".b-barra"), "conta os escolhidos")
    foto("9-escolher")
    pg.select_option("[data-j-muda=sit]", "zerei")
    diz("2 jogos em “Zerei”")
    pg.click(".recado button")
    check(esperar(lambda: um("SELECT situacao FROM jogos WHERE id='j001'")[0] == "jogando", 5), "muda vários de uma vez, com Desfazer")
    pg.wait_for_selector("[data-j-muda=por]")
    pg.select_option("[data-j-muda=por]", "+")
    pg.fill("#b-nome", "De papel")
    pg.click("#folha .bt")
    diz("em De papel")
    pg.click("[data-j-juntar]")
    pg.wait_for_selector("#folha [name=principal]")
    check(pg.locator("#folha [name=principal]").count() == 2 and pg.locator("#folha [name=principal]:checked").count() == 1, "juntar pergunta qual fica")
    foto("10-juntar")
    antes = [dict(r) for r in est.banco.ler().execute("SELECT * FROM jogos ORDER BY id")]
    pg.click("#folha .bt")
    diz("Agora é um jogo só")
    pg.click(".recado button")
    diz("Voltaram a ser jogos separados")
    depois = [dict(r) for r in est.banco.ler().execute("SELECT * FROM jogos ORDER BY id")]
    muda = [(a["id"], k, a[k], d[k]) for a, d in zip(antes, depois) for k in a if (a[k] or None) != (d[k] or None)]
    check(not muda, f"Desfazer na tela devolve os dois como eram {muda}")
    nomes = pg.evaluate("""async l => { const m = await import('/tela/js/obras.js'); return l.map(([nome, escrito]) => m.nome({t: 'jogo', nome, escrito})); }""",
                        [["Half-Life 2", 0], ["BioShock Infinite", 0], ["Counter-Strike 1.6", 0], ["Marvel's Spider-Man", 0], ["BioShock", 1], ["MeuJogo-0.5-pc", 0], ["MeuJogo-Parte0 95", 0], ["Outro_jogo", 0]])
    check(nomes == ["Half-Life 2", "BioShock Infinite", "Counter-Strike 1.6", "Marvel's Spider-Man", "BioShock", "Meu Jogo", "Meu Jogo Parte", "Outro jogo"], f"os nomes certos ficam como são, e só os de pasta são arrumados {nomes}")
    pg.click("[data-j-escolher]")
    pg.wait_for_selector("[data-j-sel=j001]")
    pg.click("[data-j-escolher]")
    pg.click("[data-j-arrumar]")
    pg.wait_for_selector("[data-arruma='De papel']")
    foto("11-colecoes")
    pg.fill("[data-arruma='De papel'] input", "De pano")
    pg.click("[data-arruma='De papel'] button:not([type=button])")
    diz("agora é “De pano”")
    check(Ac.ler_etiquetas(est.banco.ler(), "j002", "etiqueta") == ["De pano"], "a coleção muda de nome nos jogos todos")
    pg.wait_for_selector("[data-js=colecao] option[value='De pano']", state="attached")
    pg.click("[data-j-arrumar]")
    pg.click("[data-acaba='De pano']")
    pg.click("[data-acaba='De pano']")
    diz("continuam na estante")
    check(Ac.ler_etiquetas(est.banco.ler(), "j002", "etiqueta") == [], "e acaba com dois cliques, sem tirar os jogos")
    pg.click("[data-j-sortear]")
    pg.wait_for_selector(".abertura h1")
    diz("Sorteado entre")
    check(True, "sortear abre um jogo")

    print("A página do jogo")
    PNG = (velha / "covers" / "s001.png").read_bytes()
    WEB = {"https://exemplo.com/casa": "<title>Casa do Lago</title><meta property='og:title' content='Casa do Lago'><meta name=author content='Quem Fez'><meta property='og:description' content='Uma casa <b>&</b> um lago.'><meta property='og:image' content='/capa.png'>".encode(),
           "https://exemplo.com/capa.png": PNG}

    def web(u, *_):
        if u not in WEB:
            raise Ac.NaoDa("Não achei essa página. Confira o endereço.")
        return WEB[u]
    pagina.baixar = web
    vai("#/jogo/j002", "[data-jp=ler]")
    foto("12-jogo")
    pg.click("[data-jp=ler]")
    pg.fill("#folha [name=url]", "exemplo.com/nada")
    pg.keyboard.press("Enter")
    pg.wait_for_selector("#folha .erro:has-text('Não achei')")
    pg.fill("#folha [name=url]", "exemplo.com/casa")
    pg.keyboard.press("Enter")
    pg.wait_for_selector("#folha [data-pagina-usar]")
    check("Quem Fez" in pg.inner_text("#folha") and pg.locator("#folha .p-imgs img").count() == 1, "mostra o que achou antes de mudar")
    foto("13-pagina")
    pg.check("#folha [name=nome]")
    pg.check("#folha [name=imagem]")
    pg.click("#folha [data-pagina-usar] .bt")
    diz("Guardado")
    pg.wait_for_selector(".abertura h1:text-is('Casa do Lago')")
    check(um("SELECT capa_de FROM jogos WHERE id='j002'")[0] == "voce", "nome, dados e capa entram juntos")
    vai("#/jogo/j001", "[data-jp=zerar]")
    era = um("SELECT segundos FROM jogos WHERE id='j001'")[0]
    pg.click("[data-jp=zerar]")
    diz("O tempo foi zerado")
    pg.wait_for_selector("[data-jp=voltar]")
    pg.click(".recado button")
    check(era > 0 and esperar(lambda: um("SELECT segundos FROM jogos WHERE id='j001'")[0] == era, 5), "zerar o tempo dá para desfazer")

    print("Leitura, escuro e estreito")
    vai("#/leitura", "[data-b-arrumar]")
    pg.click("[data-b-arrumar]")
    pg.wait_for_selector("[data-arruma]")
    pg.click("#folha [data-fecha]")
    pg.click("[data-b-sortear]")
    pg.wait_for_selector(".abertura h1")
    diz("Sorteada entre")
    vai("#/ajustes", "#tema")
    pg.select_option("#tema", "escuro")
    vai("#/hoje", ".h-abre")
    foto("14-hoje-escuro")
    pg.set_viewport_size({"width": 390, "height": 800})
    for h, sel, nome in (("#/hoje", ".h-abre", "hoje"), ("#/arquivo", ".edicao", "arquivo"), ("#/ajustes", "#tema", "ajustes"), ("#/jogos", ".b-cantos", "jogos")):
        vai(h, sel)
        foto("15-estreito-" + nome)
    check(not pg.locator(".pe-pag").is_visible(), "o teste não vê o que toca de verdade neste PC")
    check(not erros, f"nenhum erro na página {erros[:3]}")
    nav.close()
est._fechar()
vazia.estante._fechar()
fim()

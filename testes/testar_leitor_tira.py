"""O leitor na tela, em tira: posição exata, página gigante, página estragada, internet que cai, programa reaberto, teclado e aparência."""
from apoio_leitor import *  # noqa: F403

with Tela() as t:
    pg, ate, vejo, abre, esperar, URL = t.pg, t.ate, t.vejo, t.abre, t.esperar, t.url

    print("Tira")
    abre(TO[1])
    pos = "(() => { const c = document.querySelector('.pg'), y = c.scrollTop + c.clientHeight / 2; for (const f of document.querySelectorAll('.tira .fl')) { const a = f.offsetTop, b = f.offsetHeight; if (y >= a && y < a + b) return +f.dataset.i + (y - a) / b; } })()"
    ate("document.querySelectorAll('.fl img').length >= 1")
    check(pg.evaluate("document.querySelector('.tira').offsetHeight") == sum(5000 + i for i in range(1, 9)), "a altura toda reservada antes das páginas chegarem")
    pg.mouse.move(600, 400, steps=3)
    pg.evaluate("document.querySelector('.pg').scrollTop = 17321")
    pg.mouse.wheel(0, 100)
    pg.wait_for_timeout(200)
    p0 = pg.evaluate(pos)
    check(esperar(lambda: abs((lambda r: r and r[0] + r[1] or 0)(est.banco.ler().execute("SELECT pagina, parte FROM cap_posicoes WHERE cap=?", (TO[1],)).fetchone()) - p0) < .0005, 5), "o ponto exato é guardado, numa página de 5 mil pontos")
    n_img = pg.evaluate("document.querySelectorAll('.fl').length")
    pg.reload()
    pg.wait_for_selector(".leitor .barra-l")
    dif = abs(pg.evaluate(pos) - p0) * 5004 / 800
    check(dif < .02, f"reabre no mesmo ponto, com {dif:.2%} da tela de diferença")
    pg.set_viewport_size({"width": 700, "height": 620})
    pg.wait_for_timeout(200)
    check(abs(pg.evaluate(pos) - p0) < .001, "mudar o tamanho da janela não perde o ponto")
    pg.set_viewport_size({"width": 1200, "height": 800})
    pg.wait_for_timeout(200)
    pg.click("[data-l=painel]"), pg.click("text=Estreita")
    check(abs(pg.evaluate(pos) - p0) < .001 and n_img <= 6, "nem mudar a largura; e só a vizinhança fica montada")
    pg.click("text=Média")
    pg.click("text=Fundo claro")
    pg.screenshot(path=TELAS / "leitor-tira-claro.png")
    pg.click("text=Fundo escuro")
    pg.click("button[data-l=rolar]")
    y0 = pg.evaluate("document.querySelector('.pg').scrollTop")
    pg.wait_for_timeout(500)
    y1 = pg.evaluate("document.querySelector('.pg').scrollTop")
    pg.keyboard.press("Escape")
    pg.keyboard.press("r")
    pg.wait_for_timeout(100)
    y2 = pg.evaluate("document.querySelector('.pg').scrollTop")
    pg.wait_for_timeout(200)
    check(y1 > y0 + 15 and pg.evaluate("document.querySelector('.pg').scrollTop") == y2, "rolar sozinho, e parar")
    pg.keyboard.press("End")
    pg.wait_for_timeout(100)
    check(leitura(TO[1]) == "andamento", "o começo da última página ainda não é o fim")
    for _ in range(8):
        pg.keyboard.press("Space")
        pg.wait_for_timeout(40)
    check(esperar(lambda: leitura(TO[1]) == "lido"), "no fim da tira, lido")
    abre(TO[2])
    pg.evaluate("document.querySelector('.pg').scrollTop = 30000")
    ate("[...document.querySelectorAll('.fl[data-i=\"0\"] img')].some(i => i.naturalHeight === 2000)")
    check(pg.evaluate("document.querySelectorAll('.fl img').length") < 21, "a página gigante aparece em pedaços, só os que estão perto")
    abre(TO[3])
    pg.wait_for_selector(".nao-veio")
    ate("document.querySelectorAll('.fl img').length >= 2")  # cada página chega na sua hora
    check("Página 2" in pg.inner_text(".nao-veio") and pg.locator(".fl img").count() == 2, "uma página estragada diz qual é, e as outras aparecem")
    pg.goto(URL + f"#/ler/{TO[5]}")
    pg.wait_for_selector("text=Este capítulo não abriu")
    pg.screenshot(path=TELAS / "leitor-nao-abriu.png")
    pg.click("text=Fechar")
    check(ate("!document.querySelector('.leitor')"), "capítulo que não abre tem saída")

    print("Da internet, na tela")
    est.leitor.cache.pasta = RAIZ / "cache-novo"
    longe.demora, longe.pedidos = .1, []
    abre(L[0])
    pg.wait_for_selector(".fl img")
    pg.wait_for_timeout(700)
    check(len(set(longe.pedidos)) <= 6, f"não baixa o capítulo inteiro de uma vez ({len(set(longe.pedidos)) - 1} de 12)")
    longe.falha = "rede"
    est.leitor.cache.pasta = RAIZ / "cache-outro"
    pg.keyboard.press("End")
    pg.wait_for_selector(".nao-veio")
    longe.falha = None
    pg.click("text=Tentar de novo")
    check(vejo(12), "página que falhou volta com um clique")

    print("O programa morreu e voltou")
    est.leitor._abertos.clear()
    pg.keyboard.press("Home")
    check(vejo(1), "a tela aberta continua, sem a pessoa fazer nada")

    print("Teclado e aparência")
    pg.keyboard.press("Tab")
    ok = []
    for _ in range(30):
        pg.keyboard.press("Tab")
        ok.append(pg.evaluate("!!document.activeElement.closest('#leitor')"))
    check(all(ok), "o Tab não sai do leitor")
    pg.mouse.move(620, 410, steps=3)
    pg.wait_for_timeout(2900)
    pg.evaluate("document.querySelector('.pg').focus()")
    ate("document.querySelector('.leitor').classList.contains('quieto')")
    pg.wait_for_timeout(400)
    pg.screenshot(path=TELAS / "leitor-so-pagina.png")
    check(pg.evaluate("getComputedStyle(document.querySelector('.barra-l')).opacity") == "0", "parado, só a página")
    pg.set_viewport_size({"width": 380, "height": 700})
    pg.mouse.move(200, 300, steps=3)
    pg.wait_for_timeout(300)
    check(pg.evaluate("[...document.querySelectorAll('.barra-l')].every(b => b.scrollWidth <= innerWidth)"), "cabe numa janela estreita")
    pg.screenshot(path=TELAS / "leitor-380.png")
fim()

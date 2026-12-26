"""O programa de verdade, na tela, com extensões de verdade que precisam do navegador e do desenho do Android: instalar, abrir uma obra, ver a amostra, usar "Guardar e ler" e ler o capítulo inteiro no leitor, da primeira à última página. Usa os sites delas.
A Blitz Toons abre o navegador invisível; a xkcd desenha o texto como página.
cenario_paginas.py [nome,nome]   Dados numa pasta temporária.
Com ESTANTE3_PROGRAMA, usa uma Estante instalada (a pasta com app, python e motor), com o Python e o motor dela, e no fim deixa que ela se feche sozinha."""
import json, os, pathlib, re, shutil, subprocess, sys, time, urllib.request
R = pathlib.Path(__file__).parents[1]; E3 = pathlib.Path(os.environ.get("ESTANTE3_CODIGO") or str(R.parent / "Estante3")); NOMES = (sys.argv[1] if len(sys.argv) > 1 else "Blitz Toons,xkcd").split(","); sys.argv = ["cenario_paginas.py"]
sys.path[:0] = [str(E3 / "testes")]; sys.dont_write_bytecode = True
import apoio; from apoio import RAIZ, esperar, montar_antiga, porta_livre
from playwright.sync_api import sync_playwright
from estante3.nucleo import conversao
apoio.socket.getaddrinfo = apoio._real
REPO = "https://github.com/keiyoushi/extensions/raw/repo/index.pb"; ruim = 0; erros = []
ADULTO = re.compile(r"adult|hentai|smut|ecchi|mature|18\+|\+18|yaoi|yuri|er[óo]tic|porn|nsfw|sexual|sexo|íntima|doujin|boys.?love|\bBL\b|\bGL\b|成人", re.I)
def check(c, m):
    global ruim; ruim += not c; print("  ok -" if c else "  FALHOU -", m, flush=True)
velha, nova = montar_antiga(), RAIZ / "nova"; conversao.trazer(velha, nova, lambda *a: None, lambda: None)
P = porta_livre(); U = f"http://127.0.0.1:{P}/"; fotos = R / "dist/cenarios"; fotos.mkdir(parents=True, exist_ok=True)
INST = os.environ.get("ESTANTE3_PROGRAMA"); INST = INST and pathlib.Path(INST); INST and os.environ.pop("ESTANTE3_MOTOR", None)
prog = subprocess.Popen([str(INST / "python/pythonw.exe"), str(INST / "app/Estante3.pyw")] if INST else [sys.executable, str(E3 / "Estante3.pyw")], env={**os.environ, "ESTANTE3_SOZINHA": "25" if INST else "60", "ESTANTE3_PORTA": str(P), "ESTANTE3_SEM_JANELA": "1", "ESTANTE3_SO_LOCAL": "1"})
def no_ar():
    try: return urllib.request.urlopen(U + "api/quem", timeout=2).status == 200
    except OSError: return False
def ler(pg, n, foto):
    """O capítulo inteiro pelo leitor, com a tecla que a pessoa usaria. Conta as páginas que a tela mostrou de verdade, uma a uma."""
    pg.click("text=Guardar e ler"); pg.wait_for_selector(".leitor .pg, .leitor .fim-cap, #avisos .recado", state="attached"); pg.wait_for_selector(".leitor .barra-l.baixo input", state="attached")
    total = int(pg.get_attribute(".leitor .barra-l.baixo input", "max")); vistas, ruins, t = set(), {}, time.time()
    while time.time() - t < 200:
        # as que estão na tela agora: abertas (o navegador sabe o tamanho), com erro, ou ainda vindo
        l = pg.evaluate("""() => { const a = document.querySelector('.leitor .pg').getBoundingClientRect(); return [...document.querySelectorAll('.leitor .fl')].filter(e => { const b = e.getBoundingClientRect(); return b.bottom > a.top + 2 && b.top < a.bottom - 2 && b.right > a.left + 2 && b.left < a.right - 2; }).map(e => {
            const im = [...e.querySelectorAll('img')], alt = im.map(x => x.alt).find(Boolean) || '', erro = e.querySelector('.nao-veio p')?.textContent || ''; return {n: +(alt || erro).replace(/\\D+/, '').match(/^\\d+/)?.[0] || 0, certa: im.length > 0 && im.every(x => x.complete && x.naturalWidth > 1) && !e.querySelector('i[data-p]'), erro}; }); }""")
        vindo = [x for x in l if not x["certa"] and not x["erro"]]; vistas |= {x["n"] for x in l if x["certa"] and x["n"]}; ruins.update({x["n"]: x["erro"] for x in l if x["erro"]})
        if not l or vindo: pg.wait_for_timeout(80); continue
        if len(vistas) == 1 and not ruins: foto(4)
        if vistas | set(ruins) >= set(range(1, total + 1)): break
        pg.keyboard.press("PageDown"); pg.wait_for_timeout(120)
    faltou = sorted(set(range(1, total + 1)) - vistas); foto(5)
    check(not faltou, f"{n}: o capítulo inteiro no leitor, {len(vistas)} de {total} páginas em {time.time() - t:.0f} s" + (f"; faltou {faltou[:12]} {list(ruins.values())[:2]}" if faltou else ""))
    pg.keyboard.press("End"); pg.wait_for_timeout(400); pg.keyboard.press("Escape"); esperar(lambda: pg.wait_for_timeout(60) or not pg.locator(".leitor").count(), 10)
    pg.wait_for_selector("text=Ler este capítulo"); check(True, f"{n}: ao fechar, a amostra já sabe que a obra está na estante")
def filhos():
    s = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_Process | ForEach-Object { \"$($_.ProcessId) $($_.ParentProcessId) $($_.Name)\" }"], capture_output=True, text=True).stdout
    l = [x.split(" ", 2) for x in s.splitlines() if x.strip()]; meus = {str(prog.pid)}
    for _ in range(5): meus |= {a for a, b, _ in l if b in meus}
    return {a: n for a, _, n in l if a in meus and n.lower() in ("java.exe", "msedge.exe", "chrome.exe")}
try:
    check(esperar(no_ar), "a Estante abriu")
    with sync_playwright() as p:
      try:
        pg = p.chromium.launch().new_context(viewport={"width": 1320, "height": 860}, color_scheme="light").new_page(); pg.set_default_timeout(45000); pg.on("pageerror", lambda e: erros.append(str(e)))
        pg.goto(U + "#/fontes"); pg.fill("#f-end", REPO); pg.click("text=Ver o que tem"); pg.wait_for_selector(".f-visto"); pg.click("text=Adicionar este repositório"); pg.click("text=Ver extensões"); pg.wait_for_selector("#f-txt")
        def fonte(n):
            pg.evaluate("location.hash = '#/fontes'"); pg.wait_for_selector("text=Ver extensões"); pg.click("text=Ver extensões"); pg.wait_for_selector("#f-txt"); pg.fill("#f-txt", n); pg.press("#f-txt", "Enter"); esperar(lambda: pg.wait_for_timeout(100) or pg.evaluate("[...document.querySelectorAll('main button')].filter(b => b.textContent.trim() == 'Instalar').length == 1"), 20)
            print(n, "|", pg.inner_text("main .linhas")[:400].replace("\n", " / ")); mista = "adult" in pg.inner_text("main .linhas").lower(); foto = lambda k: mista or pg.screenshot(path=str(fotos / f"p-{n}-{k}.png")); foto(1); pg.locator("main button:text-is('Instalar')").first.click(); pg.wait_for_selector("text=Instalada"); check(True, f"{n}: instalada")
            pg.click("main .cab-pag >> text=Fontes"); pg.wait_for_selector("text=Extensões instaladas"); foto(2); pg.locator(f"li.fonte:has(b:text-is({json.dumps(n, ensure_ascii=False)})) .f-uma a").first.click(); pg.wait_for_selector("#f-q", timeout=95000); pg.wait_for_selector(".item, main .erro, main p:has-text('não achou nada')", timeout=95000)
            if not pg.locator(".item").count() and not pg.locator("main .erro").count(): print("   a lista veio vazia: procurando"); pg.fill("#f-q", "one"); pg.press("#f-q", "Enter"); pg.wait_for_selector(".item, main .erro, main h2:has-text('Resultados para')", timeout=95000)
            q = pg.locator(".item").count(); check(q > 0, f"{n}: {q} obras na lista")
            for k in range(min(q, 6)):  # obra com marca de adulta é pulada, e de uma fonte mista não se tira foto
                pg.locator(".item").nth(k).click(); pg.wait_for_selector(".f-caps, main .erro", state="attached", timeout=95000)
                if pg.locator(".f-caps a").count() and not ADULTO.search(pg.inner_text("main")): break
                print("   obra pulada", "" if pg.locator(".f-caps a").count() else "(sem capítulo livre)"); pg.go_back(); pg.wait_for_selector(".item")
            else: raise AssertionError("nenhuma obra livre no começo da lista")
            c = pg.locator(".f-caps a").count(); check(c > 0, f"{n}: {c} capítulos"); t = time.time()
            for k in dict.fromkeys((c - 1, 0, c // 2)):  # um capítulo que caiba no teste
                pg.locator(".f-caps a").nth(k).click(); ok = esperar(lambda: pg.wait_for_timeout(100) or pg.locator("main .erro:visible").count() or pg.evaluate("(document.querySelector('.f-pagina') || {}).naturalWidth > 100"), 60)
                m = re.search(r"Página 1 de (\d+)", pg.inner_text("main")); 
                if ok and not pg.locator("main .erro:visible").count() and (not m or int(m[1]) <= 130): break
                print("   capítulo pulado:", m[0] if m else pg.inner_text("main").strip()[:160].replace("\n", " / ")); pg.go_back(); pg.wait_for_selector(".f-caps a")
            else: raise AssertionError("nenhum capítulo curto que abra")
            check(ok, f"{n}: a página aparece ({time.time() - t:.0f} s): " + pg.evaluate("(document.querySelector('main') || document.body).innerText").strip()[:120].replace("\n", " / ")); foto(3); ler(pg, n, foto)
        for n in NOMES:  # uma fonte que falha não impede as outras
            try: fonte(n)
            except Exception as e:
                check(False, f"{n}: parou: {str(e)[:200]} | " + pg.evaluate("document.body.innerText")[:300].replace("\n", " / ")); pg.screenshot(path=str(fotos / f"falhou-{n}.png")) if "adult" not in pg.inner_text("body").lower() else None
                pg.goto(U + "#/hoje"); pg.reload(); pg.goto(U + "#/fontes")
        f = filhos(); print("   abertos pela Estante:", sorted(f.values())); check(not erros, f"nenhum erro na tela {erros[:2]}")
      except Exception: print(pg.evaluate("location.hash")); raise
except Exception as e:
    check(False, f"parou: {str(e)[:300]}"); f = filhos()
finally:
    if INST:
        try: check(prog.wait(60) == 0, "sem janela, a Estante instalada se fechou sozinha")
        except subprocess.TimeoutExpired: check(False, "a Estante instalada não se fechou sozinha")
    prog.kill()
time.sleep(3); vivos = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Process -Id " + ",".join(f or ["0"]) + " -EA SilentlyContinue | ForEach-Object { $_.Name }"], capture_output=True, text=True).stdout.split() if f else []
check(not vivos, f"a Estante fechou{'' if INST else ' de repente'}, e nada dela ficou aberto {vivos}"); shutil.rmtree(RAIZ, ignore_errors=True); print("Tudo certo" if not ruim else f"FALHOU: {ruim}"); sys.exit(bool(ruim))

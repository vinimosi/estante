"""Os cenários 1, 2, 3, 16 e 17 de ponta a ponta: o programa aberto de verdade, um repositório público, a extensão da Komga sem mudança e uma Komga local. Dados numa pasta temporária."""
import json, os, pathlib, re, shutil, sqlite3, subprocess, sys, tempfile, threading, time, urllib.request
R = pathlib.Path(__file__).parents[1]; E3 = pathlib.Path(os.environ.get("ESTANTE3_CODIGO") or str(R.parent / "Estante3")); sys.argv = ["cenarios.py"]
sys.path[:0] = [str(E3 / "testes"), str(R / "provas")]; sys.dont_write_bytecode = True
import apoio; from apoio import RAIZ, esperar, montar_antiga, porta_livre
import komga; from playwright.sync_api import sync_playwright
from estante3.nucleo import conversao
REPO = "https://github.com/keiyoushi/extensions/raw/repo/index.pb"
def check(c, m):
    """Falha sem sair na hora: os programas abertos aqui precisam ser fechados."""
    if not c: raise AssertionError(m)
    print("  ok -", m)
T0 = time.time(); K, erros = {}, []
apoio.socket.getaddrinfo = apoio._real
def abre_komga():
    try: K["p"], K["url"], K["pede"] = komga.ligar(RAIZ / "komga", porta_livre())
    except BaseException as e: K["erro"] = e
(RAIZ / "komga").mkdir(); t = threading.Thread(target=abre_komga); t.start()
velha, nova = montar_antiga(), RAIZ / "nova"; conversao.trazer(velha, nova, lambda *a: None, lambda: None)
P = porta_livre(); U = f"http://127.0.0.1:{P}/"
prog = subprocess.Popen([sys.executable, str(E3 / "Estante3.pyw")], env={**os.environ, "ESTANTE3_PORTA": str(P), "ESTANTE3_SEM_JANELA": "1", "ESTANTE3_SO_LOCAL": "1"})
def no_ar():
    try: return urllib.request.urlopen(U + "api/quem", timeout=2).status == 200
    except OSError: return False
def motores():
    s = subprocess.run(["powershell", "-NoProfile", "-Command", f"Get-CimInstance Win32_Process -Filter \"name='java.exe' and ParentProcessId={prog.pid}\" | ForEach-Object {{ $_.ProcessId }}"], capture_output=True, text=True).stdout
    return [int(x) for x in s.split()]
fotos = R / "dist/cenarios"; fotos.mkdir(parents=True, exist_ok=True)
try:
    check(esperar(no_ar), "a Estante 3 abriu, com dados de mentira numa pasta temporária")
    with sync_playwright() as p:
        pg = p.chromium.launch().new_context(viewport={"width": 1320, "height": 860}, color_scheme="light").new_page(); pg.set_default_timeout(15000)
        pg.on("pageerror", lambda e: erros.append(str(e))); foto = lambda n: pg.screenshot(path=str(fotos / f"{n}.png"))
        ate = lambda js, d: check(esperar(lambda: pg.wait_for_timeout(60) or pg.evaluate(js), 40), d)
        print("Cenário 1: adicionar um repositório"); pg.goto(U + "#/fontes"); pg.fill("#f-end", "http://127.0.0.1:1/index.pb"); pg.click("text=Ver o que tem"); pg.wait_for_selector(".erro:has-text('https')")
        pg.fill("#f-end", REPO); t1 = time.time(); pg.click("text=Ver o que tem"); pg.wait_for_selector(".f-visto"); foto("1-repositorio")
        check("9add655a 78e96c4e" in pg.inner_text(".f-visto"), f"mostra origem, quantidade e chave antes de confirmar ({time.time() - t1:.1f} s): " + pg.inner_text(".f-visto p >> nth=0")); pg.click("text=Adicionar este repositório")
        print("Cenário 2: consultar as extensões"); pg.click("text=Ver extensões"); pg.wait_for_selector("#f-txt"); total = pg.inner_text("[role=status]"); pg.fill("#f-txt", "komga"); pg.press("#f-txt", "Enter"); ate("document.querySelectorAll('main .linhas li').length === 1", f"lista ({total}) e acha a Komga pelo nome"); foto("2-extensoes")
        print("Cenário 3: instalar"); t1 = time.time(); pg.click("text=Instalar"); pg.wait_for_selector("text=Instalada"); check(True, f"baixa, confere a assinatura, experimenta e instala em {time.time() - t1:.1f} s")
        pg.click("main .cab-pag >> text=Fontes"); pg.wait_for_selector("text=Extensões instaladas"); foto("3-instalada")
        t.join()
        if "erro" in K: raise K["erro"]
        print("Cenário 16: a Komga"); pg.click(".f-uma a >> nth=0"); pg.click("text=Ajustes desta fonte"); pg.wait_for_selector(".f-ajustes"); foto("4-ajustes")
        campos = pg.evaluate("[...document.querySelectorAll('.f-ajustes [data-chave]')].map(e => [e.dataset.chave, e.dataset.tipo])"); print("   campos:", campos)
        for k, tipo in campos:
            c = pg.locator(f"[data-chave={json.dumps(k)}]")
            if k == "Password": c.fill(komga.SENHA)
            elif re.search("address|endere", k, re.I): c.fill(K["url"])
            elif re.search("user|e-?mail", k, re.I): c.fill(komga.CONTA)
        pg.click(".f-ajustes >> text=Guardar"); t1 = time.time()
        pg.wait_for_selector(".item, main .erro"); print("   ", pg.inner_text("main")[:300].replace("\n", " / ")); check(pg.locator(".item").count() == 3, f"as três obras do servidor aparecem ({time.time() - t1:.1f} s)")
        pg.fill("#f-q", "farol"); t1 = time.time(); pg.press("#f-q", "Enter"); pg.wait_for_selector("text=Resultados para"); check(pg.locator(".item").count() == 1, f"busca pelo nome ({time.time() - t1:.1f} s)")
        ate("[...document.querySelectorAll('.item img')].length === 1 && [...document.querySelectorAll('.item img')].every(i => i.naturalWidth)", "com a capa"); foto("5-busca")
        pg.click(".item"); pg.wait_for_selector(".f-caps a"); check(pg.locator(".f-caps a").count() == 4, "a obra e os quatro capítulos"); foto("6-obra")
        t1 = time.time(); pg.click(".f-caps a >> nth=0"); pg.wait_for_selector("text=Página 1 de 5"); ate("document.querySelector('.f-pagina').naturalWidth === 900", f"uma página, do tamanho original"); foto("7-pagina")
        busca = lambda: (pg.evaluate("location.hash = '#/leitura'"), pg.wait_for_selector("h1:text-is('Leitura')"), pg.evaluate("location.hash = '#/fontes'"), pg.click(".f-uma a >> nth=0"), pg.wait_for_selector("#f-q"))
        print("Cenário 17: matar o motor"); ms = motores(); check(len(ms) == 1, "um motor aberto"); busca()
        subprocess.run(["taskkill", "/f", "/pid", str(ms[0])], capture_output=True); pg.fill("#f-q", "horta"); t1 = time.time(); pg.press("#f-q", "Enter"); pg.wait_for_selector(".item:has-text('Horta'), main .erro")
        check(pg.locator(".item:has-text('Horta')").count() == 1 and motores() != ms, f"o motor volta sozinho e a busca funciona ({time.time() - t1:.1f} s)")
        check(not erros, f"nenhum erro na tela {erros[:2]}")
    reg = (nova / "estante.log").read_text("utf-8", "replace")
    check(komga.SENHA not in reg and not [a for a in nova.rglob("*") if a.is_file() and komga.SENHA.encode() in a.read_bytes()], "a senha não está escrita em arquivo nenhum, nem no registro")
    print("   linhas no registro:", len(reg.splitlines())); print("\n".join("   " + x[:200] for x in reg.splitlines() if "HTTP/1.1" not in x)[:1500])
except Exception as e:
    print("PAROU:", str(e)[:300]); print((nova / "estante.log").read_text("utf-8", "replace")[-2500:]); print(json.dumps({k: {**v, "preferencias": "..."} for k, v in json.loads((nova / "extensoes/estado.json").read_text("utf-8"))["extensoes"].items()})[:900]); raise SystemExit(1)
finally:
    prog.kill(); t.join()
    if "p" in K: K["p"].kill(); K["p"].wait()
time.sleep(1); check(not motores(), "a Estante fechou e o motor também"); print(f"{time.time() - T0:.0f} s"); shutil.rmtree(RAIZ, ignore_errors=True)

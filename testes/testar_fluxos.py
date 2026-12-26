"""Os nove usos, do começo ao fim, com o programa de verdade e a tela clicada como a pessoa clica: abrir; carregar os jogos; achar e iniciar um jogo; perceber a
música; mostrar os dados e a letra; abrir a biblioteca; ler; sincronizar; fechar e abrir de novo com tudo no lugar. Programa e jogo rodam de verdade; lojas, sites e contas, não."""
import atexit
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.request
import zipfile

from PIL import Image
from playwright.sync_api import sync_playwright

from apoio import PROGRAMA, RAIZ, check, esperar, fim, foto, ler_ja, montar_antiga, porta_livre
from estante3.nucleo import unica

velha, nova, FORA, HQ, HD = montar_antiga(), RAIZ / "nova", RAIZ / "fora", RAIZ / "hq", RAIZ / "meus jogos"
FORA.mkdir()
shutil.rmtree(nova, ignore_errors=True)
(HQ / "Papel").mkdir(parents=True)
for n in (1, 2):
    with zipfile.ZipFile(HQ / "Papel" / f"Capítulo {n}.cbz", "w") as z:
        for i in range(1, 7):
            Image.new("RGB", (600, 900 + i), (i * 30, 90, 120)).save(RAIZ / "p.jpg")
            z.write(RAIZ / "p.jpg", f"{i}.jpg")
(HD / "Vale do Sino").mkdir(parents=True)
shutil.copy(os.path.join(os.environ["SystemRoot"], "System32", "PING.EXE"), HD / "Vale do Sino" / "Vale do Sino.exe")
(FORA / "conta.json").write_text(json.dumps({"99": {"titulo": "Torre de Papel", "cap": 73, "lista": "Lendo", "nota": None}}), "utf-8")
conta = lambda: json.loads(ler_ja(FORA / "conta.json"))["99"]
antes, porta = foto(velha), porta_livre()
URL = f"http://127.0.0.1:{porta}/"
amb = {**os.environ, "ESTANTE3_DATA": str(nova), "ESTANTE3_FORA": str(FORA), "ESTANTE3_PORTA": str(porta), "ESTANTE3_SEM_JANELA": "1", "ESTANTE3_SOZINHA": "4", "PYTHONDONTWRITEBYTECODE": "1"}
abertos = []


def inteiro(p):
    """Um arquivo do programa aberto. Se está sendo gravado, tenta de novo; um que continua fechado para leitura derruba o teste."""
    for vez in range(40):
        try:
            return p.read_bytes()
        except FileNotFoundError:  # saiu entre a lista e a leitura
            return b""
        except PermissionError:
            if vez == 39:
                raise
            time.sleep(.25)


def abrir():
    abertos.append(subprocess.Popen([sys.executable, str(PROGRAMA / "testes/programa_falso.py")], env=amb, creationflags=0x08000000))
    return abertos[-1]


atexit.register(lambda: [p.kill() for p in abertos if p.poll() is None])
escolhe = lambda p: (FORA / "escolha.txt").write_text(str(p), "utf-8")


def pede(c, metodo="GET", corpo=None):
    r = urllib.request.Request(URL + c, json.dumps(corpo).encode() if corpo is not None else None, {"X-Estante": "1", "Content-Type": "application/json"}, method=metodo)
    with urllib.request.urlopen(r, timeout=20) as x:
        return json.loads(x.read() or b"null")


def um(sql, *a):
    b = sqlite3.connect(f"file:{nova / 'estante.db'}?mode=ro", uri=True)
    try:
        return b.execute(sql, a).fetchone()
    finally:
        b.close()


erros = []


def janela(nav):
    pg = nav.new_page(viewport={"width": 1320, "height": 860})
    pg.set_default_timeout(8000)
    pg.on("pageerror", lambda e: erros.append(str(e)))
    pg.on("crash", lambda *_: erros.append("a página caiu"))
    return pg


espera = lambda pg, f, s=15: esperar(lambda: pg.wait_for_timeout(60) or f(), s)
vai = lambda pg, h, sel: (pg.evaluate(f"location.hash = '#/{h}'"), ve(pg, sel))


def ve(pg, sel, **k):
    """Espera aparecer; se não vier, conta o que está na tela."""
    try:
        pg.wait_for_selector(sel, **k)
    except Exception as e:
        print("na tela:", pg.inner_text("body")[:700])
        check(False, f"{sel} aparece ({type(e).__name__})")


with sync_playwright() as p:
    nav = p.chromium.launch()
    print("1. Abrir")
    prog = abrir()
    check(esperar(lambda: unica.quem_usa(porta, nova) == "estante", 25), "o programa abre")
    pg = janela(nav)
    pg.goto(URL)
    pg.click("button:has-text('Trazer')")
    ve(pg, "text=/confer/i", timeout=30000)
    check(espera(pg, lambda: pede("api/estado")["situacao"] == "pronta", 30) and pede("api/estado")["conferencia"]["certo"], "traz os dados da Estante 2 e confere")

    print("2. Carregar os jogos")
    pg.goto(URL + "#/jogos")
    ve(pg, "text=/Vale ?Encantado/")
    check("Escondido" not in pg.inner_text("main"), "os jogos aparecem, sem os escondidos")

    print("3. Achar e iniciar um jogo")
    escolhe(HD)
    vai(pg, "origens", "[data-pasta-nova]")
    pg.click("[data-pasta-nova]")
    check(espera(pg, lambda: um("SELECT 1 FROM jogos WHERE nome='Vale do Sino'"), 25), "um jogo novo na pasta acompanhada é achado sozinho")
    jid = um("SELECT id FROM jogos WHERE nome='Vale do Sino'")[0]
    pede(f"api/jogo/{jid}", "PATCH", {"argumentos": "-n 34 127.0.0.1"})
    vai(pg, f"jogo/{jid}", ".abertura .bt:text-is('Jogar')")
    pg.click(".abertura .bt:text-is('Jogar')")
    check(espera(pg, lambda: pede("api/estado")["abertos"]), "Jogar abre o jogo, e a Estante percebe que ele está aberto")

    print("4. Perceber a música")
    (FORA / "tocando.json").write_text(json.dumps({"status": "tocando", "desde": time.time()}), "utf-8")
    ve(pg, "footer:has-text('Maré')")
    check("Aurora Sul" in pg.inner_text("footer"), "a música aparece embaixo, em qualquer tela")

    print("5. Os dados e a letra")
    vai(pg, "musica", ".sala h1:text-is('Maré')")
    ve(pg, "text=Verso de teste número 3")
    check(espera(pg, lambda: "Cartas ao Litoral" in pg.inner_text("main") and "2022" in pg.inner_text("main")), "a letra acompanha, com o disco e o ano")
    check(espera(pg, lambda: um("SELECT count(*) FROM tocadas WHERE titulo='Maré'")[0] == 1, 45), "e ela entra no histórico")

    print("6. A biblioteca de mangás")
    vai(pg, "leitura", "text=Torre de Papel")
    check(pg.locator("main a[href^='#/serie/']").count() > 20, "as obras aparecem")
    escolhe(HQ)
    pede("api/leitura/pastas", "POST", {})
    ob = pede("api/fontes/pc/buscar", "POST", {})["obras"][0]
    sid = pede("api/leitura/obras", "POST", {"fonte": "pc", "obra": ob, "nova": True})["id"]

    print("7. O leitor")
    onde = lambda: um("SELECT cap, pagina FROM cap_posicoes WHERE cap IN (SELECT id FROM caps WHERE serie=?)", sid)
    vai(pg, f"serie/{sid}", "a.bt:has-text('Ler')")
    pg.click("a.bt:has-text('Ler')")
    ve(pg, ".leitor img")
    for _ in range(14):  # em tira, o espaço desce um pedaço da tela
        if "3 de 6" in pg.inner_text(".leitor"):
            break
        pg.keyboard.press("Space")
        pg.wait_for_timeout(350)
    check(espera(pg, lambda: (onde() or [0, 0])[1] == 2), f"lê, vira a página e guarda onde parou {onde()}")
    pg.keyboard.press("Escape")
    ve(pg, ".leitor", state="detached")

    print("8. Sincronizar")
    vai(pg, "contas", "[data-c-entrar=mu]")
    pg.fill("#c-u", "Leitora")
    pg.fill("#c-s", "Senha-Boa-77")
    pg.click("[data-c-entrar=mu] .bt")
    ve(pg, "text=Conta de Leitora")
    cap = um("SELECT id FROM caps WHERE serie='s001' AND numero=74")[0]
    pede("api/leitura/s001/marcar", "POST", {"caps": [cap], "leitura": "lido"})
    check(espera(pg, lambda: conta()["cap"] == 74, 40), "o capítulo lido aqui aparece na conta")
    c = json.loads(ler_ja(FORA / "conta.json"))
    c["99"]["cap"] = 75
    (FORA / "conta.json").write_text(json.dumps(c), "utf-8")
    pg.click("[data-c-ja=mu]")
    check(espera(pg, lambda: um("SELECT lido FROM series WHERE id='s001'")[0] == 75, 40), "e o que foi lido noutro lugar aparece aqui")
    check(not any(b"Senha-Boa-77" in inteiro(x) for x in list(nova.rglob("*")) if x.is_file()), "a senha não ficou guardada em lugar nenhum")

    check(espera(pg, lambda: not pede("api/estado")["abertos"], 50) and 30 <= um("SELECT segundos FROM jogos WHERE id=?", jid)[0] <= 42, f"o jogo aberto lá atrás fechou, e o tempo está certo ({um('SELECT segundos FROM jogos WHERE id=?', jid)[0]:.0f} s de 33)")

    print("9. Fechar e abrir de novo")
    pede("api/tela", "PUT", {"tema": "escuro"})
    quadro = lambda: {t: um(f"SELECT count(*) FROM {t}")[0] for t in ("jogos", "series", "caps", "leituras", "tocadas", "jogo_sessoes", "etiquetas", "cap_posicoes")} | {
        "tempo": um("SELECT sum(segundos) FROM jogos")[0], "lido": um("SELECT sum(lido) FROM series")[0], "nota": um("SELECT nota FROM jogos WHERE id='j001'")[0]}
    (FORA / "tocando.json").unlink()
    pg.wait_for_timeout(1500)
    fica = quadro()
    pg.close()
    check(esperar(lambda: prog.poll() is not None, 40) and "Fechada." in (nova / "estante.log").read_text("utf-8"), "fechada a janela, o programa se fecha sozinho, direito")
    prog = abrir()
    check(esperar(lambda: unica.quem_usa(porta, nova) == "estante", 25), "e abre de novo")
    pg = janela(nav)
    pg.goto(URL)
    ve(pg, "h1")
    check(quadro() == fica and pg.evaluate("document.documentElement.dataset.tema") == "escuro", f"com tudo no lugar: {fica['jogos']} jogos, {fica['series']} obras, o tempo, as notas e o tema")
    vai(pg, "contas", "text=Conta de Leitora")
    vai(pg, f"jogo/{jid}", "h1:has-text('Vale do Sino')")
    vai(pg, "arquivo", "text=Maré")
    vai(pg, f"serie/{sid}", "a.bt:has-text('Continuar'), a.bt:has-text('Ler')")
    pg.click("a.bt:has-text('Continuar'), a.bt:has-text('Ler')")
    ve(pg, ".leitor img")
    check(espera(pg, lambda: "3 de 6" in pg.inner_text(".leitor")) and onde()[1] == 2, "a conta continua ligada, a música está no Arquivo e o leitor abre na página em que parou")
    pg.close()
    nav.close()
    prog.wait(40)
log = (nova / "estante.log").read_text("utf-8")
check("Traceback" not in log and not erros, f"nenhum erro no programa nem nas telas {erros[:2]}")
check("Senha-Boa-77" not in log and "Torre de Papel" not in log and "Maré" not in log, "o registro não diz senha, obra nem música")
check(foto(velha) == antes, "os dados da Estante 2 não mudaram em nada")
fim()

"""Matar tudo no meio da leitura: o motor, o programa e a janela. O ponto da leitura volta, e o que está no computador nem percebe."""
import os
import signal
import sqlite3
import subprocess
import sys
import urllib.request

from apoio_leitor import *  # noqa: F403
from apoio import PROGRAMA, porta_livre
import fonte_falsa as FF

ate_que = lambda f, s=20: esperar(f, s)

print("O motor morre")
rep, F1 = FF.Repositorio(), FF.fonte_id("um")
rep.pacotes = {"um.jar": FF.pacote("um")}
real = S.Fontes
dados2 = RAIZ / "outra"
conversao.trazer(velha, dados2)
S.Fontes = lambda d, a: real(d, a, lambda e: FF.Falso(dados2 / "extensoes/troca" / e[-60:]), (.05, .1, .15))
app2 = criar(dados2, velha)
est2 = app2.estante


def ped2(m, u, corpo=None):
    r = app2.test_client().open(u, method=m, base_url="http://127.0.0.1:8766", headers={"X-Estante": "1"}, **({"json": corpo} if corpo is not None else {}))
    return r.status_code, r.get_json(silent=True) if r.is_json else r.data


est2.fontes.propria("pc").pastas = lambda: [str(HQ)]
ped2("POST", "/api/fontes/repositorio", {"endereco": rep.url, "chave": FF.CHAVE})
ped2("POST", "/api/fontes/extensao", {"endereco": rep.url, "pacote": "ext.de.um"})
o = ped2("POST", "/api/leitura/obras", {"fonte": F1, "obra": {"url": "/obra/1", "titulo": "Obra 1", "memo": {"n": 1}}})[1]["id"]
k = ped2("GET", f"/api/serie/{o}")[1]["caps"][0]["id"]
pc = ped2("POST", "/api/leitura/obras", {"fonte": "pc", "obra": obras["Papel"], "nova": True})[1]["id"]
kpc = ped2("GET", f"/api/serie/{pc}")[1]["caps"][0]["id"]
st, d = ped2("GET", f"/api/ler/{k}")
check(st == 200 and d["online"] and ped2("GET", f"/api/ler/pagina/{d['vez']}/0")[0] == 200, "lê um capítulo da extensão")
st, dp = ped2("GET", f"/api/ler/{kpc}")
morre = lambda: ped2("POST", f"/api/fontes/{F1}/buscar", {"texto": "morre", "pagina": 1})
r = morre()
check(r[0] == 502 and r[1]["codigo"] == "motor", f"o motor morreu {r}")
check(all(ped2("GET", f"/api/ler/pagina/{dp['vez']}/{i}")[0] == 200 for i in range(3)) and ped2("GET", f"/api/ler/{kpc}")[0] == 200, "o capítulo do computador nem percebe")
est2.leitor.cache.pasta = RAIZ / "vazio"
ate_que(lambda: ped2("GET", f"/api/ler/pagina/{d['vez']}/1")[0] == 200, 10)
check(ped2("GET", f"/api/ler/pagina/{d['vez']}/1")[0] == 200, "e a página da extensão volta com o motor, no mesmo capítulo aberto")
est2.fontes.motores.fechar()
est2._fechar()

print("O programa morre no meio de uma tira")
with est.banco.gravar() as g:  # o programa de verdade só conhece as pastas pelo ajuste
    g.execute("INSERT OR REPLACE INTO ajustes VALUES ('estante3.quadrinhos', ?)", (json.dumps([str(HQ)]),))
est._fechar()
porta = porta_livre()
U = f"http://127.0.0.1:{porta}/"
amb = {**os.environ, "ESTANTE3_DATA": str(nova), "ESTANTE3_PORTA": str(porta), "ESTANTE3_SEM_JANELA": "1", "ESTANTE3_SOZINHA": "60", "ESTANTE3_SO_LOCAL": "1", "PYTHONDONTWRITEBYTECODE": "1"}


def abrir():
    p = subprocess.Popen([sys.executable, str(PROGRAMA / "Estante3.pyw")], env=amb, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def vivo():
        try:
            return urllib.request.urlopen(U + "api/estado", timeout=2).status == 200
        except OSError:
            return False
    check(ate_que(vivo), "o programa abre")
    return p


POS = "(() => { const c = document.querySelector('.pg'), y = c.scrollTop + c.clientHeight / 2; for (const f of document.querySelectorAll('.tira .fl')) { const a = f.offsetTop, b = f.offsetHeight; if (y >= a && y < a + b) return f.dataset.i * 5000 + (y - a); } })()"
perto = lambda a, b: abs(a - b) <= .02 * 800
prog = abrir()
perfil = RAIZ / "perfil"
with sync_playwright() as p:
    def navegador():
        cx = p.chromium.launch_persistent_context(str(perfil), viewport={"width": 1200, "height": 800}, args=["--remote-debugging-port=0"])
        pg = cx.pages[0]
        pg.set_default_timeout(15000)
        pg.goto(U + f"#/ler/{TO[1]}")
        pg.wait_for_selector(".leitor .barra-l")
        pg.wait_for_function("() => document.querySelector('.fl img')")
        return cx, pg

    cx, pg = navegador()
    pg.mouse.move(600, 400, steps=2)
    pg.evaluate("document.querySelector('.pg').scrollTop = 12000")
    for _ in range(5):
        pg.mouse.wheel(0, 120)
        pg.wait_for_timeout(60)
    pg.wait_for_timeout(2300)
    y = pg.evaluate(POS)
    prog.kill()
    prog.wait()
    pg.keyboard.press("PageDown")
    pg.wait_for_timeout(500)
    check(pg.locator(".fl img").count() >= 1, "com o programa morto, as páginas que já chegaram continuam na tela")
    pg.evaluate("document.querySelector('.pg').scrollTop = 30000")
    pg.wait_for_selector(".nao-veio")
    prog = abrir()
    pg.wait_for_function("() => !document.querySelector('.nao-veio') && [...document.querySelectorAll('.fl img')].some(i => { const r = i.getBoundingClientRect(); return r.top < 700 && r.bottom > 100; })", timeout=25000)
    check(perto(pg.evaluate("document.querySelector('.pg').scrollTop"), 30000), "o programa volta, e as páginas também, no mesmo lugar e sem a pessoa fazer nada")
    pg.evaluate("document.querySelector('.pg').scrollTop = 21000")
    parou, ultima = time.time(), lambda: sqlite3.connect(f"file:{(nova / 'estante.db').as_posix()}?mode=ro", uri=True).execute("SELECT em FROM cap_posicoes WHERE cap=?", (TO[1],)).fetchone()
    pg.mouse.wheel(0, 120)
    # o leitor grava 1,5 s depois de a pessoa parar. Quem grava depois disso já gravou o lugar novo
    check(ate_que(lambda: pg.wait_for_timeout(50) or (ultima() or [0])[0] >= parou + 1.4, 10), f"parou de rolar: o lugar foi guardado em {time.time() - parou:.1f} s")
    y = pg.evaluate(POS)

    print("A janela morre no meio de uma tira")
    import psutil
    alvo = [x for x in psutil.process_iter(["cmdline"]) if any(str(perfil) in a for a in x.info["cmdline"] or [])]
    for x in alvo:
        try:
            x.kill()
        except psutil.Error:
            pass
    prog.kill()
    prog.wait()
    prog = abrir()
    cx, pg = navegador()
    d = abs(pg.evaluate(POS) - y) / 800
    check(d <= .02, f"os dois mortos: volta ao mesmo ponto, com {d:.2%} da altura da tela de diferença")
    cx.close()
prog.kill()
prog.wait()
b = sqlite3.connect(nova / "estante.db")
check(b.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "o banco continua inteiro")
b.close()
fim()

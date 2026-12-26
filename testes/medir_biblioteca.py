"""Mede a Estante com uma biblioteca de 20 mil itens (17 mil obras e 3 mil jogos), 120 mil leituras e 20 mil músicas. Tudo de mentira, numa pasta temporária.

    python testes/medir_biblioteca.py

Sai com erro se alguma tela demorar mais do que o limite."""
import json
import os
import sys
import threading
import time

import psutil
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from apoio import RAIZ, T0, dados, fim, check, montar_antiga
from estante3.nucleo import conversao
from estante3.servidor import criar

LIMITE = {"abrir": 3000, "tela": 1500, "resposta": 400}  # milissegundos
eu = psutil.Process()
mb = lambda: eu.memory_info().rss / 1e6

print("Montar")
velha, nova = montar_antiga(series=17000), RAIZ / "nova"
lib = json.loads((velha / "library.json").read_text("utf-8"))
base = lib["games"][0]
gen, sit = ["RPG", "Ação", "Puzzle", "Corrida"], ["jogando", "zerado", "", "quero"]
lib["games"] += [{**base, "id": f"g{i:05}", "name": f"Jogo de prova {i}", "exe": rf"C:\Jogos\g{i}\jogo.exe", "cover": None, "genres": [gen[i % 4]], "situacao": sit[i % 4], "added": T0 + i,
                  "playtime": i * 7, "sessoes": [[1780000000 + i * 90, 600]], "last_played": 1780000000 + i * 90, "favorite": i % 50 == 0} for i in range(2995)]
(velha / "library.json").write_text(json.dumps(lib), "utf-8")
t = time.time()
conversao.trazer(velha, nova)
print(f"  trazer da Estante 2: {time.time() - t:.1f} s")
app = criar(nova, velha)
est = app.estante
agora = time.time()
with est.banco.gravar() as c:
    c.executemany("INSERT INTO leituras (serie, capitulo, em, aqui) VALUES (?,?,?,1)", ((f"s{5 + i % 16000:03}", i % 200 + 1, agora - i * 700) for i in range(120000)))
    c.executemany("INSERT INTO tocadas (em, chave, titulo, artista, fonte, duracao, aqui) VALUES (?,?,?,?,'Spotify',200,1)",
                  ((agora - i * 4000, f"faixa {i % 3000}|artista {i % 300}", f"Faixa {i % 3000}", f"Artista {i % 300}") for i in range(20000)))
srv = make_server("127.0.0.1", 0, app, threaded=True)
srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL, ruins = f"http://127.0.0.1:{srv.server_port}", []


def mede(nome, ms, limite, extra=""):
    print(f"  {nome:<34}{ms:7.0f} ms  {extra}")
    if ms > limite:
        ruins.append(f"{nome}: {ms:.0f} ms (limite {limite})")


print("Respostas do servidor (a melhor de três)")
cl = app.test_client()
mes = time.strftime("%Y-%m")
for rota in ("/api/acervo", "/api/hoje", f"/api/arquivo?mes={mes}", "/api/biblioteca", "/api/numeros", "/api/achar?q=faixa+29", "/api/serie/s100", "/api/jogo/g00100", "/api/musica/historico", "/api/estado"):
    tempos = []
    for _ in range(3):
        t = time.perf_counter()
        r = cl.get(rota, base_url="http://127.0.0.1:8766")
        tam = len(r.get_data())
        tempos.append((time.perf_counter() - t) * 1000)
    if r.status_code == 404:
        print(f"  {rota:<34} (não existe)")
        continue
    mede(rota, min(tempos), 1500 if rota == "/api/acervo" else LIMITE["resposta"], f"{tam / 1e3:.0f} KB, {r.status_code}")

ESPERA = """async h => {
  const main = document.querySelector('main'), de = main.innerHTML, t = performance.now();
  location.hash = h;
  const quadro = () => new Promise(r => requestAnimationFrame(() => setTimeout(r)));
  let antes = '', parado = 0;
  while (performance.now() - t < 15000) { await quadro(); const a = main.childElementCount + '|' + main.innerHTML.length;
    if (a === antes && main.innerText.length > 20 && main.innerHTML !== de) { if (!parado) parado = performance.now(); if (performance.now() - parado > 400) break; } else { parado = 0; antes = a; } }
  return parado - t; }"""
print("Telas")
with sync_playwright() as p:
    nav = p.chromium.launch()
    pg = nav.new_page(viewport={"width": 1320, "height": 860})
    pg.set_default_timeout(30000)
    erros = []
    pg.on("pageerror", lambda e: erros.append(str(e)))
    t = time.perf_counter()
    pg.goto(URL + "/")
    pg.wait_for_selector("h1")
    mede("abrir (Hoje)", (time.perf_counter() - t) * 1000, LIMITE["abrir"])
    for h in ("jogos", "leitura", "jogo/g00100", "serie/s100", "lidos", "numeros", "arquivo", "musica", "repetidas", "indicacoes", "downloads", "ajustes", "hoje", "leitura", "jogos"):
        mede("#/" + h, pg.evaluate(ESPERA, "#/" + h), LIMITE["tela"], f"{pg.evaluate('document.querySelectorAll(`*`).length')} partes na página")
    pg.evaluate("location.hash = '#/leitura'")
    pg.wait_for_timeout(1200)
    pg.keyboard.press("Control+k")
    t = time.perf_counter()
    pg.fill("#achar input", "Série 169")
    pg.wait_for_function("() => document.querySelector('#res').innerText.includes('Série 169')")
    mede("achar na Estante", (time.perf_counter() - t) * 1000, 600)
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(300)
    rolar = pg.evaluate("""async () => { let pior = 0, u = performance.now(), n = 0; const ini = u;
        while (performance.now() - ini < 2500) { scrollBy(0, 900); await new Promise(r => requestAnimationFrame(r)); const a = performance.now(); pior = Math.max(pior, a - u); u = a; n++; } return [pior, n / 2.5]; }""")
    mede("rolar a Leitura, pior quadro", rolar[0], 250, f"{rolar[1]:.0f} quadros por segundo")
    print(f"  memória da página: {pg.evaluate('performance.memory.usedJSHeapSize') / 1e6:.0f} MB; do programa: {mb():.0f} MB")
    nav.close()
print(f"  banco: {sum(x.stat().st_size for x in nova.glob('estante.db*')) / 1e6:.0f} MB")
check(not erros, f"nenhum erro nas páginas {erros[:2]}")
check(not ruins, "tudo dentro do limite" if not ruins else "passou do limite: " + "; ".join(ruins))
est._fechar()
fim()
sys.stdout.flush()
os._exit(0)

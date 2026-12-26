"""Mede o leitor no Edge, com a janela visível: python testes/medir_leitor.py velocidade | memoria [--escondido]. Cada uma dura menos de um minuto. Não entra no todos.py."""
import random
import statistics
import sys

import psutil
from PIL import ImageFilter

from apoio_leitor import *  # noqa: F403


def quadro(l, a, i):
    """Uma página com traços e retícula, para pesar como uma de verdade."""
    r = random.Random(i)
    im = Image.effect_noise((l // 4, a // 4), 60).resize((l, a)).filter(ImageFilter.GaussianBlur(1)).convert("RGB")
    for _ in range(14):
        x, y = r.randrange(l), r.randrange(a)
        im.paste((r.randrange(255), r.randrange(255), r.randrange(255)), (x, y, min(l, x + l // 4), min(a, y + a // 10)))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=88)
    return b.getvalue()


tiras, folhas = [quadro(800, 1600, i) for i in range(12)], [quadro(1800, 2600, i) for i in range(12)]
cbz(W / "Capítulo 50.cbz", [tiras[i % 12] for i in range(300)])
cbz(M / "Capítulo 50.cbz", [folhas[i % 12] for i in range(60)])
for n in ("Torre", "Papel"):
    ped("POST", f"/api/leitura/{ids[n]}/atualizar")
k = {n: next(x["id"] for x in ped("GET", f"/api/serie/{ids[n]}")[1]["caps"] if x["numero"] == 50) for n in ids}
print(f"páginas de {len(tiras[0]) // 1024} e {len(folhas[0]) // 1024} KB")
srv = make_server("127.0.0.1", 0, app, threaded=True)
srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL, perfil = f"http://127.0.0.1:{srv.server_port}/", RAIZ / "perfil"
ROLA = """([v, ate]) => new Promise(ok => { const c = document.querySelector('.pg'), d = [], longas = []; let a = performance.now(), i = a, y = c.scrollTop, vazio = 0;
  const o = new PerformanceObserver(l => longas.push(...l.getEntries().map(e => e.duration))); o.observe({entryTypes: ['longtask']});
  const anda = t => { d.push(t - a); y += v * (t - a) / 1000; a = t; c.scrollTop = y;
    const m = c.getBoundingClientRect(), n = [...document.querySelectorAll('.fl')].find(f => { const r = f.getBoundingClientRect(); return r.top <= 400 && r.bottom > 400; }); if (n && !n.querySelector('img')) vazio++;
    if (t - i > ate * 1000 || c.scrollTop + c.clientHeight >= c.scrollHeight - 2) { o.disconnect(); ok({d: d.slice(2), longas, vazio}); } else requestAnimationFrame(anda); };
  requestAnimationFrame(anda); })"""


def memoria(partes=False):
    """O que é só do navegador do teste, somando todos os processos dele."""
    s, d = 0, {}
    for x in psutil.process_iter(["cmdline"]):
        try:
            if any(str(perfil) in a for a in x.info["cmdline"] or []):
                pais = [x, *x.children(recursive=True)]
                t = {}
                for q in pais:
                    tipo = next((a.split("=")[1] for a in q.cmdline() if a.startswith("--type=")), "principal")
                    t[tipo] = t.get(tipo, 0) + q.memory_info().private // 1048576
                if sum(t.values()) > s:
                    s, d = sum(t.values()), t
        except psutil.Error:
            pass
    return f"{s} MB {d if partes else ''}"


def quadros(nome, r):
    d = sorted(r["d"])
    p = lambda q: d[int(len(d) * q)]
    print(f"{nome}: meio {p(.5):.1f} ms, p95 {p(.95):.1f} ms, p99 {p(.99):.1f} ms, maior {d[-1]:.0f} ms, travamentos {sorted(map(round, r['longas']))[-3:]}, quadros com página em branco {r['vazio']} de {len(d)}")


with sync_playwright() as p:
    cx = p.chromium.launch_persistent_context(str(perfil), channel="msedge", headless="--escondido" in sys.argv, viewport={"width": 1320, "height": 820}, args=["--window-position=60,40"])
    pg = cx.pages[0]
    pg.set_default_timeout(20000)
    print("navegador", cx.browser.version if cx.browser else pg.evaluate("navigator.userAgent").split()[-1])
    if "memoria" not in sys.argv:
        abre = []
        for i in range(8):
            n = ("Torre", "Papel")[i % 2]
            pg.goto(URL + f"#/serie/{ids[n]}")
            pg.wait_for_selector(".abertura")
            pg.wait_for_timeout(200)
            abre.append(pg.evaluate("""k => new Promise(ok => { const t = performance.now(); location.hash = '#/ler/' + k; const v = () => { const i = document.querySelector('.fl img'); if (i && i.naturalWidth) requestAnimationFrame(() => ok(performance.now() - t)); else requestAnimationFrame(v); }; v(); })""", k[n]))
        print(f"primeira página: meio {statistics.median(abre):.0f} ms, pior {max(abre):.0f} ms  {[round(x) for x in abre]}")
        vira = []
        for _ in range(40):
            vira.append(pg.evaluate("""() => new Promise(ok => { const a = document.querySelector('.l-folha .fl').dataset.i, t = performance.now(); dispatchEvent(new Event('x')); document.querySelector('.leitor').dispatchEvent(new KeyboardEvent('keydown', {key: ' ', bubbles: true, cancelable: true})); const v = () => { const f = document.querySelector('.l-folha .fl'); if (f && f.dataset.i !== a && f.querySelector('img')) ok(performance.now() - t); else requestAnimationFrame(v); }; v(); })"""))
            pg.wait_for_timeout(60)
        vira.sort()
        print(f"virar a página: meio {vira[20]:.0f} ms, p95 {vira[37]:.0f} ms, pior {vira[-1]:.0f} ms")
        pg.goto(URL + f"#/ler/{k['Torre']}")
        pg.wait_for_selector(".tira .fl img")
        pg.wait_for_timeout(500)
        quadros("rolar lendo (1.500 pontos/s)", pg.evaluate(ROLA, [1500, 8]))
        quadros("rolar depressa (6.000 pontos/s)", pg.evaluate(ROLA, [6000, 8]))
    else:
        pg.goto("about:blank")
        pg.wait_for_timeout(1500)
        print("Edge vazio:", memoria(True))
        pg.goto(URL + "#/leitura")
        pg.wait_for_selector("h1")
        pg.wait_for_timeout(1500)
        print("Estante aberta:", memoria(True))
        pg.goto(URL + f"#/ler/{k['Torre']}")
        pg.wait_for_selector(".tira .fl img")
        pg.wait_for_timeout(1000)
        print(f"memória no começo {memoria(True)}")
        for volta in range(3):
            pg.evaluate("document.querySelector('.pg').scrollTop = 0")
            pg.wait_for_timeout(300)
            r = pg.evaluate(ROLA, [40000, 30])
            print(f"volta {volta + 1} das 300 páginas: {memoria(True)}, maior quadro {max(r['d']):.0f} ms, montadas {pg.evaluate('document.querySelectorAll(`.fl`).length')}")
    cx.close()
srv.shutdown()

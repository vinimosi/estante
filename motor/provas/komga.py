"""Uma Komga de verdade, com obras desenhadas aqui, só para a prova. Atende apenas este computador e guarda tudo numa pasta temporária."""
import base64, json, pathlib, secrets, subprocess, sys, time, urllib.request, zipfile, io, os
from PIL import Image, ImageDraw, ImageFont
R = pathlib.Path(__file__).parents[1]; F = next(p for p in (R, R.parent / "Motor") if (p / "ferramentas/java").exists()) / "ferramentas"
CONTA, SENHA = "teste@example.com", secrets.token_urlsafe(12)  # conta que só existe nesta pasta temporária
def desenhar(pasta):
    f = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 64)
    for s, cor, n in (("O Farol de Areia", "#29506b", 4), ("Torre de Papel", "#7a3b2e", 3), ("A Horta do Avô", "#3d6b3a", 2)):
        d = pasta / s; d.mkdir(parents=True)
        for c in range(1, n + 1):
            with zipfile.ZipFile(d / f"{s} {c:03}.cbz", "w") as z:
                for p in range(1, 6):
                    im = Image.new("RGB", (900, 1300), "#f3efe4"); q = ImageDraw.Draw(im); q.rectangle([50, 50, 850, 760], fill=cor); q.ellipse([300 + p * 40, 200, 600 + p * 40, 500], fill="#f3c969")
                    q.text((60, 840), s, font=f, fill="#222"); q.text((60, 940), f"Capítulo {c}, página {p}", font=f, fill="#222"); b = io.BytesIO(); im.save(b, "JPEG", quality=85); z.writestr(f"{p:03}.jpg", b.getvalue())
def ligar(pasta, porta):
    desenhar(pasta / "obras"); java = next((F / "jdk").iterdir()) / "bin/java.exe"
    p = subprocess.Popen([java, "-Xmx700m", f"-Djava.io.tmpdir={pasta}", "-jar", F / "baixados/komga.jar", f"--server.port={porta}", "--server.address=127.0.0.1", f"--komga.config-dir={pasta / 'cfg'}"],
                         cwd=pasta, stdout=open(pasta / "komga.log", "w"), stderr=subprocess.STDOUT)
    url = f"http://127.0.0.1:{porta}"
    def pede(c, corpo=None, metodo=None, **h):
        a = base64.b64encode(f"{CONTA}:{SENHA}".encode()).decode()
        r = urllib.request.Request(url + c, data=json.dumps(corpo).encode() if corpo is not None else None, method=metodo or ("POST" if corpo is not None else "GET"), headers={"Content-Type": "application/json", **({"Authorization": "Basic " + a} if not h else h)})
        b = urllib.request.urlopen(r, timeout=10).read(); return json.loads(b) if b else None
    ate = time.time() + 70
    while True:
        try: pede("/api/v1/claim", metodo="POST", **{"X-Komga-Email": CONTA, "X-Komga-Password": SENHA}); break
        except OSError as e:
            if time.time() > ate or p.poll() is not None: p.kill(); raise SystemExit(f"a Komga não abriu: {e}\n" + (pasta / "komga.log").read_text(errors="replace")[-1500:])
            time.sleep(.5)
    pede("/api/v1/libraries", {"name": "Provas", "root": str(pasta / "obras")})
    while time.time() < ate and pede("/api/v1/books?size=50").get("totalElements", 0) < 9: time.sleep(.5)
    while time.time() < ate and any(b["media"]["status"] == "UNKNOWN" for b in pede("/api/v1/books?size=50")["content"]): time.sleep(.5)
    return p, url, pede
if __name__ == "__main__":
    import tempfile; d = pathlib.Path(tempfile.mkdtemp(prefix="estante-komga-")); t = time.time(); p, u, pede = ligar(d, 25611)
    print(f"Komga pronta em {time.time() - t:.0f} s", [(s["name"], s["booksCount"]) for s in pede("/api/v1/series")["content"]]); p.kill(); p.wait(); import shutil; shutil.rmtree(d, ignore_errors=True)

"""O site de mentira e a extensão das provas (Paginas.kt): compilada e assinada na hora, com uma chave que nasce e morre ali. Tudo neste computador."""
import http.server, io, os, pathlib, subprocess, sys, tempfile, threading, time, zipfile
from PIL import Image
R = pathlib.Path(__file__).parents[1]; F = next(p for p in (R, R.parent / "Motor") if (p / "ferramentas/jdk").exists()) / "ferramentas"; JDK = next((F / "jdk").iterdir()) / "bin"; K = F / "kotlin/kotlinc/lib"
def bytes_de(fmt, cor=(0, 128, 255)):
    b = io.BytesIO(); Image.new("RGB", (120, 160), cor).save(b, fmt); return b.getvalue()
def ruidosa():
    im = Image.effect_noise((120, 160), 90).convert("RGB"); b = io.BytesIO(); im.save(b, "PNG"); return b.getvalue()
PNG = ruidosa(); ARQ = {"/i.webp": bytes_de("WEBP"), "/i.png": bytes_de("PNG"), "/a.pdf": bytes_de("PDF"), "/p.png": PNG, "/c.bin": bytes(x ^ 0x5a for x in PNG)}
try: ARQ["/i.avif"] = bytes_de("AVIF")
except (KeyError, OSError): pass
VIU = []
class Site(http.server.BaseHTTPRequestHandler):
    def do_GET(s):
        cam, cab, cod, tipo = s.path, [], 200, "text/html; charset=utf-8"; VIU.append((cam, dict(s.headers))); c = "<title>título</title><p>corpo</p>"
        if cam == "/entrar": cab = [("Set-Cookie", "dosite=1; Path=/; HttpOnly; Max-Age=9999")]
        elif cam.startswith("/devagar"): time.sleep(.4)
        elif cam == "/quem": c = s.headers.get("Cookie") or "ninguém"
        elif cam == "/referer": c = s.headers.get("Referer") or "nenhum"
        elif cam == "/ponte": c = "<script>Ponte.manda('oi da página')</script>"
        elif cam == "/tudo": c = "<script src=/a.js></script>"
        elif cam == "/a.js": tipo, c = "text/javascript", "window.veio='do site'"
        elif cam == "/desafio": cod, cab = 403, [("cf-mitigated", "challenge")]
        elif cam == "/barrado": cod, c = 403, "<title>Attention Required! | Cloudflare</title>"
        elif cam == "/widget": c = "<script src='https://challenges.cloudflare.com/turnstile/v0/api.js'></script>"
        elif cam in ARQ: tipo = "application/octet-stream" if cam == "/c.bin" else "image/x"
        b = ARQ.get(cam) or c.encode(); s.send_response(cod); [s.send_header(*x) for x in [("Content-Type", tipo), ("Content-Length", str(len(b))), *cab]]; s.end_headers(); s.wfile.write(b)
    def log_message(s, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site); srv.daemon_threads = True; P = srv.server_port; threading.Thread(target=srv.serve_forever, daemon=True).start()

# a extensão: compilada, assinada com uma chave que nasce e morre aqui
t = pathlib.Path(tempfile.mkdtemp(prefix="estante-paginas-")); fonte = t / "Paginas.kt"; fonte.write_text((R / "provas/Paginas.kt").read_text(encoding="utf-8").replace("PORTA", str(P)), encoding="utf-8"); jar = t / "x.jar"
# para o compilador, as classes do Android são de Java, como no Android de verdade
with zipfile.ZipFile(R / "dist/motor/motor.jar") as de, zipfile.ZipFile(t / "motor-java.jar", "w") as para:
    for i in de.infolist(): b = de.read(i); para.writestr(i.filename, b.replace(b"Lkotlin/Metadata;", b"Lkotlin/Xetadata;") if i.filename.startswith(("android", "org/chromium", "app/cash", "tachiyomi/decoder")) else b)
libs = [t / "motor-java.jar", *(a for a in (R / "dist/motor").glob("*.jar") if a.name != "motor.jar")]
r = subprocess.run([JDK / "java.exe", "-cp", str(K / "kotlin-compiler.jar"), "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler", "-no-stdlib", "-no-reflect", "-jvm-target", "21", "-nowarn", "-Xskip-metadata-version-check", "-cp", ";".join(map(str, libs)), "-d", str(jar), str(fonte)], capture_output=True, text=True, encoding="utf-8")
if r.returncode: sys.exit(r.stderr[-4000:])
with zipfile.ZipFile(jar, "a") as z: z.writestr("AndroidManifest.xml", '<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="prova.paginas" android:versionCode="1" android:versionName="1.6.1"><application android:label="Prova"><meta-data android:name="tachiyomix.name" android:value="Prova"/><meta-data android:name="tachiyomi.extension.class" android:value=".Prova"/><meta-data android:name="tachiyomi.extension.nsfw" android:value="0"/><meta-data android:name="tachiyomix.extensionLib" android:value="1.6"/></application></manifest>')
senha = ["-storepass:env", "SENHA_DA_PROVA", "-keypass:env", "SENHA_DA_PROVA"]; amb = {**os.environ, "SENHA_DA_PROVA": os.urandom(12).hex()}
subprocess.run([JDK / "keytool.exe", "-genkeypair", "-keystore", t / "k.p12", *senha, "-alias", "a", "-keyalg", "RSA", "-dname", "CN=prova"], check=True, capture_output=True, env=amb); subprocess.run([JDK / "jarsigner.exe", "-keystore", t / "k.p12", *senha, jar, "a"], check=True, capture_output=True, env=amb)

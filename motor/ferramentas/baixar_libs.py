"""Bibliotecas do motor: baixa do Maven Central (e o Injekt do JitPack), seguindo as dependências, e confere o SHA-1 publicado."""
import hashlib, pathlib, re, sys, urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
L = pathlib.Path(__file__).parent / "libs"
INI = """org.jetbrains.kotlinx:kotlinx-coroutines-core-jvm:1.11.0 org.jetbrains.kotlinx:kotlinx-serialization-json-jvm:1.11.0 org.jetbrains.kotlinx:kotlinx-serialization-json-okio-jvm:1.11.0
org.jetbrains.kotlinx:kotlinx-serialization-protobuf-jvm:1.11.0 com.squareup.okhttp3:okhttp-jvm:5.4.0 com.squareup.okhttp3:okhttp-brotli:5.4.0 com.squareup.okhttp3:okhttp-zstd:5.4.0
com.squareup.zstd:zstd-kmp-okio-jvm:0.4.0 org.jetbrains.kotlin:kotlin-stdlib:2.4.10 org.jsoup:jsoup:1.22.2 io.reactivex:rxjava:1.3.8 com.github.null2264.injekt:injekt-core:4135455a2a""".split()
def pega(c, ext):
    g, a, v = c.split(":"); base = "https://jitpack.io" if g.startswith("com.github.") else "https://repo1.maven.org/maven2"
    u = f"{base}/{g.replace('.', '/')}/{a}/{v}/{a}-{v}.{ext}"
    d = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "curl/8"}), timeout=60).read()
    try: s = urllib.request.urlopen(urllib.request.Request(u + ".sha1", headers={"User-Agent": "curl/8"}), timeout=30).read().decode().split()[0]
    except Exception: s = None
    if s and hashlib.sha1(d).hexdigest() != s: raise ValueError("SHA-1 diferente: " + u)
    return d, bool(s)
def deps(c):
    x = ET.fromstring(re.sub(rb'xmlns="[^"]+"', b"", pega(c, "pom")[0], count=1)); g0, a0, v0 = c.split(":")
    for d in x.findall("./dependencies/dependency"):
        g, a, v, sc, op = (d.findtext(k) or "" for k in ("groupId", "artifactId", "version", "scope", "optional"))
        v = {"${project.version}": v0}.get(v, v)
        if sc in ("", "compile", "runtime") and op != "true" and v and "$" not in v: yield f"{g}:{a}:{v}"
        elif sc in ("", "compile", "runtime"): print("  sem versao clara:", g, a, v, "em", c)
v = lambda s: tuple(int(n) for n in re.findall(r"\d+", s))
todos, fila = {}, INI
while fila:
    with ThreadPoolExecutor(8) as ex: novos = [d for l in ex.map(lambda c: list(deps(c)), fila) for d in l]
    for c in fila:
        k = c.rsplit(":", 1)[0]
        if k not in todos or v(c.split(":")[2]) > v(todos[k].split(":")[2]): todos[k] = c
    fila = sorted({d for d in novos if d.rsplit(":", 1)[0] not in todos or v(d.split(":")[2]) > v(todos[d.rsplit(":", 1)[0]].split(":")[2])})
for f in L.glob("*.jar"): f.unlink()
def baixa(c):
    try: d, conf = pega(c, "jar")
    except urllib.error.HTTPError as e: return f"  sem jar ({e.code}): {c}"
    (L / f"{c.split(':')[1]}-{c.split(':')[2]}.jar").write_bytes(d); return f"{len(d)/1e6:6.2f} MB {'conferido' if conf else 'SEM SHA'} {c}"
with ThreadPoolExecutor(8) as ex: print("\n".join(sorted(ex.map(baixa, todos.values()))))

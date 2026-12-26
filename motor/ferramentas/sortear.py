"""Sorteia 20 extensões sem WebView nem desenho do Android, sem as adultas, sempre as mesmas (semente fixa), e baixa junto a da Komga."""
import json, pathlib, random, re, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
ref, idx = map(pathlib.Path, sys.argv[1:]); D = pathlib.Path(__file__).parent / "extensoes"
ex = json.load(open(idx, encoding="utf-8"))["extensionList"]["extensions"]
P = re.compile(r"android\.webkit\.WebView|android\.graphics|quickjs|app\.cash")
def usa(p): return any(P.search(f.read_text("utf-8", "ignore")) for f in p.rglob("*.kt")) if p.exists() else None
tema = {}
def classe(e):
    lang, nome = e["packageName"].split(".")[-2:]; p = ref / "src" / lang / nome
    if not p.exists(): return None
    b = (p / "build.gradle.kts").read_text("utf-8", "ignore"); t = re.search(r'theme(?:Pkg)?\s*=\s*"(\w+)"', b)
    libs = re.findall(r'lib[s]?[.:("]+(\w+)', b)
    if t and t[1] not in tema: tema[t[1]] = usa(ref / "lib-multisrc" / t[1])
    return not (usa(p) or (t and tema[t[1]]) or any(usa(ref / "lib" / l) for l in libs)), t and t[1]
r = random.Random(20261224); cand = [e for e in ex if e["contentWarning"] != "CONTENT_WARNING_NSFW"]; r.shuffle(cand)
esc, fora, sem = [], 0, 0
for e in cand:
    c = classe(e)
    if c is None: sem += 1; continue
    if not c[0]: fora += 1; continue
    esc.append((e, c[1]))
    if len(esc) == 20: break
print("vistas", len(esc) + fora + sem, "| fora por WebView, desenho ou QuickJS:", fora, "| sem codigo no clone:", sem)
kom = next(e for e in ex if e["packageName"].endswith(".all.komga"))
def baixa(x):
    e, t = x; u = e["resources"]["jarUrl"]; d = urllib.request.urlopen(u, timeout=60).read(); (D / (e["packageName"].split("extension.")[1] + ".jar")).write_bytes(d); return f'{len(d)//1024:5} KB {e["packageName"].split("extension.")[1]:<34} tema={t} {e["versionName"]} {e["contentWarning"][16:]}'
with ThreadPoolExecutor(6) as p: print("\n".join(p.map(baixa, [(kom, None)] + esc)))
json.dump([kom] + [e for e, _ in esc], open(D / "sorteadas.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

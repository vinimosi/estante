"""Que classes e membros as extensões usam e ninguém fornece (lê o arquivo .class direto, sem executar nada)."""
import collections, pathlib, struct, sys, zipfile
def pool(b):
    n = struct.unpack(">H", b[8:10])[0]; c, i, p = [None] * n, 1, 10
    while i < n:
        t = b[p]
        if t == 1: l = struct.unpack(">H", b[p+1:p+3])[0]; c[i] = b[p+3:p+3+l].decode("utf-8", "replace"); p += 3 + l
        elif t in (3, 4): p += 5
        elif t in (5, 6): p += 9; i += 1
        elif t in (7, 8, 16, 19, 20): c[i] = (t, struct.unpack(">H", b[p+1:p+3])[0]); p += 3
        elif t == 15: p += 4
        else: c[i] = (t, *struct.unpack(">HH", b[p+1:p+5])); p += 5
        i += 1
    return c
def refs(b):
    c = pool(b); cl = lambda i: c[c[i][1]]
    for x in c:
        if isinstance(x, tuple) and x[0] in (9, 10, 11): nt = c[x[2]]; yield cl(x[1]), c[nt[1]] + c[nt[2]]
        elif isinstance(x, tuple) and x[0] == 7: yield c[x[1]], ""
def nomes(z): return {n[:-6] for n in z.namelist() if n.endswith(".class")}
R = pathlib.Path(__file__).parents[1]
tem = set()
for j in [*(R / "ferramentas/libs").glob("*.jar"), *(R / "dist").glob("motor*.jar")]: tem |= nomes(zipfile.ZipFile(j))
uso = collections.defaultdict(lambda: collections.defaultdict(set))
for j in sorted((R / "ferramentas/extensoes").glob("*.jar")):
    z = zipfile.ZipFile(j); dela = nomes(z)
    for n in dela:
        for c, m in refs(z.read(n + ".class")):
            c = c.strip("[").removeprefix("L").rstrip(";") if c.startswith("[") else c
            if len(c) > 1 and c not in tem and c not in dela and not c.startswith(("java/", "javax/", "jdk/", "sun/", "org/xml", "org/w3c")): uso[c][m].add(j.stem)
for c in sorted(uso, key=lambda c: (-len(set().union(*uso[c].values())), c)):
    q = set().union(*uso[c].values()); print(f"{len(q):3} {c}" + (f"  ({', '.join(sorted(q))})" if len(q) < 3 else ""))
    if "-m" in sys.argv:
        for m in sorted(uso[c]): m and print("       ", m)

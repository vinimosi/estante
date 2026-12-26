import os, pathlib, shutil, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
R = pathlib.Path(__file__).parents[1]; F = next(p for p in (R, R.parent / "Motor") if (p / "ferramentas/java").exists()) / "ferramentas"; sys.path.insert(0, os.environ.get("ESTANTE3_CODIGO") or str(R.parent / "Estante3")); sys.dont_write_bytecode = True
from estante3.leitura import isolamento as I
N = "Estante.ProvaFecha"; I.criar_perfil(N); t = pathlib.Path(tempfile.mkdtemp(prefix="estante-fecha-")); J = F / "java"
for p in (J, F.parent / "dist/prova"): I.conceder(N, p)
I.conceder(N, t, True)
def roda(x):
    rigor, k = x; p = I.Preso(N, [J / "bin/java.exe", "-Xmx128m", "-Xss256k", "-XX:ErrorFile=" + str(t / f"{rigor}{k}.log"), "-cp", F.parent / "dist/prova", "Fecha", "3000"], t, rigor=rigor); p.entrada.close()
    s = p.saida.read().decode(errors="replace"); p.esperar(20); return "sobreviveu" in s
try:
    with ThreadPoolExecutor(3) as ex:
        for rigor in (True, False): print("checagem do Windows", "ligada:   " if rigor else "desligada:", sum(ex.map(roda, [(rigor, k) for k in range(6)])), "de 6 sobreviveram")
finally: shutil.rmtree(t, ignore_errors=True); I.apagar_perfil(N)

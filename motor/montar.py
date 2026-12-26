"""Monta o motor: compila, junta as bibliotecas e deixa em dist/motor. Usa só o que está em ferramentas/ (o Java do PC não entra); sem a pasta aqui, usa a do Motor/ ao lado."""
import hashlib, pathlib, shutil, subprocess, sys, zipfile
R = pathlib.Path(__file__).parent; F = next(p for p in (R, R.parent / "Motor") if (p / "ferramentas/jdk").exists()) / "ferramentas"; K = F / "kotlin/kotlinc/lib"; JDK = next((F / "jdk").iterdir()); D = R / "dist/motor"
libs = sorted((F / "libs").glob("*.jar")); D.mkdir(parents=True, exist_ok=True); saida = D / "motor.jar"
r = subprocess.run([JDK / "bin/java.exe", "-Xmx1500m", "-cp", str(K / "kotlin-compiler.jar"), "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler", "-no-stdlib", "-no-reflect", "-jvm-target", "21", "-nowarn", "-Xcontext-parameters",
    f"-Xplugin={K / 'kotlinx-serialization-compiler-plugin.jar'}", "-cp", ";".join(map(str, libs)), "-d", str(saida), str(R / "src")], capture_output=True, text=True, errors="replace", encoding="utf-8")
if r.returncode: sys.exit(r.stderr[-6000:])
with zipfile.ZipFile(saida, "a") as z:  # é por aqui que as corrotinas acham a linha principal
    z.writestr(zipfile.ZipInfo("META-INF/services/kotlinx.coroutines.internal.MainDispatcherFactory", (2026, 1, 1, 0, 0, 0)), "estante.FabricaPrincipal\n")
for l in libs: shutil.copy2(l, D / l.name)
h = hashlib.sha256()  # de que código este motor saiu: o empacotador da Estante confere (motor_da_estante, em empacotar.py, faz a mesma conta)
for p in sorted((R / "src").rglob("*.kt"), key=lambda p: p.relative_to(R).as_posix()): h.update(p.relative_to(R).as_posix().encode() + b"\0" + p.read_bytes().replace(b"\r\n", b"\n") + b"\0")
(D / "FONTE.txt").write_text(h.hexdigest(), "ascii")
print("motor montado:", round(sum(a.stat().st_size for a in D.glob("*.jar")) / 1e6, 1), "MB com as bibliotecas; só o nosso:", round(saida.stat().st_size / 1e3), "KB")

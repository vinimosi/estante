"""Copia do Mihon (Apache-2.0) só o contrato das fontes e a rede básica. Uso: python trazer_contrato.py <clone do mihon>
Mudanças: sai a anotação do Compose; CloudflareInterceptor e NetworkHelper não vêm (os da Estante são outros)."""
import pathlib, subprocess, sys
M, D = pathlib.Path(sys.argv[1]), pathlib.Path(__file__).parent / "src/contrato"
c = subprocess.run(["git", "-C", str(M), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
S, C = "source-api/src/main/kotlin/", "core/common/src/main/kotlin/"
N = C + "eu/kanade/tachiyomi/network/"
L = [str(p.relative_to(M)).replace("\\", "/") for p in (M / S).rglob("*.kt")] + [N + x + ".kt" for x in ("HttpException", "Requests", "ProgressListener", "ProgressResponseBody", "OkHttpExtensions",
     "interceptor/UncaughtExceptionInterceptor", "interceptor/UserAgentInterceptor", "interceptor/RateLimitInterceptor", "interceptor/SpecificHostRateLimitInterceptor")] + [
     C + "tachiyomi/core/common/util/lang/RxCoroutineBridge.kt", C + "mihon/core/common/extensions/JsonObject.kt"]
for a in L:
    t = (M / a).read_text("utf-8").replace("import androidx.compose.runtime.Stable\n", "").replace("@Stable\n", "")
    d = D / a.split("/kotlin/")[1]; d.parent.mkdir(parents=True, exist_ok=True)
    d.write_text(f"// Do Mihon (Apache-2.0), {a}, commit {c[:7]}. Ver licencas/.\n" + t, "utf-8", newline="\n")
print(len(L), "arquivos")

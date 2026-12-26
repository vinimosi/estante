"""Ensaia a atualização e a volta, com os instaladores de verdade, uma cópia dos dados e pastas temporárias:

    python empacotar/ensaiar.py <pasta da versão de antes, com o Instalar-Estante-3.exe> [--deixar]

A de antes é instalada, recebe a de dist/ pelo botão Atualizar dela (só o GitHub é de mentira: a assinatura e a troca são as reais) e depois volta pelo
próprio instalador. Em cada parada a pessoa faz alguma coisa, e tudo é comparado. A Estante instalada e os dados de verdade só são lidos. O acesso das
contas não é copiado: nada daqui fala com o MangaUpdates nem com o MyAnimeList."""
import hashlib
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from conferir import RAIZ, VERSAO, abertos, do_java  # noqa: E402

LUGAR = Path(tempfile.gettempdir()) / "estante3-ensaio da volta"
MEUS = Path(os.environ["APPDATA"]) / "Estante 3"
erros, certo = [], 0

# o programa de antes, com os endereços do GitHub levando para os arquivos de dist/
COM_GITHUB = r"""
import json, runpy, sys, io
from pathlib import Path
app, dist = Path(sys.argv[1]), Path(sys.argv[2]); sys.path.insert(0, str(app)); sys.argv = [str(app / "Estante3.pyw")]
from estante3.nucleo import atualizar as A
class R(io.BytesIO):
    length = None
    headers = {}
    status = 200
def abrir(url, prazo=30):
    d = json.loads((dist / "github.json").read_text("utf-8"))
    return R(json.dumps(d).encode()) if url.endswith("/releases/latest") else R((dist / url.rsplit("/", 1)[1]).read_bytes())
A.abrir = abrir
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def check(c, m):
    global certo
    print("  ok -" if c else "FALHOU:", m, flush=True)
    if not c:
        raise AssertionError(m)
    certo += 1


def banco(p):
    c = sqlite3.connect(p)
    c.row_factory = sqlite3.Row
    return c


def retrato(dados):
    """Tudo o que está guardado: cada tabela, linha por linha, e cada arquivo. Só a hora em que ela procurou versão nova fica de fora."""
    c = banco(dados / "estante.db")
    tabelas = {n: {repr(tuple(l)) for l in c.execute(f'SELECT * FROM "{n}"') if "estante3.atualizacao" not in tuple(l)} for (n,) in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    c.close()
    fora = ("estante.db", "estante.log", "estante-anterior.log")
    arqs = {p.relative_to(dados).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in dados.rglob("*") if p.is_file() and not p.name.startswith(fora) and "troca" not in p.relative_to(dados).parts}
    return tabelas, arqs


def compara(a, b, pode=()):
    """O que sumiu ou mudou de a para b. Em pode, as tabelas em que a pessoa mexeu ou a hora muda."""
    t = [f"{n}: {len(a[0][n] - b[0].get(n, set()))} linhas" for n in a[0] if n not in pode and a[0][n] - b[0].get(n, set())]
    return t + [p for p in a[1] if a[1][p] != b[1].get(p) and not p.startswith("extensoes/")] + [p for p in a[1] if p.startswith("extensoes/pacotes") and p not in b[1]]


def main():
    antes_dir = Path(sys.argv[1]).resolve()
    java = do_java()
    shutil.rmtree(LUGAR, ignore_errors=True)
    prog, dados, github = LUGAR / "Estante 3", LUGAR / "dados", LUGAR / "github"
    dados.mkdir(parents=True)
    print("Uma cópia dos dados")
    with sqlite3.connect(f"file:{(MEUS / 'estante.db').as_posix()}?mode=ro", uri=True) as de, sqlite3.connect(dados / "estante.db") as para:
        de.backup(para)
    para.close(), de.close()
    c = banco(dados / "estante.db")
    c.execute("DELETE FROM ajustes WHERE chave='estante3.pasta_leitura'")  # nunca a pasta de verdade
    c.execute("INSERT OR REPLACE INTO ajustes VALUES ('estante3.downloads_parados', 'true')")
    c.commit(), c.close()
    for n in ("capas", "extensoes", "leitura"):
        if (MEUS / n).exists():
            shutil.copytree(MEUS / n, dados / n, ignore=shutil.ignore_patterns("troca", "janelas"))
    (dados / "contas").mkdir()
    (dados / "contas/ensaio.txt").write_text("um arquivo no lugar do acesso")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        porta = s.getsockname()[1]
    amb = {**os.environ, "TEMP": str(LUGAR), "TMP": str(LUGAR), "ESTANTE3_DATA": str(dados), "ESTANTE3_ANTIGA": str(LUGAR / "não há"), "ESTANTE3_SO_LOCAL": "1", "ESTANTE3_SEM_JANELA": "1", "ESTANTE3_SOZINHA": "9999", "ESTANTE3_PORTA": str(porta), "PYTHONIOENCODING": "utf-8"}
    amb.pop("ESTANTE3_MOTOR", None)

    def pede(caminho, corpo=None, metodo=None):
        r = urllib.request.Request(f"http://127.0.0.1:{porta}{caminho}", None if corpo is None else json.dumps(corpo).encode(), {"X-Estante": "1", "Content-Type": "application/json"}, method=metodo)
        with urllib.request.urlopen(r, timeout=60) as x:
            return json.loads(x.read())

    def espera(f, seg):
        t = time.time()
        while time.time() - t < seg:
            try:
                if r := f():
                    return r
            except OSError:
                pass
            time.sleep(.3)

    def instala(exe):
        check(subprocess.run([str(exe), "/pasta", str(prog)], env={**os.environ, "TEMP": str(LUGAR)}).returncode == 0, f"instalada por {exe.parent.parent.name}/{exe.parent.name}")

    def fecha():
        for p in abertos(LUGAR):
            subprocess.run(["taskkill", "/f", "/pid", p.split()[0]], capture_output=True)
        check(espera(lambda: not abertos(LUGAR), 20), "fechada, sem nada aberto")

    def abre(com_github=False):
        args = [str(prog / "python/python.exe"), "-c", COM_GITHUB, str(prog / "app"), str(github)] if com_github else [str(prog / "python/pythonw.exe"), str(prog / "app/Estante3.pyw")]
        subprocess.Popen(args, env=amb, cwd=prog / "app", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return espera(lambda: pede("/api/estado"), 40)

    def pessoa(nota, n):
        """Dá uma nota e marca um capítulo, como na tela."""
        c = banco(dados / "estante.db")
        s = c.execute("SELECT id FROM series WHERE tirada_em IS NULL AND id IN (SELECT serie FROM caps WHERE leitura<>'lido') ORDER BY id LIMIT 1 OFFSET ?", (n,)).fetchone()[0]
        k = c.execute("SELECT id FROM caps WHERE serie=? AND leitura<>'lido' LIMIT 1", (s,)).fetchone()[0]
        c.close()
        pede("/api/biblioteca", {"obras": [{"id": s, "nota": nota}]}, "PUT")
        pede(f"/api/leitura/{s}/marcar", {"caps": [k], "leitura": "lido"}, "POST")
        feitas.append((s, nota, k))

    def ficou():
        c = banco(dados / "estante.db")
        r = all(c.execute("SELECT nota FROM series WHERE id=?", (s,)).fetchone()[0] == nota and c.execute("SELECT leitura FROM caps WHERE id=?", (k,)).fetchone()[0] == "lido" for s, nota, k in feitas)
        c.close()
        return r

    def motor(diz):
        fs = pede("/api/fontes")
        (LUGAR / f"fontes-{diz}.json").write_text(json.dumps(fs, ensure_ascii=False, indent=1), "utf-8")
        return fs

    feitas, MEXE = [], ("ajustes", "series", "caps", "mudancas", "leituras", "vinculos", "etiquetas", "obra_dados", "serie_nomes")
    exe_antes, dist = antes_dir / "Instalar-Estante-3.exe", RAIZ / "dist"
    zip_novo = dist / f"Estante-{VERSAO}.zip"
    try:
        print("A versão de antes")
        instala(exe_antes)
        velha = (prog / "app/VERSAO.txt").read_text().strip()
        e = abre(True)
        github.mkdir()
        check(e and e["atualizacao"]["versao"] == velha and e["situacao"] == "pronta", f"a {velha} abre com a cópia dos dados")
        motor("antes")
        pessoa(7, 0)
        zero = retrato(dados)
        print("Atualizar pelo botão")
        for p in (zip_novo, dist / f"{zip_novo.name}.assinatura", *dist.glob("Estante-Motor-*.zip")):
            shutil.copy2(p, github)
        url = lambda n: {"name": n, "browser_download_url": f"https://github.com/x/{n}", "size": (github / n).stat().st_size, "digest": "sha256:" + hashlib.sha256((github / n).read_bytes()).hexdigest()}
        (github / "github.json").write_text(json.dumps({"tag_name": f"v{VERSAO}", "body": "", "assets": [url(p.name) for p in github.iterdir()]}))
        check(pede("/api/atualizacao/ver", {}, "POST")["nova"]["versao"] == VERSAO, f"ela vê a {VERSAO}, maior que a dela")
        t = time.time()
        pede("/api/atualizacao", {}, "POST")
        e = espera(lambda: (x := pede("/api/estado"))["atualizacao"]["versao"] == VERSAO and x, 150)
        if not e:
            print(json.dumps(pede("/api/atualizacao")), (prog / "atualizacao.log").read_text("utf-8-sig") if (prog / "atualizacao.log").exists() else "")
        check(e and e["situacao"] == "pronta", f"conferiu a assinatura, trocou programa, Python e motor, e abriu a {VERSAO} ({time.time() - t:.0f} s)")
        certo_motor = json.loads((prog / "app/motor.json").read_text())["versao"]
        check((prog / "motor/VERSAO.txt").read_text().strip() == certo_motor and (prog / "app-anterior/VERSAO.txt").read_text().strip() == velha, "com o motor certo, e a de antes guardada ao lado")
        d = compara(zero, retrato(dados))
        check(not d and ficou(), f"nenhum dado se perdeu na ida {d[:5]}")
        fs = motor("nova")
        check(len(fs.get("fontes") or fs.get("extensoes") or []) > 0, "as extensões instaladas continuam lá")
        pessoa(8, 1)
        um = retrato(dados)
        fecha()
        print("Voltar pelo instalador de antes")
        instala(exe_antes)
        check((prog / "app/VERSAO.txt").read_text().strip() == velha, f"a {velha} voltou")
        e = abre()
        check(e and e["atualizacao"]["versao"] == velha and e["situacao"] == "pronta", "e abre os dados que a nova usou")
        d = compara(um, retrato(dados))
        check(not d and ficou(), f"nada se perdeu na volta, nem o que foi feito na nova {d[:5]}")
        motor("volta")
        pessoa(9, 2)
        dois = retrato(dados)
        fecha()
        print("E a nova outra vez, pelo instalador dela")
        instala(dist / "Instalar-Estante-3.exe")
        e = abre()
        check(e and e["atualizacao"]["versao"] == VERSAO, f"a {VERSAO} abre por cima da {velha}")
        d = compara(dois, retrato(dados))
        check(not d and ficou(), f"com tudo no lugar {d[:5]}")
        fecha()
        d = compara(zero, retrato(dados), MEXE)
        check(not d, f"do começo ao fim, só mudou o que a pessoa fez {d[:5]}")
        check(do_java() == java, "o Java do computador não mudou")
    except AssertionError:
        reg = dados / "estante.log"
        print(reg.read_text("utf-8", "replace")[-2500:] if reg.exists() else "")
        return 1
    finally:
        for p in abertos(LUGAR):
            subprocess.run(["taskkill", "/f", "/pid", p.split()[0]], capture_output=True)
    if "--deixar" not in sys.argv:
        time.sleep(1)
        shutil.rmtree(LUGAR, ignore_errors=True)
    print(f"\nTudo certo: {certo} verificações.")


if __name__ == "__main__":
    sys.exit(main())

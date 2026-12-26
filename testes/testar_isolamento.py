"""A caixa das extensões: o que um programa preso nela alcança. Com o motor de verdade, se ele estiver montado. A prova completa, com a internet e a rede da casa, é Motor/provas/prova_windows.py."""
import http.server
import os
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from apoio import PROGRAMA, RAIZ, check, esperar, fim
from estante3.leitura import isolamento as I, motor as M
from estante3.leitura.servico import pasta_motor

NOME, S32 = "Estante.Teste", Path(os.environ["SystemRoot"], "System32")
cmd, SEGREDO = [S32 / "cmd.exe", "/d", "/c"], uuid.uuid4().hex
troca = RAIZ / "troca"
troca.mkdir()
isca = RAIZ / "isca.txt"
isca.write_text(SEGREDO)
(troca / "dentro.txt").write_text(SEGREDO)
srv = http.server.HTTPServer(("127.0.0.1", 0), type("H", (http.server.BaseHTTPRequestHandler,), {"do_GET": lambda s: (s.send_response(200), s.end_headers(), s.wfile.write(SEGREDO.encode())), "log_message": lambda *a: None}))
threading.Thread(target=srv.serve_forever, daemon=True).start()
web = [S32 / "curl.exe", "-s", "-m", "5", f"http://127.0.0.1:{srv.server_port}/"]


def preso(c):
    p = I.Preso(NOME, c, troca)
    p.entrada.close()
    s = (p.saida.read() + p.erros.read()).decode("cp850", "replace")
    p.esperar(15)
    return s


def solto(c):
    r = subprocess.run([str(x) for x in c], capture_output=True, cwd=troca)
    return (r.stdout + r.stderr).decode("cp850", "replace")


I.criar_perfil(NOME)
try:
    I.conceder(NOME, troca, True)
    print("Um programa comum do Windows")
    check(SEGREDO in preso([*cmd, "type", troca / "dentro.txt"]), "lê a pasta de troca")
    for nome, c, marca in (("ler um arquivo da pessoa", [*cmd, "type", isca], SEGREDO), ("gravar fora da troca", [*cmd, f"echo x>{RAIZ}\\g.txt&&echo GRAVOU"], "GRAVOU"),
                           ("abrir outro programa", [*cmd, S32 / "whoami.exe"], "\\"), ("alcançar um servidor deste computador", web, SEGREDO)):
        check(marca in solto(c), f"fora da caixa dá para {nome}")
        check(marca not in preso(c), "  e dentro dela não")

    print("O motor de verdade")
    m, jar = pasta_motor(), PROGRAMA.parent / "Motor/ferramentas/extensoes/all.komga.jar"
    if m and jar.exists():
        M.CAIXA = NOME
        cx = M.Caixa(*m, RAIZ / "ext")
        cx.preparar()
        bom = jar.read_bytes()
        (cx.pacotes / "bom.jar").write_bytes(bom)
        meio = len(bom) // 2
        (cx.pacotes / "mexido.jar").write_bytes(bom[:meio] + bytes([bom[meio] ^ 1]) + bom[meio + 1:])
        fora = RAIZ / "fora.jar"
        fora.write_bytes(bom)
        t = time.time()
        p = M.Processo(lambda: cx.abrir("comum"), registro=lambda *a: None)
        check(time.time() - t < 10, f"abre preso ({time.time() - t:.1f} s)")
        v = p.pedir("verificar", {"arquivo": str(cx.pacotes / "bom.jar")})
        check(v["pacote"].endswith("all.komga") and len(v["chaves"][0]) == 64, "confere a assinatura de uma extensão publicada")

        def recusa(faz, d):
            try:
                p.pedir(faz, d)
            except M.Falha as e:
                return e.codigo
        check(recusa("carregar", {"arquivo": str(cx.pacotes / "bom.jar"), "chave": "0" * 64}) == "recusado", "chave que não é a do repositório: não carrega")
        check(recusa("carregar", {"arquivo": str(cx.pacotes / "mexido.jar"), "chave": v["chaves"][0]}) in ("recusado", "extensao"), "um byte trocado: não carrega")
        check(recusa("verificar", {"arquivo": str(fora)}), "arquivo fora das pastas liberadas: nem abre")
        check(len(p.pedir("carregar", {"arquivo": str(cx.pacotes / "bom.jar"), "chave": v["chaves"][0]})) == 3, "a extensão certa carrega")
        pico = p.p.pico() / 1e6
        check(pico < 150, f"memória com uma extensão: {pico:.0f} MB")
        check(sorted(cx._pronta) == [NOME], "as comuns usam a caixa comum")
        t = time.time()
        q = M.Processo(lambda: cx.abrir("ext.com.senha"), registro=lambda *a: None)
        check(time.time() - t < 10 and len(cx._pronta) == 2, f"a que tem senha abre na caixa dela ({time.time() - t:.1f} s)")
        da_outra = cx.troca("ext.com.senha") / "guardado.txt"
        da_outra.write_text(SEGREDO)

        def tenta(caixa, c, onde):
            x = I.Preso(caixa, c, onde)
            x.entrada.close()
            s = (x.saida.read() + x.erros.read()).decode("cp850", "replace")
            x.esperar(15)
            return s
        dela, comum = M.caixa_de("ext.com.senha"), M.caixa_de("comum")
        check(SEGREDO in tenta(dela, [*cmd, "type", da_outra], cx.troca("ext.com.senha")), "ela lê os próprios arquivos")
        check(SEGREDO not in tenta(comum, [*cmd, "type", da_outra], cx.troca("comum")), "  e as comuns não")
        tenta(comum, [*cmd, f"echo x>{da_outra}"], cx.troca("comum"))
        check(da_outra.read_text() == SEGREDO, "  nem trocam")
        check(SEGREDO not in tenta(comum, [*cmd, "dir", "/b", "/s", cx.trocas], cx.troca("comum")) and "guardado" not in tenta(comum, [*cmd, "dir", "/b", "/s", cx.trocas], cx.troca("comum")), "  nem veem que existem")
        tenta(comum, [*cmd, f"echo x>{cx.pacotes}\\novo.jar"], cx.troca("comum"))
        check(not (cx.pacotes / "novo.jar").exists(), "e ninguém grava na pasta dos pacotes")
        q.matar()
        esperar(lambda: not q.vivo, 5)
        cx.esquecer("ext.com.senha")
        check(not cx.troca("ext.com.senha").exists() and len(cx._pronta) == 1, "tirar a extensão tira a caixa dela")
        p.matar()
        check(esperar(lambda: not p.vivo, 5), "e fecha quando a Estante manda")
        # a Estante morre sem avisar: o Windows fecha o motor junto
        cod = (f"import sys; sys.path.insert(0, r'{PROGRAMA}'); sys.dont_write_bytecode = True\nfrom estante3.leitura import motor as M; from estante3.leitura.servico import pasta_motor; M.CAIXA = {NOME!r}\n"
               f"cx = M.Caixa(*pasta_motor(), r'{RAIZ / 'ext2'}'); p = M.Processo(lambda: cx.abrir('comum'), registro=lambda *a: None); print(p.p.pid, flush=True); input()")
        q = subprocess.Popen([sys.executable, "-c", cod], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        pid = int(q.stdout.readline())
        vivo = lambda: str(pid) in subprocess.run(["tasklist", "/fi", f"PID eq {pid}", "/nh"], capture_output=True, text=True, errors="replace").stdout
        check(vivo(), "outro motor aberto por outra Estante")
        q.kill()
        check(esperar(lambda: not vivo(), 8), "se a Estante cair, o motor cai junto")
    else:
        print("  o motor não está montado neste computador: esta parte não foi testada")
finally:
    I.apagar_perfil(NOME)
fim()

"""Roda todas as suítes da Estante 3, sete de cada vez (cada uma tem a pasta e a porta dela), e mostra só o resultado."""
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

aqui, t = Path(__file__).parent, time.time()
# a saída vai para arquivos: num cano que ninguém está lendo, a suíte trava quando ele enche, e a página do teste fica esperando
saidas = {a.stem: tempfile.TemporaryFile() for a in aqui.glob("testar_*.py")}


def rodar(a):
    i = time.time()
    r = subprocess.run([sys.executable, str(a)], cwd=aqui, stdout=saidas[a.stem], stderr=subprocess.STDOUT, env={**os.environ, "PYTHONIOENCODING": "utf-8"}).returncode
    return r, time.time() - i


# mais do que sete disputa o computador, e as que contam segundos falham à toa. Essas começam primeiro, uma por segundo, com as demoradas
ANTES = ("fluxos", "pagina_programa", "jogos", "programa", "extensao", "atualizar", "copias", "seguranca", "listas", "fontes", "baixar_tela", "novas_telas", "isolamento", "leitor_quedas", "leitor_tira", "leitor_paginas", "downloads", "musica")
todas = sorted(aqui.glob("testar_*.py"), key=lambda a: (ANTES.index(a.stem[7:]) if a.stem[7:] in ANTES else 99, a.stem))
roda, ps = ThreadPoolExecutor(7), {}
for i, a in enumerate(todas):
    ps[a.stem] = roda.submit(rodar, a)
    if i < 6:
        time.sleep(1)
ruim = 0
for nome in sorted(ps):
    codigo, levou = ps[nome].result()
    saidas[nome].seek(0)
    linhas = [x for x in saidas[nome].read().decode("utf-8", "replace").splitlines() if x.strip() and "HTTP/1.1" not in x]
    certo = codigo == 0 and linhas and linhas[-1].startswith("Tudo certo")
    ruim += not certo
    print(f"{nome:<23}{linhas[-1] if certo else 'FALHOU'} ({levou:.0f} s)")
    if not certo:
        print("\n".join("    " + x[:300] for x in linhas[-45:]))
print(f"{time.time() - t:.0f} s")
sys.exit(bool(ruim))

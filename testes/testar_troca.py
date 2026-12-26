"""A passagem da Estante 2 para a 3 no computador da pessoa: atalhos, nome em Aplicativos, tirar a 2. Num registro e em pastas só do teste."""
import os
import subprocess
import winreg

from apoio import RAIZ, check, esperar, fim, montar_antiga
from estante3.nucleo import atualizar as A, conversao, troca as T
from estante3.servidor import criar

T.LISTA = rf"Software\Estante-teste-{os.getpid()}"
NOMES = lambda: sorted(n for n in ("Estante", "Estante3") if T._ler(n))


def registrar(nome, lugar, mostra):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"{T.LISTA}\{nome}") as k:
        for n, v in (("DisplayName", mostra), ("InstallLocation", str(lugar)), ("UninstallString", f'x "{lugar}\\app\\desinstalar.ps1"')):
            winreg.SetValueEx(k, n, 0, winreg.REG_SZ, v)
        winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)


def tirar_registro():
    for n in ("Estante", "Estante3"):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, rf"{T.LISTA}\{n}")
        except OSError:
            pass


def programa(lugar, *arquivos):
    for a in ("python/pythonw.exe", *arquivos):
        (lugar / a).parent.mkdir(parents=True, exist_ok=True)
        (lugar / a).write_text("x")
    return lugar


def ps(texto):
    r = subprocess.run(["powershell", "-NoProfile", "-Command", texto], capture_output=True, text=True, encoding="oem", errors="replace", creationflags=T.SEM_JANELA)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def atalho(pasta, nome, alvo):
    ps(f"$l = (New-Object -ComObject WScript.Shell).CreateShortcut({aspas(f'{pasta / nome}.lnk')}); $l.TargetPath = {aspas(alvo)}; $l.Save()")


aspas = lambda t: "'" + str(t).replace("'", "''") + "'"
le = lambda p: ps(f"$l = (New-Object -ComObject WScript.Shell).CreateShortcut({aspas(p)}); $l.TargetPath + '|' + $l.Arguments").split("|")
mesa, menu = RAIZ / "Área d'água", RAIZ / "menu"
mesa.mkdir(), menu.mkdir()
veio = programa(RAIZ / "Programs/Estante", "app/Estante3.pyw", "app/Estante.pyw", "app/estante.ico")
lado = RAIZ / "Programs/Estante 3"
try:
    print("Quem veio pelo botão Atualizar da 2")
    check(not T.acertar(veio, (mesa, menu)) and T.outra(veio) is None, "sem nada no registro, não faz nada")
    registrar("Estante", veio, "Estante")
    atalho(mesa, "Estante", veio / "python/pythonw.exe"), atalho(menu, "Estante", RAIZ / "outro.exe")
    check(T.acertar(veio, (mesa, menu)), "acerta na primeira vez que abre")
    check(sorted(p.name for p in mesa.iterdir()) == ["Estante 3.lnk"], "o atalho passa a se chamar Estante 3")
    alvo = le(mesa / "Estante 3.lnk")
    check(T._igual(alvo[0], veio / "python/pythonw.exe") and alvo[1] == f'"{veio}\\app\\Estante3.pyw"', "e abre a Estante 3")
    check([p.name for p in menu.iterdir()] == ["Estante.lnk"], "um atalho de outra pasta não é tocado")
    d = T._ler("Estante3")
    check(NOMES() == ["Estante3"] and d["DisplayName"][0] == "Estante 3" and d["NoModify"] == (1, winreg.REG_DWORD) and "desinstalar.ps1" in d["UninstallString"][0], "em Aplicativos também, e o desinstalador continua valendo")
    check(not T.acertar(veio, (mesa, menu)), "da segunda vez, não há o que mudar")
    tirar_registro()
    registrar("Estante", veio, "Estante")
    antes, T.ATALHOS = T.ATALHOS, "param([string]$Lugar, [string[]]$Pastas)\nthrow 'x'"
    try:
        T.acertar(veio, (mesa,))
        falhou = False
    except OSError:
        falhou = True
    T.ATALHOS = antes
    check(falhou and NOMES() == ["Estante"], "se os atalhos falham, o registro fica como estava, para tentar de novo")
    programa(lado, "app/Estante3.pyw")
    registrar("Estante3", lado, "Estante 3")
    check(not T.acertar(veio, (mesa, menu)) and NOMES() == ["Estante", "Estante3"], "com outra Estante 3 ao lado, nada é trocado")
    check(T.outra(veio)["nome"] == "Estante 3" and T.outra(lado)["nome"] == "Estante" and T.outra(lado)["tipo"] == "3", "e cada uma sabe da outra")

    print("Quem instalou a 3 ao lado da 2")
    tirar_registro()
    dois = programa(RAIZ / "Programs/Dois", "app/app.py", "app/Estante.pyw", "app/desinstalar.ps1")
    registrar("Estante", dois, "Estante"), registrar("Estante3", lado, "Estante 3")
    check(not T.acertar(lado, (mesa, menu)) and NOMES() == ["Estante", "Estante3"], "a 3 não mexe no registro da 2")
    velha, nova = montar_antiga(series=6), RAIZ / "nova"
    app = criar(nova, velha)
    est, c = app.estante, app.test_client()
    pede = lambda u, m="GET": (r := c.open(u, method=m, base_url="http://127.0.0.1:8766", headers={"X-Estante": "1"})) and (r.status_code, r.get_json())
    A.instalada, est.atualizacao.lugar = lambda: True, lado
    s = pede("/api/estado")[1]
    check(s["atualizacao"]["outra"]["tipo"] == "2" and not s["atualizacao"]["outra"]["trouxe"] and s["atualizacao"]["pode_trazer"], "antes de trazer, ela diz que a 2 está aqui e que falta trazer")
    check(pede("/api/trazer", "POST")[0] == 202 and esperar(lambda: not est.trazendo, 60) and est.relatorio["certo"], "traz")
    o = est.atualizacao.situacao()
    check(o["outra"]["trouxe"] and not o["outra"]["usada_depois"] and o["pode_trazer"], "depois, oferece tirar, e ainda dá para trazer de novo")
    q = est.relatorio["quando"] + 60
    os.utime(velha / "leitura.json", (q, q))
    check(est.atualizacao.outra()["usada_depois"], "se a 2 foi usada depois, ela avisa")
    abertos, avisos = [], []

    class Falso:
        def wait(self):
            tirar_registro()  # o desinstalador da 2 faz isto
            registrar("Estante3", lado, "Estante 3")

    T._abrir, est.avisos.mandar = lambda script: abertos.append(script) or Falso(), lambda n, **k: avisos.append(n)
    check(pede("/api/atualizacao/tirar-a-2", "POST")[0] == 202 and abertos == [dois / "app/desinstalar.ps1"], "tirar abre o desinstalador da própria Estante 2")
    check(esperar(lambda: "atualizacao" in avisos) and est.atualizacao.outra() is None, "e a tela fica sabendo quando ele termina")
    check(pede("/api/atualizacao/tirar-a-2", "POST")[0] == 409 and len(abertos) == 1, "sem a 2, não há o que tirar")
    n = est.banco.ler().execute("SELECT count(*) FROM jogos").fetchone()[0]
    r = pede("/api/trazer", "POST")
    check(r[0] == 409 and not est.trazendo and n and not est.atualizacao.situacao()["pode_trazer"], "e os dados velhos não entram mais por cima dos novos")
    check((velha / "library.json").exists() and (dois / "app/app.py").exists(), "nada da Estante 2 foi apagado por aqui")
    est._fechar()
finally:
    tirar_registro()
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, T.LISTA)
    except OSError:
        pass
fim()

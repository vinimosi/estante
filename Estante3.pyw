"""Abre a Estante 3 como um programa: janela própria, ícone perto do relógio, sem terminal."""
import os
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from estante3 import PORTA  # noqa: E402
from estante3.nucleo import lugares, unica  # noqa: E402

PORTA = int(os.environ.get("ESTANTE3_PORTA") or PORTA)
URL = f"http://127.0.0.1:{PORTA}/"
SEM_JANELA = bool(os.environ.get("ESTANTE3_SEM_JANELA"))  # nos testes
SOZINHA = float(os.environ.get("ESTANTE3_SOZINHA") or 60)  # segundos sem janela até fechar


def registro(dados):
    arq = dados / "estante.log"
    try:
        if arq.exists() and arq.stat().st_size > 1_000_000:
            arq.replace(dados / "estante-anterior.log")
    except OSError:
        pass  # outra Estante está usando
    sys.stdout = sys.stderr = open(arq, "a", encoding="utf-8", buffering=1)
    import logging
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
    logging.getLogger("werkzeug").setLevel(logging.WARNING)  # os endereços pedidos contam o que a pessoa lê
    print(f"\n=== Estante 3 aberta em {time.strftime('%d/%m/%Y %H:%M')} ===")


def avisar(texto):
    print(texto)
    if not SEM_JANELA:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, texto, "Estante 3", 0x40)


def janela(onde=""):
    if SEM_JANELA:
        return print("[janela] abriria", URL + onde)
    nav = lugares.navegador()
    if nav:
        subprocess.Popen([nav, f"--app={URL}{onde}", "--window-size=1320,860"])
    else:
        import webbrowser
        webbrowser.open(URL + onde)


def itens_do_menu(est, pystray, sair):
    """O menu do ícone, montado de novo a cada minuto: as últimas obras lidas e os últimos jogos, a um clique."""
    from estante3 import conjunto
    from estante3.jogos.acervo import NaoDa
    curto = lambda t: t if len(t) <= 40 else t[:39] + "…"

    def seguir(tipo, ident):
        def vai():
            try:
                onde = conjunto.seguir(est, tipo, ident)
                if onde:
                    janela(onde)
            except Exception as e:
                print("[ícone]", type(e).__name__, e if isinstance(e, NaoDa) else "")
                janela(f"#/{tipo}/{ident}")  # a página dele mostra o que houve
        return lambda *_: threading.Thread(target=vai, daemon=True).start()  # o ícone não espera um jogo abrir

    try:
        a = conjunto.atalhos(est)
    except Exception as e:
        print("[ícone]", type(e).__name__)
        a = {"jogos": [], "series": []}
    l = [pystray.MenuItem("Abrir a Estante 3", lambda *_: janela(), default=True)]
    if a["series"]:
        l += [pystray.Menu.SEPARATOR, pystray.MenuItem("Continuar lendo", None, enabled=False)]
        l += [pystray.MenuItem(curto(s["nome"]) + (f", {s['cap']}" if s["cap"] else ""), seguir("serie", s["id"])) for s in a["series"]]
    if a["jogos"]:
        l += [pystray.Menu.SEPARATOR, pystray.MenuItem("Jogar de novo", None, enabled=False)]
        l += [pystray.MenuItem(curto(j["nome"]), seguir("jogo", j["id"])) for j in a["jogos"]]
    return (*l, pystray.Menu.SEPARATOR, pystray.MenuItem("Fechar", sair))


def main():
    dados = lugares.pasta_dados()
    registro(dados)
    quem = unica.decidir(PORTA, dados)
    if quem == "aberta":
        return janela()
    if quem != "livre":
        return avisar(unica.AVISOS[quem].format(porta=PORTA))

    from werkzeug.serving import make_server
    from estante3.servidor import criar
    app = criar(dados)
    servidor = make_server("127.0.0.1", PORTA, app, threaded=True)
    servidor.daemon_threads = True
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    jogos = app.estante.jogos
    jogos.ligar(olhar=not os.environ.get("ESTANTE3_SO_LOCAL"))  # nos testes, nada de lojas nem de internet
    if not os.environ.get("ESTANTE3_SO_LOCAL"):
        app.estante.musica.ligar()
    app.estante.downloads.ligar()
    if not os.environ.get("ESTANTE3_SO_LOCAL"):
        app.estante.sinc.ligar()
        app.estante.novos.ligar()
        app.estante.navegador.ligar()
        app.estante.lancamentos.ligar()
    janela()
    fim, icone = threading.Event(), None

    def sair(*_):
        abertos = jogos.sessoes.lista()
        if abertos and _ and not SEM_JANELA:  # veio do menu, e não da janela fechada
            import ctypes
            texto = f"{abertos[0]['nome']} está aberto. Se a Estante 3 fechar agora, o tempo só continua contando se você abrir ela de novo antes de fechar o jogo.\n\nFechar mesmo assim?"
            if ctypes.windll.user32.MessageBoxW(0, texto, "Estante 3", 0x4 | 0x20 | 0x40000) != 6:
                return
        elif app.estante.atualizacao.agora and _ and not SEM_JANELA:
            import ctypes
            texto = "A Estante 3 está baixando uma parte do programa. Se ela fechar agora, o que já baixou se perde. Os seus dados não mudam.\n\nFechar agora?"
            if ctypes.windll.user32.MessageBoxW(0, texto, "Estante 3", 0x4 | 0x20 | 0x40000) != 6:
                return
        elif app.estante.downloads.trabalhando() and _ and not SEM_JANELA:
            import ctypes
            texto = "A Estante 3 ainda está baixando capítulos. Se ela fechar, os downloads continuam de onde pararam quando você abrir de novo.\n\nFechar agora?"
            if ctypes.windll.user32.MessageBoxW(0, texto, "Estante 3", 0x4 | 0x20 | 0x40000) != 6:
                return
        fim.set()
        if icone:
            icone.stop()

    def vigia():
        while not fim.wait(1):
            if app.estante.avisos.sozinho_ha() > SOZINHA and not app.estante.trazendo and not jogos.sessoes.ids() and not app.estante.downloads.trabalhando() and not app.estante.atualizacao.agora:
                print("Janela fechada: encerrando.")
                sair()

    app.estante.atualizacao.sair = sair
    if not os.environ.get("ESTANTE3_SO_LOCAL"):
        app.estante.atualizacao.ligar()
        app.estante.copias.ligar()
    threading.Thread(target=vigia, daemon=True).start()
    if not SEM_JANELA:
        try:
            import pystray
            from PIL import Image, ImageDraw
            im = Image.new("RGB", (64, 64), "#1f1e1b")
            d = ImageDraw.Draw(im)
            for x, cor in ((12, "#ece9e0"), (27, "#ece9e0"), (42, "#f7d63c")):
                d.rectangle([x, 12, x + 10, 52], fill=cor)
            icone = pystray.Icon("estante3", im, "Estante 3", menu=pystray.Menu(lambda: itens_do_menu(app.estante, pystray, sair)))

            def renovar():
                while not fim.wait(60):
                    try:
                        icone.update_menu()
                    except Exception as e:
                        print("[ícone]", type(e).__name__)
            threading.Thread(target=renovar, daemon=True).start()
            icone.run()
        except Exception:
            traceback.print_exc()
    fim.wait()
    while app.estante.trazendo:  # nunca fecha no meio da troca do banco
        time.sleep(0.2)
    jogos.sessoes.guardar()
    app.estante.musica.guardar()
    for v in (app.estante.sinc, app.estante.novos, app.estante.navegador, app.estante.lancamentos):  # o que ainda não foi mandado vai na próxima vez
        v.segurar(4)
    app.estante.copias.fechar()
    app.estante.downloads.fechar()
    app.estante.fontes.fechar()
    app.estante._fechar()
    print("Fechada.")
    os._exit(0)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        avisar("A Estante 3 não conseguiu abrir. Os detalhes estão no arquivo estante.log, na pasta de dados dela.")

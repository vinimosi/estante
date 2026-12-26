"""O navegador das páginas invisíveis: o que já vem no Windows (Edge, ou Chrome), aberto pela Estante com uma pasta vazia e só dele.
Não usa nada do navegador da pessoa. Cada grupo de extensões tem um espaço à parte, que não enxerga o dos outros."""
import secrets
import shutil
import threading
import time

from .. import isolamento as I
from ...nucleo import lugares
from .cdp import Cano, Fechou, Recusou
from .porteiro import Porteiro

MEMORIA = 1200 << 20  # tudo junto: o Windows fecha o navegador que passar disso
# o que o navegador faria sozinho e uma página invisível não precisa
SEM = ("Translate,OptimizationHints,MediaRouter,DialMediaRouteProvider,AutofillServerCommunication,InterestFeedContentSuggestions,CertificateTransparencyComponentUpdater,"
       "msSmartScreenProtection,msEdgeShopping,EdgeCollections,msUndersideButton,msImplicitSignin,SpareRendererForSitePerProcess,PaintHolding,HttpsUpgrades")


class Edge:
    def __init__(self, pasta, resolver=None, extras=()):
        nav = lugares.navegador()
        if not nav:
            raise OSError("sem navegador")
        self.perfil = pasta / secrets.token_hex(6)
        self._sessoes, self._grupos, self._trava = {}, {}, threading.Lock()
        self.cano = self.job = self.porteiro = None
        try:
            self.perfil.mkdir(parents=True)
            self.porteiro = Porteiro(*([resolver] if resolver else []))
            self.cano = Cano([nav, f"--user-data-dir={self.perfil}", "--headless=new", "--no-first-run", "--no-default-browser-check", "--disable-sync", "--do-not-de-elevate", "--edge-skip-compat-layer-relaunch", "--disable-background-networking",
                              "--disable-component-update", "--disable-domain-reliability", "--disable-client-side-phishing-detection", "--disable-extensions", "--disable-default-apps",
                              "--disable-breakpad", "--no-pings", "--mute-audio", "--disable-gpu", "--renderer-process-limit=3", f"--disable-features={SEM}",
                              # sem isto, uma página desligada da tela anda devagar e os relógios dela param
                              "--disable-background-timer-throttling", "--disable-renderer-backgrounding", "--disable-backgrounding-occluded-windows",
                              # toda a rede passa pelo porteiro, inclusive o que iria para este computador
                              f"--proxy-server=http://127.0.0.1:{self.porteiro.porta}", "--proxy-bypass-list=<-loopback>", "--force-webrtc-ip-handling-policy=disable_non_proxied_udp", "--disable-quic",
                              *extras, "about:blank"], self._ouvir, self._caiu)
            self.job = I.prender(self.cano.p.pid, MEMORIA)
            v = self.cano.pedir("Browser.getVersion", prazo=20)
            # o nome do navegador de verdade, com a Estante no fim (como na janela de confirmação)
            maior = v["product"].partition("/")[2].partition(".")[0]
            self.versao = maior
            self.nome = f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{maior}.0.0.0 Safari/537.36" + (f" Edg/{maior}.0.0.0" if nav.lower().endswith("msedge.exe") else "") + " Estante/3"
            self.cano.pedir("Target.setDiscoverTargets", discover=True)
        except BaseException:
            self.fechar()
            raise

    @property
    def vivo(self):
        return self.cano.vivo

    # ---------------------------------------------------------------- quem ouve o quê
    def ligar(self, sessao, ouvir):
        with self._trava:
            self._sessoes[sessao] = ouvir

    def soltar(self, *sessoes):
        with self._trava:
            for s in sessoes:
                self._sessoes.pop(s, None)

    def _ouvir(self, sessao, metodo, dados):
        if sessao:
            f = self._sessoes.get(sessao)
            if f:
                f(sessao, metodo, dados)
        elif metodo == "Target.targetCreated":
            t = dados["targetInfo"]
            if t["type"] == "page" and t.get("openerId"):  # uma página invisível não abre outra janela
                self.cano.mandar("Target.closeTarget", targetId=t["targetId"])

    def _caiu(self):
        with self._trava:
            quem = dict(self._sessoes)
        for s, f in quem.items():
            f(s, "Estante.caiu", {})

    # ---------------------------------------------------------------- um espaço por grupo
    def espaco(self, grupo):
        """(identificação, os lugares cujo armazenamento já foi reposto)."""
        with self._trava:
            g = self._grupos.get(grupo)
        if not g:
            i = self.cano.pedir("Target.createBrowserContext")["browserContextId"]
            self.cano.pedir("Browser.setDownloadBehavior", behavior="deny", browserContextId=i)
            with self._trava:
                g = self._grupos.setdefault(grupo, (i, set()))
        return g

    def esquecer(self, grupo):
        with self._trava:
            g = self._grupos.pop(grupo, None)
        if g:
            try:
                self.cano.mandar("Target.disposeBrowserContext", browserContextId=g[0])
            except Fechou:
                pass

    def _soltar(self):
        with self._trava:
            job, self.job = self.job, None
        if job:
            I.soltar(job)

    def fechar(self):
        """Não dá erro: o que não sair agora (um arquivo que o Windows ainda segura) a próxima limpeza tira."""
        if self.cano:
            self.cano.fechar(self._soltar)
        self._soltar()  # e os programas que ele abriu
        if self.porteiro:
            self.porteiro.fechar()
        for _ in range(20):
            shutil.rmtree(self.perfil, ignore_errors=True)
            if not self.perfil.exists():
                break
            time.sleep(.2)


__all__ = ["Edge", "Fechou", "Recusou"]

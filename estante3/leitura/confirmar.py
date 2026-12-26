"""WebView visível nativo (WebView2, estilo Mihon): abre uma janela isolada do Microsoft Edge WebView2
acionada manualmente pela pessoa sempre que um site exigir verificação, login ou desbloqueio.

Não usa nenhuma flag de depuração remota/CDP (--remote-debugging-pipe ou --remote-debugging-port) e não
executa scripts nem polling enquanto a página está aberta. A janela nunca fecha sozinha no meio de
redirecionamentos: quando a pessoa fecha a janela no "X" ou clica em "Já confirmei" na Estante, a sessão
completa (cookies inclusive HttpOnly, localStorage, IndexedDB e User-Agent real) é capturada, gravada com
proteção DPAPI em extensoes/sessoes/*.acesso e enviada ao Motor das extensões."""
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
import urllib.parse
from pathlib import Path

from ..nucleo import lugares
from . import isolamento
from .motor import Falha
from .pagina.sessoes import LER, REPOR, do_site

VISITA = 1800  # segundos máximos com a janela aberta (30 min)
FIM = {
    "confirmado": "Sessão guardada. A Estante já está tentando de novo.",
    "nada": "A janela fechou sem o site guardar cookies ou sessão. Você pode abrir o WebView novamente quando quiser.",
    "demorou": "A janela ficou aberta por tempo demais e foi fechada. Abra no WebView novamente se precisar.",
    "nao_abriu": "Não consegui abrir a janela do navegador.",
    "nao_guardou": "Não consegui guardar a sessão deixada pelo site. Abra no WebView novamente.",
}
EXECUTAVEL = Path(__file__).resolve().parent / "webview2" / "JanelaWebView2.exe"


def _filtrar_sessao(cookies, locais, host):
    biscoitos = [c for c in (cookies or []) if isinstance(c, dict) and c.get("dominio") and do_site(str(c["dominio"]), host)]
    arm = {
        str(lugar): {str(k): str(v) for k, v in valores.items()}
        for lugar, valores in (locais or {}).items()
        if isinstance(valores, dict) and do_site(urllib.parse.urlsplit(str(lugar)).hostname or "", host)
    }
    return biscoitos, arm


class Janela:
    """Uma janela visível nativa do Microsoft Edge WebView2 com barra de endereço e perfil temporário isolado
    (sem contas pessoais, senhas ou histórico do usuário) e sem flags de depuração remota (CDP)."""

    def __init__(self, url, pasta, extras=()):
        if not EXECUTAVEL.exists():
            raise OSError("sem WebView2")
        self.perfil = pasta / secrets.token_hex(6)
        self.perfil.mkdir(parents=True)
        self.p, self.job, self.hwnd = None, None, 0
        self.nome, self._erro = "", ""
        self._trava = threading.Lock()
        self._n, self._esperas = 0, {}
        self._pronto, self._saiu = threading.Event(), threading.Event()
        self._sessao_final = None
        self._erros = bytearray()

        oculto = any(x in ("--headless=new", "--oculto") for x in extras)
        cmd = [str(EXECUTAVEL), "--perfil", str(self.perfil), "--url", str(url or "about:blank")]
        if oculto:
            cmd.append("--oculto")
        self.flags = tuple(cmd)

        try:
            self.p = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=str(EXECUTAVEL.parent),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            try:
                self.job = isolamento.prender(self.p.pid)  # se a Estante cair, a janela fecha junto
            except OSError:
                self.job = None
            threading.Thread(target=self._ler_erros, daemon=True).start()
            threading.Thread(target=self._ouvir, daemon=True).start()
            if not self._pronto.wait(20):
                raise OSError(f"WebView2 não respondeu ({self._diagnostico()})")
            if self._erro or not self.nome:
                raise OSError(self._erro or f"WebView2 encerrou ao abrir ({self._diagnostico()})")
            self._pedir("config", ler_js=LER, prazo=5)
        except BaseException:
            self.fechar()
            raise

    @staticmethod
    def quem():
        """(nome, versão) do navegador deste computador, sem abrir nada. Vazios quando não há nenhum."""
        nav = Janela._binario_versao()
        return (Janela._nome(nav), Janela._versao(nav)) if nav else ("", "")

    @staticmethod
    def _binario_versao():
        base = Path(os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\EdgeWebView\Application"))
        if base.exists():
            achados = sorted(base.glob("*/msedgewebview2.exe"))
            if achados:
                return str(achados[-1])
        return lugares.navegador()

    @staticmethod
    def _versao(nav):
        import ctypes
        v, n = ctypes.WinDLL("version"), ctypes.c_uint()
        t = v.GetFileVersionInfoSizeW(nav, None)
        b, p = ctypes.create_string_buffer(t), ctypes.POINTER(ctypes.c_uint32)()
        if t and v.GetFileVersionInfoW(nav, 0, t, b) and v.VerQueryValueW(b, "\\", ctypes.byref(p), ctypes.byref(n)):
            return f"{p[2] >> 16}.{p[2] & 65535}.{p[3] >> 16}.{p[3] & 65535}"
        return "0"

    @staticmethod
    def _nome(nav):
        maior = Janela._versao(nav).partition(".")[0]
        chrome = f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{maior}.0.0.0 Safari/537.36"
        baixo = nav.lower()
        return chrome + (f" Edg/{maior}.0.0.0" if baixo.endswith(("msedge.exe", "msedgewebview2.exe")) else "")

    def _diagnostico(self):
        rc = self.p.poll() if self.p else None
        txt = " ".join(self._erros.decode("utf-8", "replace").split())[:300]
        return f"codigo={rc}" + (f" stderr={txt}" if txt else "")

    def _ler_erros(self):
        err = self.p.stderr if self.p else None
        if not err:
            return
        try:
            while b := err.read1(4096):
                self._erros += b
                if len(self._erros) > 4096:
                    del self._erros[:-4096]
        except OSError:
            pass
        finally:
            try:
                err.close()
            except OSError:
                pass

    def _ouvir(self):
        out = self.p.stdout if self.p else None
        try:
            if out:
                for raw in out:
                    linha = raw.decode("utf-8", "replace").strip()
                    if not linha:
                        continue
                    try:
                        m = json.loads(linha)
                    except ValueError:
                        continue
                    ev = m.get("evento")
                    if ev == "pronto":
                        self.nome = str(m.get("ua") or "")
                        self.hwnd = int(m.get("hwnd") or 0)
                        self._pronto.set()
                    elif ev == "erro":
                        self._erro = str(m.get("erro") or "erro no WebView2")
                        self._pronto.set()
                    elif ev == "sessao":
                        if m.get("ua"):
                            self.nome = str(m["ua"])
                        self._sessao_final = (m.get("cookies") or [], m.get("locais") or {})
                        self._saiu.set()
                    elif "id" in m:
                        with self._trava:
                            ev_cmd = self._esperas.pop(str(m["id"]), None)
                        if ev_cmd:
                            ev_cmd[0].append(m)
                            ev_cmd[1].set()
        except OSError:
            pass
        finally:
            self._pronto.set()
            self._saiu.set()
            with self._trava:
                pendentes = list(self._esperas.values())
                self._esperas.clear()
            for res, ev_cmd in pendentes:
                res.append({"evento": "fechada"})
                ev_cmd.set()
            if out:
                try:
                    out.close()
                except OSError:
                    pass

    def _mandar(self, dados):
        if not self.p or not self.p.stdin or self._saiu.is_set():
            raise OSError("fechada")
        linha = (json.dumps(dados, ensure_ascii=False) + "\n").encode("utf-8")
        with self._trava:
            try:
                self.p.stdin.write(linha)
                self.p.stdin.flush()
            except OSError:
                raise OSError("fechada") from None

    def _pedir(self, acao, prazo=10, **k):
        with self._trava:
            self._n += 1
            cid = str(self._n)
            res, ev_cmd = [], threading.Event()
            self._esperas[cid] = (res, ev_cmd)
        try:
            self._mandar({"acao": acao, "id": cid, **k})
        except BaseException:
            with self._trava:
                self._esperas.pop(cid, None)
            raise
        if not ev_cmd.wait(prazo):
            with self._trava:
                self._esperas.pop(cid, None)
            raise TimeoutError(f"WebView2 não respondeu a {acao}")
        m = res[0]
        if m.get("evento") == "fechada":
            raise OSError("fechada")
        if m.get("evento") == "erro_cmd":
            raise OSError(str(m.get("erro") or acao))
        return m

    def visitar(self, url, biscoitos, locais=None):
        """Pré-carrega os cookies e o armazenamento já guardados da fonte e navega para a URL."""
        repor = ""
        if locais:  # restaura localStorage/IndexedDB uma única vez para que um logout manual na janela valha
            repor = "(()=>{if(top!==self)return;try{if(sessionStorage.getItem('estante3'))return;sessionStorage.setItem('estante3','1')}catch{return}" + REPOR % json.dumps(locais) + "})()"
        self._pedir("visitar", url=url, biscoitos=list(biscoitos or []), repor_js=repor, prazo=10)

    def guardado(self, host, com_locais=False):
        """Lê os cookies (inclusive HttpOnly) e, quando com_locais=True, o armazenamento local/IndexedDB."""
        m = self._pedir("ler", com_locais=bool(com_locais), ler_js=LER, prazo=10)
        return _filtrar_sessao(m.get("cookies"), m.get("locais") if com_locais else {}, host)

    def esperar(self, host, para, concluir, prazo):
        """Aguarda sem polling nem injeção de scripts até a pessoa fechar no 'X' ou clicar em 'Já confirmei'."""
        ate = time.time() + prazo
        while not self._saiu.is_set() and not para.is_set() and not concluir.is_set():
            restante = ate - time.time()
            if restante <= 0:
                return "demorou", ([], {})
            self._saiu.wait(min(0.25, restante))
        if para.is_set():
            return "cancelado", ([], {})
        if concluir.is_set() and not self._saiu.is_set():
            try:
                self._mandar({"acao": "concluir", "ler_js": LER})
            except OSError:
                pass
            self._saiu.wait(8)
        if self._sessao_final is not None:
            return "ok", _filtrar_sessao(self._sessao_final[0], self._sessao_final[1], host)
        return "ok", ([], {})

    def _soltar(self):
        job, self.job = self.job, None
        if job:
            isolamento.soltar(job)

    def fechar(self):
        if self.p:
            try:
                if self.p.stdin:
                    if not self._saiu.is_set():
                        self.p.stdin.write(b'{"acao":"fechar"}\n')
                        self.p.stdin.flush()
                    self.p.stdin.close()
            except OSError:
                pass
            for espera, fazer in ((4, self._soltar), (2, self.p.kill), (3, None)):
                try:
                    self.p.wait(espera)
                    break
                except subprocess.TimeoutExpired:
                    try:
                        fazer and fazer()
                    except OSError:
                        pass
        self._soltar()
        for _ in range(25):
            shutil.rmtree(self.perfil, ignore_errors=True)
            if not self.perfil.exists():
                break
            time.sleep(.2)


class Confirmar:
    """Controla a janela visível do WebView (uma de cada vez).

    Nunca fecha sozinha no meio de verificações ou redirecionamentos: aguarda a pessoa fechar a janela
    no "X" ou clicar em "Já confirmei" na Estante, e então persiste cookies, storage e User-Agent via Sessoes."""

    def __init__(self, pasta, avisos, abrir=None, dados=None):
        self.janelas, self.avisos, self._abrir = pasta / "janelas", avisos, abrir or Janela
        self._dados_de = dados or (lambda dono: None)
        self._trava, self._onde = threading.Lock(), {}
        self.atual, self._para, self._concluir = None, threading.Event(), threading.Event()
        self.depois, self.nao_deu = lambda dono: None, lambda fonte, fim: None
        shutil.rmtree(self.janelas, ignore_errors=True)  # sobras de quando a Estante fechou inesperadamente

    def dados(self, dono):
        """Sessão atual (cookies + User-Agent) para envio ao motor das extensões."""
        return self._dados_de(dono)

    def pediu(self, fonte, dono, url):
        """Registra a URL onde o site pediu verificação para que 'Abrir no WebView' leve exatamente a ela."""
        url = str(url or "")
        if re.match(r"https?://[^/\s]+", url):
            with self._trava:
                self._onde[fonte] = url
        return Falha("verificacao", url)

    def onde(self, fonte):
        """Última URL em que esta fonte pediu verificação."""
        with self._trava:
            return self._onde.get(fonte) or ""

    def comecar(self, fonte, dono, nome, url, guarda):
        """Abre a janela visível do WebView para esta fonte.
        guarda: (biscoitos, locais, receber) onde receber(cookies, locais, ua, host) persiste a sessão."""
        url = str(url or "").strip()
        if not re.match(r"https?://[^/\s]+", url):
            raise Falha("sem_endereco")
        with self._trava:
            if self.atual:
                return False
            self._para = threading.Event()
            self._concluir = threading.Event()
            self.atual = eu = {"fonte": fonte, "nome": nome, "site": urllib.parse.urlsplit(url).hostname, "url": url}
        self.avisos.mandar("confirmacao", situacao="aberta", **eu)
        threading.Thread(target=self._acompanhar, args=(fonte, dono, url, self._para, self._concluir, guarda), daemon=True).start()
        return True

    def concluir(self):
        """Acionado pelo botão opcional 'Já confirmei' na Estante: lê a sessão atual e fecha a janela."""
        with self._trava:
            if not self.atual:
                return False
            self._concluir.set()
            return True

    def _acompanhar(self, fonte, dono, url, para, concluir, guarda):
        fim, j, host, visto = "nao_abriu", None, urllib.parse.urlsplit(url).hostname, ([], {})
        try:
            self.janelas.mkdir(parents=True, exist_ok=True)
            tinha = any(guarda[:2])
            j = self._abrir("about:blank" if tinha else url, self.janelas)
            if tinha:
                j.visitar(url, *guarda[:2])
            if hasattr(j, "esperar"):
                estado, visto = j.esperar(host, para, concluir, VISITA)
                if estado == "demorou":
                    fim = "demorou"
            else:
                ate = time.time() + VISITA
                while time.time() < ate and not para.is_set() and not concluir.is_set():
                    try:
                        visto = j.guardado(host)
                    except TimeoutError:
                        pass
                    if para.wait(.6) or concluir.is_set():
                        break
                if concluir.is_set() and not para.is_set():
                    try:
                        visto = j.guardado(host, True)
                    except TypeError:
                        visto = j.guardado(host)
                    except (OSError, TimeoutError):
                        pass
                elif time.time() >= ate and not para.is_set():
                    fim = "demorou"
        except (OSError, ValueError) as e:
            if not j:
                print(f"[webview] a janela não abriu: {type(e).__name__}: {e}")
        except Exception as e:
            print(f"[webview] {type(e).__name__}: {e}")
        finally:
            try:
                if j and not para.is_set() and fim != "demorou":
                    fim = "nao_guardou"
                    if any(visto):
                        guarda[2](visto[0], visto[1], j.nome, host)
                        fim = "confirmado"
                    else:
                        fim = "nada"
            except Exception as e:
                fim = "nao_guardou"
                print(f"[webview] guardar: {type(e).__name__}")
            finally:
                self._acabou(j, fim, dono, para)

    def _acabou(self, j, fim, dono, para):
        if j:
            j.fechar()
        with self._trava:
            quem, self.atual = self.atual, None
        if para.is_set():
            return
        if fim == "confirmado":
            self.depois(dono)
        else:
            self.nao_deu(quem["fonte"], FIM[fim])
        self.avisos.mandar("confirmacao", situacao=fim, frase=FIM[fim], **quem)

    def fechar(self):
        self._para.set()

"""Traduz o que uma extensão pede à página dela (o WebView do Android) para o navegador invisível, e conta de volta o que aconteceu.

A extensão nunca fala com o navegador: ela pede uma das coisas em FAZ, e a Estante decide. Uma página invisível nunca carrega uma
verificação contra robôs: ela fica anotada, e quem confirma é a pessoa, na janela do site (confirmar.py)."""
import base64
import json
import queue
import re
import secrets
import shutil
import threading
import time
import urllib.parse

from .edge import Edge, Fechou, Recusou
from .sessoes import BANCO, REPOR, do_navegador, para_navegador

OLHAR = 10  # segundos entre uma olhada e outra no navegador parado
PAGINAS, FILA, VIDA, OCIOSO = 2, 60, 240, 60  # ao mesmo tempo; segundos na fila; segundos abertas; segundos até fechar o navegador parado
GRANDE, CORPO, RECADO, CONSOLE = 512 << 10, 64 << 20, 4 << 20, 60
VERIFICA = re.compile(r"https?://([^/]*\.)?(challenges\.cloudflare\.com|hcaptcha\.com|recaptcha\.net|arkoselabs\.com|funcaptcha\.com|geetest\.com|captcha-delivery\.com)(:\d+)?/"
                      r"|https?://(www\.)?(google|gstatic)\.com/recaptcha/|https?://check\.ddos-guard\.net/|https?://[^/]+/(cdn-cgi/challenge-platform|\.well-known/ddos-guard)/", re.I)
ERROS = {"ERR_NAME_NOT_RESOLVED": -2, "ERR_CONNECTION": -6, "ERR_PROXY": -6, "ERR_TUNNEL": -6, "ERR_SOCKS": -6, "ERR_ADDRESS": -6, "ERR_TIMED_OUT": -8, "ERR_TOO_MANY_REDIRECTS": -9, "ERR_UNKNOWN_URL_SCHEME": -10, "ERR_CERT": -11, "ERR_SSL": -11, "ERR_INVALID_URL": -12}
RECUSAS = {"ERR_BLOCKED_BY_CLIENT", "ERR_ABORTED"}


def _origem(u):
    p = urllib.parse.urlsplit(u)
    return f"{p.scheme}://{p.netloc.rpartition('@')[2]}".lower() if p.scheme in ("http", "https") else "null"


def _sem_fim(u):
    return u.partition("#")[0]


def combina(regras, origem):
    """As regras de origem do Android: *, https://site, https://*.site, https://site:porta."""
    p = urllib.parse.urlsplit(origem)
    for r in regras:
        if r == "*":
            return True
        q = urllib.parse.urlsplit(r)
        try:
            portas = [x.port or {"https": 443, "http": 80}.get(x.scheme) for x in (p, q)]
        except ValueError:
            continue
        h, d = (p.hostname or ""), (q.hostname or "")
        if p.scheme == q.scheme and portas[0] == portas[1] and h and (h == d or d.startswith("*.") and h.endswith(d[1:])):
            return True
    return False


# o objeto que a página vê (o WebMessageListener do Android): só nos lugares permitidos, e o cabo dele some do resto da página
OBJETO = """(()=>{const c=globalThis[%(cabo)s];try{delete globalThis[%(cabo)s]}catch{}if(!c||!(%(regra)s))return;const o=new EventTarget();let f=null;
Object.defineProperty(o,'onmessage',{get:()=>f,set:v=>{f=v}});o.addEventListener('message',e=>{if(typeof f==='function')f.call(o,e)});
o.postMessage=m=>{if(m instanceof ArrayBuffer)m=new TextDecoder().decode(m);c(String(m))};Object.defineProperty(globalThis,%(nome)s,{value:o,configurable:true,writable:true})})()"""


def _regra(origens):
    """A mesma conferência de combina(), dentro da página: só para o objeto não aparecer onde não deve. Quem decide é combina()."""
    if "*" in origens:
        return "true"
    partes = []
    for r in origens:
        q = urllib.parse.urlsplit(r)
        h, porta = q.hostname or "", q.port or {"https": 443, "http": 80}.get(q.scheme)
        lugar = f"location.hostname.endsWith({json.dumps(h[1:])})" if h.startswith("*.") else f"location.hostname==={json.dumps(h)}"
        partes.append(f"(location.protocol==={json.dumps(q.scheme + ':')}&&{lugar}&&(location.port||(location.protocol==='https:'?'443':'80'))==={json.dumps(str(porta))})")
    return "||".join(partes) or "false"


class Pagina:
    """Uma página. Tudo o que chega (da extensão e do navegador) passa por uma fila só, na ordem."""

    def __init__(self, dono, n, dela):
        self.dono, self.n, self.d = dono, n, dela
        self.fila, self.fechada, self.alvo, self.sessao = queue.Queue(), False, None, None
        self.sessoes, self.contextos, self.pontes, self.scripts, self.quadros = set(), {}, {}, {}, {}
        self.carrega = None  # o que a extensão mandou carregar: {url, cabecalhos, corpo, tipo}
        self.url, self.titulo, self.falhou, self._console, self._repor, self._postos = "about:blank", "", None, 0, {}, []
        self._passo, self._pendentes, self._ultima, self._indo, self._perdidas = None, {}, "", {}, set()
        threading.Thread(target=self._andar, daemon=True).start()

    # ---------------------------------------------------------------- a fila
    def mandar(self, chegou, **k):
        self.dono.mandar({"pagina": self.n, "chegou": chegou, **k})

    def _cdp(self, metodo, sessao=None, depois=None, **k):
        """Sem esperar. depois(certo, erro) volta para a fila."""
        self.edge.cano.mandar(metodo, sessao or self.sessao, (lambda c, e: self.fila.put((depois, c, e))) if depois else None, **k)

    def _pedir(self, metodo, sessao=None, **k):
        return self.edge.cano.pedir(metodo, sessao or self.sessao, **k)

    def _andar(self):
        vaga = False
        try:
            vaga = self.dono.todas.vagas.acquire(timeout=FILA)
            if not vaga:
                raise Recusou("muitas páginas ao mesmo tempo")
            if self.fechada:
                return
            self.edge = self.dono.todas.navegador()
            self._abrir()
            ate = time.time() + VIDA
            while not self.fechada:
                try:
                    f, *a = self.fila.get(timeout=max(.1, ate - time.time()))
                except queue.Empty:
                    f, a = None, ()
                if time.time() > ate:
                    raise Recusou("a página ficou aberta tempo demais")
                if f:
                    f(*a)
        except Exception as e:  # o que der errado numa página termina nela
            if not self.fechada:
                sem = isinstance(e, OSError)
                print(f"[pagina] parou: {type(e).__name__}" + (f": {e}" if isinstance(e, Recusou) else ""))
                self.mandar("caiu", porque="sem navegador" if sem else str(e)[:200] if isinstance(e, (Recusou, Fechou)) else type(e).__name__, travou=not sem)
        finally:
            self.fechada = True
            self._fechar()
            if vaga:
                self.dono.todas.vagas.release()
            self.dono.saiu(self)

    # ---------------------------------------------------------------- abrir e fechar
    def _abrir(self):
        self.espaco, self.repostos = self.edge.espaco(self.dono.grupo)
        self.dono.aplicar()
        self._levar_biscoitos(self.dono.sessao.lista())
        self.dono.vistos = set()  # o que o navegador recusou não conta como apagado por um site
        self.alvo = self._pedir("Target.createTarget", sessao=None, url="about:blank", browserContextId=self.espaco, newWindow=True)["targetId"]
        self.sessao = self._pedir("Target.attachToTarget", sessao=None, targetId=self.alvo, flatten=True)["sessionId"]
        # uma janela recém-criada ainda está trocando de página: o que for pedido sem esperar a primeira resposta se perde
        self._pedir("Page.enable")
        self._pedir("Runtime.evaluate", expression="1")
        self._entrar(self.sessao)
        self._medida()
        self._ajustar({"nome": None, **self.d})
        self._armar_repor()
        for p in self.d.get("pontes") or []:  # antes dos scripts: um script do começo da página já pode usar a ponte
            self._ponte(p)
        for s in self.d.get("scripts") or []:
            self._script(s)
        self._pedir("Runtime.evaluate", expression="1")

    def _entrar(self, sessao, quadro=True, parado=False):
        """Liga o que a Estante precisa ouvir numa página, num quadro de outro site ou num trabalhador dela."""
        self.sessoes.add(sessao)
        self.edge.ligar(sessao, self._ouvir)
        for m, k in (("Runtime.enable", {}), ("Network.enable", {"maxTotalBufferSize": 1 << 20, "maxResourceBufferSize": 1 << 19}), ("Fetch.enable", {"patterns": [{"urlPattern": "*", "requestStage": "Request"}]}),
                     *([("Page.enable", {}), ("DOMStorage.enable", {}), ("Page.setLifecycleEventsEnabled", {"enabled": True}), ("Network.setBypassServiceWorker", {"bypass": True})] if quadro else []),
                     ("Target.setAutoAttach", {"autoAttach": True, "waitForDebuggerOnStart": True, "flatten": True})):
            self._cdp(m, sessao, **k)
        if parado:
            if quadro:
                self._nome(sessao)
                self._cdp("Emulation.setScriptExecutionDisabled", sessao, value=not self.d["js"])
                for s in self.scripts.values():
                    self._por_script(sessao, s)
            self._cdp("Runtime.runIfWaitingForDebugger", sessao)

    def _fechar(self):
        if self.alvo and self.edge.vivo:
            try:
                self._trazer_biscoitos()
                self._pedir("Target.closeTarget", sessao=None, targetId=self.alvo, prazo=5)
            except (Fechou, Recusou):
                pass
        if self.alvo:
            self.edge.soltar(*self.sessoes)

    # ---------------------------------------------------------------- cookies: os da extensão entram, os da página voltam
    def _levar_biscoitos(self, postos, tirados=()):
        l = [para_navegador(b) for b in postos]
        for i in range(0, len(l), 200):
            try:
                self.edge.cano.pedir("Storage.setCookies", cookies=l[i:i + 200], browserContextId=self.espaco)
            except Recusou:  # um cookie torto não pode levar os outros junto
                for c in l[i:i + 200]:
                    try:
                        self.edge.cano.pedir("Storage.setCookies", cookies=[c], browserContextId=self.espaco)
                    except Recusou:
                        pass
        for nome, dominio, caminho in tirados:
            self._cdp("Network.deleteCookies", name=nome, domain=dominio, path=caminho)

    def _trazer_biscoitos(self):
        """Antes de contar algo à extensão: o pedido que ela fizer em seguida já leva os cookies que a página ganhou."""
        self.dono.aplicar(self)
        self.dono.da_pagina([do_navegador(c) for c in self.edge.cano.pedir("Storage.getCookies", browserContextId=self.espaco).get("cookies", []) if not c.get("partitionKey")])

    # ---------------------------------------------------------------- o que a extensão pede
    def pediu(self, m):
        self.fila.put((self._faz, m))

    def _faz(self, m):
        f = FAZ.get(m.get("faz"))
        if not f:
            raise Recusou(f"pedido desconhecido: {str(m.get('faz'))[:40]}")
        f(self, m)

    def _carregar(self, m):
        url = str(m.get("url") or "about:blank")
        corpo = self._corpo(m)
        self.falhou = None
        if corpo is not None and _origem(url) == "null":
            # sem endereço: uma página solta, como no Android
            url = f"data:{m.get('tipo') or 'text/html'};charset=utf-8;base64,{base64.b64encode(corpo).decode()}"
            corpo = None
        elif _origem(url) == "null" and not url.startswith(("about:blank", "data:")):
            return self._erro(url, "ERR_UNKNOWN_URL_SCHEME")
        self._ultima = url
        self.carrega = {"url": _sem_fim(url), "cabecalhos": m.get("cabecalhos") or {}, "corpo": corpo, "tipo": m.get("tipo") or "text/html", "metodo": m.get("metodo"), "envia": m.get("envia")}
        self._armar_repor(_origem(url))

        def foi(certo, erro):
            e = (erro or {}).get("message") or certo.get("errorText")
            if e and "ERR_ABORTED" not in e and not self.falhou:
                self._erro(url, e.removeprefix("net::"))
        # o Referer vai pela navegação: trocado no meio do caminho, o navegador o tira quando ele é de outro site
        de = next((str(v) for k, v in self.carrega["cabecalhos"].items() if k.lower() == "referer" and _origem(str(v)) != "null"), None)
        self._cdp("Page.navigate", depois=foi, url=url, **({"referrer": de, "referrerPolicy": "unsafeUrl"} if de else {}))

    def _corpo(self, m):
        if m.get("arquivo"):
            return self.dono.recolher(m["arquivo"])
        return base64.b64decode(m["b"]) if "b" in m else m["html"].encode("utf-8", "replace") if isinstance(m.get("html"), str) else None

    def _erro(self, url, texto):
        """O site não abriu: o Android conta o erro e depois o fim."""
        self.falhou = url
        codigo = next((c for k, c in ERROS.items() if texto.startswith(k)), -1)
        self.mandar("erro", url=url, codigo=codigo, frase=texto[:100], principal=True)
        self.mandar("terminou", url=url, titulo="")

    def _ajustar(self, m):
        self.d.update({k: m[k] for k in ("nome", "js", "imagens", "cache", "origem_cab", "intercepta", "navega") if k in m})
        for s in self.sessoes:
            if "nome" in m:
                self._nome(s)
            if "js" in m:
                self._cdp("Emulation.setScriptExecutionDisabled", s, value=not self.d["js"])
        if "cache" in m:
            self._cdp("Network.setCacheDisabled", cacheDisabled=m["cache"] == 2)
        if "largura" in m:
            self.d.update(largura=m["largura"], altura=m["altura"])
            self._medida()

    def _medida(self):
        self._cdp("Emulation.setDeviceMetricsOverride", width=self.d["largura"], height=self.d["altura"], deviceScaleFactor=1, mobile=False)

    def _nome(self, sessao):
        """O nome que a extensão escolheu, sem inventar os outros dados que um navegador manda. Sem escolha, o de verdade, com a Estante no fim."""
        self._cdp("Emulation.setUserAgentOverride", sessao, userAgent=(self.d.get("nome") or self.edge.nome)[:500])

    def _script(self, s):
        """Um script da extensão no começo (ou no fim) de cada página nova. {n, js, origens, mundo, fim}"""
        s = {**s, "ids": {}, "fora": False}
        self.scripts[s["n"]] = s
        for x in self.sessoes:
            self._por_script(x, s)

    def _por_script(self, sessao, s):
        js = s["js"]
        if not s.get("puro"):
            regra = _regra(s.get("origens") or ["*"])
            js = f"if({regra}){{{js}\n}}" if regra != "true" else js
            if s.get("fim"):
                js = f"document.addEventListener('DOMContentLoaded',()=>{{{js}\n}},{{once:true}})"
        mundo = {"worldName": s["mundo"]} if s.get("mundo") else {}
        for cabo in s.get("cabos") or ():
            self._cdp("Runtime.addBinding", sessao, name=cabo, **({"executionContextName": s["mundo"]} if mundo else {}))

        def entrou(certo, erro):
            s["ids"][sessao] = certo.get("identifier")
            if s["fora"]:  # saiu antes de o navegador responder
                self._sem_script(sessao, s["ids"][sessao])
        self._cdp("Page.addScriptToEvaluateOnNewDocument", sessao, entrou, source=js, runImmediately=False, **mundo)

    def _tirar(self, m):
        s = self.scripts.pop(m["n"], None)
        if s:
            s["fora"] = True
        for sessao, i in list((s or {}).get("ids", {}).items()):
            self._sem_script(sessao, i)

    def _sem_script(self, sessao, i):
        if i and sessao in self.sessoes:
            self._cdp("Page.removeScriptToEvaluateOnNewDocument", sessao, identifier=i)

    def _ponte(self, p):
        """O objeto por onde a página manda recados à extensão. {nome, origens, mundo}"""
        cabo, origens = "e" + secrets.token_hex(8), p.get("origens") or ["*"]
        self.pontes[cabo] = {"nome": p["nome"], "origens": origens}
        self._script({"n": "ponte:" + p["nome"], "js": OBJETO % {"cabo": json.dumps(cabo), "nome": json.dumps(p["nome"]), "regra": _regra(origens)}, "mundo": p.get("mundo"), "cabos": [cabo], "puro": True})

    def _executar(self, m):
        quadro = m.get("quadro")
        c = self.contextos.get(quadro) if quadro else None
        if quadro and not c:
            return self._valor(m["n"], None)

        def veio(certo, erro):
            r = certo.get("result") or {}
            bom = not erro and not certo.get("exceptionDetails")
            if m.get("certo") and not bom:
                return self._valor(m["n"], None, False)
            self._valor(m["n"], r.get("value") if bom else None)
        self._cdp("Runtime.evaluate", c["sessao"] if c else None, veio, expression=str(m["js"]), returnByValue=True, awaitPromise=False, userGesture=False, **({"uniqueContextId": c["unico"]} if c else {}))

    def _valor(self, n, v, certo=True):
        self._trazer_biscoitos()
        t = json.dumps(v, ensure_ascii=False)
        self.mandar("valor", n=n, certo=certo, **self._grande("json", t))

    def _grande(self, nome, texto):
        """Um texto grande vai pela pasta de troca, e não pela conversa."""
        b = texto.encode("utf-8", "replace")
        return {nome: texto} if len(b) < GRANDE else {"arquivo": self.dono.deixar(b[:CORPO])}

    def _recado(self, m):
        """A resposta da extensão ao quadro que mandou o recado."""
        c = self.contextos.get(m.get("quadro"))
        if c:
            js = f"(()=>{{const o=globalThis[{json.dumps(m['nome'])}];if(o)o.dispatchEvent(new MessageEvent('message',{{data:{json.dumps(m['dados'])}}}))}})()"
            self._cdp("Runtime.evaluate", c["sessao"], expression=js, uniqueContextId=c["unico"])

    def _navegar(self, m):
        faz = m["faz"]
        if faz == "parar":
            self._cdp("Page.stopLoading")
        elif faz == "recarregar":
            self._cdp("Page.reload")
        elif faz == "ir":
            def veio(certo, erro):
                i, l = certo.get("currentIndex", 0) + int(m["passos"]), certo.get("entries") or []
                if 0 <= i < len(l):
                    self._cdp("Page.navigateToHistoryEntry", entryId=l[i]["id"])
            self._cdp("Page.getNavigationHistory", depois=veio)
        elif faz == "limpar_cache":
            self._cdp("Network.clearBrowserCache")
        elif faz == "limpar_armazenamento":
            for l in list(self.dono.sessao.locais):
                self._cdp("Storage.clearDataForOrigin", origin=l.partition("#")[0], storageTypes="all")
                self.dono.sessao.local(l)

    def _foto(self, m):
        def veio(certo, erro):
            self.mandar("valor", n=m["n"], certo=not erro, **({"arquivo": self.dono.deixar(base64.b64decode(certo["data"]))} if certo.get("data") else {"json": "null"}))
        self._cdp("Page.captureScreenshot", depois=veio, format="png")

    # ---------------------------------------------------------------- pedidos da página
    def _responder(self, m):
        q = self._pendentes.pop(m["n"], None)
        if not q:
            return
        if m.get("segue"):
            return self._seguir(q)
        if m.get("aborta"):
            return self._cdp("Fetch.failRequest", q["sessao"], self._tanto_faz, requestId=q["requestId"], errorReason="Aborted" if m.get("levou") else "Failed")
        corpo = self._corpo(m) or b""
        cab = {str(k): str(v) for k, v in (m.get("cabecalhos") or {}).items() if k.lower() not in ("content-length", "content-encoding", "transfer-encoding")}
        if m.get("tipo") and not any(k.lower() == "content-type" for k in cab):
            cab["Content-Type"] = m["tipo"] + (f"; charset={m['letras']}" if m.get("letras") else "")
        self._entregar(q, int(m.get("codigo") or 200), corpo, cab, m.get("frase"))

    def _entregar(self, q, codigo, corpo, cab, frase=None):
        self._cdp("Fetch.fulfillRequest", q["sessao"], self._tanto_faz, requestId=q["requestId"], responseCode=codigo, responseHeaders=[{"name": k, "value": v} for k, v in cab.items() if not re.search(r"[\r\n\0]", k + v)],
                  body=base64.b64encode(corpo).decode(), **({"responsePhrase": re.sub(r"[^ -~]", "", frase)} if frase else {}))

    def _tanto_faz(self, certo, erro):
        """O pedido já tinha sido abandonado pela página."""

    def _seguir(self, q, cabecalhos=None):
        url = q["request"]["url"]
        novos = dict(cabecalhos or {})
        for c in self.d.get("origem_cab") or []:
            if combina(c["origens"], _origem(url)):
                novos[c["nome"]] = c["valor"]
        self.edge.porteiro.permitir(url)
        k = {}
        if novos:
            tira = {x.lower() for x in novos}
            k["headers"] = [{"name": a, "value": b} for a, b in q["request"]["headers"].items() if a.lower() not in tira] + [{"name": a, "value": str(b)} for a, b in novos.items() if not re.search(r"[\r\n\0]", a + str(b))]
        self._cdp("Fetch.continueRequest", q["sessao"], self._tanto_faz, requestId=q["requestId"], **k)

    def _barrar(self, q, porque="BlockedByClient"):
        self._cdp("Fetch.failRequest", q["sessao"], self._tanto_faz, requestId=q["requestId"], errorReason=porque)

    def _parou(self, sessao, q):
        """Fetch.requestPaused: um pedido da página espera a decisão."""
        q["sessao"], p, url = sessao, q["request"], q["request"]["url"]
        tipo, principal = q.get("resourceType", "Other"), q.get("resourceType") == "Document" and q.get("frameId") == self.alvo
        if not url.startswith(("https://", "http://")):
            return self._barrar(q)
        c = self.carrega if principal and self.carrega and _sem_fim(url) == self.carrega["url"] else None
        if c:
            self.carrega = None
        if VERIFICA.match(url):
            self.verificacao(principal)
            return self._barrar(q)
        if c and c["corpo"] is not None:
            tipo_c = c["tipo"] if "charset" in c["tipo"] else c["tipo"] + "; charset=utf-8"
            return self._entregar(q, 200, c["corpo"], {"Content-Type": tipo_c, "Cache-Control": "no-store"})
        if not self.d["imagens"] and tipo == "Image":
            return self._barrar(q)
        if c and c.get("metodo") == "POST":
            self.edge.porteiro.permitir(url)
            return self._cdp("Fetch.continueRequest", sessao, self._tanto_faz, requestId=q["requestId"], method="POST", postData=c["envia"], headers=[{"name": a, "value": b} for a, b in {**p["headers"], "Content-Type": "application/x-www-form-urlencoded", **c["cabecalhos"]}.items()])
        q["mais"] = c["cabecalhos"] if c else {}
        if not self.d.get("intercepta") and not (principal and not c and self.d.get("navega")):
            return self._seguir(q, q["mais"])
        n = secrets.token_hex(6)
        self._pendentes[n] = q
        self.mandar("pedido", n=n, url=url, metodo=p["method"], tipo=tipo, principal=principal, da_pagina=principal and not c, redirecionou=bool(q.get("redirectedRequestId")), cabecalhos={**p["headers"], **q["mais"]})

    def verificacao(self, principal=False):
        """O site quer confirmar que há uma pessoa. A página invisível não tenta: a extensão fica sabendo, e a janela do site cuida disso."""
        u = self.url if _origem(self.url) != "null" and not self.carrega else self._ultima
        self.mandar("verificacao", url=u if _origem(u) != "null" else "", principal=principal)

    # ---------------------------------------------------------------- o que o navegador conta
    def _ouvir(self, sessao, metodo, dados):
        f = OUVE.get(metodo)
        if f:
            self.fila.put((f, self, sessao, dados))

    def _navegou(self, sessao, d):
        f = d["frame"]
        self._voltou(_origem(f["url"]))
        if sessao == self.sessao and not f.get("parentId") and not f.get("unreachableUrl"):
            self._chegou(f["loaderId"], f["url"] + f.get("urlFragment", ""))

    def _voltou(self, o):
        if o in self._repor or o + BANCO in self._repor:
            self.repostos.add(o)
            self._armar_repor()

    def _chegou(self, quem, url):
        """A página principal trocou. O Edge conta isto de um jeito ou de outro (Page.frameNavigated ou a etapa "commit"), e às vezes dos dois."""
        if quem == self._passo or quem in self._perdidas:
            return
        self.falhou, self.url, self._passo = None, url, quem
        self._voltou(_origem(url))
        self._trazer_biscoitos()
        self.mandar("comecou", url=url)

    def _saindo(self, sessao, d):
        if d["frameId"] == self.alvo and d.get("navigationType") not in ("sameDocument", "historySameDocument"):
            self._indo = {d["loaderId"]: d["url"]}

    def _etapa(self, sessao, d):
        if sessao != self.sessao or d.get("frameId") != self.alvo:
            return
        quem, qual = d.get("loaderId"), d.get("name")
        if qual in ("commit", "load") and quem in self._indo:
            self._chegou(quem, self._indo[quem])
        if qual == "load" and quem == self._passo and not self.falhou:
            def veio(certo, erro):
                self._trazer_biscoitos()
                self.titulo = str((certo.get("result") or {}).get("value") or "")[:500]
                self.mandar("terminou", url=self.url, titulo=self.titulo)
            self._cdp("Runtime.evaluate", depois=veio, expression="document.title", returnByValue=True)

    def _dentro(self, sessao, d):
        if d["frameId"] == self.alvo:
            self.url = d["url"]
            self.mandar("andou", url=self.url)

    def _nao_veio(self, sessao, d):
        r = self.quadros.pop(d["requestId"], None)
        if r and r[1]:
            self._perdidas.add(d["requestId"])
        if not r or r[1] and d.get("canceled"):
            return
        url, principal = r
        texto = d.get("errorText", "").removeprefix("net::")
        if principal and texto not in RECUSAS:
            return None if self.falhou else self._erro(url, texto)
        if not principal and texto not in RECUSAS and self.d.get("intercepta"):
            self.mandar("erro", url=url, codigo=next((c for k, c in ERROS.items() if texto.startswith(k)), -1), frase=texto[:100], principal=False)

    def _vai(self, sessao, d):
        if len(self.quadros) > 2000:
            self.quadros.clear()
        self.quadros[d["requestId"]] = d["request"]["url"], d.get("type") == "Document" and d.get("frameId") == self.alvo
        if d["requestId"] in self._indo:  # um redirecionamento muda o endereço no caminho
            self._indo[d["requestId"]] = d["request"]["url"] + d["request"].get("urlFragment", "")
        if sessao != self.sessao and not d.get("frameId"):  # um trabalhador da página
            self.edge.porteiro.permitir(d["request"]["url"])

    def _respondeu(self, sessao, d):
        r, principal = d["response"], d.get("type") == "Document" and d.get("frameId") == self.alvo
        cab = {k.lower(): v for k, v in r.get("headers", {}).items()}
        if principal and (cab.get("cf-mitigated") == "challenge" or cab.get("x-amzn-waf-action") or r["status"] in (403, 503) and cab.get("server", "").lower().startswith("ddos-guard")):
            self.url = r["url"]
            return self.verificacao(True)
        if r["status"] >= 400:
            self.mandar("http", url=r["url"], codigo=r["status"], frase=r.get("statusText") or "", tipo=r.get("mimeType"), principal=principal, cabecalhos={k: v for k, v in cab.items() if k != "set-cookie"})

    def _contexto(self, sessao, d):
        c = d["context"]
        x = c.get("auxData") or {}
        self.contextos[c["uniqueId"]] = {"sessao": sessao, "unico": c["uniqueId"], "id": c["id"], "origem": c.get("origin") or "null", "quadro": x.get("frameId")}

    def _sem_contexto(self, sessao, d):
        self.contextos.pop(d.get("executionContextUniqueId"), None)

    def _sem_contextos(self, sessao, d):
        self.contextos = {k: c for k, c in self.contextos.items() if c["sessao"] != sessao}

    def _chamou(self, sessao, d):
        """Um recado da página. Quem mandou é o que o navegador diz, e não o que a página diz."""
        p = self.pontes.get(d["name"])
        c = next((c for c in self.contextos.values() if c["sessao"] == sessao and c["id"] == d["executionContextId"]), None)
        if not p or not c or len(d["payload"]) > RECADO or not combina(p["origens"], c["origem"]):
            return
        self._trazer_biscoitos()
        o = c["origem"] if c["origem"].startswith(("https:", "http:")) else "null"
        self.mandar("recado", nome=p["nome"], origem=o, principal=c["quadro"] == self.alvo, quadro=c["unico"], **self._grande("dados", d["payload"]))

    def _disse(self, sessao, d):
        self._console += 1
        if self._console <= CONSOLE:
            topo = ((d.get("stackTrace") or {}).get("callFrames") or [{}])[0]
            texto = " ".join(str(a.get("value", a.get("description", a.get("type")))) for a in d.get("args", []))
            self.mandar("console", nivel=d["type"], texto=texto[:400], de=str(topo.get("url", ""))[:200], linha=topo.get("lineNumber", 0) + 1)

    def _juntou(self, sessao, d):
        t = d["targetInfo"]["type"]
        if t == "iframe" or t in ("worker", "shared_worker"):
            self._entrar(d["sessionId"], t == "iframe", d.get("waitingForDebugger"))
        else:
            self._cdp("Target.detachFromTarget", None, sessionId=d["sessionId"])

    def _separou(self, sessao, d):
        self.sessoes.discard(d["sessionId"])
        self.edge.soltar(d["sessionId"])
        self._sem_contextos(d["sessionId"], None)

    def _guardou(self, d, valor=None, tudo=False):
        i = d["storageId"]
        if i.get("isLocalStorage"):
            lugar = i.get("securityOrigin") or i.get("storageKey", "").rstrip("/")
            self.dono.sessao.local(lugar, None if tudo else d["key"], valor)

    def _armar_repor(self, logo=None):
        """O armazenamento local guardado volta antes de qualquer script da página, uma vez por site."""
        quero = {o: v for o, v in self.dono.sessao.locais.items() if o.partition("#")[0] not in self.repostos and o != "null"}
        if quero == self._repor and "repor" in self.scripts:
            return
        self._repor = {o: dict(v) for o, v in quero.items()}
        self._tirar({"n": "repor"})
        if quero:
            outros = list(self.scripts.values())
            for s in outros:  # ele precisa ser o primeiro: os da extensão já podem procurar o que estava guardado
                self._tirar(s)
            self._script({"n": "repor", "js": "(()=>{" + REPOR % json.dumps(self._repor) + "})()", "mundo": "estante", "puro": True})
            for s in outros:
                self._script(s)

    def _perguntou(self, sessao, d):
        self._cdp("Page.handleJavaScriptDialog", sessao, self._tanto_faz, accept=d["type"] == "beforeunload")

    def _quebrou(self, sessao, d):
        raise Recusou("a página quebrou")

    def _sumiu(self, sessao, d):
        raise Fechou("o navegador fechou")

    def fechar(self, m=None):
        self.fechada = True
        self.fila.put((lambda: None,))


FAZ = {"carregar": Pagina._carregar, "ajustar": Pagina._ajustar, "script": Pagina._script, "tirar": Pagina._tirar, "ponte": Pagina._ponte, "executar": Pagina._executar, "recado": Pagina._recado, "responder": Pagina._responder,
       "foto": Pagina._foto, **dict.fromkeys(("parar", "recarregar", "ir", "limpar_cache", "limpar_armazenamento"), Pagina._navegar)}
OUVE = {"Fetch.requestPaused": Pagina._parou, "Page.frameNavigated": Pagina._navegou, "Page.lifecycleEvent": Pagina._etapa, "Page.frameStartedNavigating": Pagina._saindo, "Page.navigatedWithinDocument": Pagina._dentro, "Network.requestWillBeSent": Pagina._vai,
        "Network.responseReceived": Pagina._respondeu, "Network.loadingFailed": Pagina._nao_veio, "Network.webSocketCreated": lambda p, s, d: p.edge.porteiro.permitir(d["url"]),
        "Runtime.executionContextCreated": Pagina._contexto, "Runtime.executionContextDestroyed": Pagina._sem_contexto, "Runtime.executionContextsCleared": Pagina._sem_contextos, "Runtime.bindingCalled": Pagina._chamou,
        "Runtime.consoleAPICalled": Pagina._disse, "Target.attachedToTarget": Pagina._juntou, "Target.detachedFromTarget": Pagina._separou, "Page.javascriptDialogOpening": Pagina._perguntou, "Inspector.targetCrashed": Pagina._quebrou, "Estante.caiu": Pagina._sumiu,
        "DOMStorage.domStorageItemAdded": lambda p, s, d: p._guardou(d, d["newValue"]), "DOMStorage.domStorageItemUpdated": lambda p, s, d: p._guardou(d, d["newValue"]),
        "DOMStorage.domStorageItemRemoved": lambda p, s, d: p._guardou(d), "DOMStorage.domStorageItemsCleared": lambda p, s, d: p._guardou(d, tudo=True)}


class Lado:
    """As páginas de um motor. `falar` manda uma mensagem a ele; deixar e recolher usam a pasta de troca dele."""

    def __init__(self, todas, grupo, falar, deixar, recolher):
        self.todas, self.grupo, self._falar, self.deixar, self.recolher = todas, grupo, falar, deixar, recolher
        self.sessao, self.paginas, self._trava, self._levando, self.vivo = todas.sessoes.de(grupo), {}, threading.Lock(), threading.RLock(), True
        self._mudancas, self.vistos = [], set()

    def mandar(self, m):
        if self.vivo:
            try:
                self._falar(m)
            except Exception:  # o motor fechou: as páginas dele saem em seguida
                self.vivo = False

    def chegou(self, m):
        """Roda na linha que lê o motor: não espera nada."""
        if "biscoitos" in m:
            with self._trava:
                self._mudancas.append(m["biscoitos"])
                p = next(iter(self.paginas.values()), None)  # o espaço é o mesmo para todas
            return p.fila.put((self.aplicar, p)) if p else self.aplicar()
        n, faz = int(m["pagina"]), m.get("faz")
        with self._trava:
            p = self.paginas.get(n)
            if faz == "abrir":
                if p or len(self.paginas) >= 12:
                    return self.mandar({"pagina": n, "chegou": "caiu", "porque": "muitas páginas ao mesmo tempo", "travou": False})
                self.paginas[n] = Pagina(self, n, {**{"js": True, "imagens": True, "largura": 1280, "altura": 900}, **{k: v for k, v in m.items() if k not in ("pagina", "faz")}})
                return
        if p:
            p.fechar() if faz == "fechar" else p.pediu(m)

    def aplicar(self, p=None):
        """Os cookies que a extensão mudou, na ordem. Com uma página aberta, o navegador fica sabendo antes de qualquer leitura."""
        with self._levando:
            with self._trava:
                l, self._mudancas = self._mudancas, []
            for m in l:
                postos, tirados = self.sessao.mudar(m.get("por") or (), m.get("tirar") or ())
                if p and p.sessao:
                    p._levar_biscoitos(postos, tirados)
                    self.vistos -= set(map(tuple, tirados))

    def da_pagina(self, lista):
        """Os cookies que estão no navegador agora: o que mudou vai para o motor e para o cofre."""
        with self._levando:
            agora = {(b["nome"], b["dominio"].lower(), b["caminho"]) for b in lista}
            postos, tirados = self.sessao.mudar(lista, self.vistos - agora)
            self.vistos = agora
        if postos or tirados:
            self.mandar({"biscoitos": {"por": postos, "tirar": tirados}})

    def saiu(self, p):
        with self._trava:
            self.paginas.pop(p.n, None)
        self.aplicar()
        self.todas.usado = time.time()

    def sincronizar(self, postos=(), agentes=None):
        """Empurra cookies e User-Agents novos para o motor já ligado e para eventuais páginas abertas."""
        if postos:
            self.mandar({"biscoitos": {"por": list(postos), "tirar": []}})
            with self._trava:
                p = next(iter(self.paginas.values()), None)
            if p and p.sessao:
                p.fila.put((p._levar_biscoitos, list(postos), ()))
        if agentes is not None:
            self.mandar({"agentes": dict(agentes)})

    def morreu(self):
        self.vivo = False
        for p in list(self.paginas.values()):
            p.fechar()


class Paginas:
    """O navegador liga na primeira página e fecha depois de um minuto parado."""

    def __init__(self, pasta, sessoes, abrir=Edge):
        self.pasta, self.sessoes, self._abrir = pasta, sessoes, abrir
        self.vagas, self._trava, self.edge, self.usado, self.lados = threading.BoundedSemaphore(PAGINAS), threading.Lock(), None, 0, []
        self._acabou = threading.Event()
        try:
            self._sobras = [p for p in pasta.iterdir() if re.fullmatch("[0-9a-f]{12}", p.name)]  # de quando a Estante caiu
        except OSError:  # ainda não existe, ou não se deixa ler: a Estante abre do mesmo jeito
            self._sobras = []
        threading.Thread(target=self._ocioso, daemon=True).start()

    def navegador(self):
        with self._trava:
            if self._acabou.is_set():
                raise Fechou("a Estante está fechando")
            if not self.edge or not self.edge.vivo:
                self._largar()
                self.edge = self._abrir(self.pasta)
            self.usado = time.time()
            return self.edge

    def lado(self, grupo, falar, deixar, recolher):
        l = Lado(self, grupo, falar, deixar, recolher)
        self.lados = [x for x in self.lados if x.vivo] + [l]
        return l

    def _largar(self):
        """Fecha o navegador, aconteça o que acontecer. Só com a trava."""
        e, self.edge = self.edge, None
        if e:
            try:
                e.fechar()
            except Exception as x:
                print(f"[pagina] fechar o navegador: {type(x).__name__}")
            if e.perfil.exists():
                self._sobras.append(e.perfil)

    def _varrer(self):
        for p in self._sobras:
            shutil.rmtree(p, ignore_errors=True)
        self._sobras = [p for p in self._sobras if p.exists()]

    def _ocioso(self):
        while True:
            try:
                with self._trava:
                    self._varrer()
                    if self.edge and time.time() - self.usado > OCIOSO and not any(l.paginas for l in self.lados):
                        self._largar()
            except Exception as x:  # esta linha não pode morrer: sem ela o navegador parado ficaria aberto
                print(f"[pagina] cuidar do navegador: {type(x).__name__}")
            if self._acabou.wait(OLHAR):
                return

    def esquecer(self, grupo):
        if self.edge:
            self.edge.esquecer(grupo)
        self.sessoes.esquecer(grupo)

    def fechar(self):
        """A Estante está saindo. As páginas têm um instante para entregar os cookies, e depois o navegador fecha com elas ou sem elas."""
        self._acabou.set()
        for l in self.lados:
            l.morreu()
        ate = time.time() + 3
        while time.time() < ate and any(l.paginas for l in self.lados):
            time.sleep(.05)
        if self._trava.acquire(timeout=8):  # preso abrindo: o Windows fecha o navegador junto com a Estante
            try:
                self._largar()
                self._varrer()
            finally:
                self._trava.release()
        self.sessoes.guardar()

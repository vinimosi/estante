"""Repositórios de extensões: ler o índice, mostrar o que é, instalar só o que tem a assinatura certa. Nenhum vem pronto com a Estante."""
import base64
import gzip
import hashlib
import http.client
import io
import ipaddress
import json
import re
import socket
import ssl
import threading
import time
import urllib.parse
import zlib
from pathlib import Path

from ..nucleo import internet, segredos
from ..nucleo.lugares import trocar
from .motor import Falha

LIBS = ("1.6",)
INDICE, PACOTE = 30 << 20, 40 << 20
AGENTE = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Estante/3"
SO_INTERNET = True  # os testes desligam, para usar um repositório de mentira neste computador
NOME = re.compile(r"[a-zA-Z][\w]*(\.[a-zA-Z][\w]*)+")


class NaoDa(Exception):
    """Um motivo para mostrar à pessoa."""


# -------------------------------------------------------------------- internet
def _ligar(onde, *a, **k):
    """Confere o endereço da ligação já aberta, antes de mandar qualquer coisa por ela."""
    s = socket.create_connection(onde, *a, **k)
    if SO_INTERNET and not ipaddress.ip_address(s.getpeername()[0].partition("%")[0]).is_global:
        s.close()
        raise NaoDa("Esse endereço é da rede da sua casa. Ele precisa estar na internet.")
    return s


def buscar(url, limite, saltos=5, cabecalhos=None, espera=30):
    """Só https e só endereço de internet, conferido depois de ligar e a cada redirecionamento."""
    for _ in range(saltos):
        try:
            u = urllib.parse.urlsplit(url)
            porta = u.port
        except ValueError:
            raise NaoDa("Esse endereço não está certo.") from None
        if not u.hostname or u.scheme not in ("http", "https") or u.username:
            raise NaoDa("Esse endereço não está certo.")
        if SO_INTERNET and u.scheme != "https":
            raise NaoDa("O endereço precisa começar com https.")
        c = (http.client.HTTPSConnection(u.hostname, porta, timeout=min(30, espera), context=ssl.create_default_context()) if u.scheme == "https" else http.client.HTTPConnection(u.hostname, porta, timeout=min(30, espera)))
        c._create_connection = _ligar
        try:
            c.request("GET", (u.path or "/") + (f"?{u.query}" if u.query else ""), headers={"User-Agent": AGENTE, "Accept-Encoding": "identity", **(cabecalhos or {})})
            r = c.getresponse()
            if r.status in (301, 302, 303, 307, 308):
                url = urllib.parse.urljoin(url, r.getheader("Location") or "")
                if cabecalhos and urllib.parse.urlsplit(url).netloc != u.netloc:
                    cabecalhos = {k: x for k, x in cabecalhos.items() if k != "Cookie"}  # a confirmação é só do site que a deu
                continue
            if r.status != 200:
                e = NaoDa(f"O endereço respondeu com o erro {r.status}.")
                e.codigo = r.status
                raise e
            b = r.read(limite + 1)
            if len(b) > limite:
                raise NaoDa("O arquivo é grande demais para ser o que diz.")
            internet.conferir(r)
            return b
        except (OSError, http.client.HTTPException) as e:
            raise NaoDa("Não consegui ligar a esse endereço. Veja a internet e tente de novo.") from e
        finally:
            c.close()
    raise NaoDa("O endereço manda para outro lugar vezes demais.")


# -------------------------------------------------------------------- índice
def _campos(b):
    """Leitura mínima de protobuf: {número: [valores]}."""
    r, i = {}, 0

    def numero():
        nonlocal i
        v = d = 0
        while True:
            x = b[i]
            i += 1
            v |= (x & 127) << d
            d += 7
            if x < 128:
                return v
            if d > 63:
                raise ValueError("número grande demais")
    while i < len(b):
        k = numero()
        t = k & 7
        if t == 0:
            v = numero()
        elif t == 2:
            n = numero()
            if i + n > len(b):
                raise ValueError("cortado")
            v, i = b[i:i + n], i + n
        elif t in (1, 5):
            n = 8 if t == 1 else 4
            v, i = b[i:i + n], i + n
        else:
            raise ValueError("tipo desconhecido")
        r.setdefault(k >> 3, []).append(v)
    return r


def _do_pb(b):
    um = lambda c, n: (c.get(n) or [b""])[-1]
    txt = lambda c, n: (lambda v: v.decode("utf-8", "replace") if isinstance(v, bytes) else str(v))(um(c, n))
    loja = _campos(b)
    if not isinstance(um(loja, PB["lista"]), bytes) or not um(loja, PB["lista"]):
        raise ValueError("sem lista")
    lista = _campos(um(loja, PB["lista"]))
    exts = []
    for x in lista.get(PB["extensoes"], []):
        e = _campos(x)
        rec = _campos(um(e, PB["recursos"]))
        fontes = []
        for y in e.get(PB["fontes"], []):
            f = _campos(y)
            fontes.append({"id": str(um(f, 1) or 0), "name": txt(f, 2), "language": txt(f, 3), "homeUrl": txt(f, 4)})
        exts.append({"name": txt(e, 1), "packageName": txt(e, 2), "resources": {"apkUrl": txt(rec, 1), "iconUrl": txt(rec, 2), "jarUrl": txt(rec, 501)}, "extensionLib": txt(e, 4),
                     "versionCode": um(e, 5) or 0, "versionName": txt(e, 6), "contentWarning": um(e, 7) or 0, "sources": fontes})
    return {"name": txt(loja, 1), "signingKey": txt(loja, 3), "extensionList": {"extensions": exts}}


PB = {"lista": 101, "extensoes": 1, "recursos": 3, "fontes": 8}
AVISO = {"CONTENT_WARNING_SAFE": "livre", "CONTENT_WARNING_MIXED": "misto", "CONTENT_WARNING_NSFW": "adulto", 1: "livre", 2: "misto", 3: "adulto"}


def ler_indice(b, url):
    try:
        if b[:2] == b"\x1f\x8b":
            with gzip.GzipFile(fileobj=io.BytesIO(b)) as g:
                b = g.read(INDICE + 1)
            if len(b) > INDICE:
                raise NaoDa("O índice é grande demais.")
        if b[:1] == b"[":
            d = {"name": urllib.parse.urlsplit(url).hostname, "signingKey": "", "extensionList": {"extensions": [
                {"name": str(e.get("name")).removeprefix("Tachiyomi: "), "packageName": e.get("pkg"), "resources": {}, "extensionLib": str(e.get("version")).rpartition(".")[0], "versionCode": e.get("code"),
                 "versionName": e.get("version"), "contentWarning": 3 if e.get("nsfw") else 1, "sources": [{"id": s.get("id"), "name": s.get("name"), "language": s.get("lang")} for s in e.get("sources") or []]}
                for e in json.loads(b) if isinstance(e, dict)]}}
        elif b[:1] == b"{":
            d = json.loads(b)
        else:
            d = _do_pb(b)
        lista = d["extensionList"]["extensions"]
        if not isinstance(lista, list):
            raise ValueError("lista")
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, EOFError, OSError, zlib.error, RecursionError) as e:
        raise NaoDa("Esse endereço não tem um índice de extensões que a Estante entenda.") from e
    chave = str(d.get("signingKey") or "").lower().replace(":", "")
    chave = chave if re.fullmatch(r"[0-9a-f]{64}", chave) else ""
    exts, ruins = [], 0
    for e in lista:
        try:
            jar = (e.get("resources") or {}).get("jarUrl") or ""
            x = {"pacote": e["packageName"], "nome": str(e["name"])[:120], "versao": str(e["versionName"])[:40], "codigo": int(e["versionCode"]), "lib": str(e["extensionLib"]),
                 "conteudo": AVISO.get(e.get("contentWarning"), "misto"), "jar": urllib.parse.urljoin(url, jar) if jar else "",
                 "fontes": [{"id": str(s["id"]), "nome": str(s["name"])[:120], "idioma": str(s.get("language") or "")[:20]} for s in e.get("sources") or []]}
            if not NOME.fullmatch(x["pacote"]) or len(x["pacote"]) > 150:
                raise ValueError("pacote")
        except (KeyError, TypeError, ValueError, AttributeError):
            ruins += 1
            continue
        x["impede"] = "O repositório não diz com que chave assina." if not chave else "Só existe para Android neste repositório." if not jar else \
            f"Feita para a versão {x['lib']} do contrato; a Estante usa a {LIBS[-1]}." if x["lib"] not in LIBS else None
        exts.append(x)
    return {"nome": str(d.get("name") or urllib.parse.urlsplit(url).hostname)[:120], "chave": chave, "extensoes": exts, "ilegiveis": ruins}


# -------------------------------------------------------------------- o que está instalado
class Repositorios:
    def __init__(self, pasta, provar):
        """provar(arquivo, chave) confere e experimenta o pacote num motor novo: devolve (o que ele diz de si, as fontes)."""
        self.pasta, self._provar, self._trava, self._uma = Path(pasta), provar, threading.RLock(), threading.Lock()
        self.arq = self.pasta / "estado.json"
        try:
            self.e = json.loads(self.arq.read_text("utf-8"))
        except FileNotFoundError:
            self.e = {"repositorios": {}, "extensoes": {}, "falhas": {}}
        except (OSError, ValueError):
            trocar(self.arq, self.arq.with_name(f"estado-estragado-{int(time.time())}.json"))
            self.e = {"repositorios": {}, "extensoes": {}, "falhas": {}}

    def _guardar(self):
        self.pasta.mkdir(parents=True, exist_ok=True)
        tmp = self.arq.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.e, ensure_ascii=False, indent=1), "utf-8")
        trocar(tmp, self.arq)

    def _indice(self, url):
        return self.pasta / "indices" / (hashlib.sha256(url.encode()).hexdigest()[:24] + ".json")

    # ---- repositórios
    def olhar(self, url):
        """O que há nesse endereço, sem guardar nada."""
        url = str(url or "").strip()
        b = buscar(url, INDICE)
        if b[:1] == b"{" and b'"index_v2"' in b[:20000]:  # o arquivo antigo só aponta para o índice novo
            try:
                de = urllib.parse.urljoin(url, str(json.loads(b)["index_v2"]))
            except (ValueError, KeyError, TypeError):
                raise NaoDa("Esse endereço não tem um índice de extensões que a Estante entenda.") from None
            d = ler_indice(buscar(de, INDICE), de)
        else:
            d = ler_indice(b, url)
        return {**{k: d[k] for k in ("nome", "chave", "ilegiveis")}, "endereco": url, "total": len(d["extensoes"]), "servem": sum(not x["impede"] for x in d["extensoes"]),
                "adultas": sum(x["conteudo"] == "adulto" for x in d["extensoes"]), "_d": d}

    def adicionar(self, url, chave):
        """A chave é a que a pessoa viu e confirmou: se o repositório mudou nesse meio-tempo, não entra."""
        o = self.olhar(url)
        if o["chave"] != (chave or ""):
            raise NaoDa("O repositório mudou de chave desde que você olhou. Confira de novo antes de confirmar.")
        with self._trava:
            self.e["repositorios"][o["endereco"]] = {"nome": o["nome"], "chave": o["chave"], "posto_em": time.time(), "lido_em": time.time()}
            self._por_indice(o["endereco"], o["_d"])
            self._guardar()

    def _por_indice(self, url, d):
        a = self._indice(url)
        a.parent.mkdir(parents=True, exist_ok=True)
        tmp = a.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False), "utf-8")
        trocar(tmp, a)

    def reler(self, url):
        r = self.e["repositorios"].get(url)
        if not r:
            raise NaoDa("Esse repositório não está na lista.")
        o = self.olhar(url)
        if o["chave"] != r["chave"]:
            raise NaoDa("O repositório mudou de chave. Nada foi atualizado: tire e adicione de novo só se você souber o motivo.")
        with self._trava:
            r["lido_em"] = time.time()
            self._por_indice(url, o["_d"])
            self._guardar()

    def remover(self, url):
        """As extensões já instaladas continuam."""
        with self._trava:
            if self.e["repositorios"].pop(url, None) is None:
                raise NaoDa("Esse repositório não está na lista.")
            self._indice(url).unlink(missing_ok=True)
            self._guardar()

    def disponiveis(self, url):
        if url not in self.e["repositorios"]:
            raise NaoDa("Esse repositório não está na lista.")
        try:
            return json.loads(self._indice(url).read_text("utf-8"))["extensoes"]
        except (OSError, ValueError, KeyError):
            raise NaoDa("A lista deste repositório não está guardada. Leia o repositório de novo.") from None

    # ---- extensões
    def instalar(self, url, pacote):
        rep = self.e["repositorios"].get(url)
        x = next((x for x in self.disponiveis(url) if x["pacote"] == pacote), None)
        if not x:
            raise NaoDa("Essa extensão não está no repositório.")
        if x["impede"]:
            raise NaoDa(x["impede"])
        with self._uma:
            velha = self.e["extensoes"].get(pacote)
            if velha and velha["chave"] != rep["chave"]:
                raise NaoDa("Já existe uma extensão com esse nome, assinada por outra chave. Tire a outra antes.")
            if velha and velha["codigo"] > x["codigo"]:
                raise NaoDa("A versão instalada é mais nova que a do repositório.")
            b = buscar(x["jar"], PACOTE)
            sha = hashlib.sha256(b).hexdigest()
            final = self.pasta / "pacotes" / f"{pacote}-{x['codigo']}-{sha[:12]}.jar"
            final.parent.mkdir(parents=True, exist_ok=True)
            espera = final.with_name(f"espera-{sha[:12]}.jar")
            espera.write_bytes(b)
            try:
                p, fontes = self._provar(espera, rep["chave"])
                if p.get("pacote") != pacote or p.get("codigo") != x["codigo"]:
                    raise NaoDa("O pacote baixado não é o que o repositório prometeu.")
                self._sem_dono(pacote, fontes)
                trocar(espera, final)
            except Falha as e:
                raise NaoDa({"recusado": f"Recusada: {e.detalhe}.", "incompativel": "Esta extensão usa algo que a Estante não tem."}.get(e.codigo, f"A extensão não abriu, e nada mudou. {e}")) from e
            finally:
                espera.unlink(missing_ok=True)
            with self._trava:
                self.e["extensoes"][pacote] = {**{k: (velha or {}).get(k) for k in ("preferencias", "locais", "senha", "entrou", "conta")}, "nome": x["nome"], "versao": x["versao"], "codigo": x["codigo"], "lib": x["lib"], "arquivo": final.name, "sha256": sha,
                    "chave": rep["chave"], "repositorio": url, "conteudo": x["conteudo"], "faltam": [str(f)[:60] for f in p.get("faltam") or []][:9], "fontes": fontes, "instalada_em": time.time(),
                    "anterior": {k: velha[k] for k in ("versao", "codigo", "arquivo", "sha256", "fontes", "faltam")} if velha and velha["sha256"] != sha else (velha or {}).get("anterior")}
                self._guardar()

    def _sem_dono(self, pacote, fontes):
        """Uma fonte é de uma extensão só: senão, a segunda receberia os pedidos e a senha da primeira."""
        ids = {f["id"] for f in fontes}
        outra = next((e["nome"] for p, e in self.e["extensoes"].items() if p != pacote and ids & {f["id"] for f in e["fontes"]}), None)
        if outra:
            raise NaoDa(f"Recusada: ela diz ser uma fonte que já é da extensão {outra}. Para trocar uma pela outra, tire a {outra} antes.")

    def voltar(self, pacote):
        with self._trava:
            e = self.e["extensoes"].get(pacote)
            if not e or not e.get("anterior"):
                raise NaoDa("Não há uma versão anterior guardada.")
            a = e["anterior"]
            self._sem_dono(pacote, a["fontes"])
            e["anterior"] = {k: e[k] for k in a}
            e.update(a)
            self._guardar()

    def tirar(self, pacote):
        with self._trava:
            e = self.e["extensoes"].pop(pacote, None)
            if not e:
                raise NaoDa("Essa extensão não está instalada.")
            for f in self.e["falhas"].copy():
                if f in {x["id"] for x in e["fontes"]}:
                    del self.e["falhas"][f]
            self._guardar()
        for a in (e, e.get("anterior") or {}):
            if a.get("arquivo"):
                try:
                    (self.pasta / "pacotes" / a["arquivo"]).unlink(missing_ok=True)
                except OSError:
                    pass  # o motor ainda segura o arquivo; sem registro, ele não é mais usado

    def extensao(self, pacote):
        """O que o motor precisa para carregar."""
        with self._trava:
            e = self.e["extensoes"].get(pacote)
            if not e:
                return None
            pref = json.loads(segredos.abrir(base64.b64decode(e["preferencias"]))) if e.get("preferencias") else {}
            return {"arquivo": str(self.pasta / "pacotes" / e["arquivo"]), "chave": e["chave"], "locais": e.get("locais") or [], "senha": bool(e.get("senha")), "preferencias": pref}

    def da_fonte(self, fonte):
        for p, e in self.e["extensoes"].items():
            for f in e["fontes"]:
                if f["id"] == fonte:
                    return p, f
        raise Falha("desligada")

    def preferiu(self, escopo, nome, valores):
        """O motor avisou que uma preferência mudou. Tudo fica protegido pelo Windows, porque pode ter senha."""
        with self._trava:
            # do motor das comuns nunca se aceita um ajuste de quem tem senha ou endereço local: essas rodam sozinhas
            dono = escopo if escopo in self.e["extensoes"] else next((p for p, e in self.e["extensoes"].items() if not (e.get("senha") or e.get("locais")) and nome in {f"source_{f['id']}" for f in e["fontes"]}), None)
            if not dono:
                return
            e = self.e["extensoes"][dono]
            pref = self.extensao(dono)["preferencias"]
            pref[nome] = valores
            if len(pref) > 50 or len(json.dumps(pref)) > 1 << 20:
                return
            e["preferencias"] = base64.b64encode(segredos.proteger(json.dumps(pref))).decode()
            self._guardar()

    def marcar(self, pacote, senha=False, local=None):
        """A pessoa pôs uma senha ou um endereço da casa: a extensão passa a rodar sozinha."""
        with self._trava:
            e = self.e["extensoes"][pacote]
            antes = (e.get("senha"), list(e.get("locais") or []))
            e["senha"] = bool(e.get("senha") or senha)
            if local and local not in (e.get("locais") or []):
                e["locais"] = [*(e.get("locais") or []), local][-6:]
            if (e["senha"], list(e.get("locais") or [])) != antes:
                self._guardar()
                return True
        return False

    def entrou(self, pacote, sim, conta=False):
        """A pessoa abriu o site por esta extensão (ou quis esquecer). conta: foi para entrar na conta, e não só para confirmar. Quem tem a entrada de alguém roda sozinha, como quem tem senha."""
        with self._trava:
            e = self.e["extensoes"][pacote]
            e["conta"] = bool(sim and (conta or e.get("conta")))
            e["entrou"], e["senha"] = time.time() if sim else False, bool(e.get("senha") or sim)
            self._guardar()

    def enderecos(self, pacote, fontes):
        """O site de cada fonte, para apagar o que ele guardou quando a extensão sair. As instaladas por uma versão de antes não tinham isso anotado."""
        sites = {str(f.get("id")): str(f.get("endereco") or "")[:300] for f in fontes if isinstance(f, dict)} if isinstance(fontes, list) else {}
        with self._trava:
            mudou = False
            for f in (self.e["extensoes"].get(pacote) or {}).get("fontes", []):
                if sites.get(f["id"]) and f.get("endereco") != sites[f["id"]]:
                    f["endereco"], mudou = sites[f["id"]], True
            if mudou:
                self._guardar()

    def falhou(self, fonte, etapa, f):
        """O diagnóstico de cada fonte: a última falha, até dar certo de novo."""
        with self._trava:
            if f is None:
                if self.e["falhas"].pop(fonte, None):
                    self._guardar()
            elif f.codigo != "cancelado":
                self.e["falhas"][fonte] = {"em": time.time(), "etapa": etapa, "codigo": f.codigo, "frase": str(f), "detalhe": f.detalhe, "prova": no_disco(f.prova)}
                self._guardar()

    def tentou(self, fonte, frase):
        """A pessoa abriu a janela e ela não resolveu: fica escrito junto da falha, até dar certo."""
        with self._trava:
            if fonte in self.e["falhas"]:
                self.e["falhas"][fonte]["tentou"] = frase
                self._guardar()


def no_disco(prova):
    """A prova sem os caminhos nem os títulos: eles diriam o que a pessoa lê."""
    return {**{k: prova[k] for k in ("erro", "onde") if k in prova}, "passos": [{k: v for k, v in p.items() if k not in ("caminho", "para", "titulo")} for p in prova.get("passos", [])]} if prova else {}


def endereco_local(valor):
    """"servidor:porta" quando a pessoa digitou um endereço deste computador ou da rede da casa; senão None."""
    try:
        u = urllib.parse.urlsplit(str(valor).strip())
        if u.scheme not in ("http", "https") or not u.hostname:
            return None
        porta = u.port or (443 if u.scheme == "https" else 80)
        ips = {x[4][0].partition("%")[0] for x in socket.getaddrinfo(u.hostname, porta, type=socket.SOCK_STREAM)}
    except (OSError, ValueError):
        return None
    return f"{u.hostname}:{porta}" if ips and not any(ipaddress.ip_address(i).is_global for i in ips) else None

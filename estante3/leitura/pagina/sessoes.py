"""As sessões das fontes: os cookies e o armazenamento local que os sites guardam, por grupo de extensões. No disco, só protegidos pelo
Windows, fora do banco, das cópias e do registro. Os pedidos das extensões e as páginas invisíveis usam os mesmos."""
import hashlib
import threading
import time
import urllib.parse

from ...nucleo import segredos

ESPERA = 3  # segundos sem mudança até gravar
BISCOITOS, VALOR, POR_LUGAR, TOTAL = 1500, 8192, 1 << 20, 4 << 20
SEM_DATA = 60 * 86400  # um cookie sem data sai depois disto sem uso
BANCO = "#banco"  # "https://site#banco": os bancos do navegador (IndexedDB) daquele site, cada um num texto. Muitos sites guardam a entrada ali
# Numa página: volta com o que está nela, {lugar: {nome: valor}}. Só vai o que cabe num texto sem mudar; chave presa ao navegador fica de fora.
LER = """(async()=>{const certo=v=>v===null||['string','boolean'].includes(typeof v)||Number.isFinite(v)||(Array.isArray(v)?v.every(certo):typeof v==='object'&&Object.getPrototypeOf(v)===Object.prototype&&Object.values(v).every(x=>x===undefined||certo(x)));
const p=q=>new Promise((a,b)=>{q.onsuccess=()=>a(q.result);q.onerror=q.onblocked=()=>b(q.error)}),bancos={};
try{for(const {name,version} of await indexedDB.databases()){const db=await p(indexedDB.open(name));db.onversionchange=()=>db.close();try{const l=[];for(const n of db.objectStoreNames){const s=db.transaction(n).objectStore(n),[ks,vs]=await Promise.all([p(s.getAllKeys(null,2000)),p(s.getAll(null,2000))]);
l.push({n,k:s.keyPath,a:s.autoIncrement,i:[...s.indexNames].map(x=>{const i=s.index(x);return{n:x,k:i.keyPath,u:i.unique,m:i.multiEntry}}),v:ks.map((k,x)=>[k,vs[x]]).filter(x=>certo(x))})}
const t=JSON.stringify({versao:version,l});if(t.length<4e5&&l.some(s=>s.v.length))bancos[name]=t}finally{db.close()}}}catch{}
return JSON.stringify({[location.origin]:{...localStorage},[location.origin+'#banco']:bancos})})()"""
# E o contrário, antes de qualquer script da página: só o que o site ainda não tem. %s: o que LER devolveu
REPOR = """const tem=%s,d=tem[location.origin],b=tem[location.origin+'#banco'];if(d)for(const k in d)try{if(localStorage.getItem(k)===null)localStorage.setItem(k,d[k])}catch{}
if(b)for(const n in b)try{const {versao,l}=JSON.parse(b[n]),q=indexedDB.open(n,versao);q.onerror=e=>e.preventDefault();q.onsuccess=()=>q.result.close();q.onupgradeneeded=e=>{if(!e.oldVersion)for(const s of l){const o=q.result.createObjectStore(s.n,{keyPath:s.k,autoIncrement:s.a});
for(const i of s.i)o.createIndex(i.n,i.k,{unique:i.u,multiEntry:i.m});for(const [k,v] of s.v)s.k===null?o.put(v,k):o.put(v)}}}catch{}"""


def do_site(dominio, host):
    """Este domínio é do mesmo site que o host? Vale para cima (exemplo.com) e para baixo (api.exemplo.com)."""
    d, h = dominio.lstrip(".").lower(), host.lower().removeprefix("www.")
    return d == h or h.endswith("." + d) or d.endswith("." + h)


def serve_cookie(dominio, host):
    """Um cookie deste domínio pode ser enviado para este host?"""
    d, h = dominio.lstrip(".").lower(), host.lower()
    return h == d or (dominio.startswith(".") and h.endswith("." + d))


def chave(b):
    return b["nome"], b["dominio"], b["caminho"]


def biscoito(b):
    """Confere um cookie vindo de fora. None quando não serve."""
    try:
        r = {"nome": str(b["nome"]), "valor": str(b["valor"]), "dominio": str(b["dominio"]).lower(), "caminho": str(b.get("caminho") or "/"), "ate": float(b["ate"]) if b.get("ate") else None,
             "seguro": bool(b.get("seguro")), "so_http": bool(b.get("so_http")), "mesmo": b["mesmo"] if b.get("mesmo") in ("Strict", "Lax", "None") else None}
    except (KeyError, TypeError, ValueError, AttributeError):
        return None
    junto = r["nome"] + r["valor"] + r["dominio"] + r["caminho"]
    return r if r["dominio"].strip(".") and len(junto) <= VALOR and not any(c in junto for c in "\r\n\0;") else None


def do_navegador(c):
    """Um cookie como o navegador conta (CDP), no nosso jeito."""
    return {"nome": c["name"], "valor": c["value"], "dominio": c["domain"], "caminho": c.get("path") or "/", "ate": c["expires"] if not c.get("session") and c.get("expires", -1) > 0 else None,
            "seguro": c.get("secure"), "so_http": c.get("httpOnly"), "mesmo": c.get("sameSite")}


def para_navegador(b):
    return {"name": b["nome"], "value": b["valor"], "path": b["caminho"], "secure": b["seguro"], "httpOnly": b["so_http"], **({"expires": b["ate"]} if b["ate"] else {}), **({"sameSite": b["mesmo"]} if b["mesmo"] else {}),
            **({"domain": b["dominio"]} if b["dominio"].startswith(".") else {"url": f"http{'s' if b['seguro'] else ''}://{b['dominio']}{b['caminho']}"})}


class Sessao:
    def __init__(self, cofre, nome, fora):
        self._cofre, self._nome, self._fora, self._trava, self._relogio = cofre, nome, fora, threading.RLock(), None
        d = cofre.ler(nome) or {}
        agora = time.time()
        self.biscoitos = {chave(b): b for b in d.get("biscoitos", []) if (b["ate"] or d["em"] + SEM_DATA) > agora}
        self.locais = d.get("locais", {})
        self.agentes = {str(k).lower().lstrip(".").removeprefix("www."): str(v)[:500] for k, v in (d.get("agentes") or {}).items() if k and v}
        self.versao = d.get("versao") or "0"

    def lista(self):
        with self._trava:
            agora = time.time()
            for k in [k for k, b in self.biscoitos.items() if b["ate"] and b["ate"] <= agora]:
                del self.biscoitos[k]
            return list(self.biscoitos.values())

    def mudar(self, por=(), tirar=()):
        """Devolve o que mudou de verdade: (postos, tirados)."""
        with self._trava:
            postos, tirados = [], []
            for b in filter(None, map(biscoito, por)):
                k = chave(b)
                if b["ate"] and b["ate"] <= time.time():
                    if self.biscoitos.pop(k, None):
                        tirados.append(list(k))
                elif self.biscoitos.get(k) != b and (k in self.biscoitos or len(self.biscoitos) < BISCOITOS):
                    self.biscoitos[k] = b
                    postos.append(b)
            for k in map(tuple, tirar):
                if self.biscoitos.pop(k, None):
                    tirados.append(list(k))
            if postos or tirados:
                self.versao = f"{time.time():.6f}"
                self._depois()
            return postos, tirados

    def agente(self, host, ua=None):
        """Guarda (ou remove) o User-Agent real do navegador visível usado neste site."""
        h = str(host or "").lower().lstrip(".").removeprefix("www.")
        if not h:
            return
        with self._trava:
            antes = self.agentes.get(h)
            if ua:
                self.agentes[h] = str(ua)[:500]
                if len(self.agentes) > 200:
                    del self.agentes[next(iter(self.agentes))]
            else:
                self.agentes.pop(h, None)
            if self.agentes.get(h) != antes:
                self.versao = f"{time.time():.6f}"
                self._depois()

    def agente_de(self, host):
        h = str(host or "").lower().removeprefix("www.")
        with self._trava:
            for d, ua in self.agentes.items():
                if h == d or h.endswith("." + d):
                    return ua
        return ""

    def cabecalhos(self, url):
        """Cabeçalhos (Cookie e User-Agent) desta sessão para um endereço específico."""
        u = urllib.parse.urlsplit(url)
        host, caminho = (u.hostname or "").lower(), u.path or "/"
        if not host:
            return {}
        meus = [b for b in self.lista() if serve_cookie(b["dominio"], host) and caminho.startswith(b["caminho"])]
        ua = self.agente_de(host)
        r = {}
        if ua:
            r["User-Agent"] = ua
        if meus:
            r["Cookie"] = "; ".join(f"{b['nome']}={b['valor']}" for b in meus)
        return r

    def local(self, lugar, nome=None, valor=None):
        """Um site mudou o armazenamento local. Sem nome: limpou tudo; sem valor: tirou."""
        if not lugar.startswith(("https://", "http://")):
            return
        with self._trava:
            d = self.locais.setdefault(lugar, {})
            antes = dict(d)
            if nome is None:
                d.clear()
            elif valor is None:
                d.pop(nome, None)
            else:
                d[nome] = valor
                if sum(len(k) + len(v) for k, v in d.items()) > POR_LUGAR:
                    d.pop(nome)
            if not d:
                del self.locais[lugar]
            while sum(len(k) + len(v) for x in self.locais.values() for k, v in x.items()) > TOTAL:
                del self.locais[next(iter(self.locais))]
            if d != antes:
                self._depois()

    def _depois(self):
        if not self._relogio:
            self._relogio = threading.Timer(ESPERA, self.guardar)
            self._relogio.daemon = True
            self._relogio.start()

    def guardar(self):
        with self._trava:
            if self._relogio:
                self._relogio.cancel()
                self._relogio = None
            try:
                self._cofre.guardar(self._nome, {"em": time.time(), "versao": self.versao, "biscoitos": [b for b in self.lista() if not self._fora(b["nome"])], "locais": self.locais, "agentes": self.agentes})
            except (OSError, RuntimeError) as e:
                print(f"[sessoes] não deu para guardar: {type(e).__name__}")

    def parar(self):
        with self._trava:
            if self._relogio:
                self._relogio.cancel()
                self._relogio = None
            self.biscoitos.clear(), self.locais.clear(), self.agentes.clear()


class Sessoes:
    def __init__(self, pasta, fora=lambda nome: False):
        """fora: nomes que já são guardados em outro lugar (a confirmação do site, em confirmar.py)."""
        self.cofre, self._fora, self._abertas, self._trava = segredos.Cofre(pasta), fora, {}, threading.Lock()

    @staticmethod
    def _nome(grupo):
        return "comum" if grupo == "comum" else hashlib.sha256(grupo.encode()).hexdigest()[:24]

    def de(self, grupo):
        with self._trava:
            if grupo not in self._abertas:
                self._abertas[grupo] = Sessao(self.cofre, self._nome(grupo), self._fora)
            return self._abertas[grupo]

    def tem(self, grupo):
        s = self.de(grupo)
        return bool(s.biscoitos or s.locais or s.agentes)

    def esquecer(self, grupo):
        with self._trava:
            s = self._abertas.pop(grupo, None)
        if s:
            s.parar()
        self.cofre.apagar(self._nome(grupo))

    def esquecer_sites(self, hosts):
        """Uma extensão comum saiu: as sessões dos sites dela saem da parte comum."""
        s = self.de("comum")
        dela = lambda d: any(do_site(d, h) for h in hosts)
        s.mudar(tirar=[k for k in list(s.biscoitos) if dela(k[1])])
        for l in [l for l in list(s.locais) if dela(urllib.parse.urlsplit(l).hostname or "")]:
            s.local(l)
        for h in [h for h in list(s.agentes) if dela(h)]:
            s.agente(h, None)

    def guardar(self):
        with self._trava:
            for s in self._abertas.values():
                s.guardar()

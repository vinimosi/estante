"""As fontes que a própria Estante lê, com o mesmo contrato das extensões: cada uma diz em `sabe` o que faz, e responde no mesmo formato.

pedir(faz, dados, prazo, cancela): buscar -> {obras, mais}; obra -> {obra, capitulos, endereco}; paginas -> [{url, imagem}]; endereco -> texto
imagem(url, imagem, prazo) -> bytes"""
import html
import json
import os
import re
import threading
import time
import urllib.parse
import zipfile
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from . import arquivos as A
from .arquivos import FOTOS, QUADRINHOS, natural
from .motor import IMAGEM, Falha
from .repositorios import NaoDa, buscar



def baixar(url, prazo, cabecalhos=None):
    """O ponto único de internet daqui."""
    return buscar(url, IMAGEM, cabecalhos=cabecalhos, espera=prazo)


class Passa:
    """O tempo que resta de um pedido, e se a pessoa desistiu dele."""

    def __init__(self, prazo, cancela=None):
        self._ate, self._cancela = time.monotonic() + prazo, cancela

    def ver(self):
        if self._cancela and self._cancela.is_set():
            raise Falha("cancelado")
        resta = self._ate - time.monotonic()
        if resta <= 0:
            raise Falha("prazo")
        return resta


class Ritmo:
    """Um pedido de cada vez, com uma pausa entre eles. Quem desiste sai da fila na hora."""

    def __init__(self, pausa):
        self.pausa, self._livre, self._trava = pausa, 0.0, threading.Lock()

    @contextmanager
    def vez(self, passa):
        while not self._trava.acquire(timeout=.05):
            passa.ver()
        try:
            while (falta := self._livre - time.monotonic()) > 0:
                passa.ver()
                time.sleep(min(falta, .05))
            passa.ver()
            try:
                yield
            finally:
                self._livre = time.monotonic() + self.pausa
        finally:
            self._trava.release()


class Propria:
    id, nome, idioma, sabe = "", "", "", frozenset()
    passe = staticmethod(lambda url: {})  # o que a pessoa confirmou na janela do site

    def pedir(self, faz, dados=None, prazo=30, cancela=None):
        if faz == "populares":
            faz, dados = "buscar", {**(dados or {}), "texto": ""}
        if faz not in self.sabe:
            raise Falha("incompativel", faz)
        return getattr(self, "_" + faz)(dados or {}, Passa(prazo, cancela))


# ---------------------------------------------------------------- WeebCentral
class WeebCentral(Propria):
    id, nome, idioma = "weebcentral", "WeebCentral", "en"
    sabe = frozenset(("buscar", "obra", "paginas", "imagem", "endereco"))
    BASE, POR_VEZ = "https://weebcentral.com", 32

    def __init__(self, pausa=2.0, pausa_imagem=.3):
        self._site, self._fotos = Ritmo(pausa), Ritmo(pausa_imagem)

    def _baixar(self, ritmo, url, passa):
        if not url.startswith("https://"):
            raise Falha("site", "endereço sem https")
        with ritmo.vez(passa):
            try:
                return baixar(url, passa.ver(), {"Referer": self.BASE + "/", **self.passe(url)})
            except NaoDa as e:
                s = getattr(e, "codigo", None)
                raise Falha("verificacao" if s == 403 else "limite" if s in (429, 503) else "http" if s else "rede", url if s == 403 else str(e)) from None

    def _pagina(self, caminho, passa):
        b = self._baixar(self._site, self.BASE + caminho, passa)
        if b"challenge-form" in b[:20_000] or b"cf-chl-" in b[:20_000]:
            raise Falha("verificacao", self.BASE + caminho)
        return b.decode("utf-8", "replace")

    def _buscar(self, d, passa):
        t, pagina = re.sub(r"[!#:(),-]", " ", str(d.get("texto") or "")).strip(), max(1, int(d.get("pagina") or 1))
        p = self._pagina("/search/data?" + urllib.parse.urlencode({
            "text": t, "limit": self.POR_VEZ, "offset": (pagina - 1) * self.POR_VEZ, "display_mode": "Full Display", "sort": "Best Match" if t else "Popularity",
            "order": "Descending", "official": "Any", "anime": "Any", "adult": "Any"}), passa)
        obras = {}
        for m in re.finditer(r'<a href="https://weebcentral\.com/series/([A-Z0-9]+)/([^"]*)"(.*?)</a>', p, re.S):
            alt, capa = re.search(r'alt="(.*?) cover"', m[3]), re.search(r'<img src="(https://[^"]+)"', m[3])
            if m[1] not in obras:
                obras[m[1]] = {"url": m[1], "titulo": html.unescape(alt[1]) if alt else m[2].replace("-", " "), "capa": html.unescape(capa[1]) if capa else None, "memo": None}
        return {"obras": list(obras.values()), "mais": len(obras) >= self.POR_VEZ}

    @staticmethod
    def _codigo(v):
        if not re.fullmatch(r"[A-Z0-9]{10,40}", str(v)):
            raise Falha("site", "código estranho")
        return v

    def _obra(self, d, passa):
        i = self._codigo(d["obra"]["url"])
        p = self._pagina(f"/series/{i}", passa)
        o = {"url": i, "memo": None}
        t = re.search(r"<h1[^>]*>(.*?)</h1>", p, re.S)
        if t:
            o["titulo"] = html.unescape(re.sub(r"<[^>]+>", "", t[1])).strip()

        def campo(nome):
            m = re.search(rf"<strong>\s*{nome}[^<]*</strong>(.*?)</li>", p, re.S)
            return [html.unescape(x).strip() for x in re.findall(r"<(?:a|span|li)\b[^>]*>([^<]+)</", m[1])] if m else []
        o["autor"], o["generos"] = ", ".join(campo("Author")) or None, campo("Tags")
        o["situacao"] = {"Ongoing": "Em andamento", "Complete": "Completa", "Hiatus": "Em hiato", "Canceled": "Cancelada"}.get(next(iter(campo("Status")), ""))
        m = re.search(r"<strong>\s*Associated Name[^<]*</strong>\s*<ul[^>]*>(.*?)</ul>", p, re.S)
        o["outros_nomes"] = [html.unescape(x).strip() for x in re.findall(r"<li[^>]*>\s*([^<]+?)\s*</li>", m[1])] if m else []
        m = re.search(r"<strong>\s*Description\s*</strong>\s*<p[^>]*>(.*?)</p>", p, re.S)
        o["descricao"] = html.unescape(m[1]).strip() if m else None
        lista, caps = self._pagina(f"/series/{i}/full-chapter-list", passa), {}
        for m in re.finditer(r'<a href="(?:https://weebcentral\.com)?/chapters/([A-Z0-9]+)"(.*?)</a>', lista, re.S):
            nome, quando = re.search(r'<span class="">\s*(.*?)\s*</span>', m[2], re.S), re.search(r'datetime="([^"]+)"', m[2])
            try:
                quando = int(datetime.fromisoformat(quando[1]).timestamp() * 1000) if quando else None
            except ValueError:
                quando = None
            caps.setdefault(m[1], {"url": m[1], "nome": html.unescape(nome[1]) if nome else "", "numero": None, "data": quando, "trancado": False, "memo": None})
        return {"obra": o, "capitulos": list(caps.values()), "endereco": f"{self.BASE}/series/{i}"}

    def _paginas(self, d, passa):
        p = self._pagina(f"/chapters/{self._codigo(d['capitulo']['url'])}/images?is_prev=False&reading_style=long_strip", passa)
        onde = p.find('id="chapter-images"')
        return [{"url": "", "imagem": html.unescape(u)} for u in re.findall(r'<img\s[^>]*?src="(https://[^"]+)"', p[max(0, onde):], re.S) if "/static/" not in u]

    def _endereco(self, d, passa):
        return f"{self.BASE}/chapters/{self._codigo(d['capitulo']['url'])}" if d.get("capitulo") else f"{self.BASE}/series/{self._codigo(d['obra']['url'])}"

    def imagem(self, url, imagem, prazo):
        return self._baixar(self._fotos, str(imagem or ""), Passa(prazo))


# ---------------------------------------------------------------- quadrinhos do computador (só leitura)
def _tem_fotos(pasta):
    return any(x.is_file() and Path(x.name).suffix.lower() in FOTOS for x in os.scandir(pasta))


def _capitulos(p):
    """Os capítulos desta pasta ou arquivo, pelo nome que têm dentro dela ("." é a própria pasta)."""
    if not p.is_dir():
        return ["."] if p.suffix.lower() in QUADRINHOS else []
    l = [x.name for x in os.scandir(p) if not (x.is_symlink() or x.is_junction()) and (_tem_fotos(x.path) if x.is_dir() else Path(x.name).suffix.lower() in QUADRINHOS)]
    return sorted(l, key=natural) or (["."] if _tem_fotos(p) else [])


def marca(p):
    """O número que o Windows dá à pasta. Não muda quando ela troca de nome ou de lugar no mesmo disco."""
    try:
        s = os.stat(p)
        return f"{s.st_dev}-{s.st_ino}" if s.st_ino else None
    except OSError:
        return None


class Pc(Propria):
    id, nome = "pc", "Quadrinhos do computador"
    sabe = frozenset(("buscar", "obra", "paginas", "imagem"))
    POR_VEZ = 60

    def __init__(self, pastas, cache):
        """pastas: função com as pastas que a pessoa escolheu. cache: onde RAR e 7z são descompactados."""
        self.pastas, self.cache, self._abertos, self._trava = pastas, Path(cache), {}, threading.Lock()

    def _dentro(self, p):
        """Só o que está nas pastas escolhidas, mesmo que o pedido traga outro caminho ou um atalho leve para fora."""
        try:
            r = Path(p).resolve()
        except (OSError, ValueError):
            raise Falha("lugar") from None
        if not any(Path(x).resolve() in r.parents for x in self.pastas()):
            raise Falha("lugar", "fora das pastas escolhidas")
        return r

    def _itens(self):
        for raiz in self.pastas():
            try:
                l = sorted((x for x in Path(raiz).iterdir() if not x.name.startswith(".")), key=lambda x: natural(x.name))
            except OSError:
                continue
            yield from l

    @staticmethod
    def _titulo(p):
        n = p.stem if p.suffix.lower() in QUADRINHOS else p.name
        return " ".join(re.sub(r"[\[(].*?[\])]", " ", n).replace("_", " ").split()) or n

    def _buscar(self, d, passa):
        t, obras, pula = str(d.get("texto") or "").casefold().split(), [], (max(1, int(d.get("pagina") or 1)) - 1) * self.POR_VEZ
        if self.pastas() and not any(os.path.isdir(p) for p in self.pastas()):
            raise Falha("lugar")
        for p in self._itens():
            passa.ver()
            if t and not all(x in p.name.casefold() for x in t):
                continue
            try:
                caps = _capitulos(p)
            except OSError:  # uma pasta sem permissão não esconde as outras
                continue
            if caps:
                obras.append({"url": str(p), "titulo": self._titulo(p), "capa": json.dumps([str(p), caps[0], None]), "memo": {"marca": marca(p)}})
                if len(obras) > pula + self.POR_VEZ:
                    break
        return {"obras": obras[pula:pula + self.POR_VEZ], "mais": len(obras) > pula + self.POR_VEZ}

    def _obra(self, d, passa):
        o = d["obra"]
        p, m = self._dentro(o["url"]), (o.get("memo") or {}).get("marca")
        if not p.exists():  # trocou de nome ou de lugar: o Windows ainda sabe quem é
            p = next((x for x in self._itens() if m and marca(x) == m), None)
            if p is None:
                raise Falha("lugar")
        try:
            caps = _capitulos(p)
            datas = [int(os.stat(p / n if n != "." else p).st_mtime * 1000) for n in caps]
        except OSError:
            raise Falha("lugar") from None
        obra = {"url": str(p), "titulo": self._titulo(p), "capa": json.dumps([str(p), caps[0], None]) if caps else None, "memo": {"marca": marca(p)}}
        return {"obra": obra, "endereco": None, "capitulos": [
            {"url": n, "nome": self._titulo(p) if n == "." else Path(n).stem if Path(n).suffix.lower() in QUADRINHOS else n, "numero": None, "data": t, "trancado": False, "memo": {"pasta": str(p)}} for n, t in zip(caps, datas)]}

    def _arquivo(self, pasta, cap):
        r = self._dentro(pasta if cap == "." else Path(pasta) / cap)
        if not r.exists():
            raise Falha("lugar")
        return r

    def abrir(self, pasta, cap):
        """O capítulo aberto. Os últimos ficam à mão: um PDF demora para abrir, e cada página é um pedido."""
        a = self._arquivo(pasta, cap)
        chave = (str(a), a.stat().st_mtime_ns)
        with self._trava:
            x = self._abertos.pop(chave, None)
            if x:
                self._abertos[chave] = x
                return x
        x = A.abrir(a, self.cache)
        with self._trava:
            self._abertos[chave] = x
            while len(self._abertos) > 3:
                self._abertos.pop(next(iter(self._abertos)))
        return x

    def _paginas(self, d, passa):
        c = d["capitulo"]
        pasta = c["memo"]["pasta"]
        return [{"url": "", "imagem": json.dumps([pasta, c["url"], n], ensure_ascii=False)} for n in self.abrir(pasta, c["url"]).nomes]

    def imagem(self, url, imagem, prazo):
        try:
            pasta, cap, nome = json.loads(imagem)
            x = self.abrir(pasta, cap)
            if not x.nomes:
                raise Falha("arquivo")
            return x.ler(x.nomes.index(nome) if nome is not None else 0)
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, zipfile.BadZipFile):
            raise Falha("arquivo") from None


# ---------------------------------------------------------------- um site lido no navegador, com a extensão da Estante
class Navegador(Propria):
    sabe = frozenset(("endereco",))

    def __init__(self, site):
        """site: as regras dele, como a pessoa configurou na Estante."""
        self.site, self.id, self.nome = site, "site:" + str(site.get("chave")), site.get("nome") or str(site.get("chave")).capitalize()

    def _endereco(self, d, passa):
        dom, c, slug = str(self.site.get("dominio") or ""), d.get("capitulo"), (d.get("obra") or {}).get("url")
        if not re.fullmatch(r"[\w-]+(\.[\w-]+)+", dom):
            raise Falha("site", "sem o endereço do site")
        if c:
            caminho = (c.get("memo") or {}).get("caminho") or (str(self.site.get("modelo_capitulo") or "").replace("{slug}", str(slug)).replace("{n}", f"{c['numero']:g}") if slug and c.get("numero") is not None else "")
        else:
            memo = d["obra"].get("memo")  # o endereço da página, quando a extensão já passou por ela
            caminho = str((memo or {}).get("caminho") or "" if isinstance(memo, dict) else "") or (str(self.site.get("modelo_serie") or "").replace("{slug}", str(slug)) if slug else "")
        if not re.match(r"/(?!/)", caminho):
            raise Falha("site", "sem o endereço da obra")
        return f"https://{dom}" + urllib.parse.quote(caminho, safe="/?&=%#-._~:@!$'()*+,;")

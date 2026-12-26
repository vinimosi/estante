"""Achar obras pelo MangaUpdates: nome, capa, resumo e códigos. Ele não tem capítulos para ler; para isso, a obra é ligada a uma fonte."""
import html
import json
import re
import threading
import time
import urllib.error
import urllib.request
from collections import OrderedDict

from .. import VERSAO
from ..nucleo import internet
from .motor import Falha, tipo_da_imagem
from .proprias import Passa, Ritmo

API, CAPAS = "https://api.mangaupdates.com/v1", "https://cdn.mangaupdates.com/"
TIPOS = {"manga": "Mangá", "manhwa": "Manhwa", "manhua": "Manhua", "doujinshi": "Doujinshi", "novel": "Novel", "artbook": "Artbook"}
VALE, POR_VEZ = 600, 25


def baixar(url, corpo=None, prazo=20):
    """O ponto único de internet daqui. Só o nome do programa vai junto: nada da pessoa."""
    r = urllib.request.Request(url, data=json.dumps(corpo).encode() if corpo is not None else None, headers={"User-Agent": f"Estante/{VERSAO}", **({"Content-Type": "application/json"} if corpo is not None else {})})
    return internet.ler(r, prazo, 15_000_000)


def resumo(t):
    """O resumo vem com HTML, links e listas de onde comprar. Fica só a história."""
    t, linhas = html.unescape(re.sub(r"<br\s*/?>", "\n", t or "", flags=re.I)), []
    for l in re.sub(r"<[^>]+>", "", t).split("\n"):
        if re.match(r"\(?\s*(source|original (novel|webtoon|web ?novel|webcomic)|official\b.*:|links?\b|raws?\b|also (known|available)|notes?\b)", l.strip().strip("*_ "), re.I):
            break
        linhas.append(l.rstrip())
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", "\n".join(linhas))
    t = re.sub(r"https?://\S+|\*\*|__|(?<!\w)[*_](?=\S)|(?<=\S)[*_](?!\w)", "", t)
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def _capa(r):
    u = ((r.get("image") or {}).get("url") or {}) if isinstance(r.get("image"), dict) else {}
    return next((str(x)[len(CAPAS):] for x in (u.get("original"), u.get("thumb")) if str(x or "").startswith(CAPAS)), None)


def _curta(r):
    ano = re.search(r"\d{4}", str(r.get("year") or ""))
    return {"mu_id": int(r["series_id"]), "titulo": html.unescape(str(r.get("title") or "")).strip(), "tipo": TIPOS.get(str(r.get("type") or "").lower(), r.get("type") or None), "ano": int(ano[0]) if ano else None,
            "capa": _capa(r), "nota": r.get("bayesian_rating") or None}


def _situacao(r):
    t = str(r.get("status") or "").lower()
    return "Em hiato" if "hiatus" in t else "Cancelada" if re.search(r"cancel|discontinu", t) else "Completa" if r.get("completed") or "complete" in t else "Em andamento" if t.strip() else None


def _falha(codigo, detalhe=""):
    return Falha(codigo, detalhe, "O MangaUpdates")


class Catalogo:
    def __init__(self, pausa=1.0):
        self._ritmo, self._capas, self._guarda, self._trava = Ritmo(pausa), Ritmo(.1), OrderedDict(), threading.Lock()

    def _pedir(self, url, corpo=None, ritmo=None):
        p = Passa(25)
        try:
            with (ritmo or self._ritmo).vez(p):
                return baixar(url, corpo, p.ver())
        except Falha as f:  # a vez não chegou a tempo
            raise _falha(f.codigo, f.detalhe) from None
        except urllib.error.HTTPError as e:
            raise _falha("limite" if e.code in (429, 503) else "http", str(e.code)) from None
        except OSError as e:
            raise _falha("rede", type(e).__name__) from None

    def _json(self, chave, url, corpo=None):
        with self._trava:
            tem = self._guarda.get(chave)
        if tem and time.time() - tem[0] < VALE:
            return tem[1]
        try:
            r = json.loads(self._pedir(url, corpo))
        except ValueError:
            r = None
        if not isinstance(r, dict):
            raise _falha("site")
        with self._trava:
            self._guarda[chave] = (time.time(), r)
            while len(self._guarda) > 80:
                self._guarda.popitem(last=False)
        return r

    def buscar(self, texto, pagina=1):
        r = self._json(("busca", texto, pagina), f"{API}/series/search", {"search": texto, "page": pagina, "perpage": POR_VEZ})
        try:
            return {"obras": [_curta(x["record"]) for x in r["results"]], "mais": pagina * POR_VEZ < int(r.get("total_hits") or 0)}
        except (KeyError, TypeError, ValueError, AttributeError):
            self._largar(("busca", texto, pagina))
            raise _falha("site") from None

    def obra(self, mu_id):
        r = self._json(("obra", mu_id), f"{API}/series/{int(mu_id)}")
        try:
            lista = lambda k, c: [html.unescape(str(x[c])).strip() for x in r.get(k) or [] if isinstance(x, dict) and x.get(c)]
            gente = lambda papel: ", ".join(dict.fromkeys(html.unescape(str(x["name"])) for x in r.get("authors") or [] if isinstance(x, dict) and x.get("name") and str(x.get("type")).lower() == papel)) or None
            cap = r.get("latest_chapter")
            pagina = str(r.get("url") or "")
            return {**_curta(r), "outros_nomes": lista("associated", "title")[:40], "descricao": resumo(r.get("description"))[:20_000] or None, "generos": lista("genres", "genre")[:40], "autor": gente("author"), "artista": gente("artist"),
                    "situacao": _situacao(r), "traduzida": int(bool(r.get("completed"))), "ultimo": cap if isinstance(cap, (int, float)) and cap > 0 else None, "votos": r.get("rating_votes") or None, "pagina": pagina if pagina.startswith("https://www.mangaupdates.com/") else None}
        except (KeyError, TypeError, ValueError, AttributeError):
            self.esquecer(mu_id)
            raise _falha("site") from None

    def esquecer(self, mu_id):
        self._largar(("obra", mu_id))

    def _largar(self, chave):
        with self._trava:
            self._guarda.pop(chave, None)

    def lancamentos(self):
        """Os lançamentos dos últimos dias, de todas as obras, numa página só."""
        r = self._json(("dias",), f"{API}/releases/days?page=1&include_metadata=true")
        return r["results"] if isinstance(r, dict) and isinstance(r.get("results"), list) else []

    def capa(self, nome):
        if not re.fullmatch(r"image/(thumb/)?[\w.-]+", nome or ""):
            raise _falha("site")
        b = self._pedir(CAPAS + nome, ritmo=self._capas)
        t = tipo_da_imagem(b)
        if not t:
            raise _falha("site")
        return b, t

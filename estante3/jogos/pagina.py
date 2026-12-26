"""Dados de um jogo pela página dele (itch.io, Steam, F95zone ou o site de quem fez) e a versão nova que ela anuncia.
A Estante lê a página uma vez, quando a pessoa pede, como qualquer navegador sem conta. Se a página pedir login, idade ou
verificação, ela para e avisa. A leitura foi portada da Estante 2."""
import html
import json
import re
import threading
import time
import urllib.parse
from html.parser import HTMLParser

from ..leitura import repositorios
from . import acervo as Ac
from . import capas

IMG = re.compile(r"\.(jpe?g|png|webp|gif)(\?|$)", re.I)
RUIM = re.compile(r"(logo|icon|favicon|avatar|emoji|smilie|sprite|spacer|pixel|badge|button|banner_ad|placeholder|default|steam_share|share_image|og-image|blank)", re.I)
BARREIRA = re.compile(r"^(iniciar sess|sign in|log ?in|entrar|login|just a moment|attention required|checking your browser|ddos-guard|age verification|are you (over )?18)", re.I)
PAUSA = 1.5  # entre uma página e outra, ao ver a versão de todos
MAIOR = 4_000_000


def baixar(url, limite=MAIOR):
    """O ponto único de internet daqui: só https e só endereço de fora da rede de casa. Os testes trocam."""
    try:
        return repositorios.buscar(url, limite, cabecalhos={"Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8"})
    except repositorios.NaoDa as e:
        if getattr(e, "codigo", None) in (401, 403, 429, 503):
            raise Ac.NaoDa("Essa página não deixou a Estante ler. Tente outro endereço, como a página de quem fez o jogo.") from e
        raise Ac.NaoDa("Não achei essa página. Confira o endereço." if getattr(e, "codigo", None) in (404, 410) else str(e)) from e


class _Pagina(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta, self.titulo, self._no_titulo, self.imgs, self.links = {}, "", False, [], []

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): v or "" for k, v in attrs}
        if tag == "meta":
            k = (a.get("property") or a.get("name") or a.get("itemprop") or "").lower()
            if k and a.get("content"):
                self.meta.setdefault(k, a["content"].strip())
        elif tag == "title":
            self._no_titulo = True
        elif tag == "img":
            src = a.get("data-src") or a.get("data-url") or a.get("data-lazy-src") or a.get("src") or ""
            if src and not src.startswith("data:"):
                self.imgs.append(src)
        elif tag == "a" and IMG.search(a.get("href", "")):
            self.links.append(a["href"])

    def handle_endtag(self, tag):
        self._no_titulo = self._no_titulo and tag != "title"

    def handle_data(self, d):
        if self._no_titulo:
            self.titulo += d


class _PrimeiroPost(HTMLParser):
    """O texto e as imagens do primeiro post de um tópico de fórum (XenForo)."""
    BLOCO = {"br", "p", "div", "li", "tr", "h1", "h2", "h3", "h4", "blockquote"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ativo = self.fim = False
        self.nivel, self.partes, self.imgs, self.links = 0, [], [], []

    def handle_starttag(self, tag, attrs):
        if self.fim:
            return
        a = {k.lower(): v or "" for k, v in attrs}
        if not self.ativo:
            if tag == "div" and "bbWrapper" in a.get("class", ""):
                self.ativo, self.nivel = True, 1
            return
        self.nivel += tag == "div"
        if tag in self.BLOCO:
            self.partes.append("\n")
        if tag == "img":
            src = a.get("data-src") or a.get("data-url") or a.get("src") or ""
            if src and not src.startswith("data:"):
                self.imgs.append(src)
        elif tag == "a" and IMG.search(a.get("href", "")):
            self.links.append(a["href"])

    def handle_endtag(self, tag):
        if self.ativo and not self.fim and tag == "div":
            self.nivel -= 1
            if self.nivel <= 0:
                self.fim, self.ativo = True, False

    def handle_data(self, d):
        if self.ativo and not self.fim:
            self.partes.append(re.sub(r"\s*\n\s*", " ", d))  # quebras do código da página não contam

    def texto(self):
        linhas = [re.sub(r"[ \t\u00a0]+", " ", x).strip() for x in "".join(self.partes).split("\n")]
        return re.sub(r"\n{3,}", "\n\n", "\n".join(linhas)).strip()


ROTULOS = ["Overview", "Thread Updated", "Updated", "Release Date", "Developer", "Developer/Publisher", "Publisher", "Censored", "Censorship", "Version", "OS", "Platform", "Language",
           "Languages", "Genre", "Genres", "Installation", "Changelog", "Developer Notes", "Download", "Downloads", "Store", "Translations", "Voiced", "Length", "Other Games", "Prequel",
           "Sequel", "Note", "Notes"]
_ROTULO = re.compile(r"(?:^|\n)[ \t]*(" + "|".join(re.escape(r) for r in sorted(ROTULOS, key=len, reverse=True)) + r")[ \t]*:", re.I)
ESTADOS = {"completed": "Completo", "abandoned": "Abandonado", "onhold": "Pausado", "on hold": "Pausado"}
MOTORES = ["Ren'Py", "Unity", "RPGM", "Unreal Engine", "HTML", "Flash", "QSP", "RAGS", "Tads", "Java", "WebGL", "Wolf RPG", "Godot", "ADRIFT", "Others"]


def _post(texto_da_pagina):
    pp = _PrimeiroPost()
    pp.feed(texto_da_pagina)
    pedacos, blocos = _ROTULO.split(pp.texto()), {}
    for rot, val in zip(pedacos[1::2], pedacos[2::2]):
        blocos.setdefault(rot.lower(), val.strip())
    limpo = lambda t: re.sub(r"\n{3,}", "\n\n", "\n".join(x for x in t.split("\n") if not re.match(r"^\s*spoiler\b", x, re.I))).strip()
    dev = limpo(blocos.get("developer", "") or blocos.get("developer/publisher", "")).split("\n")[0]
    ano = re.search(r"(19|20)\d\d", blocos.get("release date", ""))
    return {"descricao": limpo(blocos.get("overview", ""))[:4000], "versao": limpo(blocos.get("version", "")).split("\n")[0].strip(),
            "estudio": re.split(r"\s+[-|–]\s+|\s{2,}|\s+(?:Patreon|Itch\.io|Subscribestar|Steam|Discord|Twitter|Website)\b", dev, flags=re.I)[0].strip(),
            "ano": int(ano.group(0)) if ano else None,
            "generos": [x.strip(" .") for x in re.split(r"[,\n]", limpo(blocos.get("genre", "") or blocos.get("genres", ""))) if 1 < len(x.strip(" .")) < 30][:30],
            "imagens": [u for u in pp.links if "/thumb/" not in u] or pp.imgs}


def _forum(m, texto):
    """Título do tipo "VN - Ren'Py - Nome do Jogo [v0.1] [Quem fez]" e o primeiro post."""
    t = re.sub(r"\s*\|\s*F95zone.*$", "", m["nome"], flags=re.I)
    colchetes = re.findall(r"\[([^\]]+)\]", t)
    nome = re.sub(r"^\s*(?:[A-Za-z'’\. ]{1,14}\s+-\s+)+", "", re.sub(r"\[[^\]]*\]", "", t)).strip(" -")
    prefixos = [x.strip() for x in re.findall(r"([A-Za-z'’\. ]{1,14})\s+-\s+", t.split(nome)[0])] if nome and nome in t else []
    p = _post(texto)
    m["nome"], m["imagem"] = nome or m["nome"], ""  # a imagem de prévia é sempre a do fórum
    if colchetes and not re.match(r"v?\d", colchetes[-1], re.I):
        m["estudio"] = colchetes[-1]
    m["versao"] = next((c for c in colchetes if re.match(r"(v|ver\.?|ep|ch|chapter|episode|season|build|r)?\s*\d", c, re.I) or re.search(r"\b(final|completed?)\b", c, re.I)), "") or p["versao"]
    m["estado"] = next((ESTADOS[x.lower()] for x in prefixos if x.lower() in ESTADOS), "Em desenvolvimento")
    limpo = lambda x: x.lower().replace("'", "").replace("’", "")
    m["motor"] = next((e for x in prefixos for e in MOTORES if limpo(x) == limpo(e)), "")
    if len(p["descricao"]) > len(m["descricao"].rstrip(". …")) - 5:
        m["descricao"] = p["descricao"]
    m.update(estudio=m["estudio"] or p["estudio"], ano=p["ano"], generos=p["generos"])
    if p["imagens"]:
        m["conteudo"] = p["imagens"]
    m["conteudo"].sort(key=lambda u: not ("attachments.f95zone.to" in u and "/thumb/" not in u))


def ler(url):
    """O que a página diz do jogo: {nome, descricao, estudio, ano, generos, versao, estado, motor, imagens, pagina, aviso}."""
    url = (url or "").strip()
    if not url or len(url) > 2000 or re.search(r"\s", url):
        raise Ac.NaoDa("Cole o endereço da página do jogo.")
    url = re.sub(r"^http://", "https://", url if re.match(r"https?://", url, re.I) else "https://" + url, flags=re.I)
    vazio = {"nome": "", "descricao": "", "estudio": "", "ano": None, "generos": [], "versao": "", "estado": "", "motor": "", "imagens": [], "pagina": url, "aviso": ""}
    steam = re.search(r"store\.steampowered\.com/(?:agecheck/)?app/(\d+)", url, re.I)
    if steam:
        try:
            d = capas.steam_dados(steam[1])
        except (OSError, ValueError) as e:
            raise Ac.NaoDa("A Steam não respondeu. Veja a internet e tente de novo.") from e
        if not d.get("nome"):
            raise Ac.NaoDa("A Steam não tem os dados desse jogo.")
        return {**vazio, **{k: d[k] for k in ("nome", "descricao", "estudio", "ano", "generos", "pagina") if d.get(k)},
                "imagens": [x for x in (capas.CDN.format(steam[1], "_2x"), capas.CDN.format(steam[1], ""), d.get("deitada")) if x]}
    bruto = baixar(url)
    if capas.imagem(bruto):  # o endereço já é de uma imagem
        return {**vazio, "imagens": [url], "pagina": ""}
    marca = re.search(rb"charset=[\"']?([\w-]+)", bruto[:4000])
    try:
        texto = bruto.decode(marca[1].decode() if marca else "utf-8", "replace")
    except LookupError:
        texto = bruto.decode("utf-8", "replace")
    p = _Pagina()
    p.feed(texto)
    g, host = lambda *ks: next((html.unescape(p.meta[k]).strip() for k in ks if p.meta.get(k)), ""), (urllib.parse.urlsplit(url).hostname or "").lower()
    aba = re.sub(r"\s+", " ", p.titulo).strip()
    m = {**vazio, "nome": g("og:title", "twitter:title") or aba, "descricao": g("og:description", "description", "twitter:description"), "estudio": g("author", "article:author"),
         "imagem": g("og:image", "og:image:url", "twitter:image", "twitter:image:src"), "conteudo": p.links + p.imgs}
    if BARREIRA.match(m["nome"] or aba) or BARREIRA.match(aba):
        raise Ac.NaoDa("Essa página pediu login ou uma verificação, então a Estante não leu. Tente outro endereço, como a página de quem fez o jogo.")
    if host.endswith(".itch.io"):
        try:
            d = json.loads(baixar(url.split("?")[0].rstrip("/") + "/data.json"))
            m["nome"], m["imagem"] = d.get("title") or m["nome"], d.get("cover_image") or m["imagem"]
            m["estudio"] = ((d.get("authors") or [{}])[0].get("name")) or m["estudio"]
        except (Ac.NaoDa, ValueError, AttributeError, IndexError, TypeError) as e:
            print("[pagina] os dados do itch.io não vieram:", type(e).__name__)
        if not m["estudio"]:
            quem = re.match(r".+? by (.+?)(?: - itch\.io)?$", aba)
            m["estudio"] = quem[1] if quem else host.split(".")[0]
    elif host.removeprefix("www.") == "f95zone.to":
        _forum(m, texto)
    boa = m["imagem"] and not RUIM.search(m["imagem"])
    todas = ([m["imagem"]] if boa else []) + [u for u in m["conteudo"] if not RUIM.search(u)] + ([m["imagem"]] if m["imagem"] and not boa else [])
    todas = [urllib.parse.urljoin(url, u) for u in todas]
    m["imagens"] = list(dict.fromkeys(re.sub(r"^http://", "https://", u) for u in todas if re.match(r"https?://", u) and not u.lower().endswith(".svg")))[:24]
    m["nome"] = re.sub(r"\s*[|\-–]\s*(itch\.io|Game Jolt|Steam|F95zone).*$", "", m["nome"])[:300].strip()
    m["descricao"] = re.sub(r"^\s*overview:?\s*", "", m["descricao"], flags=re.I)[:4000]
    return {k: m[k] for k in vazio}


def _anotar_versao(c, j, m):
    """Na primeira vez, a versão da página é a que a pessoa tem."""
    if not m["versao"]:
        return
    novo = {"versao_nova": m["versao"], "conferido_em": time.time(), **({} if j["versao"] else {"versao": m["versao"]}), **{k: m[k] for k in ("estado", "motor") if m[k]}}
    Ac.mudar(c, j["id"], **novo)
    for k in novo:
        Ac.anotar(c, j["id"], k)


class Paginas:
    def __init__(self, est):
        self.est, self._lidas, self._uma = est, {}, threading.Lock()  # jogo -> o que a página disse

    def olhar(self, jid, url):
        Ac.pegar(self.est.banco.ler(), jid)
        m = self._lidas[jid] = ler(url)
        return {**{k: v for k, v in m.items() if k != "imagens"}, "imagens": len(m["imagens"])}

    def _lida(self, jid):
        m = self._lidas.get(jid)
        if not m:
            raise Ac.NaoDa("Leia a página de novo antes de usar.")
        return m

    def imagem(self, jid, n):
        l = self._lida(jid)["imagens"]
        if not 0 <= n < len(l):
            return None
        try:
            b = baixar(l[n], capas.MAIOR)
        except Ac.NaoDa:
            return None
        return b if capas.imagem(b) else None

    def usar(self, jid, nome, dados, imagem):
        m, bruto = self._lida(jid), None
        if imagem is not None:
            bruto = self.imagem(jid, imagem)
            if not bruto:
                raise Ac.NaoDa("Essa imagem não chegou. Escolha outra, ou use só os dados.")
        with self.est.banco.gravar() as c:
            j = Ac.pegar(c, jid)
            novo = {}
            if nome and m["nome"]:
                novo["nome"] = m["nome"]
            if dados:
                novo |= {k: m[k] for k in ("descricao", "estudio", "ano", "pagina") if m[k]}
                if m["descricao"]:
                    novo["dados_de"] = "voce"  # você escolheu: a busca automática não troca
                _anotar_versao(c, j, m)
                if m["generos"]:
                    Ac.etiquetas(c, jid, "genero", list(dict.fromkeys(m["generos"])))
            if novo:
                Ac.mudar(c, jid, **novo)
                for k in novo:
                    Ac.anotar(c, jid, k)
        if bruto:
            self.est.jogos.capas.guardar(jid, bruto, "voce", sua=True)

    # ------------------------------------------------------------ versões
    def versao(self, jid):
        """Lê a página do jogo de novo. Devolve a versão que ela anuncia."""
        j = Ac.pegar(self.est.banco.ler(), jid)
        if not j["pagina"]:
            raise Ac.NaoDa("Este jogo não tem uma página guardada.")
        m = ler(j["pagina"])
        if not m["versao"]:
            raise Ac.NaoDa("Essa página não diz a versão do jogo.")
        with self.est.banco.gravar() as c:
            _anotar_versao(c, Ac.pegar(c, jid), m)
        return m["versao"]

    def quais(self, c):
        return [r["id"] for r in c.execute(f"SELECT id FROM jogos WHERE {Ac.NA_ESTANTE} AND coalesce(pagina,'')<>'' AND coalesce(versao_nova, versao, '')<>'' ORDER BY ordem")]

    def todas(self):
        """Uma página de cada vez, devagar. Devolve quantas vai olhar."""
        ids = self.quais(self.est.banco.ler())
        if not ids:
            raise Ac.NaoDa("Nenhum jogo tem uma página que diga a versão. Use “Dados de uma página” no jogo.")
        if not self._uma.acquire(blocking=False):
            raise Ac.NaoDa("A Estante já está olhando as páginas.")

        def anda():
            novas = falhas = 0
            try:
                for i, jid in enumerate(ids):
                    if not self.est.banco or self.est.trazendo:
                        return
                    if i:
                        time.sleep(PAUSA)
                    try:
                        antes = Ac.pegar(self.est.banco.ler(), jid)["versao_nova"]
                        novas += self.versao(jid) != antes
                    except Exception as e:
                        falhas += 1
                        print("[pagina] versão:", type(e).__name__, e if isinstance(e, Ac.NaoDa) else "")
                frase = "Nenhuma versão nova." if not novas else "Um jogo tem versão nova." if novas == 1 else f"{novas} jogos têm versão nova."
                self.est.avisos.mandar("recado", texto=frase + (f" {'Uma página não respondeu' if falhas == 1 else f'{falhas} páginas não responderam'}." if falhas else ""))
                self.est.avisos.mandar("mudou")
            finally:
                self._uma.release()
                if self.est.banco:
                    self.est.banco.soltar()
        threading.Thread(target=anda, daemon=True).start()
        return len(ids)

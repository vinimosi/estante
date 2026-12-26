"""Acompanha o painel de mídia leitura por leitura: o que é música, onde ela está e quanto tocou de verdade.

Música, propaganda e vídeo comum chegam iguais no painel. A regra é não adivinhar: no navegador só é música o que dá sinal disso
(canal de artista, disco, nome de clipe). "Artista - Nome" sem outro sinal fica em dúvida até a letra confirmar. O resto é vídeo, e
não entra no histórico nem é procurado na internet. Um programa desconhecido é tratado como navegador. Rádio ao vivo aparece, mas não
entra no histórico. A pessoa pode dizer "é música" ou "não é", e isso vale para o canal, ou para um programa desconhecido inteiro."""
import hashlib
import re

from . import nomes as N

NAVEGADORES = {"msedge": "Edge", "chrome": "Chrome", "firefox": "Firefox", "308046b0af4a39cb": "Firefox", "opera": "Opera", "brave": "Brave", "vivaldi": "Vivaldi",
              "zen": "Zen", "librewolf": "LibreWolf", "waterfox": "Waterfox", "arc": "Arc", "floorp": "Floorp", "thorium": "Thorium", "chromium": "Chromium"}
INTEIROS = {"zen", "arc"}  # nomes curtos demais para procurar no meio de outro
PROGRAMAS = {"spotify": "Spotify", "zunemusic": "Media Player", "music.ui": "Media Player", "foobar": "foobar2000", "vlc": "VLC", "itunes": "iTunes",
             "applemusic": "Apple Music", "deezer": "Deezer", "tidal": "TIDAL", "musicbee": "MusicBee", "aimp": "AIMP", "winamp": "Winamp"}
CONTA = 30         # segundos tocando para entrar no histórico
RETOMA = 15 * 60   # a mesma música, retomada antes disso, continua sendo a mesma vez
FIRME = 1.5        # o nome chega antes da duração e da capa: só depois disso a música está inteira
CURTO, LONGO = 40, 15 * 60
PODCAST = 20 * 60  # no Spotify, daqui para cima só conta se a letra confirmar
_ANUNCIO = re.compile(r"(advertisement|an[uú]ncio|publicidade|patrocinado|sponsored)\b", re.I)
_CLIPE = re.compile(r"\b(official (music |lyric |hd )?(video|audio|visuali[sz]er|mv)|(video)?clipe oficial|v[ií]deo oficial|[aá]udio oficial|lyrics?( video)?|letra|"
                    r"m/?v|visuali[sz]er|music video|feat\.?|ft\.?|remix|ao vivo|live at|acoustic|ac[uú]stico|remaster(ed)?|cover|instrumental)(?!\w)", re.I)
_VIDEO = re.compile(r"\b(tutorial|como (fazer|usar|jogar|instalar)|how to|review|an[aá]lise|trailer|teaser|gameplay|walkthrough|detonado|epis[oó]dio|episode|ep\.? ?\d+|"
                    r"podcast|react(ion|s|ing)?|reagindo|aula|curso|unboxing|not[ií]cias|news|entrevista|interview|vlog|highlights|melhores momentos|explicad[oa]|explained|"
                    r"document[aá]rio|documentary|resumo|cap[ií]tulo|parte \d+|part \d+ of|speedrun|livestream|making of|behind the scenes|bastidores)\b", re.I)
_INTEIRO = re.compile(r"\b(full (album|ep|set|show|concert)|(whole|complete) album|([aá]lbum|disco|show|dvd|ep) completo|(dj|live) set|mix(tape)?|megamix|mixado)\b|\bset\s*(@|\d{4}|$)", re.I)
_RADIO = re.compile(r"\b(r[aá]dio|24/7|24h|lo-?fi|beats to|non-?stop)\b|\bfm\b", re.I)


def chave(s):
    """A mesma da Estante 2, para os dois históricos se reconhecerem."""
    return hashlib.sha1("|".join((s["app"].split("#")[0], s["titulo"], s["artista"])).lower().encode("utf-8", "replace")).hexdigest()[:16]


def navegador(app):
    return any(_tem(n, app.lower()) for n in NAVEGADORES)


def _tem(n, app):
    return n in re.split(r"[^a-z0-9]+", app) if n in INTEIROS else n in app


def conhecido(app):
    return any(_tem(n, app.lower()) for n in (*PROGRAMAS, *NAVEGADORES))


def do_programa(app):
    """Onde fica a resposta da pessoa sobre um programa inteiro. O ":" não existe em nome de canal."""
    return "programa:" + programa(app).lower()


def tocador(app, canais={}):
    """É um programa de música? Um desconhecido só é se a pessoa disser."""
    return not navegador(app) and (conhecido(app) or canais.get(do_programa(app)) is True)


def comprida(s, canais={}):
    """Um disco, um set ou uma mixagem no navegador: não há letra nem disco para procurar pelo nome."""
    return not tocador(s["app"], canais) and not s["album"].strip() and s["duracao"] > LONGO


def precisa(dur):
    """Quantos segundos tocando para entrar no histórico: uma faixa curta conta quando toca quase inteira."""
    return min(CONTA, dur * .8) if dur else CONTA


def programa(app):
    a = app.lower()
    achou = next((nome for t, nome in {**PROGRAMAS, **NAVEGADORES}.items() if _tem(t, a)), None)
    return achou or re.sub(r"\.exe$", "", app.split("!")[-1].split("#")[0], flags=re.I) or "Outro programa"


def canal(s):
    return N.normal(N.limpar_canal(s["artista"]))


def que_e(s, maior=0, canais={}, confirmada=lambda s: None):
    """"musica", "anuncio", "video", "radio" ou "duvida". maior: a maior duração já vista com este mesmo nome."""
    t, a, dur = s["titulo"].strip(), s["artista"].strip(), s["duracao"]
    if _ANUNCIO.match(t):
        return "anuncio"
    spotify, nav, album = "spotify" in s["app"].lower(), not tocador(s["app"], canais), s["album"].strip()
    oficial = re.search(r"-\s*topic$|vevo$", a, re.I)  # YouTube Music e canais de artista
    letra = lambda sem: {True: "musica", False: sem}.get(confirmada(s), "duvida")
    if spotify:
        if not a or a.lower() in ("spotify", "advertisement") or t.lower() == "spotify" or (not album and 0 < dur < 65):
            return "anuncio"
    # a propaganda do YouTube pode vir com o nome do vídeo. Nenhuma sem botão de pular passa de um minuto e meio: música de verdade não fica presa aqui
    if nav and 0 < dur < min(maior * .5, 95) and maior - dur > 20:
        return "anuncio"
    if nav and 0 < dur < CURTO and not album:  # a propaganda também usa o nome do canal do artista: a letra desta duração decide
        return letra("anuncio") if oficial else "anuncio"
    if canal(s) in canais:
        return "musica" if canais[canal(s)] else "video"
    if s.get("tipo") == "video" and not navegador(s["app"]) or s.get("tipo") == "imagem":
        return "video"
    if spotify and dur > PODCAST and not _INTEIRO.search(t):  # um podcast chega igual a uma música
        return "video" if _VIDEO.search(t) else letra("video")
    if not nav:
        return "musica" if a or album or 0 < dur <= LONGO else "video"  # um filme no VLC: longo, sem artista nem disco
    if album or oficial:
        return "musica"
    if _VIDEO.search(t):
        return "video"
    if not dur:
        return "radio" if _RADIO.search(f"{t} {a}") else "video"
    if not a or dur > LONGO:
        return "musica" if a and _INTEIRO.search(t) else "video"
    par = N.separar(N.limpar_titulo(t))
    if _CLIPE.search(t) or par and (N.artista_parecido(par[0], N.limpar_canal(a)) or N.artista_parecido(par[1], N.limpar_canal(a))):
        return "musica"
    if par:
        return letra("video")
    return "video"


class Ouvinte:
    def __init__(self):
        self.apps, self.maior, self.preferida = {}, {}, ""

    def posicao(self, app, agora):
        a = self.apps[app]
        p = a["base"] + (max(0.0, agora - a["base_em"]) * a["ritmo"] if a["toca"] else 0)
        return max(0.0, min(p, a["dur"]) if a["dur"] else p)

    def passo(self, sessoes, agora, canais={}, confirmada=lambda s: None):
        """Uma leitura do painel. Devolve (o que mostrar, vezes que mudaram). Cada vez: a mesma linha do histórico, sempre com o total."""
        vezes, vivos = [], set()
        for s in sessoes:
            if not s["titulo"].strip():
                continue
            app, k = s["app"], chave(s)
            vivos.add(app)
            toca = s["status"] == "tocando" or s["status"] == "mudando" and app in self.apps and self.apps[app]["k"] == k and self.apps[app]["toca"]
            info, a = (s["posicao"], s["atualizado"]), self.apps.get(app)
            if a is None or a["k"] != k:
                velho = a
                if velho:
                    self._fechar(velho, vezes)
                a = self.apps[app] = {"k": k, "info": info, "toca": False, "ouvida": 0.0, "vez": {"em": None, "antes": None, "nova": False}, "salva": 0.0, "olhado": agora, "dur": 0.0, "ultima": 0.0,
                                      "firme": agora, "visto": velho["visto"] if velho else 0.0, "ritmo": 1.0, "base": s["posicao"], "base_em": self._quando(s, agora)}
                if velho and velho["info"] == info:  # o nome trocou e a posição ainda é a da anterior
                    a.update(base=0.0, base_em=agora)
                if toca:
                    a["visto"] = agora
            else:
                aqui = self.posicao(app, agora)
                if a["info"] != info:
                    a.update(info=info, base=s["posicao"], base_em=self._quando(s, agora))
                elif a["toca"] != toca:  # pausou ou voltou sem o programa avisar a posição: vale a que a Estante contou
                    a.update(base=aqui, base_em=agora)
                if toca and not a["toca"]:
                    a["visto"] = agora
            if abs(a["dur"] - s["duracao"]) > 1:
                a["firme"] = agora
            a.update(dur=s["duracao"], ritmo=s.get("ritmo") or 1.0)
            tipo = a["tipo"] = que_e(s, self.maior.get(k, 0), canais, confirmada)
            if tipo != "anuncio" and agora - a["firme"] >= FIRME:
                self.maior[k] = max(self.maior.get(k, 0), s["duracao"])
                if len(self.maior) > 300:
                    self.maior.pop(next(iter(self.maior)))
            passou, era = min(max(0.0, agora - a["olhado"]), 12.0), a["toca"]  # o computador dormindo não conta
            a.update(olhado=agora, toca=toca, s=s)
            onde, falta = self.posicao(app, agora), precisa(a["dur"])
            if tipo in ("musica", "duvida"):
                if toca and onde < 6 and a["ultima"] > max(falta, a["dur"] * .8) and a["ouvida"] >= falta:  # tocou até o fim e começou de novo
                    self._fechar(a, vezes)
                    a.update(ouvida=0.0, vez={"em": None, "antes": None, "nova": True}, salva=0.0)
                elif era:
                    a["ouvida"] += passou
                if toca and a["vez"]["em"] is None:
                    a["vez"]["em"] = agora - a["ouvida"]
                if tipo == "musica" and a["ouvida"] >= falta and (not a["salva"] or a["ouvida"] - a["salva"] >= CONTA or era and not toca):
                    self._fechar(a, vezes)
            a["ultima"] = onde
        for app in [x for x in self.apps if x not in vivos]:
            self._fechar(self.apps.pop(app), vezes)
        if self.preferida not in self.apps:
            self.preferida = ""
        return self.escolher(agora, canais), vezes

    @staticmethod
    def _quando(s, agora):
        return s["atualizado"] if 0 <= agora - s["atualizado"] < 6 * 3600 else agora

    @staticmethod
    def _fechar(a, vezes):
        """Manda para o histórico o que esta vez já tocou."""
        if a.get("tipo") == "musica" and a["ouvida"] >= precisa(a["dur"]) and a["ouvida"] - a["salva"] >= 1:
            s = a["s"]
            vezes.append({"chave": a["k"], "vez": a["vez"], "titulo": s["titulo"].strip(), "artista": s["artista"].strip(), "album": s["album"].strip(),
                          "fonte": programa(s["app"]), "duracao": round(a["dur"]), "ouvida": round(a["ouvida"], 1)})
            a["salva"] = a["ouvida"]

    def guardar(self):
        vezes = []
        for a in self.apps.values():
            self._fechar(a, vezes)
        return vezes

    def escolher(self, agora, canais={}):
        """A que a pessoa escolheu; senão a que toca (música antes de vídeo); senão a música pausada que tocou por último."""
        v = [(app, a) for app, a in self.apps.items() if a["s"]["status"] != "fechado"]
        if self.preferida:
            app = self.preferida
        else:
            ordem = lambda x: (x[1]["tipo"] in ("musica", "anuncio", "radio"), x[1]["s"]["atual"], x[1]["visto"])
            tocando = [x for x in v if x[1]["toca"]]
            pausadas = [x for x in v if x[1]["tipo"] == "musica"]
            if not (tocando or pausadas):
                return None
            app = max(tocando, key=ordem)[0] if tocando else max(pausadas, key=lambda x: x[1]["visto"])[0]
        a = self.apps[app]
        s = a["s"]
        t, ar = N.mostrar(s["titulo"], s["artista"], navegador(app))
        return {"app": app, "chave": a["k"], "tipo": a["tipo"], "fonte": programa(app), "titulo": t, "artista": ar, "album": s["album"].strip(), "tocando": a["toca"],
                "posicao": round(self.posicao(app, agora), 2), "duracao": round(a["dur"], 2), "ritmo": a["ritmo"], "botoes": s["botoes"], "firme": agora - a["firme"] >= FIRME,
                "escolhida": bool(self.preferida), "programa": None if conhecido(app) else tocador(app, canais),  # None: a Estante conhece
                "fontes": [{"app": x, "fonte": programa(x), "titulo": N.mostrar(b["s"]["titulo"], b["s"]["artista"], navegador(x))[0]} for x, b in v] if len(v) > 1 else []}

"""Nomes de música: limpar o que o YouTube põe em volta, separar artista e música, comparar e reconhecer a versão."""
import re
import unicodedata
from functools import lru_cache

_LIXO = (r"official|oficial|video|vídeo|videoclipe|clipe|clip|lyrics?|letra|legendad[oa]|tradução|traducao|"
         r"audio|áudio|visuali[sz]er|hd|hq|4k|8k|1080p|720p|mv|m/v|remaster(ed)?|explicit|explícito|"
         r"color coded|full song|music video|performance video|dance video")
_PARENTESES = re.compile(r"\s*[\(\[\{【]([^\)\]\}】]*)[\)\]\}】]")
_RX_LIXO = re.compile(r"\b(" + _LIXO + r")\b", re.I)
_FEAT = re.compile(r"\s*[\(\[]?\s*\b(feat\.?|ft\.?|featuring|participação)\s[^\)\]]*[\)\]]?", re.I)
_DEPOIS_DO_TRACO = re.compile(r"\s+[-–—]\s+((\d{4}\s+)?remaster(ed)?(\s+\d{4})?|radio edit|single version|album version|mono|stereo|bonus track)\s*$", re.I)
_SEPARA = re.compile(r"\s+[-–—~]\s+|\s+[-–—]|[-–—]\s+")
VERSOES = {"ao vivo": r"ao vivo|live|en vivo|unplugged", "acústica": r"ac[uú]stic[oa]|acoustic", "remix": r"remix|mix|bootleg|mashup", "demo": r"demo",
           "outra velocidade": r"sped up|slowed|nightcore|speed up", "karaokê": r"karaok[eê]|instrumental", "cover": r"cover"}


@lru_cache(20000)
def normal(s):
    """Sem maiúsculas, acentos e sinais. Vale para qualquer escrita: na Estante 2, nomes em japonês ou coreano viravam um texto vazio."""
    s = unicodedata.normalize("NFKD", (s or "").lower())
    s = unicodedata.normalize("NFC", "".join(c for c in s if unicodedata.combining(c) in (0, 8, 9)))  # 8 e 9 fazem parte da letra (が, हिन्दी)
    return re.sub(r"[^\w]+|_", " ", s.replace("&", " and ")).strip()


def limpar_titulo(t):
    """'Artista - Música (Official Video) [4K]' -> 'Artista - Música'. O que não é enfeite do vídeo, como '(Live At Wembley)', fica."""
    t = (t or "").strip()
    t = _PARENTESES.sub(lambda m: "" if _RX_LIXO.search(m[1]) and not versao(m[1]) else m[0], t)
    t = re.split(r"\s+[|│]\s+|\s+//\s+", t)[0]
    t = re.sub(r"(\s+#\S+)+\s*$", "", t)
    t = re.sub(r"\s+(official|oficial)\s+(music\s+)?(video|vídeo|audio|áudio|clipe)\s*$", "", t, flags=re.I)
    t = _DEPOIS_DO_TRACO.sub("", t)
    t = re.sub(r'^["“”\']+|["“”\']+$', "", t.strip())
    return re.sub(r"\s{2,}", " ", t).strip(" -–—")


def limpar_canal(a):
    a = re.sub(r"\s*-\s*topic$", "", (a or "").strip(), flags=re.I)  # canais automáticos do YouTube: "Artista - Topic"
    a = re.sub(r"\s*vevo$", "", a, flags=re.I)
    return re.sub(r"\s+(official|oficial|tv|channel|canal)$", "", a, flags=re.I).strip()


def sem_feat(t):
    return re.sub(r"\s{2,}", " ", _FEAT.sub("", t or "")).strip()


def separar(t):
    """'Artista - Música' -> ('Artista', 'Música'); None quando não tem o traço."""
    p = _SEPARA.split(t or "", maxsplit=1)
    if len(p) == 2 and p[0].strip() and p[1].strip():
        return p[0].strip(), p[1].strip().strip('"“”')
    return None


def versao(t):
    """As marcas de versão no nome ('Ao Vivo', 'Remix'). Só fora do nome principal: entre parênteses ou depois de um traço."""
    t = t or ""
    partes = [m[1] for m in _PARENTESES.finditer(t)] + _SEPARA.split(t)[1:] if re.search(r"[\(\[\{【]|\s[-–—]", t) else [t] if len(t.split()) <= 2 else []
    return frozenset(v for v, rx in VERSOES.items() if any(re.search(rf"\b({rx})\b", p, re.I) for p in partes))


def _base(t):
    return normal(_PARENTESES.sub("", sem_feat(t or "")).split(" - ")[0]) or normal(t)


def _dentro(a, b):
    """Um nome inteiro dentro do outro. Escritas sem espaço entre as palavras comparam pedaço a pedaço."""
    return f" {a} " in f" {b} " or (not a.isascii() and len(a) > 1 and a in b)


def parecido(a, b):
    a, b = _base(a), _base(b)
    if not a or not b:
        return False
    if a == b or _dentro(a, b) or _dentro(b, a):
        return True
    pa, pb = set(a.split()), set(b.split())
    return len(pa & pb) / max(len(pa), len(pb)) >= .6


def nomes_do_artista(a):
    return [x.strip() for x in re.split(r"\s*,\s*|\s+(?:and|&|feat\.?|ft\.?|featuring|x|e|com|with|vs\.?)\s+", a or "", flags=re.I) if x.strip()]


def artista_parecido(a, b):
    na, nb = normal(a), normal(b)
    if not na or not nb:
        return False
    if na == nb or _dentro(na, nb) or _dentro(nb, na) or na.replace(" ", "") == nb.replace(" ", ""):
        return True
    return bool({normal(x) for x in nomes_do_artista(a)} & {normal(x) for x in nomes_do_artista(b)} - {""})


@lru_cache(20000)
def mostrar(titulo, artista, navegador):
    """(música, artista) para a tela. No navegador, o título costuma trazer os dois e o "artista" é o canal."""
    if not navegador:
        return (titulo or "").strip(), (artista or "").strip()
    t, a = limpar_titulo(titulo) or (titulo or "").strip(), limpar_canal(artista)
    s = separar(t)
    if not s or versao(s[1]) and len(s[1].split()) <= 3 and not artista_parecido(s[0], a):  # "Música - Ao Vivo"
        return t, a
    if artista_parecido(s[1], a) and not artista_parecido(s[0], a):  # "Música - Artista"
        return s
    return s[1], s[0]


def candidatos(titulo, artista, album, navegador):
    """Jeitos de procurar a mesma música, do mais provável ao mais fiel: (música, artista, álbum)."""
    m, a = mostrar(titulo, artista, navegador)
    limpo = limpar_titulo(m) or m
    todos = [(limpo, a, album), (m, a, album), (sem_feat(limpo), a, ""), (limpar_titulo(titulo), limpar_canal(artista), "")]
    vistos, out = set(), []
    for mus, art, alb in todos:
        k = (normal(mus), normal(art))
        if mus and art and k not in vistos:
            vistos.add(k)
            out.append((mus, art, alb or ""))
    return out

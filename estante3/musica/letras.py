"""Letras do LRCLIB, escolhidas pela gravação: nome, artista, versão (ao vivo, remix...) e duração.

Uma letra com tempo só é acompanhada se a duração bate; a de outra gravação aparece inteira, sem tempo, a não ser que a pessoa escolha ela."""
import re
import urllib.parse

from . import nomes as N
from .rede import Lugar

LRCLIB = Lugar("O LRCLIB", .8)
PERTO = 3  # segundos de diferença entre duas durações da mesma gravação


def ler_lrc(txt):
    """'[01:02.50] linha' -> [[62.5, 'linha'], ...], em ordem. Um verso com dois tempos entra duas vezes."""
    txt, out = txt or "", []
    m = re.search(r"\[offset:\s*([+-]?\d+)\s*\]", txt, re.I)
    antes = int(m[1]) / 1000 if m else 0  # positivo: a letra aparece mais cedo
    for linha in txt.splitlines():
        tempos = re.findall(r"\[(\d+):(\d{1,2}(?:[.:]\d{1,3})?)\]", linha)
        texto = re.sub(r"\[[^\]]*\]|<\d+:\d{1,2}(?:[.:]\d{1,3})?>", "", linha).strip()
        out += [[round(max(0.0, int(a) * 60 + float(b.replace(":", ".")) - antes), 2), texto] for a, b in tempos]
    return sorted(out, key=lambda x: x[0])


def _texto(r):
    return (r.get("plainLyrics") or "\n".join(t for _, t in ler_lrc(r.get("syncedLyrics")))).strip()


def _serve(r):
    """Letras com uma ou duas linhas (como "teste") não contam."""
    return isinstance(r, dict) and bool(r.get("instrumental") or len([x for x in _texto(r).splitlines() if x.strip()]) >= 4)


def _perto(r, dur):
    return bool(dur) and abs((r.get("duration") or 0) - dur) <= PERTO


def pronta(r, dur, escolhida=False):
    """O que fica guardado de um registro do LRCLIB."""
    base = {"id": r.get("id"), "de": {"nome": r.get("trackName") or r.get("name") or "", "artista": r.get("artistName") or "", "album": r.get("albumName") or "", "duracao": r.get("duration")}}
    if r.get("instrumental"):
        return {"estado": "instrumental", **base}
    linhas = ler_lrc(r.get("syncedLyrics"))
    outra = bool(linhas and dur and not _perto(r, dur))
    return {"estado": "achou", "linhas": linhas if linhas and (escolhida or not outra) else None, "texto": _texto(r), "outra_gravacao": outra and not escolhida, "escolhida": escolhida, **base}


def _busca(**q):
    r = LRCLIB.pedir("https://lrclib.net/api/search?" + urllib.parse.urlencode(q))
    return [x for x in r if _serve(x)] if isinstance(r, list) else []


def procurar(titulo, artista, album, dur, navegador):
    """A letra desta gravação, ou {"estado": "nao_achou"}. SemRede se o serviço não respondeu."""
    dur = dur if 1 <= dur <= 3600 else 0
    cands, quer = N.candidatos(titulo, artista, album, navegador), N.versao(titulo)
    if not cands:
        return {"estado": "nao_achou"}
    for mus, art, alb in cands[:2]:
        q = {"track_name": mus, "artist_name": art, **({"album_name": alb} if alb else {}), **({"duration": round(dur)} if dur else {})}
        r = LRCLIB.pedir("https://lrclib.net/api/get?" + urllib.parse.urlencode(q))
        if _serve(r) and (r.get("syncedLyrics") or r.get("instrumental")) and (dur or N.versao(r.get("trackName")) == quer):
            return pronta(r, dur)
    mus, art, _ = cands[-1] if len(cands) > 2 else cands[0]
    vistos = {}
    for q in ({"track_name": mus, "artist_name": art}, {"q": f"{art} {mus}"}):
        for r in _busca(**q):
            if N.parecido(r.get("trackName") or r.get("name"), mus) and N.artista_parecido(r.get("artistName"), art):
                vistos[r.get("id")] = r
        if any(_perto(r, dur) and r.get("syncedLyrics") for r in vistos.values()):
            break
    if not vistos:
        return {"estado": "nao_achou"}
    # a mesma gravação primeiro: duração, depois a versão escrita no nome, depois ter o tempo de cada verso
    return pronta(max(vistos.values(), key=lambda r: (_perto(r, dur) and not r.get("instrumental"), N.versao(r.get("trackName")) == quer, not r.get("instrumental"),
                                                      bool(r.get("syncedLyrics")), len(_texto(r)))), dur)


def opcoes(texto, dur):
    """Para a pessoa escolher outra letra: o que o LRCLIB tem com estas palavras, as de duração parecida primeiro."""
    l = _busca(q=texto)
    return sorted(l, key=lambda r: (abs((r.get("duration") or 0) - dur) > PERTO, not r.get("syncedLyrics"), abs((r.get("duration") or 0) - dur)))[:12]

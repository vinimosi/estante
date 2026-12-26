"""O número de um capítulo, tirado do nome que a fonte dá. Na dúvida, nenhum: capítulo sem número nunca é juntado com outro."""
import re
from typing import NamedTuple


class Numero(NamedTuple):
    temporada: int | None  # só da segunda em diante: a primeira é igual a não dizer
    volume: float | None
    numero: float | None


N = r"(\d+(?:[.,]\d+)?)"
CAP = re.compile(rf"(?:\b(?:chapters?|chap|chapitre|cap[ií]tulos?|cap|ch|episodes?|epis[oó]dios?|ep|глава)|第|#)[\s.:_#-]*{N}(?:([a-e])\b)?|\b[sS]\d+\s*[eE]{N}|{N}\s*(?:화|話|话|章|回)", re.I)
VOL = re.compile(rf"\b(?:volume|vol|v|tomo|tome|том)[\s.:_-]*{N}", re.I)
TEMP = re.compile(r"\b(?:season|temporada|saison|сезон|s)[\s.:_-]*(\d+)(?=\b|[eE]\d)|\b(\d+)[ªa]\s*temporada", re.I)
EXTRA = re.compile(r"\b(extras?|especial|special|side ?story|omake|bonus|b[oô]nus|ep[ií]logo|epilogue|pr[oó]logo|prologue|aviso|notice|hiatus)\b", re.I)


def _n(t):
    return float(t.replace(",", "."))


def reconhecer(nome, numero=None, volume=None, titulo=""):
    """numero e volume são os que a fonte declara, quando declara."""
    nome = str(nome or "")
    limpo = re.sub(re.escape(titulo), " ", nome, flags=re.I) if titulo else nome
    t, v, c = TEMP.search(limpo), VOL.search(limpo), CAP.search(limpo)
    temp = int(t[1] or t[2]) if t else 1
    try:
        vol = float(volume) if volume not in (None, "") else _n(v[1]) if v else None
    except (TypeError, ValueError):
        vol = None
    try:
        num = float(numero) if numero not in (None, "") else None
    except (TypeError, ValueError):
        num = None
    if num is not None and not 0 <= num < 100_000:
        num = None
    if num is None and c:
        num = _n(c[1] or c[3] or c[4])
        if c[2]:  # 12a, 12b: partes do mesmo capítulo
            num = round(num + (ord(c[2].lower()) - 96) / 10, 3)
    if num is None and not EXTRA.search(limpo):
        soltos = re.findall(rf"(?<![\w.,]){N}(?![\w])", TEMP.sub(" ", VOL.sub(" ", limpo)))
        if len(soltos) == 1:
            num = _n(soltos[0])
    return Numero(temp if temp > 1 else None, vol, num if num is None or num < 100_000 else None)

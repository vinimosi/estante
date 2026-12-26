"""Achar jogos em pastas: qual pasta é de um jogo, qual é o executável, que versão é e a qual coleção pertence.
Só lê. As regras são as da Estante 2, que já foram acertadas com pastas de verdade."""
import gzip
import json
import os
import re
from pathlib import Path



def norm_path(p):
    return os.path.normcase(os.path.normpath(p)) if p else ""


def read_itch_receipt(folder):
    """Jogos instalados pelo app do itch.io guardam os dados do jogo na pasta .itch."""
    base = Path(folder) / ".itch"
    try:
        if (base / "receipt.json.gz").exists():
            with gzip.open(base / "receipt.json.gz", "rt", encoding="utf-8") as f:
                d = json.load(f)
        elif (base / "receipt.json").exists():
            d = json.loads((base / "receipt.json").read_text("utf-8"))
        else:
            return None
        g = d.get("game") or {}
        if not g.get("title"):
            return None
        user = g.get("user") or {}
        return {
            "title": g["title"],
            "description": g.get("shortText") or "",
            "developer": user.get("displayName") or user.get("username") or "",
            "url": g.get("url") or "",
            "image": g.get("coverUrl") or g.get("stillCoverUrl") or "",
        }
    except Exception as e:
        print(f"[itch] não consegui ler os dados em {folder}: {e}")
        return None

SKIP_EXE = re.compile(
    r"(unins|setup|install|redist|vcredist|vc_redist|dxsetup|directx|dxwebsetup|crash|report|"
    r"updater|(?<!dis)patch|dotnet|prereq|ue4prereq|helper|cleanup|touchup|activation|register|"
    r"benchmark|uploader|notification|errorhandler|cefsharp|subprocess|quicksfv|7z|unrar)",
    re.I,
)

SKIP_DIR = re.compile(r"(^\.itch$|redist|directx|_commonredist|__installer|support|prereq|dotnet|vcredist|tools|extras|bonus)", re.I)


def _clean(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


# palavras de programas de apoio que também aparecem em nome de jogo. Instaladores ("setup", "install") não entram aqui
_TALVEZ = re.compile(r"crash|report|(?<!dis)patch|helper|cleanup|activation|register|benchmark|notification")
_NO_FIM = re.compile(r"(patch|helper|cleanup|activation|register|benchmark|notification)(er)?\d*$")
_APOIO = re.compile(r"client|handler|sender|service|launcher|tool|game|unity|error|bug|x?64|x?86|32|er$")


def pula_exe(arquivo, titulo):
    """Este programa é de apoio (instalador, aviso de erro...)? O que tem o nome do jogo não é: CrashBandicoot.exe em "Crash Bandicoot"."""
    if not SKIP_EXE.search(arquivo):
        return False
    s, t = _clean(Path(arquivo).stem), _clean(nice_name(titulo or ""))
    if SKIP_EXE.search(_TALVEZ.sub("-", s)) or _NO_FIM.search(s) or len(_APOIO.sub("", _TALVEZ.sub("", s))) < 3:
        return True
    return not (s == t or min(len(s), len(t)) >= 6 and (t.startswith(s) or s.startswith(t)))


_PASTA_APOIO = re.compile(r"(^\.itch$|redist|directx|_commonredist|__installer|prereq|dotnet|vcredist)", re.I)
_SO_APOIO = {"support", "tools", "tool", "extras", "extra", "bonus", "content", "files", "file", "stuff", "and", "e", "de", "the", "game", "dev", "mod", "modding"}


def pula_pasta(nome):
    """Uma pasta de apoio, e não de um jogo? "Tools" e "Bonus Content" são; "Tools Up!" não é."""
    return bool(_PASTA_APOIO.search(nome) or SKIP_DIR.search(nome) and set(re.findall(r"[a-zà-ÿ0-9]+", nome.lower())) <= _SO_APOIO)


def nice_name(folder_name):
    n = re.sub(r"\s*[\[\(].*?[\]\)]\s*", " ", folder_name)  # tira [GOG], (v1.2) etc.
    # tira a versão e o que vem depois: "Jogo-0.01-pc" -> "Jogo", "Saga 21.0.0 wip" -> "Saga" ("Half-Life 2" fica)
    n = re.sub(r"[\s_\-]+(?:(?:v|ver|ep|ch|episode|chapter|build)\.?\s*\d+(?:[._]\d+)*|\d+(?:\.\d+)+)[a-z]?(?:[\s_\-].*)?$", "", n, flags=re.I)
    n = re.sub(r"[\s_\-]+(pc|win|win64|windows|linux|mac|market|final|repack)$", "", n, flags=re.I)
    n = re.sub(r"[_\.]+", " ", n)
    return re.sub(r"\s+", " ", n).strip() or folder_name


def iter_exes(folder, max_depth=3, limit=400, titulo=None):
    """titulo: o nome do jogo, quando a pasta é uma de dentro dele."""
    found, titulo = [], titulo or pasta_do_titulo(folder).name
    base_depth = str(folder).rstrip(os.sep).count(os.sep)
    for root, dirs, files in os.walk(folder):
        depth = root.rstrip(os.sep).count(os.sep) - base_depth
        dirs[:] = [d for d in dirs if not SKIP_DIR.search(d)] if depth < max_depth else []
        for f in files:
            if f.lower().endswith(".exe") and not pula_exe(f, titulo):
                p = Path(root) / f
                try:
                    size = p.stat().st_size
                except OSError:
                    size = 0
                found.append((p, depth, size))
                if len(found) >= limit:
                    return found
    return found


def rank_exes(folder_name, exes):
    target = _clean(folder_name)

    def score(item):
        p, depth, size = item
        stem = _clean(p.stem)
        if stem and stem == target:
            match = 3
        elif stem and target and (stem in target or target in stem):
            match = 2
        elif stem[:4] and stem[:4] == target[:4]:
            match = 1
        else:
            match = 0
        return (-match, depth, -size)

    return [str(p) for p, _, _ in sorted(exes, key=score)]

PASTA_INTERNA = re.compile(r"^(bin|binaries|x64|x86|win64|win32|windows|game|data|engine|lib|libs|www|resources|content|"
                           r"system|runtime|renpy|jre|java|mono|monobleedingedge|plugins|nwjs|locales|swiftshader|.+_data)$", re.I)

PROFUNDIDADE_CATEGORIAS = 5  # quantas pastas de categoria dentro de categoria a busca desce (RPG\Ação\...)


def _exes_na_raiz(pasta):
    try:
        titulo = pasta_do_titulo(pasta).name
        return [p for p in Path(pasta).iterdir() if p.suffix.lower() == ".exe" and p.is_file() and not pula_exe(p.name, titulo)]
    except OSError:
        return []


def _subpastas(pasta):
    try:
        return sorted([p for p in Path(pasta).iterdir() if p.is_dir() and not pula_pasta(p.name)], key=lambda p: p.name.lower())
    except OSError:
        return []

PALAVRAS_VERSAO = r"(pc|win|windows|win64|win32|x64|x86|linux|mac|osx|android|market|final|public|release|beta|alpha|ea|early ?access|demo|patreon|steam|itch|gog|elite|premium|compressed|repack)"

EXE_GENERICOS = {"game.exe", "launcher.exe", "nw.exe", "start.exe", "play.exe", "run.exe", "main.exe", "app.exe", "client.exe", "unitycrashhandler64.exe"}


_NUMERO = re.compile(r"(?<![a-z])(v|ver|version|ep|episode|ch|chapter|season|s|build|b|r)?[ ._-]*\d+([._]\d+)*[a-z]?(?![a-z])")
_ANTES_DE_VERSAO = re.compile(r"(\d|(?<![a-z])(" + PALAVRAS_VERSAO[1:-1] + r"|pre|rc|hotfix|update|upd|patch|vers[aã]o|versi[oó]n|atualiza[cç][aã]o))[ ._-]*$")


def _da_continuacao(m):
    """O número faz parte do nome ("Hades 2", "Left 4 Dead", "FIFA 24")? Versão tem ponto, letra, zero na frente ou uma palavra antes ("v2", "beta 3")."""
    return not m[1] and not m[2] and re.fullmatch(r"[ ._-]*([1-9]\d{0,3})d?", m[0]) and not _ANTES_DE_VERSAO.search(m.string[:m.start()])


def chave_pasta(nome, continuacao=True):
    """Nome da pasta sem versão: "College-0.02-pc" e "College-0.01-pc" dão a mesma chave. "Hades" e "Hades 2" são jogos diferentes.
    continuacao=False é a regra da Estante 2, que tirava todos os números."""
    n = (nome or "").lower()
    n = re.sub(r"[\[\(].*?[\]\)]", " ", n)
    n = _NUMERO.sub(lambda m: m[0] if continuacao and _da_continuacao(m) else " ", n)
    n = re.sub(r"(?<![a-z])" + PALAVRAS_VERSAO + r"(?![a-z])", " ", n)
    return re.sub(r"[^a-z0-9]", "", n)


def so_versao(nome):
    """Pasta que é só a versão de um jogo: "versão 0.5", "v1.2", "0.13.0", "Build 12"."""
    n = re.sub(r"(?<![a-z])(vers[aã]o|version|versi[oó]n|update|atualiza[cç][aã]o|release|patch|full)(?![a-z])", " ", (nome or "").lower())
    return bool(re.search(r"\d", nome or "")) and not chave_pasta(n, False)


def pasta_do_titulo(pasta):
    """A pasta que dá nome ao jogo: a do próprio jogo, ou a de cima quando a pasta é só a versão (Outro Jogo\\versão 0.5)."""
    p = Path(pasta)
    return p.parent if so_versao(p.name) else p


def chave_do_jogo(pasta):
    """Chave para reconhecer versões novas do mesmo jogo, mesmo quando as versões ficam em subpastas."""
    return chave_pasta(pasta_do_titulo(pasta).name)


def ignorada(pasta, ignorados):
    """A pessoa mandou não mostrar este jogo? As chaves que vieram da Estante 2 não tinham o número da continuação."""
    nome = pasta_do_titulo(pasta).name
    return bool({chave_pasta(nome), chave_pasta(nome, False)} & set(ignorados))


def numero_versao(pasta):
    """Os números do nome da pasta, para comparar versões: "Jogo-0.10-pc" (0, 10) é mais nova que "Jogo-0.9-pc" (0, 9)."""
    return tuple(int(x) for x in re.findall(r"\d+", Path(pasta).name))


def achar_pastas_de_jogo(raiz, de_onde=1):
    """Desce pelas pastas de categoria (RPG, Visual Novel\\Romance...) até achar as pastas dos jogos.
    Uma pasta é de um jogo quando tem um executável nela mesma, ou só dentro das pastas do próprio jogo (bin\\x64).
    Devolve (pasta do jogo, categorias até ela). Dentro de uma pasta de jogo a busca para."""
    out = []

    def eh_jogo(pasta, subs):
        if _exes_na_raiz(pasta):
            return True
        internas = [s for s in subs if PASTA_INTERNA.match(s.name)]
        return bool(internas) and any(iter_exes(s, max_depth=3, limit=1, titulo=pasta_do_titulo(pasta).name) for s in internas) \
            and not any(_exes_na_raiz(s) for s in subs if s not in internas)

    def visitar(pasta, cats, prof):
        subs = _subpastas(pasta)
        if eh_jogo(pasta, subs):
            out.append((pasta, cats))
            return
        if prof >= PROFUNDIDADE_CATEGORIAS:
            return
        for s in subs:
            visitar(s, cats + [pasta.name], prof + 1)

    for s in _subpastas(raiz):
        visitar(s, [], de_onde)
    return out


def scan_folder(folder, pastas_loja=()):
    """Os jogos de uma pasta acompanhada. pastas_loja: as pastas dos jogos de loja, que não entram duas vezes."""
    root = Path(folder)
    if not root.is_dir():
        raise ValueError("Essa pasta não existe.")
    pastas_loja = [norm_path(p) for p in pastas_loja if p]

    def de_loja(caminho):
        c = norm_path(caminho)
        if os.sep + "steamapps" + os.sep in c + os.sep:  # tudo dentro da Steam é da Steam (inclusive ferramentas dela)
            return True
        return any(c == p or c.startswith(p + os.sep) or p.startswith(c + os.sep) for p in pastas_loja)

    out = []

    def add(name_src, exes, folder=None, cats=()):
        if not exes:
            return
        ranked = rank_exes(name_src, exes)
        meta = read_itch_receipt(folder) if folder else None
        loja = bool(folder) and de_loja(folder)
        out.append({
            "pasta": str(folder) if folder else "",
            "meta": meta,
            "name": meta["title"] if meta else nice_name(name_src),
            "exe": ranked[0],
            "alternatives": ranked[:15],
            "de_loja": loja,
            "colecao": "/".join(cats),  # as pastas de categoria até o jogo (RPG/Ação)
        })

    # exes soltos direto na pasta escolhida (caso ela já seja a pasta de um jogo)
    direct = [(p, 0, p.stat().st_size) for p in _exes_na_raiz(root)]
    achados = achar_pastas_de_jogo(root)
    if direct:  # a pasta escolhida já é um jogo: as pastas internas dele (lib, game, bin...) não são outros jogos
        achados = [(p, cats) for p, cats in achados if not PASTA_INTERNA.match(cats[0] if cats else p.name)]
    if direct and not achados:
        add(root.name, direct + iter_exes(root), root)
        return out
    if direct:
        add(root.name, direct)
    for pasta, cats in achados:
        titulo = pasta_do_titulo(pasta)
        if titulo != pasta:  # Outro Jogo\versão 0.5: o nome e a coleção vêm da pasta de cima
            cats = cats[:-1]
        try:
            add(titulo.name, iter_exes(pasta), pasta, cats)
        except PermissionError:
            continue
    # o mesmo jogo em várias versões lado a lado (versão 0.5 e versão 0.6): fica só a mais nova
    melhor = {}
    for c in out:
        k = chave_do_jogo(c["pasta"]) if c["pasta"] else ""
        if len(k) >= 3 and (k not in melhor or numero_versao(c["pasta"]) > numero_versao(melhor[k]["pasta"])):
            melhor[k] = c
    for c in out:
        k = chave_do_jogo(c["pasta"]) if c["pasta"] else ""
        if len(k) >= 3 and melhor[k] is not c:
            c["antiga"] = True  # versão mais antiga de um jogo que também está numa pasta mais nova
    return out


def nomes_para_busca(nome):
    """O nome como veio e, se forem diferentes, arrumado para a busca da Steam: palavras grudadas separadas
    ("SeekingClosure" -> "Seeking Closure", que a busca da Steam não acha junto) e sem a versão no fim
    ("Selara-Update9" -> "Selara", "TheBeginning0 95" -> "The Beginning"). "Portal 2" fica como está."""
    n = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", nome or "")
    n = re.sub(r"\s+", " ", re.sub(r"[_\-]+", " ", n)).strip()
    sem = re.sub(r"\s*(?:\b(?:update|upd|v|ver|version|ep|episode|ch|chapter|build)\s*\d+(?:[. ]\d+)*|(?<=[a-z])\d+(?:[. ]\d+)+"
                 r"|\s\d+(?:\.\d+)+)$", "", n, flags=re.I).strip()
    out = []
    for x in (nome or "", n, sem):
        if len(_clean(x)) >= 2 and x not in out:
            out.append(x)
    return out


def dentro(caminho, pastas):
    c = norm_path(caminho)
    return any(c.startswith(norm_path(p).rstrip(os.sep) + os.sep) for p in pastas)


def colecao_da_pasta(pasta, raizes):
    """As pastas de categoria entre a pasta acompanhada e o jogo: D:\\Jogos\\RPG\\Ação\\Nome -> "RPG/Ação"."""
    titulo = pasta_do_titulo(pasta)
    for r in sorted(raizes, key=lambda x: -len(norm_path(x))):
        if dentro(str(titulo), [r]):
            partes = Path(os.path.relpath(str(titulo.parent), r)).parts
            return "/".join(p for p in partes if p not in (".", ""))
    return None


def unidade_ausente(caminho):
    """O disco do caminho não está ligado (um HD externo, por exemplo)."""
    ancora = Path(caminho).anchor if caminho else ""
    return bool(ancora) and not os.path.exists(ancora)

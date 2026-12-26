"""
Impulse: cliente nativo de trainers gerenciado e atualizado automaticamente pela Estante 3.

Fica guardado dentro da pasta de dados da Estante (%APPDATA%\\Estante 3\\impulse\\Impulse.exe), sem mexer nos
arquivos das lojas nem dos jogos. A Estante verifica lançamentos oficiais do GitHub (tweak-for-me/impulse),
confere a impressão digital SHA-256 do arquivo antes de instalar e mantém o Impulse sempre atualizado.

Para saber quais jogos da estante têm trainer, usa a lista pública catalog.json (somente leitura, sem conta
nem senha). Para abrir um jogo com trainer, passa --launch (jogos de loja) ou --game (jogos de pasta) direto
para o Impulse.exe.
"""
import gzip
import hashlib
import io
import json
import os
import re
import shlex
import subprocess
import threading
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import psutil

from ..nucleo import internet
from ..nucleo.lugares import trocar

REPOSITORIO = "tweak-for-me/impulse"
RELEASES_URL = f"https://api.github.com/repos/{REPOSITORIO}/releases/latest"
RELEASES_WEB = f"https://github.com/{REPOSITORIO}/releases/latest"
CATALOGO_URL = "https://storage-cdn.wemod.com/catalog.json"
UM_DIA = 24 * 3600
MEIO_DIA = 12 * 3600
MAIOR_ZIP = 128 << 20
MAIOR_CATALOGO = 40 << 20
# loja da Estante -> como o catálogo e o Impulse chamam a mesma loja
PREFIXO = {"steam": "steam", "epic": "epic", "gog": "gog", "ea": "origin", "ubisoft": "uplay", "xbox": "uwp"}
SEM_LOJA = ("standalone", "itch", "gog")
EXE_GENERICOS = {
    "game.exe", "launcher.exe", "nw.exe", "start.exe", "play.exe", "run.exe", "main.exe", "app.exe",
    "client.exe", "setup.exe", "unins000.exe", "unitycrashhandler64.exe", "unitycrashhandler32.exe",
}

CTX = {}  # preenchido por iniciar(): DATA (pasta de dados), get_cfg e abrir_link
_lock = threading.Lock()
_lock_app = threading.Lock()
_indice = None        # lista de trainers já indexada
_por_pasta = {}       # pasta do jogo -> (versão da lista, trainer achado pelo executável ou None)
_ativo = (0.0, False)
estado = {"baixando": False, "atualizando": False, "erro": "", "versao": "", "verificado": None}


def iniciar(ctx):
    global _indice
    CTX.update(ctx)
    _indice = None
    _por_pasta.clear()
    esquecer_ativo()
    meta = _ler_meta()
    estado.update(baixando=False, atualizando=False, erro="", versao=meta.get("versao") or "", verificado=meta.get("verificado"))


def _pasta_dados():
    return Path(CTX["DATA"]) if CTX.get("DATA") else None


def _arq():
    return _pasta_dados() / "wand.json"


def _pasta_app():
    d = _pasta_dados()
    return (d / "impulse") if d else None


def _arq_meta():
    p = _pasta_app()
    return (p / "estado.json") if p else None


def _ler_meta():
    arq = _arq_meta()
    if not arq or not arq.exists():
        return {}
    try:
        d = json.loads(arq.read_text("utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _gravar_meta(meta):
    arq = _arq_meta()
    if not arq:
        return
    arq.parent.mkdir(parents=True, exist_ok=True)
    tmp = arq.with_suffix(".tmp")
    tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=1), "utf-8")
    trocar(tmp, arq)


def tupla(v):
    m = re.match(r"[vV]?(\d+)\.?(\d*)\.?(\d*)(.*)", str(v or ""))
    return (*(int(x or 0) for x in m.groups()[:3]), 0 if m[4] else 1) if m else (0, 0, 0, 0)


# ---------------------------------------------------------------- onde o Impulse está

def pasta():
    """Pasta onde Impulse.exe está instalado (nativo na pasta de dados da Estante)."""
    p = _pasta_app()
    if p and (p / "Impulse.exe").is_file():
        return str(p)
    return ""


def exe():
    p = pasta()
    return os.path.join(p, "Impulse.exe") if p else ""


def versao():
    return _ler_meta().get("versao") or estado.get("versao") or ""


def ligado(cfg):
    return (cfg.get("wand") or {}).get("ligado", True)


def ativo():
    """Impulse instalado e ligado nas Configurações."""
    global _ativo
    quando, sim = _ativo
    if time.time() - quando > 5:
        sim = bool(pasta()) and ligado(CTX["get_cfg"]())
        _ativo = (time.time(), sim)
    return sim


def esquecer_ativo():
    global _ativo
    _ativo = (0.0, False)


def _rodando(caminho=None):
    alvo = str(caminho or exe() or "").lower()
    if not alvo:
        return False
    try:
        for p in psutil.process_iter(["exe"]):
            ex = p.info.get("exe")
            if ex and ex.lower() == alvo:
                return True
    except (OSError, psutil.Error):
        pass
    return False


# ---------------------------------------------------------------- baixar e manter sempre atualizado

def _normalizar_pasta(caminho):
    """Mesmo formato de model::normalize_folder do Impulse (barras invertidas, sem barra no fim, minúsculas)."""
    return str(caminho or "").replace("/", "\\").rstrip("\\").lower()


def game_id(f):
    """Identificador usado pelo Impulse em --launch para jogos de loja (store:<loja>:<id>@<pasta>)."""
    loja = f.get("loja") or ""
    lid = str(f.get("loja_id") or "").strip()
    p = _normalizar_pasta(f.get("pasta_jogo") or f.get("pasta") or "")
    if loja in PREFIXO and lid and p:
        return f"store:{PREFIXO[loja]}:{lid.lower()}@{p}"
    return ""


def comando_jogo(f, t=None):
    """Linha de comando para abrir o jogo pelo Impulse.exe."""
    imp = exe()
    if not imp:
        raise OSError("O Impulse ainda não está instalado.")
    gid = game_id(f or {})
    if gid:
        return [imp, "--launch", gid]
    jogo_exe = (f or {}).get("exe") or ""
    if jogo_exe and os.path.isfile(jogo_exe):
        args_txt = str((f or {}).get("args") or (f or {}).get("argumentos") or "").strip()
        extra = shlex.split(args_txt, posix=False) if args_txt else []
        return [imp, "--game", jogo_exe, *extra]
    return [imp]


def abrir_app():
    """Abre (ou traz para a frente) a janela principal do Impulse."""
    imp = exe()
    if not imp:
        raise OSError("O Impulse ainda está sendo baixado. Tente de novo em alguns segundos.")
    return abrir([imp])


def abrir_jogo(f, t=None):
    """Abre um jogo específico pelo Impulse (com trainer)."""
    return abrir(comando_jogo(f, t))


def abrir(alvo):
    """Abre o Impulse com a linha de comando informada (ou a janela principal)."""
    if isinstance(alvo, dict):
        return abrir_jogo(alvo)
    if isinstance(alvo, (list, tuple)) and alvo:
        cmd = [str(x) for x in alvo]
        return subprocess.Popen(cmd, cwd=str(Path(cmd[0]).parent))
    imp = exe()
    if not imp:
        raise OSError("O Impulse ainda está sendo baixado. Tente de novo em alguns segundos.")
    return subprocess.Popen([imp], cwd=str(Path(imp).parent))


def link_jogar(t):
    return f"impulse://play/{t['titleId']}/{t['gameId']}"


def link_pagina(t):
    return f"impulse://title/{t['titleId']}/{t['gameId']}"


def _aplicar_pendente():
    """Se havia uma atualização baixada esperando o Impulse fechar, aplica agora."""
    p = _pasta_app()
    if not p:
        return False
    novo = p / "Impulse.exe.new"
    alvo = p / "Impulse.exe"
    if not novo.is_file() or _rodando(alvo):
        return False
    trocar(novo, alvo)
    meta = _ler_meta()
    if meta.get("pendente_versao"):
        meta["versao"] = meta.pop("pendente_versao")
        meta["sha256"] = meta.pop("pendente_sha256", meta.get("sha256") or "")
        _gravar_meta(meta)
        estado["versao"] = meta["versao"]
    esquecer_ativo()
    return True


def _escolher_ativo(release):
    """Escolhe Impulse.zip (preferido) ou Impulse.exe com URL segura e SHA-256 quando informado."""
    ativos = release.get("assets") or []
    for nome, e_zip in (("Impulse.zip", True), ("Impulse.exe", False)):
        for a in ativos:
            if a.get("name") != nome:
                continue
            url = str(a.get("browser_download_url") or "")
            if not url.startswith(("https://", "http://127.0.0.1:", "http://localhost:")):
                continue
            dig = str(a.get("digest") or "")
            sha = dig.removeprefix("sha256:").lower() if dig.startswith("sha256:") else ""
            if sha and not re.fullmatch(r"[0-9a-f]{64}", sha):
                continue
            return url, sha, e_zip
    return "", "", False


def _extrair_exe(dados, e_zip):
    if not e_zip:
        return dados
    with zipfile.ZipFile(io.BytesIO(dados)) as z:
        alvo = next((n for n in z.namelist() if Path(n).name.lower() == "impulse.exe" and ".." not in Path(n).parts), None)
        if not alvo:
            raise ValueError("o arquivo do Impulse não contém Impulse.exe")
        info_z = z.getinfo(alvo)
        if info_z.file_size > MAIOR_ZIP:
            raise ValueError("Impulse.exe grande demais")
        return z.read(alvo)


def _buscar_lancamento():
    """Consulta a versão mais recente pela API do GitHub; se a API estiver com limite (403/429),
    usa o redirecionamento oficial de /releases/latest (sem limite de API)."""
    req = urllib.request.Request(RELEASES_URL, headers={"User-Agent": "Estante/3", "Accept": "application/vnd.github+json"})
    try:
        bruto = internet.ler(req, 30, 2 << 20)
        rel = json.loads(bruto.decode("utf-8"))
        tag = str(rel.get("tag_name") or "").lstrip("vV")
        url, sha, e_zip = _escolher_ativo(rel)
        return tag, url, sha, e_zip
    except urllib.error.HTTPError as e:
        if e.code not in (403, 429):
            raise
    req_web = urllib.request.Request(RELEASES_WEB, headers={"User-Agent": "Estante/3"})
    with internet.caiu(), urllib.request.urlopen(req_web, timeout=30) as r:
        final = r.geturl()
    m = re.search(r"/releases/tag/(v?[^/?#]+)", final)
    if not m:
        raise ValueError("não consegui identificar a versão mais recente do Impulse")
    tag_bruta = m.group(1)
    base = final.split("/releases/tag/")[0]
    return tag_bruta.lstrip("vV"), f"{base}/releases/download/{tag_bruta}/Impulse.zip", "", True


def garantir(forcar=False):
    """Baixa o Impulse na primeira vez e mantém sempre na versão oficial mais recente do GitHub.
    Devolve um dicionário com o resultado: {"ok", "atualizou", "adiado", "versao", "erro"}."""
    p = _pasta_app()
    if not p:
        return {"ok": False, "atualizou": False, "adiado": False, "versao": "", "erro": "Pasta de dados não pronta."}
    _aplicar_pendente()
    meta = _ler_meta()
    tem = (p / "Impulse.exe").is_file()
    v_atual = meta.get("versao") or ""
    if not forcar and tem and meta.get("verificado") and time.time() - meta["verificado"] < MEIO_DIA:
        estado["versao"] = v_atual
        estado["verificado"] = meta["verificado"]
        return {"ok": True, "atualizou": False, "adiado": False, "versao": v_atual, "erro": ""}
    if not _lock_app.acquire(blocking=False):
        with _lock_app:
            return {"ok": not estado["erro"], "atualizou": False, "adiado": False, "versao": versao(), "erro": estado["erro"]}
    estado.update(atualizando=True, erro="")
    try:
        tag, url, sha, e_zip = _buscar_lancamento()
        if not tag or not url:
            raise ValueError("lançamento do Impulse sem arquivo válido")
        agora = time.time()
        if tem and v_atual and tupla(tag) <= tupla(v_atual):
            meta["verificado"] = agora
            _gravar_meta(meta)
            estado.update(versao=v_atual, verificado=agora)
            return {"ok": True, "atualizou": False, "adiado": False, "versao": v_atual, "erro": ""}

        req_dl = urllib.request.Request(url, headers={"User-Agent": "Estante/3", "Accept": "application/octet-stream"})
        corpo = internet.ler(req_dl, 120, MAIOR_ZIP)
        if len(corpo) > MAIOR_ZIP:
            raise ValueError("arquivo do Impulse grande demais")
        calculado = hashlib.sha256(corpo).hexdigest()
        if sha and calculado != sha:
            raise ValueError("impressão digital SHA-256 do Impulse não confere")
        exe_bytes = _extrair_exe(corpo, e_zip)

        p.mkdir(parents=True, exist_ok=True)
        destino = p / "Impulse.exe"
        staged = p / "Impulse.exe.new"
        staged.write_bytes(exe_bytes)
        if _rodando(destino):
            meta.update(verificado=agora, pendente_versao=tag, pendente_sha256=calculado)
            _gravar_meta(meta)
            estado.update(versao=v_atual, verificado=agora)
            return {"ok": True, "atualizou": False, "adiado": True, "versao": v_atual or tag, "erro": ""}

        trocar(staged, destino)
        meta.update(versao=tag, verificado=agora, sha256=calculado)
        meta.pop("pendente_versao", None)
        meta.pop("pendente_sha256", None)
        _gravar_meta(meta)
        estado.update(versao=tag, verificado=agora)
        esquecer_ativo()
        return {"ok": True, "atualizou": True, "adiado": False, "versao": tag, "erro": ""}
    except Exception as e:
        print("[impulse] não consegui baixar/atualizar o Impulse:", e)
        estado["erro"] = "Não consegui baixar ou atualizar o Impulse agora. Confira a internet e tente de novo."
        return {"ok": False, "atualizou": False, "adiado": False, "versao": v_atual, "erro": estado["erro"]}
    finally:
        estado["atualizando"] = False
        _lock_app.release()


# ---------------------------------------------------------------- lista de jogos com trainer

def indexar(cat):
    """Da lista completa (uns 5 MB), guarda só os jogos que têm trainer, por loja e por executável."""
    titulos = cat.get("titles") or {}
    por_id, por_exe = {}, {}
    for g in (cat.get("games") or {}).values():
        tr = g.get("trainer")
        if not tr or not g.get("titleId"):
            continue
        item = {
            "titleId": str(g["titleId"]), "gameId": str(g["id"]), "loja": g.get("platformId") or "",
            "nome": (titulos.get(g["titleId"]) or {}).get("name", ""), "cheats": tr.get("cheatCount") or 0,
        }
        for c in g.get("correlationIds") or []:
            por_id.setdefault(c.lower(), item)
        vp = (g.get("versionPath") or "").replace("/", "\\").strip("\\").lower()
        if vp.endswith(".exe") and Path(vp).name not in EXE_GENERICOS:
            por_exe.setdefault(vp, []).append(item)
    return {"por_id": por_id, "por_exe": por_exe}


def _carregar():
    global _indice
    if _indice is None:
        try:
            _indice = json.loads(_arq().read_text("utf-8")) if _arq().exists() else {}
        except (OSError, ValueError) as e:
            print("[impulse] não consegui ler a lista de trainers:", e)
            _indice = {}
    return _indice


def info():
    d = _carregar()
    return {
        "baixado": d.get("baixado"),
        "jogos": len({(x["titleId"], x["gameId"]) for x in (d.get("por_id") or {}).values()}),
        "versao": versao(),
        "instalado": bool(pasta()),
    }


def baixar(forcar=False):
    """Baixa a lista pública de trainers, no máximo uma vez por dia (ou agora, com forcar)."""
    global _indice
    d = _carregar()
    if not forcar and d.get("baixado") and time.time() - d["baixado"] < UM_DIA:
        return True
    if not _lock.acquire(blocking=False):
        with _lock:
            return not estado["erro"]
    estado.update(baixando=True, erro="")
    try:
        h = {"User-Agent": "Estante", "Accept": "application/json", "Accept-Encoding": "gzip"}
        if d.get("etag") and d.get("por_id"):
            h["If-None-Match"] = d["etag"]
        req = urllib.request.Request(CATALOGO_URL, headers=h)
        try:
            with internet.caiu(), urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read(MAIOR_CATALOGO + 1)
                if len(raw) > MAIOR_CATALOGO:
                    raise ValueError("catálogo grande demais")
                internet.conferir(r)
                if r.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                novo = indexar(json.loads(raw.decode("utf-8")))
                novo["etag"] = r.headers.get("ETag") or ""
        except urllib.error.HTTPError as e:
            if e.code != 304:
                raise
            novo = dict(d)
        novo["baixado"] = time.time()
        tmp = _arq().with_suffix(".tmp")
        tmp.write_text(json.dumps(novo, ensure_ascii=False), "utf-8")
        trocar(tmp, _arq())
        _indice = novo
        return True
    except Exception as e:
        print("[impulse] não consegui baixar a lista de trainers:", e)
        estado["erro"] = "Não consegui baixar a lista de trainers do Impulse agora. Confira a internet e tente de novo."
        return False
    finally:
        estado["baixando"] = False
        _lock.release()


# ---------------------------------------------------------------- qual jogo da estante tem trainer

def _pasta_de(f):
    if f.get("pasta_jogo"):
        return f["pasta_jogo"]
    return str(Path(f["exe"]).parent) if f.get("exe") else ""


def _exes(pasta_jogo, fundo=5, limite=20000):
    raiz = Path(pasta_jogo)
    n = 0
    for atual, dirs, arqs in os.walk(raiz):
        rel = Path(atual).relative_to(raiz)
        if len(rel.parts) >= fundo:
            dirs[:] = []
        n += len(arqs) + len(dirs)
        if n > limite:
            break
        for a in arqs:
            if a.lower().endswith(".exe"):
                yield str(rel / a).lower()


def _pelo_exe(pasta_jogo, lojas_ok):
    d = _carregar()
    por_exe = d.get("por_exe") or {}
    if not por_exe or not pasta_jogo or not os.path.isdir(pasta_jogo):
        return None
    for rel in _exes(pasta_jogo):
        for item in por_exe.get(rel, []):
            if item["loja"] in lojas_ok:
                return item
    return None


def trainer(g):
    """O trainer disponível no Impulse para este jogo, ou None."""
    if not ativo():
        return None
    d = _carregar()
    por_id = d.get("por_id") or {}
    for f in [g] + list(g.get("outras_fontes") or []):
        loja = f.get("loja") or ""
        if loja in PREFIXO and f.get("loja_id"):
            item = por_id.get(f"{PREFIXO[loja]}:{f['loja_id']}".lower())
            if item:
                return item
    for f in [g] + list(g.get("outras_fontes") or []):
        if (f.get("loja") or "") == "battlenet":
            continue
        cache = _por_pasta.get(_pasta_de(f))
        if cache and cache[0] == d.get("baixado") and cache[1]:
            return cache[1]
    return None


def preencher(jogos):
    """Em segundo plano: olha a pasta dos jogos que não foram achados pelo número da loja."""
    d = _carregar()
    if not d.get("por_exe"):
        return
    for g in jogos:
        for f in [g] + list(g.get("outras_fontes") or []):
            loja = f.get("loja") or ""
            if loja == "battlenet" or (loja in PREFIXO and f.get("loja_id")
                                       and (d.get("por_id") or {}).get(f"{PREFIXO[loja]}:{f['loja_id']}".lower())):
                continue
            p = _pasta_de(f)
            if not p or (_por_pasta.get(p) or (None,))[0] == d.get("baixado"):
                continue
            try:
                achado = _pelo_exe(p, (PREFIXO[loja],) if loja in PREFIXO else SEM_LOJA)
            except OSError as e:
                print(f"[impulse] não consegui olhar a pasta {p}: {e}")
                achado = None
            _por_pasta[p] = (d.get("baixado"), achado)


def vigiar_passo(jogos):
    """Chamado periodicamente pela Estante: garante e atualiza o Impulse, baixa o catálogo e olha jogos novos."""
    if os.environ.get("ESTANTE3_SO_LOCAL"):
        return
    if not ligado(CTX["get_cfg"]()):
        return
    garantir()
    if ativo() and baixar():
        preencher(jogos)

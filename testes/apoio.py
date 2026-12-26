"""Usado por todos os testes: uma Estante 2 de mentira, numa pasta temporária. Nada aqui lê os dados de verdade nem a internet."""
import hashlib
import json
import os
import shutil
import socket
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image

RAIZ = Path(tempfile.gettempdir()) / "estante3-testes" / f"{Path(sys.argv[0]).stem}-{os.getpid()}"
shutil.rmtree(RAIZ, ignore_errors=True)
RAIZ.mkdir(parents=True)
os.environ["ESTANTE3_DATA"], os.environ["ESTANTE3_ANTIGA"] = str(RAIZ / "nova"), str(RAIZ / "antiga")
os.environ["ESTANTE3_SO_LOCAL"] = "1"  # o programa aberto pelos testes não lê as lojas deste PC nem sai para a internet
PROGRAMA = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROGRAMA))
sys.dont_write_bytecode = True
_real, PARA_FORA = socket.getaddrinfo, []


def _so_aqui(host, *a, **k):
    if (host.decode() if isinstance(host, bytes) else host) not in (None, "", "127.0.0.1", "localhost", "::1"):
        PARA_FORA.append(host)
        raise socket.gaierror("os testes não usam a internet")
    return _real(host, *a, **k)


socket.getaddrinfo = _so_aqui

from estante3.musica import painel as _painel  # noqa: E402

# o que está tocando de verdade neste PC não é da conta dos testes: quem testa a música põe o seu próprio painel
_painel.ler, _painel.comando, _painel.motivo = lambda *_: [], lambda *_: False, lambda: ""
_ok = 0


def check(cond, msg):
    global _ok
    if not cond:
        print("FALHOU:", msg, flush=True)
        os._exit(1)
    _ok += 1
    print("  ok -", msg)


def fim():
    check(not PARA_FORA, "nada tentou sair para a internet")
    print(f"\nTudo certo: {_ok} verificações.")


def ler_ja(p, seg=5):
    """Os bytes de um arquivo que o programa aberto pode estar gravando neste instante."""
    ate = time.time() + seg
    while True:
        try:
            return p.read_bytes()
        except FileNotFoundError:
            return b""  # um arquivo de passagem, que já saiu
        except PermissionError:
            if time.time() > ate:
                raise
            time.sleep(.05)


def esperar(cond, seg=15):
    ate = time.time() + seg
    while time.time() < ate:
        if cond():
            return True
        time.sleep(0.1)
    return False


def porta_livre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def foto(pasta):
    """Tudo o que há numa pasta: nome, conteúdo e hora. Serve para provar que nada mudou nela."""
    return {p.relative_to(pasta).as_posix(): (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns) if p.is_file() else "pasta"
            for p in Path(pasta).rglob("*")}


T0 = 1_790_000_000.5
CHAVE = "chave-de-mentira-123456"


def dados(series=60):
    jogo = lambda i, nome, **k: {
        "id": f"j{i:03}", "name": nome, "exe": rf"C:\Jogos\{nome}\jogo.exe", "args": "", "workdir": "", "tags": [], "favorite": False, "hidden": False, "playtime": 0,
        "last_played": None, "added": T0 + i, "cover": None, "year": None, "description": "", "developer": "", "url": "", "version": "", "latest_version": "", "status": "",
        "engine": "", "genres": [], "update_checked": None, "pasta_jogo": "", "loja": "", "loja_id": "", "abrir": "", "outras_fontes": [], "pelo_wand": False, "sessoes": [],
        "situacao": "", "nota": "", "fora_desde": None, **k}
    serie = lambda i, nome, **k: {
        "id": f"s{i:03}", "name": nome, "titulos_alt": [], "cover": None, "capa_manual": False, "description": "", "genres": [], "status": "", "tipo": "", "autor": "", "year": None,
        "site": "", "slug": "", "outros": [], "capitulos": {}, "ultimo_lido": None, "caminho_lido": "", "proximo": "", "ultima_leitura": None, "ultimo_disponivel": None,
        "novo_desde": None, "verificado_em": None, "anilist_id": None, "mu_id": None, "por_site": {}, "primeiro": {}, "lendo": None, "lista_anilist": "", "tags": [],
        "favorite": False, "hidden": False, "added": T0 + i, **k}
    jogos = [
        jogo(1, "ValeEncantado-0.5-pc", cover="j001.jpg", playtime=5400, last_played=T0, sessoes=[[1789990000, 3600], [1790000000, 1800]], tags=["RPG/Ação", "Curtos"],
             genres=["RPG"], situacao="jogando", nota="Parei na ponte.\nLevar a chave — não esquecer 🎮", year=2024, developer="Estúdio Ção", colecao_pasta="RPG"),
        jogo(2, "Loja <b>Teste</b> & Cia", loja="steam", loja_id="000440", abrir="steam://rungameid/440", exe=None,
             outras_fontes=[{"loja": "gog", "loja_id": "7", "abrir": "", "exe": "x", "args": "", "workdir": "", "pasta_jogo": ""}]),
        jogo(3, "Fora do lugar", fora_desde=T0, playtime=61.5, last_played=T0 - 9e6),
        jogo(4, "Escondido", hidden=True),
        jogo(5, "Esquisito", year="2020?", playtime=0, sessoes=[[1, 2, 3]], campo_do_futuro={"a": [1, None, {"b": "ç"}]}, tags=["ok", 5], version="\ud800 solto")]
    ser = [
        serie(1, "Torre de Papel", titulos_alt=["Paper Tower", "종이탑", "Paper Tower"], cover="s001.png", ultimo_lido=73.0, ultima_leitura=T0, ultimo_disponivel=75.5, novo_desde=T0,
              lista_anilist="Lendo", tipo="Manhwa", genres=["Ação", "Drama"], temas=["Torre"], site="comix", slug="torre", mu_id=99, nota_mu=7.9, votos_mu=12,
              por_site={"comix": {"slug": "torre", "serie": "/title/torre", "caps": {"73": "/a/73", "74": "/a/74", "75.5": "/a/75.5", "especial": "/a/x"}, "ultimo": 75.5, "visto": T0},
                        "asura": {"slug": "torre-2", "serie": "", "caps": {}, "ultimo": None, "visto": None}},
              lendo={"n": 74.0, "caminho": "/a/74", "site": "comix", "t": T0, "pct": 0.41, "pagina": 9, "total": 22}, description="Um garoto sobe.",
              al={"em": T0, "nota": 80, "tags": ["Torre"], "recs": [{"anilist_id": 5, "nome": "Outra"}]}, mu_sinc={"lista": "Lendo", "cap": 73.0}, primeiro={"74": {"site": "comix", "t": T0}},
              baixados={"1": {"nome": "Cap 1", "paginas": 3, "t": T0}, "2": {"nome": "Cap 2", "paginas": 3, "t": T0}}),
        serie(2, "Do computador", local={"pasta": r"D:\HQ\x", "caps": [{"n": 1, "nome": "a", "arq": "a.cbz"}], "paginas": {"1": 4}}, ultimo_lido=0.0, por_site={"local": {"slug": "", "serie": "", "caps": {"1": "a"}, "ultimo": 1, "visto": None}}),
        serie(3, "Torta", por_site={"comix": {"slug": 5, "caps": {"1": "/x"}, "extra": True}}, lendo={"n": None, "x": 1}, anilist_id="12"),
        serie(4, "Escondida", hidden=True, ultimo_lido=5)]
    listas = ["Lendo", "Quero ler", "Terminado", ""]
    ser += [serie(i, f"Série {i}", lista_anilist=listas[i % 4], ultimo_lido=float(i % 30) or None, ultimo_disponivel=float(i % 30 + i % 3), tipo="Mangá") for i in range(5, series + 1)]
    lib = {"versao": 3, "games": jogos, "guardados": [jogo(9, "Desinstalado", loja="epic", loja_id="abc", playtime=100)], "nova_chave": [1]}
    lei = {"versao": 1, "series": ser, "guardadas": [serie(99999, "Pasta que saiu", ultimo_lido=3.0)],
           "leituras": [{"s": "s001", "c": 72.0, "t": T0 - 90000, "site": "comix"}, {"s": "s001", "c": 73.0, "t": T0, "site": "comix"}, {"s": "sumiu", "c": 1, "t": T0}, {"s": "s002", "c": 1, "t": T0, "x": "extra"}, "lixo"],
           "novidades": [{"s": "s001", "c": 75.5, "t": T0, "site": ""}, {"s": "s005", "c": 6.0, "t": T0}]}
    cfg = {"sgdb_key": CHAVE, "pastas": ["D:\\Jogos"], "leitura": {"sites": [{"chave": "comix"}], "preferido": ""}, "musica": {"genius_key": CHAVE + "-2"}, "boas_vindas": "feito", "vazio": None}
    mus = [{"t": 1790000100, "k": "a|b", "titulo": "Canção", "artista": "Alguém", "fonte": "Spotify.exe", "dur": 200}, {"t": 1790000500, "k": "a|b", "titulo": "Canção", "artista": "Alguém", "fonte": "Spotify.exe", "dur": 200}]
    return lib, lei, cfg, mus


def montar_antiga(pasta=None, **k):
    pasta = Path(pasta or os.environ["ESTANTE3_ANTIGA"])
    shutil.rmtree(pasta, ignore_errors=True)
    for d in ("covers", "letras", "baixados/s001", "copias"):
        (pasta / d).mkdir(parents=True)
    for nome, x in zip(("library", "leitura", "config", "musicas"), dados(**k)):
        (pasta / f"{nome}.json").write_text(json.dumps(x, ensure_ascii=nome == "library", indent=1), "utf-8")
    Image.new("RGB", (300, 450), (200, 40, 30)).save(pasta / "covers" / "j001.jpg")
    Image.new("RGB", (210, 300), (20, 90, 200)).save(pasta / "covers" / "s001.png")
    (pasta / "covers" / "sem-uso.jpg").write_bytes(b"nao sou imagem")
    (pasta / "letras" / "abc.json").write_text(json.dumps({"titulo": "Canção", "linhas": [[1.5, "la"]]}), "utf-8")
    (pasta / "baixados" / "s001" / "1.cbz").write_bytes(b"PK")
    (pasta / "mangaupdates.acesso").write_bytes(b"segredo-do-mu")
    (pasta / "wand.json").write_text("{}")
    return pasta

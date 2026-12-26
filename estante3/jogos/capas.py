"""Capa e dados dos jogos. Um caminho só, em ordem, e cada passo só preenche o que está vazio:

1. a capa que a Steam já guardou neste PC; 2. a página pública do jogo na Steam (pelo número, ou pelo nome quando ele bate certinho);
3. a imagem da própria loja (Epic, GOG, itch.io); 4. o SteamGridDB, com a chave de quem tiver; 5. a imagem que veio com o jogo.
Sem nenhuma, a tela escreve o nome na capa.

Um pedido por vez aos sites, com pausa entre eles. O que você escolheu à mão nunca é trocado. A capa trocada continua no disco e pode voltar."""
import hashlib
import html
import io
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from pathlib import Path

from ..nucleo import conversao, internet, segredos
from ..nucleo.lugares import trocar
from . import acervo as Ac
from . import lojas
from . import pastas as P

PAUSA = 1.2
MAIOR = 15_000_000
TIPOS = ((b"\xff\xd8\xff", ".jpg"), (b"\x89PNG\r\n\x1a\n", ".png"), (b"GIF8", ".gif"))
CDN = "https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{}/library_600x900{}.jpg"
AGENTE = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Estante/3.0"
DE_NOVO = 30 * 86400  # um jogo que não foi achado é procurado de novo depois disto
ESPERAS = (3600, 86400)  # um site não respondeu direito: tenta de novo em uma hora, e depois uma vez por dia
PASSA = (403, 408, 425, 429)  # erros 4xx que podem passar. Os outros (404, chave errada) são uma resposta: não tem
DAQUI = ("capa da Steam neste PC", "imagem do jogo")  # arquivos do computador: não têm a ver com a internet


def baixar(url, limite=MAIOR, **cabecalhos):
    """Um endereço da internet, só http e https. Separado para os testes trocarem."""
    if urllib.parse.urlparse(url).scheme not in ("http", "https"):
        raise ValueError("endereço que não é da internet")
    b = internet.ler(urllib.request.Request(url, headers={"User-Agent": AGENTE, "Accept": "*/*", **cabecalhos}), 25, limite)
    if len(b) > limite:
        raise ValueError("resposta grande demais")
    return b


def imagem(bruto):
    """A extensão, se é uma imagem que abre. O que não é imagem (ou é um SVG) não entra."""
    from PIL import Image
    ext = next((e for m, e in TIPOS if bruto.startswith(m)), ".webp" if bruto[:4] == b"RIFF" and bruto[8:12] == b"WEBP" else None)
    if not ext or len(bruto) > MAIOR:
        return None
    try:
        with Image.open(io.BytesIO(bruto)) as im:
            if im.width * im.height > 60_000_000 or im.width < 60 or im.height < 60:
                return None
            im.verify()
    except Exception:
        return None
    return ext


def por_no_disco(pasta, ident, bruto):
    """Grava a capa de uma obra e devolve a linha dela na tabela "capas"; None se não é uma imagem que serve."""
    ext = imagem(bruto)
    if not ext:
        return None
    resumo = hashlib.sha256(bruto).hexdigest()
    nome = f"{ident}-{resumo[:12]}{ext}"
    pasta.mkdir(parents=True, exist_ok=True)
    arq = pasta / nome
    if not arq.exists():
        tmp = arq.with_name(f"{nome}.{threading.get_ident()}.tmp")
        tmp.write_bytes(bruto)
        trocar(tmp, arq)
    return (nome, len(bruto), resumo, *conversao.tinta(io.BytesIO(bruto)))  # a tinta não sai do arquivo: o antivírus pode estar segurando ele


# ---------------------------------------------------------------- o que cada lugar responde

def steam_dados(appid):
    d = (json.loads(baixar(f"https://store.steampowered.com/api/appdetails?appids={int(appid)}&l=brazilian&cc=br")).get(str(appid)) or {}).get("data") or {}
    ano = re.search(r"(19|20)\d\d", (d.get("release_date") or {}).get("date") or "")
    limpo = html.unescape(re.sub(r"<[^>]+>", "", d.get("short_description") or "")).strip()
    return {"descricao": limpo, "estudio": ", ".join(d.get("developers") or []), "ano": int(ano[0]) if ano else None,
            "generos": [g["description"] for g in d.get("genres") or [] if g.get("description")][:12],
            "pagina": f"https://store.steampowered.com/app/{int(appid)}/" if d else "", "deitada": d.get("header_image") or "", "nome": d.get("name") or ""}


def gog_dados(gid):
    d = json.loads(baixar(f"https://gamesdb.gog.com/platforms/gog/external_releases/{urllib.parse.quote(str(gid), safe='')}"))
    jogo = d.get("game") or {}
    txt = lambda x: ((x.get("*") or x.get("en-US") or "") if isinstance(x, dict) else x or "").strip()
    ano = re.match(r"(19|20)\d\d", d.get("first_release_date") or jogo.get("first_release_date") or "")
    return {"descricao": txt(d.get("summary") or jogo.get("summary"))[:4000], "ano": int(ano[0]) if ano else None,
            "estudio": ", ".join(txt(x.get("name")) for x in jogo.get("developers") or [] if isinstance(x, dict)),
            "generos": [txt(x.get("name")) for x in jogo.get("genres") or [] if isinstance(x, dict)][:12],
            "capa": ((jogo.get("vertical_cover") or {}).get("url_format") or "").replace("{formatter}", "").replace("{ext}", "jpg")}


def steam_busca(termo):
    d = json.loads(baixar("https://store.steampowered.com/api/storesearch/?" + urllib.parse.urlencode({"term": termo, "l": "brazilian", "cc": "BR"})))
    return [(str(i["id"]), i.get("name") or "") for i in d.get("items") or [] if i.get("type", "app") == "app" and str(i.get("id", "")).isdigit()]


def steam_numero(nome):
    """Só quando o nome bate certinho, para não trazer a capa de outro jogo."""
    for termo in P.nomes_para_busca(nome):
        for appid, achado in steam_busca(termo):
            if len(P._clean(termo)) >= 2 and P._clean(achado) == P._clean(termo):
                return appid
    return None


def numero_na_pasta(j):
    """Jogos com arquivos da Steam na pasta dizem o número deles em steam_appid.txt."""
    try:
        pasta = Path(j["pasta"] or Path(j["exe"] or "").parent)
        if str(pasta) not in ("", "."):
            for arq in [pasta / "steam_appid.txt", *sorted(pasta.glob("*/steam_appid.txt"))[:3]]:
                if arq.is_file() and (t := arq.read_text("utf-8", "ignore").strip()).isdigit():
                    return t
    except OSError:
        pass
    return None


# imagens que o próprio jogo traz: a tela de título (Ren'Py, RPG Maker) ou uma capa solta na pasta. Só leitura
DO_JOGO = ("cover.*", "capa.*", "poster.*", "boxart.*", "folder.*", "game/gui/main_menu.*", "game/images/main_menu.*", "www/img/titles1/*", "img/titles1/*", "graphics/titles/*",
           "graphics/titles1/*", "game/gui/game_menu.*", "game/presplash.*")


def da_pasta(j, quantas=4):
    try:
        raiz, out = Path(j["pasta"] or Path(j["exe"] or "").parent), []
        if not raiz.is_absolute() or not raiz.is_dir() or raiz.parent == raiz:
            return []
        for padrao in DO_JOGO:
            for arq in sorted(raiz.glob(padrao, case_sensitive=False))[:2]:
                if arq.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") and arq.is_file() and 8_000 < arq.stat().st_size < MAIOR and arq not in out:
                    out.append(arq)
        return out[:quantas]
    except OSError:
        return []


class Capas:
    def __init__(self, banco, dados, mandar=lambda *a, **k: None):
        self._banco, self.pasta, self.mandar = banco, Path(dados) / "capas", mandar
        self._fila, self._trava, self._anda, self._avisar, self.sem_rede = deque(), threading.Lock(), False, False, False
        self._opcoes = {}  # jogo -> as capas oferecidas na última vez que você pediu para trocar

    # -------------------------------------------------------- guardar
    def guardar(self, jid, bruto, de, sua=False):
        """Grava a imagem e liga ao jogo. sua: você escolheu; a busca automática não troca, nem por cima de uma escolhida."""
        linha = por_no_disco(self.pasta, jid, bruto)
        if not linha:
            return None
        nome = linha[0]
        with self._banco().gravar() as c:
            j = Ac.pegar(c, jid)
            if j["capa"] and not sua:
                return None
            c.execute("INSERT OR REPLACE INTO capas VALUES (?,?,?,?,?,?,?)", linha)
            Ac.mudar(c, jid, capa=nome, capa_de=de)
            if sua:
                Ac.anotar(c, jid, "capa")
                Ac.anotar(c, jid, "capa_de")
        return nome

    def chave(self):
        r = self._banco().ler().execute("SELECT valor FROM segredos WHERE chave='sgdb_key'").fetchone()
        try:
            return segredos.abrir(r[0]) if r else ""
        except RuntimeError as e:  # dados copiados de outro computador
            print("[capas] a chave do SteamGridDB não abre nesta conta do Windows:", e)
            return ""

    def _sgdb(self, caminho, chave):
        return json.loads(baixar("https://www.steamgriddb.com/api/v2" + caminho, Authorization="Bearer " + chave)).get("data") or []

    def _sgdb_capas(self, nome, chave, exato=True):
        alvo = P._clean(nome)
        achados = [d for d in self._sgdb("/search/autocomplete/" + urllib.parse.quote(P.nomes_para_busca(nome)[-1], safe=""), chave)
                   if not exato or P._clean(d.get("name") or "") == alvo or P._clean(d.get("name") or "") in {P._clean(x) for x in P.nomes_para_busca(nome)}]
        if not achados:
            return []
        g = self._sgdb(f"/grids/game/{int(achados[0]['id'])}?dimensions=600x900,342x482,660x930&types=static&nsfw=false", chave)
        return [(x["url"], x.get("thumb") or x["url"]) for x in g if x.get("url")][:12]

    # -------------------------------------------------------- a busca automática
    def completar(self, jid, entrada=None):
        """Procura o que falta deste jogo e anota quando procurar de novo. Devolve True se algo mudou."""
        self.procurou = self.falhou = self.sem_rede = False
        mudou = self._completar(jid, entrada)
        if self.procurou:  # não fica perguntando aos sites a cada olhada
            with self._banco().gravar() as c:
                if not self.falhou:
                    Ac.guardar_dado(c, jid, "procurado_em", time.time())
                    Ac.guardar_dado(c, jid, "procurar_em", None)
                else:
                    vezes = (Ac.dado(c, jid, "procurar_em") or {}).get("vezes", 0)
                    espera = ESPERAS[0] if self.sem_rede else ESPERAS[min(vezes, 1)]  # sem internet nenhum site é incomodado
                    Ac.guardar_dado(c, jid, "procurar_em", {"em": time.time() + espera, "vezes": vezes + (not self.sem_rede)})
        return mudou

    def _completar(self, jid, entrada):
        b = self._banco()
        c = b.ler()
        j, e = Ac.pegar(c, jid), entrada or {}
        nunca = Ac.dado(c, jid, "nunca_steam")
        quer_dados, quer_capa = j["dados_de"] != "voce" and not j["descricao"], not j["capa"]
        if not quer_dados and not quer_capa:
            return False
        meta, urls, mudou = {}, [], False

        def tenta(oque, f, *a):
            try:
                return f(*a)
            except Ac.NaoDa:
                raise
            except Exception as x:  # sem internet, site fora do ar, resposta estranha: segue para o próximo lugar
                print(f"[capas] {oque}: {type(x).__name__} {x}")
                http = x.code if isinstance(x, urllib.error.HTTPError) else 0
                if oque in DAQUI or 400 <= http < 500 and http not in PASSA:
                    return None
                self.falhou = True
                self.sem_rede = self.sem_rede or isinstance(x, OSError) and not http
                return None

        self.procurou = True
        if quer_capa and j["loja"] == "steam":
            raiz = lojas.steam_pasta()
            for arq in (lojas._steam_capas_locais(raiz, j["loja_id"]) if raiz else []):
                if tenta("capa da Steam neste PC", lambda: self.guardar(jid, Path(arq).read_bytes(), "steam")):
                    quer_capa, mudou = False, True
                    break
        appid = j["loja_id"] if j["loja"] == "steam" else None if nunca else numero_na_pasta(j) or tenta("busca na Steam", steam_numero, j["nome"])
        if appid and str(appid).isdigit():
            meta = tenta("dados da Steam", steam_dados, appid) or {}
            urls += [(CDN.format(appid, "_2x"), "steam"), (CDN.format(appid, ""), "steam")]
        if not meta.get("descricao") and j["loja"] == "gog":
            g = tenta("dados da GOG", gog_dados, j["loja_id"]) or {}
            meta = {**g, **{k: v for k, v in meta.items() if v}}
            urls.append((g.get("capa"), "gog"))
        da_loja = e.get("meta") or {}
        for k, de in (("descricao", "description"), ("estudio", "developer")):
            meta[k] = meta.get(k) or da_loja.get(de)
        urls.append((e.get("capa_url"), j["loja"] or "itch"))
        if quer_dados and any(meta.get(k) for k in ("descricao", "estudio", "ano", "generos")):
            with b.gravar() as c:
                j = Ac.pegar(c, jid)
                falta = {k: meta[k] for k in ("descricao", "estudio", "ano", "pagina") if meta.get(k) and not j[k]}
                if falta:
                    Ac.mudar(c, jid, **falta)
                    mudou = True
                if falta.get("descricao") and not j["dados_de"]:
                    Ac.mudar(c, jid, dados_de="steam" if appid else j["loja"] or "itch")
                if meta.get("generos") and not Ac.ler_etiquetas(c, jid, "genero"):
                    Ac.etiquetas(c, jid, "genero", meta["generos"])
                    mudou = True
        if quer_capa:
            chave = self.chave()
            sg = [(u, "steamgriddb") for u, _ in (tenta("SteamGridDB", self._sgdb_capas, j["nome"], chave) or [])[:1]] if chave else []
            for u, de in urls + sg:
                if u and tenta("capa", lambda: self.guardar(jid, baixar(u), de)):
                    return True
            for arq in [*(e.get("capas_reserva") or []), *da_pasta(j, 1)]:
                if tenta("imagem do jogo", lambda: self.guardar(jid, Path(arq).read_bytes(), "jogo")):
                    return True
            if meta.get("deitada") and tenta("imagem da Steam", lambda: self.guardar(jid, baixar(meta["deitada"]), "steam")):
                return True
        return mudou

    def pedir(self, itens, avisar=False):
        """[(jogo, entrada da loja)] para a fila, sem repetir. avisar: foi a pessoa que pediu, e ela precisa saber se não deu."""
        with self._trava:
            self._avisar = self._avisar or avisar
            na_fila = {x[0] for x in self._fila}
            self._fila += [x for x in itens if x[0] not in na_fila]
            if self._anda or not self._fila:
                return len(self._fila)
            self._anda = True
        threading.Thread(target=self._andar, daemon=True).start()
        return len(self._fila)

    def faltando(self, sempre=False):
        """Os jogos que ainda não têm capa ou dados e que não foram procurados há pouco."""
        out = []
        c = self._banco().ler()
        for r in c.execute(f"SELECT id FROM jogos WHERE {Ac.NA_ESTANTE} AND (coalesce(capa,'')='' OR (coalesce(descricao,'')='' AND coalesce(dados_de,'')<>'voce')) ORDER BY jogado_em DESC"):
            espera = (Ac.dado(c, r["id"], "procurar_em") or {}).get("em", 0) - time.time()
            if sempre or not 0 < espera <= ESPERAS[-1] and time.time() - (Ac.dado(c, r["id"], "procurado_em", 0) or 0) > DE_NOVO:
                out.append((r["id"], None))
        return out

    def _andar(self):
        sem = 0
        while True:
            with self._trava:
                if not self._fila or not self._banco():
                    self._fila.clear()
                    avisar, self._avisar, self._anda = self._avisar, False, False
                    break
                jid, e = self._fila.popleft()
            try:
                if self.completar(jid, e):
                    self.mandar("mudou")
                elif self.sem_rede:
                    sem += 1
            except Exception as x:
                print("[capas]", type(x).__name__, x)
            time.sleep(PAUSA)
        if self._banco():
            self._banco().soltar()
        self.mandar("capas", faltam=0)
        if avisar and sem:
            self.mandar("recado", texto=f"Não deu para procurar {'um jogo' if sem == 1 else f'{sem} jogos'}: os sites não responderam. Veja a internet. A Estante tenta de novo mais tarde.")

    # -------------------------------------------------------- você escolhe
    def opcoes(self, jid, busca=""):
        """As capas que dá para pôr neste jogo. Os endereços ficam aqui: a tela só pede a de número tal."""
        c = self._banco().ler()
        j, out, avisos = Ac.pegar(c, jid), [], []
        termo = (busca or P.nomes_para_busca(j["nome"])[-1]).strip()[:120]
        for r in c.execute("SELECT arquivo FROM capas WHERE arquivo <> ? AND (arquivo GLOB ? OR arquivo GLOB ?)", (j["capa"] or "", f"{jid}-*", f"{jid}_*")):
            out.append({"de": "Já foi a capa", "arq": self.pasta / r[0]})
        out += [{"de": "Veio com o jogo", "arq": a} for a in da_pasta(j)]
        try:
            ids = [(j["loja_id"], j["nome"])] if j["loja"] == "steam" and not busca else []
            for appid, nome in ids + steam_busca(termo)[:6]:
                if ids and appid == j["loja_id"] and (appid, nome) != ids[0]:
                    continue
                out.append({"de": f"Steam: {nome}", "url": CDN.format(appid, "_2x"), "olhar": CDN.format(appid, "")})
        except Exception as e:
            print("[capas] busca na Steam:", type(e).__name__, e)
            avisos.append("A Steam não respondeu.")
        chave = self.chave()
        if chave:
            try:
                out += [{"de": "SteamGridDB", "url": u, "olhar": t} for u, t in self._sgdb_capas(termo, chave, exato=False)]
            except Exception as e:
                print("[capas] SteamGridDB:", type(e).__name__, e)
                avisos.append("O SteamGridDB não respondeu.")
        self._opcoes[jid] = out
        return {"termo": termo, "avisos": avisos, "opcoes": [{"n": i, "de": o["de"]} for i, o in enumerate(out)]}

    def _opcao(self, jid, n):
        l = self._opcoes.get(jid) or []
        if not 0 <= n < len(l):
            raise Ac.NaoDa("Essa opção não existe mais. Procure de novo.")
        return l[n]

    def olhar(self, jid, n):
        """A imagem de uma opção, para mostrar na tela. None se ela não existe (nem todo jogo da Steam tem capa em pé)."""
        o = self._opcao(jid, n)
        try:
            b = o["arq"].read_bytes() if "arq" in o else baixar(o["olhar"])
        except (OSError, ValueError):
            return None
        return b if imagem(b) else None

    def escolher(self, jid, n):
        o, sem_rede = self._opcao(jid, n), False
        for onde in ([o["arq"]] if "arq" in o else [o["url"], o["olhar"]]):
            try:
                b = onde.read_bytes() if isinstance(onde, Path) else baixar(onde)
            except (OSError, ValueError) as e:
                sem_rede = sem_rede or not isinstance(onde, Path) and isinstance(e, OSError) and not isinstance(e, urllib.error.HTTPError)
                continue
            if self.guardar(jid, b, "voce", sua=True):
                return
        raise Ac.NaoDa("A imagem não chegou. Veja a internet e tente de novo." if sem_rede else "Essa imagem não abriu. Tente outra.")

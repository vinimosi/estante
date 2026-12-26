"""O que o leitor precisa: abrir um capítulo, entregar as páginas com as medidas, e guardar onde a pessoa parou.

De onde vem: primeiro o arquivo baixado, que abre sem internet e sem o motor; depois os quadrinhos do computador; depois as outras fontes.
As páginas que vêm da internet passam por um cache em disco."""
import hashlib
import io
import json
import math
import os
import secrets
import shutil
import threading
import time
from pathlib import Path

from flask import Blueprint, Response, abort, jsonify, request
from PIL import Image

from ..jogos import acervo as Ac
from . import arquivos as A
from . import capitulos as C
from . import imagens
from .motor import Falha, tipo_da_imagem
from .servico import limpar

CACHE, VALE = 1 << 30, 7 * 86400
ALTA, PEDACO = 16_000, 2_000  # acima desta altura, a página vai em pedaços: o navegador não precisa abrir tudo de uma vez
GERAL, OBRAS = "estante3.leitor", "estante3.leitor_obras"
ACOES = ("avancar", "voltar", "proximo", "anterior", "inicio", "fim", "cheia", "modo", "maior", "menor", "normal", "rolar")
OPCOES = {"largura": lambda v: v in (0, 600, 800, 1000), "fundo": lambda v: v in ("carvao", "papel"), "ajuste": lambda v: v in ("inteira", "largura", "original"), "brilho": lambda v: type(v) is int and 30 <= v <= 100,
          "seguir": lambda v: type(v) is bool, "velocidade": lambda v: type(v) is int and 1 <= v <= 10,
          "teclas": lambda v: isinstance(v, dict) and all(k in ACOES and isinstance(x, str) and 0 < len(x) < 30 for k, x in v.items()) and len(set(v.values())) == len(v)}
DA_OBRA = {"modo": lambda v: v in ("tira", "pagina", "dupla"), "direcao": lambda v: v in ("de", "ed"), "deslocar": lambda v: type(v) is bool}


class NaoAbre(Exception):
    def __init__(self, falha, outras=()):
        super().__init__(str(falha))
        self.codigo, self.outras, self.fora, self.fonte = falha.codigo, list(outras), None, falha.fonte


class Cache:
    """Um arquivo por página. O mais antigo sai primeiro; nada daqui faz falta se sumir."""

    def __init__(self, pasta, limite=CACHE):
        self.pasta, self.limite, self._soma, self._trava = Path(pasta), limite, None, threading.Lock()

    def pegar(self, chave):
        p = self.pasta / chave
        try:
            if time.time() - p.stat().st_mtime > VALE:
                return None
            return p.read_bytes()
        except OSError:
            return None

    def guardar(self, chave, bruto):
        try:
            self.pasta.mkdir(parents=True, exist_ok=True)
            parte = self.pasta / f"{chave}.{secrets.token_hex(4)}.parte"
            parte.write_bytes(bruto)
            os.replace(parte, self.pasta / chave)
        except OSError:  # disco cheio ou arquivo preso: lê sem cache
            return
        with self._trava:
            if self._soma is not None:
                self._soma += len(bruto)
            if self._soma is None or self._soma > self.limite:
                self._limpar()

    def _limpar(self):
        l = []
        for d in self.pasta.iterdir():
            try:
                fs = [x for x in d.rglob("*") if x.is_file()] if d.is_dir() else [d]
                l.append((d.stat().st_mtime, sum(x.stat().st_size for x in fs), d))
            except OSError:
                pass
        self._soma = sum(x[1] for x in l)
        agora = time.time()
        for em, tam, d in sorted(l, key=lambda x: x[0]):
            if self._soma <= self.limite * .8 and not (d.suffix == ".parte" and agora - em > 3600):
                break
            if agora - em < 120:
                continue  # acabou de entrar: alguém está lendo
            try:
                if d.is_dir():
                    shutil.rmtree(d, ignore_errors=True)
                else:
                    d.unlink()
                self._soma -= tam
            except OSError:
                pass


class DeArquivo:
    """Capítulo que está no computador."""
    online = False

    def __init__(self, arq):
        self.arq, self.n = arq, len(arq.nomes)
        self.medidas = arq.medidas()

    def ler(self, i):
        return self.arq.ler(i)


class DaFonte:
    """Capítulo lido direto da fonte. As medidas só aparecem quando cada página chega."""
    online = True

    def __init__(self, fontes, cache, vagas, fonte, cap):
        self.fontes, self.cache, self.vagas, self.fonte = fontes, cache, vagas, fonte
        l = limpar(fontes.pedir(fonte, "paginas", {"capitulo": cap}, 60))
        if not isinstance(l, list) or not all(isinstance(x, dict) for x in l) or len(l) > 3000:
            raise Falha("extensao", "lista de páginas estranha")
        self.l, self.n, self.medidas = l, len(l), [None] * len(l)
        self.chave = hashlib.sha256(f"{fonte}|{cap['url']}|{len(l)}".encode()).hexdigest()[:32]
        self._travas = [threading.Lock() for _ in l]

    def ler(self, i):
        nome = f"{self.chave}-{i}"
        with self._travas[i]:  # duas pessoas pedindo a mesma página: a segunda espera e pega do cache
            b = self.cache.pegar(nome)
            if b is None:
                x = self.l[i]
                with self.vagas(self.fonte):
                    b = self.fontes.imagem(self.fonte, str(x.get("url") or ""), x.get("imagem") if isinstance(x.get("imagem"), str) else None, 60)[0]
                imagens.conferir(b)
                self.cache.guardar(nome, b)
            return b


class Leitor:
    def __init__(self, est):
        self.est, self.cache = est, Cache(est.dados / "leitura/cache")
        self._abertos, self._trava, self._vagas = {}, threading.Lock(), {}

    def vagas(self, fonte):
        """Duas páginas por vez em cada site, como nos downloads."""
        with self._trava:
            return self._vagas.setdefault(self.est.fontes.grupo(fonte), threading.BoundedSemaphore(2))

    # ---------------------------------------------------------------- de onde abrir
    def _edicoes(self, c, cap):
        return c.execute("SELECT e.*, o.fonte, o.id AS of FROM edicoes e JOIN obra_fontes o ON o.id = e.obra_fonte WHERE e.cap=? ORDER BY e.na_fonte='disponivel' DESC, o.fonte='pc' DESC, o.principal DESC, e.ordem", (cap,)).fetchall()

    def _serve(self, e):
        return e["na_fonte"] != "removido" and e["acesso"] != "trancado" and "paginas" in self.est.fontes.sabe(e["fonte"])

    def _baixado(self, c, cap):
        d = self.est.downloads
        return next((b for b in c.execute("SELECT * FROM baixados WHERE cap=? AND situacao='completo' ORDER BY id DESC", (cap,)) if d.caminho(b).is_file()), None)

    def abrir(self, cap, edicao=None):
        c = self.est.banco.ler()
        k = c.execute("SELECT * FROM caps WHERE id=?", (cap,)).fetchone()
        if not k:
            abort(404)
        eds, nome = self._edicoes(c, cap), self.est.fontes.nome
        b = self._baixado(c, cap)
        opcoes = ([("baixado", b)] if b and (edicao is None or b["edicao"] == edicao) else []) + [("fonte", e) for e in eds if self._serve(e) and edicao in (None, e["id"])]
        outras = [{"edicao": e["id"], "nome": nome(e["fonte"])} for e in eds if self._serve(e)]
        fora = next(({"of": e["of"], "ed": e["id"], "nome": nome(e["fonte"])} for e in eds if e["fonte"].startswith("site:") and e["na_fonte"] != "removido"), None)
        falha, o, tentou = None, None, {edicao}
        for tipo, x in opcoes:
            try:
                if tipo == "baixado":
                    o, e = DeArquivo(A.abrir(self.est.downloads.caminho(x), self.cache.pasta)), x["edicao"]
                    de = "Baixado"
                else:
                    e, de = x["id"], nome(x["fonte"])
                    tentou.add(e)
                    url = {"url": x["chave"], "nome": x["nome"], "numero": None if x["numero"] is None else f"{x['numero']:g}", "memo": json.loads(x["memo"] or "null")}
                    o = DeArquivo(self.est.fontes.propria("pc").abrir(url["memo"]["pasta"], url["url"])) if x["fonte"] == "pc" else DaFonte(self.est.fontes, self.cache, self.vagas, x["fonte"], url)
                if o.n:
                    break
                o, falha = None, falha or Falha("vazio")
            except Falha as f:
                falha = falha or f
                if tipo != "baixado":
                    break  # uma fonte por vez: quem escolhe tentar em outra é a pessoa
        if not o:
            f = falha or Falha("trancado" if any(e["acesso"] == "trancado" for e in eds) else "desligada")
            erro = NaoAbre(f, [x for x in outras if x["edicao"] not in tentou] if falha else [])
            erro.fora = fora
            raise erro
        vez = secrets.token_hex(8)
        with self._trava:
            self._abertos[vez] = o
            while len(self._abertos) > 6:
                self._abertos.pop(next(iter(self._abertos)))
        s = c.execute("SELECT id, nome, tipo, disponivel FROM series WHERE id=?", (k["serie"],)).fetchone()
        geral, da_obra = Ac.ajuste(c, GERAL, {}), Ac.ajuste(c, OBRAS, {}).get(s["id"]) or {}
        return {"vez": vez, "cap": {x: k[x] for x in ("id", "temporada", "numero", "rotulo", "leitura")}, "serie": {"id": s["id"], "nome": s["nome"]}, "edicao": e, "de": de, "online": o.online,
                "paginas": [self._medida(m) for m in o.medidas], "posicao": self._posicao(c, cap, o.n), "geral": geral, "obra": {**self._padrao(s["tipo"], o.medidas), **da_obra, "escolheu": "modo" in da_obra}, "outras": [x for x in outras if x["edicao"] != e],
                **self.vizinhos(c, k, s)}

    @staticmethod
    def _medida(m):
        return m and {"l": m[0], "a": m[1], **({"p": math.ceil(m[1] / PEDACO)} if m[1] > ALTA else {})}

    @staticmethod
    def _padrao(tipo, medidas):
        """Manhwa e manhua em tira, mangá em página da direita para a esquerda. Páginas muito compridas são sempre tira."""
        r = sorted(m[1] / m[0] for m in medidas if m)
        comprida = bool(r) and r[len(r) // 2] > 2.2
        t = (tipo or "").casefold()
        tira = comprida or t in ("manhwa", "manhua")
        return {"modo": "tira" if tira else "pagina", "direcao": "de" if t.startswith("mang") else "ed", "deslocar": False, "decidir": not tira and not any(medidas)}

    @staticmethod
    def _posicao(c, cap, n):
        p = c.execute("SELECT p.*, o.fonte FROM cap_posicoes p LEFT JOIN edicoes e ON e.id = p.edicao LEFT JOIN obra_fontes o ON o.id = e.obra_fonte WHERE p.cap=?", (cap,)).fetchone()
        if not p:
            return None
        if (p["fonte"] or "").startswith("site:"):  # anotada no navegador: a parte é do capítulo inteiro
            return {"geral": min(1, max(0, p["parte"]))}
        if p["paginas"] == n:
            return {"pagina": min(n - 1, max(0, p["pagina"])), "parte": min(1, max(0, p["parte"]))}
        return {"geral": min(1, max(0, (p["pagina"] + p["parte"]) / p["paginas"]))} if p["paginas"] else None

    # ---------------------------------------------------------------- vizinhos
    def onde_ler(self, c, serie):
        """{capítulo: "aqui" ou {of, ed, nome} do site que abre no navegador}. Quem não está não tem onde ler."""
        r = {}
        for e in c.execute("SELECT e.*, o.fonte, o.id AS of FROM edicoes e JOIN obra_fontes o ON o.id = e.obra_fonte WHERE o.serie=? AND e.na_fonte <> 'removido'", (serie,)):
            if self._serve(e):
                r[e["cap"]] = "aqui"
            elif e["fonte"].startswith("site:"):
                r.setdefault(e["cap"], {"of": e["of"], "ed": e["id"], "nome": self.est.fontes.nome(e["fonte"])})
        for b in c.execute("SELECT b.cap FROM baixados b JOIN caps k ON k.id = b.cap WHERE k.serie=? AND b.situacao='completo' AND b.problema IS NULL", (serie,)):
            r[b["cap"]] = "aqui"
        return r

    def vizinhos(self, c, k, s):
        l, onde = C.lista(c, s["id"]), self.onde_ler(c, s["id"])
        i = next((i for i, x in enumerate(l) if x["id"] == k["id"]), None)
        r = {"anterior": None, "proximo": None, "faltam": [], "vai": None}
        if i is None:
            return r
        cada = lambda x: x and {"id": x["id"], "temporada": x["temporada"], "numero": x["numero"], "rotulo": x["rotulo"], "fora": None if onde[x["id"]] == "aqui" else onde[x["id"]]}
        r["anterior"] = cada(next((x for x in reversed(l[:i]) if x["id"] in onde), None))
        p = next((x for x in l[i + 1:] if x["id"] in onde), None)
        r["proximo"] = cada(p)
        if p and k["numero"] is not None and p["numero"] is not None and p["temporada"] == k["temporada"]:
            r["faltam"] = list(range(math.floor(k["numero"]) + 1, min(math.ceil(p["numero"]), math.floor(k["numero"]) + 2000)))
        elif not p and k["numero"] is not None and (s["disponivel"] or 0) >= k["numero"] + 1:
            r["vai"] = s["disponivel"]
        return r

    def continuar(self, c, serie):
        """Por onde a pessoa segue: o capítulo que ficou pela metade ou o primeiro depois do último lido, se der para ler aqui."""
        l, onde = C.lista(c, serie), self.onde_ler(c, serie)
        pos = c.execute("SELECT p.cap FROM cap_posicoes p JOIN caps k ON k.id = p.cap WHERE k.serie=? AND k.leitura='andamento' ORDER BY p.em DESC LIMIT 1", (serie,)).fetchone()
        i = max((i for i, x in enumerate(l) if x["leitura"] == "lido"), default=-1)
        x = next((x for x in l if pos and x["id"] == pos[0] and onde.get(x["id"]) == "aqui"), None)
        metade = bool(x)
        x = x or next((x for x in l[i + 1:] if onde.get(x["id"]) == "aqui" and x["leitura"] != "lido"), None)
        return x and {"id": x["id"], "temporada": x["temporada"], "numero": x["numero"], "rotulo": x["rotulo"], "metade": metade, "comeco": i < 0 and not metade}

    # ---------------------------------------------------------------- páginas
    def _aberto(self, vez, i):
        o = self._abertos.get(vez)
        if not o or not 0 <= i < o.n:
            abort(404)  # a Estante foi reaberta: a tela abre o capítulo de novo
        return o

    def medida(self, vez, i):
        o = self._aberto(vez, i)
        if not o.medidas[i]:
            m = A.medir(io.BytesIO(o.ler(i)))
            if not m:
                raise Falha("imagem")
            o.medidas[i] = m
        return self._medida(o.medidas[i])

    def pagina(self, vez, i, pedaco=None):
        o = self._aberto(vez, i)
        if pedaco is None:
            return o.ler(i)
        chave = f"{vez}-{i}-p{{}}"
        b = self.cache.pegar(chave.format(pedaco))
        if b is None:
            with o.__dict__.setdefault("_corte", threading.Lock()):
                b = self.cache.pegar(chave.format(pedaco)) or self._cortar(o.ler(i), chave, pedaco)
        return b or abort(404)

    def _cortar(self, bruto, chave, qual):
        """Corta a tira toda de uma vez: abrir a imagem é a parte cara. PNG continua sem perda."""
        imagens.conferir(bruto)
        saiu = None
        with Image.open(io.BytesIO(bruto)) as im:
            semperda = im.format in ("PNG", "GIF") or im.mode in ("RGBA", "LA", "P")
            im = im.convert("RGBA" if "transparency" in im.info or im.mode in ("RGBA", "LA") else "RGB")
            for n, y in enumerate(range(0, im.height, PEDACO)):
                s = io.BytesIO()
                p = im.crop((0, y, im.width, min(im.height, y + PEDACO)))
                p.save(s, "PNG", compress_level=1) if semperda or p.mode == "RGBA" else p.save(s, "JPEG", quality=95, subsampling=0)
                self.cache.guardar(chave.format(n), s.getvalue())
                if n == qual:
                    saiu = s.getvalue()
        return saiu

    # ---------------------------------------------------------------- onde a pessoa parou
    def parou(self, cap, d):
        n, i, parte, ed, agora = d.get("paginas"), d.get("pagina"), d.get("parte"), d.get("edicao"), time.time()
        if not (type(n) is int and type(i) is int and 0 <= i < n <= 3000 and isinstance(parte, (int, float)) and 0 <= parte <= 1 and (ed is None or type(ed) is int)):
            abort(400)
        with self.est.banco.gravar() as c:
            k = c.execute("SELECT * FROM caps WHERE id=?", (cap,)).fetchone()
            if not k:
                abort(404)
            if d.get("fim"):
                c.execute("DELETE FROM cap_posicoes WHERE cap=?", (cap,))
                c.execute("UPDATE caps SET leitura='lido', leitura_de='pessoa', lido_em=? WHERE id=?", (agora, cap))
                if not c.execute("SELECT 1 FROM leituras WHERE serie=? AND capitulo IS ? AND em > ?", (k["serie"], k["numero"], agora - 3600)).fetchone():
                    c.execute("INSERT INTO leituras (serie, capitulo, em, aqui) VALUES (?,?,?,1)", (k["serie"], k["numero"], agora))
                C.resumir(c, k["serie"])
            else:
                c.execute("INSERT OR REPLACE INTO cap_posicoes VALUES (?,?,?,?,?,?)", (cap, ed, i, parte, n, agora))
                if k["leitura"] == "nao_lido":
                    c.execute("UPDATE caps SET leitura='andamento', leitura_de='pessoa' WHERE id=?", (cap,))
            c.execute("UPDATE series SET lido_em=? WHERE id=?", (agora, k["serie"]))
        if d.get("fim") or k["leitura"] == "nao_lido":
            self.est.avisos.mandar("mudou")
        if d.get("fim"):
            self.est.sinc.acordar()

    def ajustar(self, chave, regras, d, obra=None):
        if not isinstance(d, dict) or not d or not all(k in regras and regras[k](v) for k, v in d.items()):
            abort(400)
        with self.est.banco.gravar() as c:
            tudo = Ac.ajuste(c, chave, {})
            if obra is None:
                tudo.update(d)
            else:
                if not c.execute("SELECT 1 FROM series WHERE id=?", (obra,)).fetchone():
                    abort(404)
                tudo[obra] = {**(tudo.get(obra) or {}), **d}
            Ac.guardar_ajuste(c, chave, tudo)


def rotas(est, banco):
    bp = Blueprint("leitor", __name__, url_prefix="/api/ler")
    L = est.leitor

    @bp.before_request
    def com_dados():
        banco()

    @bp.errorhandler(NaoAbre)
    def nao_abre(e):
        return jsonify({"erro": str(e), "codigo": e.codigo, "outras": e.outras, "fora": e.fora, "fonte": e.fonte}), 502

    @bp.errorhandler(Falha)
    def falha(e):
        return jsonify({"erro": str(e), "codigo": e.codigo, "fonte": e.fonte}), 502

    @bp.get("/<int:cap>")
    def abrir(cap):
        return jsonify(L.abrir(cap, request.args.get("edicao", type=int)))

    @bp.get("/pagina/<vez>/<int:i>")
    def pagina(vez, i):
        b = L.pagina(vez, i, request.args.get("p", type=int))
        t = tipo_da_imagem(b)
        if not t:
            raise Falha("imagem")
        return Response(b, mimetype=t, headers={"Cache-Control": "no-store", "Content-Security-Policy": "default-src 'none'"})

    @bp.get("/medida/<vez>/<int:i>")
    def medida(vez, i):
        return jsonify(L.medida(vez, i))

    @bp.post("/<int:cap>/parou")
    def parou(cap):
        b = request.get_json(silent=True)
        L.parou(cap, b if isinstance(b, dict) else {})
        return jsonify({"ok": True})

    @bp.put("/ajustes")
    def ajustes():
        L.ajustar(GERAL, OPCOES, request.get_json(silent=True))
        return jsonify({"ok": True})

    @bp.put("/obra/<serie>")
    def da_obra(serie):
        L.ajustar(OBRAS, DA_OBRA, request.get_json(silent=True), serie)
        return jsonify({"ok": True})

    return bp

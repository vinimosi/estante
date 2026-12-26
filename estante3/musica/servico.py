"""A parte de música do servidor: lê o painel, avisa a tela, guarda o histórico e procura letra e disco em segundo plano."""
import io
import json
import re
import threading
import time
import urllib.parse
import webbrowser

from flask import Blueprint, Response, abort, jsonify, request

from ..jogos import acervo as Ac
from ..jogos.capas import imagem
from ..nucleo import conversao, segredos
from . import discos, letras, painel
from . import nomes as N
from . import ouvinte as O
from .rede import SemRede

LETRA_DE_NOVO, DISCO_DE_NOVO = 3 * 86400, 30 * 86400  # o que não foi achado é procurado de novo depois disto
CAPAS = 20
abrir_pagina = webbrowser.open  # os testes trocam


def faixa(c, titulo, artista, dur):
    """A gravação guardada: mesmo nome, mesmo artista e duração parecida. Ao vivo e estúdio são duas."""
    nome = f"{N.normal(artista)}|{N.normal(titulo)}"
    r = c.execute("SELECT * FROM faixas WHERE nome=? AND abs(duracao - ?) <= ? ORDER BY abs(duracao - ?) LIMIT 1", (nome, dur, letras.PERTO, dur)).fetchone()
    return nome, r


class Musica:
    def __init__(self, est):
        self.est, self.ouvinte = est, O.Ouvinte()
        self.atual, self.medido = None, 0.0  # o que a tela mostra, e quando a posição foi medida
        self.motivo, self.capas, self._tentou = "", {}, {}
        self._mandado, self._trava, self._acordar = None, threading.RLock(), threading.Event()
        self._querem, self._nova, self.falhas = {}, threading.Condition(), {}
        self._pedidas = set()  # letras que a pessoa mandou procurar

    # -------------------------------------------------------- ajustes
    def ajuste(self, nome, padrao=True):
        b = self.est.banco
        return Ac.ajuste(b.ler(), "tocando", {}).get(nome, padrao) if b else padrao

    def canais(self):
        return Ac.ajuste(self.est.banco.ler(), "musica_canais", {}) if self.est.banco else {}

    # -------------------------------------------------------- acompanhar
    def _confirmada(self, s):
        """Para um "Artista - Nome" do navegador: a letra confirmou que é música? None: ainda não se sabe."""
        if not self.est.banco:
            return None
        r = faixa(self.est.banco.ler(), s["titulo"], s["artista"], s["duracao"])[1]
        l = json.loads(r["letra"]) if r and r["letra"] else None
        if not l:
            return None
        return l["estado"] in ("achou", "instrumental") and abs(((l.get("de") or {}).get("duracao") or 0) - s["duracao"]) <= letras.PERTO

    def _quer_capa(self, s):
        k = O.chave(s)
        a = self.ouvinte.apps.get(s["app"])
        if k in self.capas or not a or a["k"] != k or time.time() - a["firme"] < O.FIRME or self._tentou.get(k, 0) >= 4:
            return False
        self._tentou[k] = self._tentou.get(k, 0) + 1
        return True

    def olhar(self, agora=None):
        """Uma leitura do painel."""
        with self._trava:
            if not self.est.banco or self.est.trazendo:
                return
            if not self.ajuste("ligado"):
                self.guardar()
                self.ouvinte, self.atual = O.Ouvinte(), None
                return self._avisar()
            self.motivo = painel.motivo()
            if self.motivo:
                self.atual = None
                return self._avisar()
            sessoes = painel.ler(self._quer_capa)
            for s in sessoes:
                b = s.pop("capa", None)
                if b and imagem(b):
                    larg, alt, matiz, forca = conversao.tinta(io.BytesIO(b))
                    self.capas[O.chave(s)] = {"b": b, "largura": larg, "altura": alt, "matiz": matiz, "forca": forca}
                    while len(self.capas) > CAPAS:
                        self.capas.pop(next(iter(self.capas)))
            while len(self._tentou) > 200:
                self._tentou.pop(next(iter(self._tentou)))
            agora = agora or time.time()
            f, vezes = self.ouvinte.passo(sessoes, agora, self.canais(), self._confirmada)
            self._anotar(vezes)
            if f and f["chave"] in self.capas:
                c = self.capas[f["chave"]]
                f["capa"] = {"src": f"/api/musica/capa/{f['chave']}", **{k: c[k] for k in ("largura", "altura", "matiz", "forca")}}
            self.atual, self.medido = f, agora
            self._avisar()
            if f and f["firme"] and f["tipo"] in ("musica", "duvida"):
                self._procurar(f)

    def _bruto(self, f):
        """Os nomes como o painel deu, para procurar e guardar."""
        a = self.ouvinte.apps.get(f["app"])
        return a["s"] if a and a["k"] == f["chave"] else None

    def _avisar(self):
        """Avisa a tela só quando algo muda: a posição ela conta sozinha."""
        f = self.atual
        marca = f and {k: v for k, v in f.items() if k not in ("posicao", "firme")} | {"motivo": self.motivo}
        velha, p, t = self._mandado or (0, 0, 0)
        espera = p + ((self.medido - t) * f["ritmo"] if f and f["tocando"] else 0)
        if self._mandado and marca == velha and (not f or abs(min(espera, f["duracao"] or espera) - f["posicao"]) < 1):
            return
        self._mandado = (marca, f["posicao"] if f else 0, self.medido)
        self.est.avisos.mandar("tocando", faixa=f)

    def _anotar(self, vezes):
        b = self.est.banco
        if not vezes or not b:
            return
        try:
            with b.gravar() as c:
                for v in vezes:
                    vez = v["vez"]
                    if vez["antes"] is None:
                        r = None if vez["nova"] else c.execute("SELECT em, ouvida FROM tocadas WHERE chave=? AND em + coalesce(ouvida, 0) > ? AND em < ? ORDER BY em DESC LIMIT 1",
                                                               (v["chave"], vez["em"] - O.RETOMA, vez["em"] + 1)).fetchone()
                        vez.update(antes=(r["ouvida"] or 0) if r else 0, em=r["em"] if r else vez["em"])  # pausou e voltou, ou a Estante reabriu: a mesma vez
                    ouvida = vez["antes"] + v["ouvida"]
                    if not c.execute("UPDATE tocadas SET ouvida=?, duracao=max(coalesce(duracao, 0), ?) WHERE chave=? AND em=?", (ouvida, v["duracao"], v["chave"], vez["em"])).rowcount:
                        c.execute("INSERT INTO tocadas (em, chave, titulo, artista, fonte, duracao, album, ouvida, aqui) VALUES (?,?,?,?,?,?,?,?,1)",
                                  (vez["em"], v["chave"], v["titulo"], v["artista"], v["fonte"], v["duracao"], v["album"], ouvida))
                        self.est.avisos.mandar("tocou")
        except Exception as e:
            print("[musica] o histórico não gravou:", type(e).__name__, e)

    def guardar(self):
        with self._trava:
            self._anotar(self.ouvinte.guardar())

    def ligar(self):
        """Chamado pelo programa (os testes chamam cada parte por conta própria)."""
        def anda():
            while True:
                try:
                    self.olhar()
                except Exception as e:
                    print("[musica]", type(e).__name__, e)
                finally:
                    if self.est.banco:
                        self.est.banco.soltar()
                self._acordar.wait(1 if self.est.avisos.telas() else 5)
                self._acordar.clear()
        threading.Thread(target=anda, daemon=True, name="musica").start()
        for q in ("letra", "disco"):
            threading.Thread(target=self._trabalhar, args=(q,), daemon=True, name=q).start()

    # -------------------------------------------------------- letra e disco
    def _procurar(self, f, de_novo=False):
        s = self._bruto(f)
        b = self.est.banco
        if not s or not b or not self.ajuste("internet"):
            return
        if O.comprida(s, self.canais()) and not de_novo:
            return
        r = faixa(b.ler(), s["titulo"], s["artista"], s["duracao"])[1]
        agora, quer = time.time(), set()
        l, d = (json.loads(r["letra"]) if r and r["letra"] else None), (json.loads(r["disco"]) if r and r["disco"] else None)
        if de_novo or not l or l["estado"] == "nao_achou" and agora - r["letra_em"] > LETRA_DE_NOVO:
            quer.add("letra")
        falta = d and d.get("artista_id") and not b.ler().execute("SELECT 1 FROM artistas WHERE id=?", (d["artista_id"],)).fetchone()
        if f["tipo"] == "musica" and (d is None or falta or not d and agora - r["disco_em"] > DISCO_DE_NOVO):
            quer.add("disco")
        quer = {q for q in quer if de_novo or agora - self.falhas.get((f["chave"], q), 0) > 120}
        if quer:
            with self._nova:
                self._querem.update({q: {"s": dict(s), "chave": f["chave"], "quer": q} for q in quer})  # só a última interessa: quem pula músicas não enche a fila
                self._nova.notify_all()

    def _trabalhar(self, q):
        """Uma linha para a letra e outra para o disco: um serviço cheio não atrasa o outro."""
        while True:
            with self._nova:
                while q not in self._querem:
                    self._nova.wait()
                p = self._querem.pop(q)
            try:
                self.buscar(p)
            except Exception as e:
                print("[musica] procura:", type(e).__name__, e)
            finally:
                if self.est.banco:
                    self.est.banco.soltar()

    def buscar(self, p):
        s, q, nav = p["s"], p["quer"], O.navegador(p["s"]["app"])
        try:
            if q == "letra":
                r = letras.procurar(s["titulo"], s["artista"], s["album"], s["duracao"], nav)
            else:
                g = self.est.banco and faixa(self.est.banco.ler(), s["titulo"], s["artista"], s["duracao"])[1]
                r = json.loads(g["disco"]) if g and g["disco"] else {}
                r = r or discos.procurar(s["titulo"], s["artista"], s["album"], s["duracao"], nav)
            self.gravar_faixa(s, **{q: r})
            if q == "disco":
                self._artista(r.get("artista_id"))  # depois de guardar: se isto falhar, o disco já ficou
            self.falhas.pop((p["chave"], q), None)
        except SemRede as e:
            print("[musica]", e)
            self.falhas[(p["chave"], q)] = time.time()
            while len(self.falhas) > 200:
                self.falhas.pop(next(iter(self.falhas)))
        self.est.avisos.mandar("musica", chave=p["chave"])
        self._acordar.set()  # uma dúvida pode ter virado certeza

    def _artista(self, mbid):
        b = self.est.banco
        if mbid and b and not b.ler().execute("SELECT 1 FROM artistas WHERE id=?", (mbid,)).fetchone():
            a = discos.artista(mbid)
            if a and not self.est.trazendo:
                with b.gravar() as c:
                    c.execute("INSERT OR REPLACE INTO artistas VALUES (?,?,?)", (mbid, json.dumps(a, ensure_ascii=False), time.time()))

    def gravar_faixa(self, s, **k):
        """Letra, disco ou atraso de uma gravação."""
        b = self.est.banco
        if not b or self.est.trazendo:
            return
        cols = {}
        for q, v in k.items():
            cols.update({q: v} if q == "atraso" else {q: json.dumps(v, ensure_ascii=False), q + "_em": time.time()})
        with b.gravar() as c:
            nome, r = faixa(c, s["titulo"], s["artista"], s["duracao"])
            if not r:
                r = {"id": c.execute("INSERT INTO faixas (nome, duracao, titulo, artista) VALUES (?,?,?,?)", (nome, s["duracao"], s["titulo"], s["artista"])).lastrowid}
            c.execute(f"UPDATE faixas SET {', '.join(x + '=?' for x in cols)} WHERE id=?", (*cols.values(), r["id"]))

    def _da_estante2(self, c, s):
        """A letra que a Estante 2 já tinha, enquanto não há internet. Sem tempo: não se sabe de que gravação ela é."""
        for r in c.execute("SELECT dados FROM letras"):
            d = json.loads(r[0])
            if isinstance(d, dict) and d.get("estado") == "achou" and d.get("texto") and N.normal(d.get("titulo")) == N.normal(s["titulo"]) and N.normal(d.get("artista")) == N.normal(s["artista"]):
                return {"estado": "achou", "linhas": None, "texto": d["texto"], "guardada": True}
        return None

    def tudo(self):
        """Para a tela: a faixa, a letra, o disco, quem canta e quantas vezes tocou."""
        with self._trava:
            f = dict(self.atual) if self.atual else None
            if f and f["tocando"]:
                f["posicao"] = round(self.ouvinte.posicao(f["app"], time.time()), 2) if f["app"] in self.ouvinte.apps else f["posicao"]
            s = dict(self._bruto(f)) if f and self._bruto(f) else None
        out = {"faixa": f, "ligado": self.ajuste("ligado"), "internet": self.ajuste("internet"), "motivo": self.motivo}
        if not s or f["tipo"] != "musica":
            return out
        c = self.est.banco.ler()
        r = faixa(c, s["titulo"], s["artista"], s["duracao"])[1]
        l = json.loads(r["letra"]) if r and r["letra"] else None
        if not l:
            falhou = (f["chave"], "letra") in self.falhas
            l = self._da_estante2(c, s) if falhou or not out["internet"] else None
            l = l or {"estado": "comprida" if O.comprida(s, self.canais()) and not falhou and (f["chave"], "letra") not in self._pedidas else "erro" if falhou else "procurando" if out["internet"] else "sem_internet"}
        d = json.loads(r["disco"]) if r and r["disco"] else {}
        a = c.execute("SELECT dados FROM artistas WHERE id=?", (d.get("artista_id"),)).fetchone() if d.get("artista_id") else None
        nome = N.normal(f["artista"])
        vezes = [x for x in c.execute("SELECT em, titulo, artista, fonte FROM tocadas WHERE tirada IS NULL ORDER BY em") if N.normal(mostrada(x)[1]) == nome] if nome else []
        return {**out, "letra": l, "atraso": (r["atraso"] if r else 0) or 0, "disco": {**d, "disco": f["album"] or d.get("disco", "")}, "artista": json.loads(a[0]) if a else None,
                "vezes": {"artista": len(vezes), "musica": sum(N.normal(mostrada(x)[0]) == N.normal(f["titulo"]) for x in vezes), "desde": vezes[0]["em"] if vezes else None}}


def mostrada(r):
    """(música, artista) de uma linha do histórico, sem os enfeites do YouTube."""
    return N.mostrar(r["titulo"], r["artista"], (r["fonte"] or "") in O.NAVEGADORES.values())


def rotas(est, banco):
    bp, mu = Blueprint("musica", __name__), est.musica

    @bp.errorhandler(Ac.NaoDa)
    def nao_da(e):
        return jsonify({"erro": str(e)}), 400

    @bp.errorhandler(SemRede)
    def sem_rede(e):
        return jsonify({"erro": f"{e} Tente de novo daqui a pouco."}), 502

    def corpo():
        b = request.get_json(silent=True)
        return b if isinstance(b, dict) else {}

    def desta():
        """A música de que a tela está falando. Se já trocou, o pedido não vale para a outra."""
        banco()
        with mu._trava:
            f = mu.atual
            s = f and f["chave"] == corpo().get("chave", request.args.get("chave")) and mu._bruto(f)
            if not s:
                raise Ac.NaoDa("Essa música já não está tocando.")
            return dict(f), dict(s)

    @bp.get("/api/musica")
    def tudo():
        banco()
        return jsonify(mu.tudo())

    @bp.get("/api/musica/capa/<k>")
    def capa(k):
        c = mu.capas.get(k)
        if not c:
            abort(404)
        return Response(c["b"], mimetype="image/" + imagem(c["b"])[1:].replace("jpg", "jpeg"), headers={"Cache-Control": "max-age=3600"})

    @bp.post("/api/musica/controle")
    def controle():
        b, f = corpo(), mu.atual
        acao, seg = b.get("acao"), b.get("segundos", 0)
        if acao not in ("tocar", "pausar", "anterior", "proximo", "posicao") or isinstance(seg, bool) or not isinstance(seg, (int, float)) or not 0 <= seg < 1e6:
            raise Ac.NaoDa("A Estante não entendeu esse pedido.")
        if not f:
            raise Ac.NaoDa("Nada está tocando agora.")
        try:
            foi = painel.comando(f["app"], acao, seg)
        except Exception as e:
            print("[musica] o botão não funcionou:", type(e).__name__)
            foi = False
        mu._acordar.set()
        if not foi:
            raise Ac.NaoDa(f"{f['fonte']} não aceitou esse botão.")
        return jsonify({"ok": True})

    @bp.post("/api/musica/fonte")
    def fonte():
        """Quando duas coisas tocam juntas, qual mostrar ("" volta a escolher sozinha)."""
        app = corpo().get("app")
        if app != "" and app not in mu.ouvinte.apps:
            raise Ac.NaoDa("Esse programa já não está tocando.")
        mu.ouvinte.preferida = app
        mu.olhar()
        return jsonify({"ok": True})

    @bp.post("/api/musica/e-musica")
    def e_musica():
        """{"sim": true/false}: vale para o canal ou artista. {"sim": null} esquece. Com {"programa": true}, vale para um programa desconhecido inteiro."""
        _, s = desta()
        todo = corpo().get("programa") is True and not O.conhecido(s["app"])
        sim, k = corpo().get("sim"), O.do_programa(s["app"]) if todo else O.canal(s)
        if sim not in (True, False, None) or not k:
            raise Ac.NaoDa("A Estante não entendeu esse pedido.")
        with est.banco.gravar() as c:
            canais = {**Ac.ajuste(c, "musica_canais", {}), k: sim}
            Ac.guardar_ajuste(c, "musica_canais", {x: v for x, v in canais.items() if v is not None})
        mu.olhar()
        return jsonify({"ok": True})

    @bp.post("/api/musica/atraso")
    def atraso():
        _, s = desta()
        v = corpo().get("atraso")
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not -60 <= v <= 60:
            raise Ac.NaoDa("Esse ajuste não existe.")
        mu.gravar_faixa(s, atraso=round(v, 1))
        return jsonify({"ok": True})

    @bp.post("/api/musica/letra/de-novo")
    def de_novo():
        f, _ = desta()
        if not mu.ajuste("internet"):
            raise Ac.NaoDa("A procura na internet está desligada.")
        mu.falhas.pop((f["chave"], "letra"), None)
        mu._pedidas.add((f["chave"], "letra"))
        mu._procurar(f, True)
        return jsonify({"ok": True})

    @bp.get("/api/musica/letra/opcoes")
    def opcoes():
        _, s = desta()
        if not mu.ajuste("internet"):
            raise Ac.NaoDa("A procura na internet está desligada.")
        l = letras.opcoes(request.args.get("busca", "").strip()[:200] or " ".join(mu.atual[k] for k in ("artista", "titulo")), s["duracao"])
        mu.oferta = {r["id"]: r for r in l if isinstance(r.get("id"), int)}
        return jsonify([{"id": i, "nome": r.get("trackName") or "", "artista": r.get("artistName") or "", "album": r.get("albumName") or "", "duracao": r.get("duration"),
                         "tempo": bool(r.get("syncedLyrics")), "instrumental": bool(r.get("instrumental"))} for i, r in mu.oferta.items()])

    @bp.post("/api/musica/letra")
    def escolher_letra():
        _, s = desta()
        r = getattr(mu, "oferta", {}).get(corpo().get("id"))
        if not r:
            raise Ac.NaoDa("Procure de novo antes de escolher.")
        mu.gravar_faixa(s, letra=letras.pronta(r, s["duracao"], True), atraso=0)
        return jsonify({"ok": True})

    @bp.post("/api/musica/genius")
    def genius():
        """Abre a página da música no Genius, no navegador. A Estante nunca lê a letra de lá."""
        f, _ = desta()
        nome, url = N.sem_feat(N.limpar_titulo(f["titulo"])), ""
        r = banco().execute("SELECT valor FROM segredos WHERE chave='tocando.genius_key'").fetchone()
        if r and mu.ajuste("internet"):
            try:
                url = no_genius(segredos.abrir(r[0]), nome, f["artista"])
            except Exception as e:
                print("[musica] Genius:", type(e).__name__)
        abrir_pagina(url or "https://genius.com/search?" + urllib.parse.urlencode({"q": f"{nome} {f['artista']}"}))
        return jsonify({"ok": True})

    @bp.post("/api/musica/pagina")
    def pagina():
        """Uma das páginas de quem canta. O endereço vem dos dados guardados, nunca da tela."""
        banco()
        a = mu.tudo().get("artista") or {}
        url = (a.get("links") or {}).get(corpo().get("nome"))
        if not url:
            raise Ac.NaoDa("Essa página não está mais aqui.")
        abrir_pagina(url)
        return jsonify({"ok": True})

    @bp.put("/api/musica/ajustes")
    def ajustes():
        banco()
        b = corpo()
        if not b or not all(k in ("ligado", "internet") and isinstance(v, bool) for k, v in b.items()):
            raise Ac.NaoDa("Essa opção não existe.")
        with est.banco.gravar() as c:
            Ac.guardar_ajuste(c, "tocando", {**Ac.ajuste(c, "tocando", {}), **b})
        mu.olhar()
        return jsonify({"ok": True})

    @bp.get("/api/musica/historico")
    def historico():
        c, agora = banco(), time.time()
        antes = request.args.get("antes", type=float) or agora + 86400
        lista = [dict(zip(("titulo", "artista"), mostrada(r)), id=r["id"], em=r["em"], fonte=r["fonte"]) for r in
                 c.execute("SELECT id, em, titulo, artista, fonte FROM tocadas WHERE tirada IS NULL AND em < ? ORDER BY em DESC LIMIT 100", (antes,))]
        semana = c.execute("SELECT titulo, artista, fonte, duracao, ouvida FROM tocadas WHERE tirada IS NULL AND em > ? ORDER BY em DESC", (agora - 7 * 86400,)).fetchall()
        conta = {}
        for r in semana:
            a = mostrada(r)[1]
            if N.normal(a):
                conta.setdefault(N.normal(a), [a, 0])[1] += 1
        return jsonify({"tocou": lista, "total": c.execute("SELECT count(*) FROM tocadas WHERE tirada IS NULL").fetchone()[0],
                        "semana": {"vezes": len(semana), "segundos": sum(r["ouvida"] if r["ouvida"] is not None else min(r["duracao"] or 0, 900) for r in semana),
                                   "artistas": sorted(conta.values(), key=lambda x: -x[1])[:5]}})

    @bp.post("/api/musica/historico/<int:i>/<any(tirar, devolver):oque>")
    def tirar(i, oque):
        """Sai da vista, mas continua no banco: dá para devolver."""
        banco()
        with est.banco.gravar() as c:
            if not c.execute("UPDATE tocadas SET tirada=? WHERE id=?", (time.time() if oque == "tirar" else None, i)).rowcount:
                raise Ac.NaoDa("Essa música não está no histórico.")
        return jsonify({"ok": True})

    @bp.post("/api/musica/historico/<any(limpar, desfazer, apagar):oque>")
    def limpar(oque):
        """limpar: tudo sai da vista, e "desfazer" devolve. apagar: o que já está fora da vista deixa de existir."""
        banco()
        with est.banco.gravar() as c:
            if oque == "limpar":
                em = time.time()
                q = c.execute("UPDATE tocadas SET tirada=? WHERE tirada IS NULL", (em,)).rowcount
                return jsonify({"ok": True, "quantas": q, "vez": em})
            if oque == "desfazer":
                return jsonify({"ok": True, "quantas": c.execute("UPDATE tocadas SET tirada=NULL WHERE tirada=?", (corpo().get("vez"),)).rowcount})
            if not c.execute("SELECT 1 FROM tocadas WHERE tirada IS NULL LIMIT 1").fetchone():
                Ac.guardar_ajuste(c, "musica_apagada", time.time())  # não sobrou nada à vista: nem os dados da Estante 2 trazem de volta
            return jsonify({"ok": True, "quantas": c.execute("DELETE FROM tocadas WHERE tirada IS NOT NULL").rowcount})

    return bp


def no_genius(chave, nome, artista):
    """O endereço da página certa, pela busca oficial deles (com a chave gratuita de quem tiver)."""
    import urllib.request
    from ..nucleo import internet
    from .rede import AGENTE
    url = "https://api.genius.com/search?" + urllib.parse.urlencode({"q": f"{nome} {artista}"})
    r = json.loads(internet.ler(urllib.request.Request(url, headers={"User-Agent": AGENTE, "Authorization": "Bearer " + chave}), 10, 2_000_000))
    hits = (r.get("response") or {}).get("hits") or []
    for h in hits:
        x = h.get("result") or {}
        if h.get("type") == "song" and re.match(r"https://genius\.com/[\w-]+$", x.get("url") or "") and N.parecido(x.get("title"), nome) and N.artista_parecido((x.get("primary_artist") or {}).get("name"), artista):
            return x["url"]
    return ""

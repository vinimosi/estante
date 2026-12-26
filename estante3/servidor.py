"""O servidor da Estante 3. Só atende a janela dela, neste computador."""
import json
import re
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

from flask import Flask, Response, abort, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

from . import VERSAO, conjunto, numeros
from .jogos import acervo as Ac
from .jogos.servico import Jogos, rotas
from .leitura import biblioteca, downloads, indicacoes, lancamentos, listas, navegador, novos, obras, paginas, sinc
from .leitura import servico as leitura
from .musica import servico as musica
from .nucleo import antiga, atualizar, conversao, copias, lugares, unica
from .nucleo.avisos import Avisos
from .nucleo.banco import Banco, BancoEstragado, BancoMaisNovo

PROTECAO = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; "
            "form-action 'none'; frame-ancestors 'none'")
TELA = {"tema": ("sistema", "claro", "escuro"), "jogos": ("vitrine", "indice", "lombadas"), "leitura": ("grade", "lista", "tabela")}
IMAGENS = ((b"\xff\xd8\xff", "image/jpeg"), (b"\x89PNG\r\n\x1a\n", "image/png"), (b"GIF8", "image/gif"))


class Estante:
    """O estado do programa: a pasta de dados, o banco e a conversão em andamento."""

    def __init__(self, dados, pasta_antiga):
        self.dados, self.antiga = Path(dados), Path(pasta_antiga)
        self.avisos, self.banco, self.problema = Avisos(), None, None
        self.trazendo, self.relatorio, self.falha = None, None, None  # trazendo: {"etapa", "parte"}
        self._trava = threading.Lock()
        self._abrir()
        self.jogos, self.musica = Jogos(self), musica.Musica(self)
        self.fontes = leitura.Fontes(self.dados, self.avisos)
        obras.ligar(self)
        self.downloads = downloads.Downloads(self)
        self.fontes.confirmou = self.downloads.confirmou
        self.leitor = paginas.Leitor(self)
        self.atualizacao, self.copias = atualizar.Atualizacao(self), copias.Copias(self)
        self.sinc, self.novos, self.navegador, self.lancamentos = sinc.Sinc(self), novos.Novos(self), navegador.DoNavegador(self), lancamentos.Lancamentos(self)

    def _abrir(self):
        self.problema = None
        if (self.dados / conversao.ATUAL).exists():
            try:
                self.banco = Banco(self.dados / conversao.ATUAL)
            except (BancoEstragado, BancoMaisNovo) as e:
                self.problema = str(e)

    def _fechar(self):
        if self.banco:
            self.banco.fechar()
            self.banco = None

    def situacao(self):
        if self.problema:
            return "problema"
        return "pronta" if self.banco else "vazia"

    @contextmanager
    def _segundo_plano_parado(self, falha):
        """Sincronização, capítulos novos e downloads esperam. O banco volta a abrir antes de eles recomeçarem."""
        nao = lambda o_que: falha(f"{o_que} não parou a tempo. Os dados não mudaram; tente de novo daqui a pouco.")
        vigias, baixando = [], False
        try:
            for v in (self.sinc, self.novos, self.navegador, self.lancamentos):
                if not v.segurar():
                    raise nao("Uma sincronização")
                vigias.append(v)
            baixando = True
            if not self.downloads.segurar():
                raise nao("Um download")
            yield
        finally:
            if not self.banco:
                self._abrir()
            if baixando:
                self.downloads.soltar()
            for v in vigias:
                v.soltar()

    @contextmanager
    def parada(self, para):
        """Nada grava no banco enquanto ele é trocado."""
        with self._trava:
            if self.trazendo:
                raise copias.NaoVoltou("A Estante ainda está trazendo os dados.")
            if self.jogos.sessoes.ids():
                raise copias.NaoVoltou(f"Feche o jogo que está aberto antes de {para}.")
            self.trazendo = {"etapa": "voltando", "parte": 0}
        try:
            with self._segundo_plano_parado(copias.NaoVoltou):
                yield
        finally:
            self.trazendo = None
            self.jogos.agora()

    def trazer(self):
        """Começa a conversão em segundo plano. False se já há uma andando."""
        with self._trava:
            if self.trazendo:
                return False
            if self.jogos.sessoes.ids():
                raise Ac.NaoDa("Feche o jogo que está aberto antes de trazer os dados.")
            self.trazendo, self.relatorio, self.falha = {"etapa": "copiando", "parte": 0}, None, None

        def andamento(etapa, parte):
            self.trazendo = {"etapa": etapa, "parte": round(parte, 3)}
            self.avisos.mandar("trazendo", **self.trazendo)

        def fazer():
            try:
                with self._segundo_plano_parado(antiga.NaoDaParaTrazer):
                    self.relatorio = conversao.trazer(self.antiga, self.dados, andamento, self._fechar)
            except antiga.NaoDaParaTrazer as e:
                self.falha = str(e)
            except Exception as e:
                import traceback
                traceback.print_exc()
                self.falha = f"A Estante não conseguiu trazer os dados ({type(e).__name__}). Os dados atuais não mudaram."
            finally:
                self.trazendo = None
                self.jogos.agora()
                self.avisos.mandar("trouxe", certo=bool(self.relatorio and self.relatorio["certo"]))

        threading.Thread(target=fazer, daemon=True).start()
        return True


def criar(dados=None, pasta_antiga=None):
    est = Estante(dados or lugares.pasta_dados(), pasta_antiga or lugares.pasta_antiga())
    app = Flask(__name__, static_folder=None)
    app.estante = est

    # ------------------------------------------------------------ segurança
    @app.before_request
    def so_a_janela():
        """Nenhum site nem extensão alcança a Estante: o pedido precisa ser para o endereço dela e vir dela."""
        porta = request.environ.get("SERVER_PORT")
        if request.host not in (f"127.0.0.1:{porta}", f"localhost:{porta}"):
            abort(403)
        origem = request.headers.get("Origin")
        if origem and origem.partition("://")[0] in ("chrome-extension", "extension"):
            # só a extensão da Estante, e só nos caminhos dela
            if origem.partition("://")[2] != navegador.ID or request.path not in navegador.ROTAS or request.method != "POST" or request.headers.get("X-Estante-Extensao") != "1":
                abort(403)
            return
        if origem and origem != f"http://{request.host}":
            abort(403)
        # a única porta para quem vem de fora: a volta do MyAnimeList, que só vale com o segredo da entrada começada aqui
        de = request.headers.get("Sec-Fetch-Site", "none")
        if de not in ("same-origin", "none") and not (request.method == "GET" and request.path == "/volta/mal"):
            abort(403)
        # "none" com "cors" é uma extensão do navegador lendo: ao ler, ele não diz qual é, então nenhuma lê
        if de == "none" and request.headers.get("Sec-Fetch-Mode", "navigate") != "navigate":
            abort(403)
        if request.method not in ("GET", "HEAD") and request.headers.get("X-Estante") != "1":
            abort(403)  # um formulário de outro site não consegue mandar este cabeçalho

    @app.after_request
    def protecao(r):
        r.headers["Content-Security-Policy"] = PROTECAO
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["Referrer-Policy"] = "no-referrer"
        r.headers.setdefault("Cache-Control", "no-cache")
        return r

    @app.teardown_appcontext
    def soltar(_):
        if b := est.banco:
            b.soltar()

    @app.errorhandler(HTTPException)
    def recusa(e):
        return jsonify({"erro": {403: "Pedido recusado.", 404: "A Estante não achou isso."}.get(e.code, e.name)}), e.code

    espere = lambda: Response(json.dumps({"erro": "A Estante está trocando os dados. Espere um instante."}, ensure_ascii=False), 503, mimetype="application/json")

    @app.errorhandler(sqlite3.ProgrammingError)
    def no_meio_da_troca(e):
        """O banco fechou no meio deste pedido, para os dados serem trocados."""
        return espere() if est.trazendo else falha(e)

    @app.errorhandler(Exception)
    def falha(e):
        app.logger.exception("falha em %s", request.path)
        return jsonify({"erro": "Algo deu errado aqui dentro. O registro da Estante tem os detalhes."}), 500

    def banco():
        b = est.banco
        if not b:
            if est.trazendo and not est.problema:
                abort(espere())
            abort(Response(json.dumps({"erro": est.problema or "A Estante 3 ainda não tem dados."}, ensure_ascii=False), 409, mimetype="application/json"))
        return b.ler()

    def linhas(sql, *a):
        return [dict(r) for r in banco().execute(sql, a)]

    # ------------------------------------------------------------ a tela
    def guardado(chave):
        """Um ajuste, ou None se não há banco agora. A tela abre mesmo no meio de uma troca."""
        b = est.banco  # ele pode virar None entre uma linha e outra
        try:
            r = b.ler().execute("SELECT valor FROM ajustes WHERE chave=?", (chave,)).fetchone() if b else None
        except sqlite3.ProgrammingError:
            if not est.trazendo:
                raise
            r = None
        return json.loads(r[0]) if r else None

    def ajustes_da_tela():
        return guardado("estante3.tela") or {}

    @app.get("/")
    def inicio():
        """O tema já vai escrito na página, para ela não piscar na cor errada ao abrir."""
        html = (lugares.TELA / "index.html").read_text("utf-8")
        return Response(html.replace('data-escolha="sistema"', f'data-escolha="{ajustes_da_tela().get("tema", "sistema")}"', 1), mimetype="text/html")

    @app.get("/tela/<path:nome>")
    def tela(nome):
        return send_from_directory(lugares.TELA, nome)

    @app.get("/capas/<nome>")
    def capa(nome):
        if not re.fullmatch(r"[\w][\w.\-]*", nome):
            abort(404)
        arq = est.dados / "capas" / nome
        try:
            bruto = arq.read_bytes()
        except OSError:
            abort(404)
        tipo = next((t for m, t in IMAGENS if bruto.startswith(m)), "image/webp" if bruto[:4] == b"RIFF" and bruto[8:12] == b"WEBP" else None)
        if not tipo:
            abort(404)  # não é uma imagem conhecida (SVG pode trazer um programa dentro)
        return Response(bruto, mimetype=tipo, headers={"Cache-Control": "max-age=86400"})

    @app.get("/api/avisos")
    def canal():
        return Response(est.avisos.ligar(), mimetype="text/event-stream", headers={"Cache-Control": "no-store"})

    # ------------------------------------------------------------ dados
    @app.get("/api/quem")
    def quem():
        return jsonify({"programa": unica.PROGRAMA, "versao": VERSAO, "dados": unica.marca(est.dados)})

    @app.get("/api/estado")
    def estado():
        conferencia = guardado("estante3.conferencia")
        return jsonify({"versao": VERSAO, "situacao": est.situacao(), "problema": est.problema, "trazendo": est.trazendo, "falha": est.falha,
                        "conferencia": est.relatorio or conferencia, "tem_antiga": antiga.existe(est.antiga), "boas_vindas": guardado(conjunto.BOAS_VINDAS) == "mostrar", "tela": ajustes_da_tela(), "copias": est.copias.lista() if est.problema else [], "abertos": est.jogos.sessoes.lista(), "atualizacao": est.atualizacao.situacao()})

    @app.post("/api/trazer")
    def trazer():
        if est.banco and not est.atualizacao.pode_trazer():
            return jsonify({"erro": "Os dados da Estante 2 já vieram, e ela não está mais neste computador."}), 409
        try:
            comecou = est.trazer()
        except Ac.NaoDa as e:
            return jsonify({"erro": str(e)}), 409
        if not comecou:
            return jsonify({"erro": "A Estante já está trazendo os dados."}), 409
        return jsonify({"ok": True}), 202

    @app.put("/api/tela")
    def guardar_tela():
        """O tema e o jeito de ver as listas."""
        b = request.get_json(silent=True)
        if not isinstance(b, dict) or not b or not all(b[k] in TELA.get(k, ()) for k in b):
            return jsonify({"erro": "Essa opção não existe."}), 400
        banco()
        with est.banco.gravar() as c:
            c.execute("INSERT OR REPLACE INTO ajustes VALUES ('estante3.tela', ?)", (json.dumps({**ajustes_da_tela(), **b}),))
        return jsonify({"ok": True})

    CAPA = "c.largura, c.altura, c.matiz, c.forca"

    @app.get("/api/acervo")
    def acervo():
        """As duas listas, só com o que a tela usa para mostrar, ordenar e achar."""
        nomes, soltas = {}, {}
        for r in banco().execute("SELECT serie, nome FROM serie_nomes ORDER BY ordem"):
            nomes.setdefault(r[0], []).append(r[1])
        jogos = linhas(f"SELECT j.id, j.nome, j.segundos, j.jogado_em, j.entrou_em, j.situacao, j.loja, j.ano, j.estudio, j.fora_desde, j.favorito, j.colecao, (coalesce(j.versao_nova, '') <> '' AND j.versao_nova <> coalesce(j.versao, '')) AS sai_nova, {Ac.ESCRITO}, substr(j.descricao, 1, 400) AS descricao, j.capa, {CAPA} "
                       "FROM jogos j LEFT JOIN capas c ON c.arquivo = j.capa WHERE NOT j.guardado AND j.tirado_em IS NULL AND NOT coalesce(j.escondido, 0) ORDER BY j.ordem")
        minhas, das_pastas = {}, Ac.ajuste(banco(), "colecoes_pastas", False)
        for r in banco().execute("SELECT obra, valor FROM etiquetas WHERE tipo='jogo' AND grupo='etiqueta' ORDER BY ordem"):
            minhas.setdefault(r[0], []).append(r[1])
        for j in jogos:
            da_pasta = j.pop("colecao")
            j["colecoes"] = list(dict.fromkeys(minhas.get(j["id"], []) + ([da_pasta] if da_pasta and das_pastas else [])))
        series = linhas(f"SELECT s.id, s.nome, s.lido, s.lido_em, s.disponivel, s.novo_desde, s.lista, s.favorito, s.nota, s.publicacao, s.entrou_em, s.tipo, s.autor, s.ano, s.capa, (SELECT count(*) FROM baixados b JOIN caps k ON k.id = b.cap WHERE k.serie = s.id AND b.situacao = 'completo' AND b.problema IS NULL) AS baixados, {CAPA} "
                        "FROM series s LEFT JOIN capas c ON c.arquivo = s.capa WHERE NOT s.guardada AND s.tirada_em IS NULL AND NOT coalesce(s.escondido, 0) ORDER BY s.ordem")
        for r in banco().execute("SELECT obra, grupo, valor FROM etiquetas WHERE tipo='serie' AND grupo IN ('etiqueta', 'genero') ORDER BY ordem"):
            soltas.setdefault((r[0], r[1]), []).append(r[2])
        ligadas, chamam = {}, {}
        for r in banco().execute("SELECT DISTINCT serie, fonte FROM obra_fontes ORDER BY serie, principal DESC, id"):
            if r[1] not in chamam:
                chamam[r[1]] = est.fontes.nome(r[1])
            if chamam[r[1]] not in ligadas.setdefault(r[0], []):
                ligadas[r[0]].append(chamam[r[1]])
        for s in series:
            s.update(fontes=ligadas.get(s["id"], []), nomes=nomes.get(s["id"], []), categorias=soltas.get((s["id"], "etiqueta"), []), generos=soltas.get((s["id"], "genero"), []))
        return jsonify({"jogos": jogos, "series": series, "contas": est.sinc.avisos(banco())})

    @app.get("/api/<any(jogo, serie):tipo>/<ident>")
    def obra(tipo, ident):
        tabela = {"jogo": "jogos", "serie": "series"}[tipo]
        r = linhas(f"SELECT o.*, {CAPA} FROM {tabela} o LEFT JOIN capas c ON c.arquivo = o.capa WHERE o.id = ?", ident)
        if not r:
            abort(404)
        o = r[0]
        for e in linhas("SELECT grupo, valor FROM etiquetas WHERE tipo=? AND obra=? ORDER BY ordem", tipo, ident):
            o.setdefault("etiquetas", {}).setdefault(e["grupo"], []).append(e["valor"])
        if tipo == "jogo":
            o["sessoes"] = linhas("SELECT inicio, segundos, aberta FROM jogo_sessoes WHERE jogo=? ORDER BY inicio DESC", ident)
            j = Ac.pegar(banco(), ident)
            o["fontes"] = [{"nome": f["nome"], "loja": f["loja"], "onde": f["exe"] or f["pasta_jogo"], "fora": Ac.fonte_fora(f)} for f in Ac.fontes(j)]
            t = est.jogos.sessoes._trainer(j)
            o["mudou_de_pasta"] = Ac.mudou_de_pasta(banco(), j)
            o["escrito"] = banco().execute(f"SELECT {Ac.ESCRITO} FROM jogos j WHERE j.id=?", (ident,)).fetchone()[0]
            o["zerado"] = Ac.dado(banco(), ident, "zerado") is not None
            o["wand"] = {"nome": t["nome"], "opcoes": t["cheats"]} if t else None
            if not Ac.ajuste(banco(), "colecoes_pastas", False):
                o["colecao"] = None
        else:
            o["sites"] = linhas("SELECT site, ultimo, visto FROM serie_sites WHERE serie=? ORDER BY ordem", ident)
            o.update(obras.pagina(banco(), est.fontes, ident))
            o["contas"] = est.sinc.da_obra(banco(), o)
            o["continuar"], o["no_site"] = est.leitor.continuar(banco(), ident), navegador.proximo(banco(), ident)
            o["leituras"] = linhas("SELECT capitulo, em, site FROM leituras WHERE serie=? ORDER BY em DESC LIMIT 100", ident)
        return jsonify(o)

    @app.get("/api/numeros")
    def os_numeros():
        return jsonify({"jogos": numeros.jogos(banco()), "leitura": numeros.leitura(banco())})

    app.register_blueprint(rotas(est, banco))
    app.register_blueprint(conjunto.rotas(est, banco))
    app.register_blueprint(musica.rotas(est, banco))
    app.register_blueprint(leitura.rotas(est.fontes))
    app.register_blueprint(obras.rotas(est, banco))
    app.register_blueprint(navegador.rotas(est, banco))
    app.register_blueprint(listas.rotas(est, banco))
    app.register_blueprint(atualizar.rotas(est))
    app.register_blueprint(copias.rotas(est))
    app.register_blueprint(downloads.rotas(est, banco))
    app.register_blueprint(paginas.rotas(est, banco))
    app.register_blueprint(biblioteca.rotas(est, banco))
    app.register_blueprint(sinc.rotas(est, banco))
    app.register_blueprint(indicacoes.rotas(est, banco))
    return app

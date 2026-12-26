"""O que junta as partes: Hoje, o Arquivo mês a mês, a busca nas músicas, as configurações, começar do zero e os atalhos do ícone."""
import datetime
import json
import os
import re

from flask import Blueprint, jsonify, request

from .jogos import acervo as Ac
from .jogos import lojas, wand
from .leitura import navegador, obras
from .musica import nomes as N
from .musica import servico as musica
from .nucleo import conversao, segredos
from .nucleo.banco import Banco

BOAS_VINDAS = "estante3.boas_vindas"
CHAVES = {"sgdb_key": "SteamGridDB", "tocando.genius_key": "Genius"}
FORA_DA_MAO = ("Terminado", "Larguei", "Pausado")


# ---------------------------------------------------------------- dias e meses
def _entre(texto, passo):
    """O começo e o fim, em segundos, do dia "2026-12-24" ou do mês "2026-12", no relógio deste computador."""
    a = datetime.datetime.strptime(texto, "%Y-%m-%d" if passo == "dia" else "%Y-%m")
    b = a + datetime.timedelta(days=1) if passo == "dia" else (a + datetime.timedelta(days=32)).replace(day=1)
    return a.timestamp(), b.timestamp()


# o que está escondido não aparece aqui de jeito nenhum: nem o nome, nem a conta
JOGOU = "jogo_sessoes s JOIN jogos j ON j.id = s.jogo AND NOT coalesce(j.escondido, 0)"
# a leitura de uma obra que já não existe no banco continua no histórico, sem nome
LEU = "(SELECT l.serie, l.capitulo, l.em, o.nome FROM leituras l LEFT JOIN series o ON o.id = l.serie WHERE NOT coalesce(o.escondido, 0)) l"


def ultimos_dias(c, quantos=4):
    """Um resumo dos últimos dias com alguma coisa, sem contar hoje."""
    hoje = datetime.date.today().isoformat()
    d = lambda col: f"date({col}, 'unixepoch', 'localtime')"
    dias = [r[0] for r in c.execute(
        f"SELECT DISTINCT dia FROM (SELECT {d('s.inicio')} AS dia FROM {JOGOU} UNION SELECT {d('l.em')} FROM {LEU} UNION SELECT {d('em')} FROM tocadas WHERE tirada IS NULL) "
        "WHERE dia < ? ORDER BY dia DESC LIMIT ?", (hoje, quantos))]
    out = []
    for x in dias:
        t = _entre(x, "dia")
        jogou = [dict(r) for r in c.execute(f"SELECT j.id, j.nome, {Ac.ESCRITO} FROM {JOGOU} WHERE s.inicio >= ? AND s.inicio < ? "
                                            "GROUP BY j.id ORDER BY sum(s.segundos) DESC", t)]
        leu = c.execute(f"SELECT count(*) FROM (SELECT DISTINCT l.serie, l.capitulo FROM {LEU} WHERE l.em >= ? AND l.em < ?)", t).fetchone()[0]
        ouviu = c.execute("SELECT count(DISTINCT chave) FROM tocadas WHERE tirada IS NULL AND em >= ? AND em < ?", t).fetchone()[0]
        out.append({"dia": x, "jogou": jogou, "leu": leu, "ouviu": ouviu})
    return out


def arquivo(c, mes=None):
    """Um mês inteiro do que foi jogado, lido e ouvido, e quais meses têm alguma coisa."""
    meses = {}
    for parte, sql in (("jogou", f"SELECT s.inicio AS em FROM {JOGOU}"), ("leu", f"SELECT l.em FROM {LEU}"), ("ouviu", "SELECT em FROM tocadas WHERE tirada IS NULL")):
        for m, n in c.execute(f"SELECT strftime('%Y-%m', em, 'unixepoch', 'localtime') AS m, count(*) FROM ({sql}) GROUP BY m"):
            if m:
                meses.setdefault(m, {"mes": m, "jogou": 0, "leu": 0, "ouviu": 0})[parte] = n
    lista = sorted(meses.values(), key=lambda x: x["mes"], reverse=True)
    if mes not in meses:
        mes = lista[0]["mes"] if lista else None
    r = {"mes": mes, "meses": lista, "jogou": [], "leu": [], "ouviu": []}
    if mes:
        t = _entre(mes, "mes")
        linhas = lambda sql: [dict(x) for x in c.execute(sql, t)]
        r["jogou"] = linhas(f"SELECT s.jogo AS id, s.inicio AS em, s.segundos, j.nome FROM {JOGOU} WHERE s.inicio >= ? AND s.inicio < ? ORDER BY s.inicio DESC")
        r["leu"] = linhas(f"SELECT l.serie AS id, l.em, l.capitulo, l.nome FROM {LEU} WHERE l.em >= ? AND l.em < ? ORDER BY l.em DESC")
        r["ouviu"] = [dict(zip(("titulo", "artista"), musica.mostrada(x)), em=x["em"]) for x in
                      linhas("SELECT em, titulo, artista, fonte FROM tocadas WHERE tirada IS NULL AND em >= ? AND em < ? ORDER BY em DESC")]
    return r


def achar_musicas(c, busca, quantas=5):
    """As músicas do histórico com essas palavras: as mais tocadas primeiro."""
    q = N.normal(busca)
    if len(q) < 2:
        return []
    achadas = []
    for r in c.execute("SELECT titulo, artista, fonte, count(*) AS vezes, max(em) AS em FROM tocadas WHERE tirada IS NULL GROUP BY chave"):
        titulo, artista = musica.mostrada(r)
        if q in N.normal(f"{titulo} {artista}") or q in N.normal(f"{artista} {titulo}"):
            achadas.append({"titulo": titulo, "artista": artista, "vezes": r["vezes"], "em": r["em"]})
    return sorted(achadas, key=lambda x: (-x["vezes"], -x["em"]))[:quantas]


# ---------------------------------------------------------------- seguir de onde parou
def onde_seguir(est, c, serie):
    """Como continuar esta obra: num capítulo que abre aqui, ou num site."""
    return {"aqui": est.leitor.continuar(c, serie), "site": navegador.proximo(c, serie)}


def atalhos(est, quantos=3):
    """Para o ícone perto do relógio: as últimas obras lidas que têm como seguir e os últimos jogos."""
    if not est.banco or est.trazendo:
        return {"jogos": [], "series": []}
    c = est.banco.ler()
    jogos = [dict(r) for r in c.execute(f"SELECT id, nome FROM jogos WHERE {Ac.NA_ESTANTE} AND jogado_em IS NOT NULL AND fora_desde IS NULL AND NOT coalesce(escondido, 0) ORDER BY jogado_em DESC LIMIT ?", (quantos,))]
    series = []
    for r in c.execute("SELECT id, nome, lista FROM series WHERE lido_em IS NOT NULL AND NOT guardada AND tirada_em IS NULL AND NOT coalesce(escondido, 0) ORDER BY lido_em DESC LIMIT 12").fetchall():
        o = None if r["lista"] in FORA_DA_MAO else onde_seguir(est, c, r["id"])
        p = o and (o["aqui"] or o["site"])
        if p:
            n = p["numero"]
            series.append({"id": r["id"], "nome": r["nome"], "cap": p.get("rotulo") or "" if n is None else "cap. " + f"{n:g}".replace(".", ",")})
            if len(series) == quantos:
                break
    return {"jogos": jogos, "series": series}


def seguir(est, tipo, ident):
    """O clique num atalho. Devolve o endereço para a janela abrir, ou None se já abriu o que precisava."""
    if tipo == "jogo":
        est.jogos.sessoes.abrir(ident)
        return None
    c = est.banco.ler()
    o = onde_seguir(est, c, ident)
    if o["aqui"]:
        return f"#/ler/{o['aqui']['id']}"
    if o["site"]:
        obras.abrir_no_navegador(obras.endereco(est, o["site"]["of"], o["site"]["ed"]), navegador.navegador(c))
        return None
    return f"#/serie/{ident}"


# ---------------------------------------------------------------- começar do zero
def comecar(est):
    """Uma estante nova e vazia, para quem não tem (ou não quer trazer) os dados da Estante 2."""
    with est._trava:
        arq = est.dados / conversao.ATUAL
        if est.trazendo or est.banco or est.problema or arq.exists():
            raise Ac.NaoDa("Esta Estante já tem dados.")
        est.dados.mkdir(parents=True, exist_ok=True)
        b = Banco(arq)
        try:
            with b.gravar() as c:
                c.execute("INSERT OR REPLACE INTO ajustes VALUES (?, ?)", (BOAS_VINDAS, json.dumps("mostrar")))
        finally:
            b.fechar()
        est._abrir()
    est.jogos.agora()


# ---------------------------------------------------------------- chaves de serviços
def testar_chave(est, nome, valor):
    """Pergunta ao serviço se a chave vale. True, False, ou None se não deu para saber agora."""
    import urllib.error
    try:
        if nome == "sgdb_key":
            est.jogos.capas._sgdb("/search/autocomplete/portal", valor)
        else:
            musica.no_genius(valor, "portal", "")
        return True
    except urllib.error.HTTPError as e:
        return False if e.code in (401, 403) else None
    except Exception:
        return None


def rotas(est, banco):
    bp = Blueprint("conjunto", __name__)

    @bp.errorhandler(Ac.NaoDa)
    def nao_da(e):
        return jsonify({"erro": str(e)}), 409

    def corpo():
        b = request.get_json(silent=True)
        return b if isinstance(b, dict) else {}

    @bp.get("/api/hoje")
    def hoje():
        c, s = banco(), request.args.get("serie", "")
        return jsonify({"dias": ultimos_dias(c), **(onde_seguir(est, c, s) if s and c.execute("SELECT 1 FROM series WHERE id=?", (s,)).fetchone() else {"aqui": None, "site": None})})

    @bp.get("/api/arquivo")
    def o_arquivo():
        mes = request.args.get("mes", "")
        return jsonify(arquivo(banco(), mes if re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", mes) else None))

    @bp.get("/api/achar")
    def achar():
        return jsonify({"musicas": achar_musicas(banco(), request.args.get("q", "")[:100])})

    @bp.post("/api/comecar")
    def do_zero():
        comecar(est)
        return jsonify({"ok": True})

    @bp.put("/api/boas-vindas")
    def boas_vindas():
        banco()
        with est.banco.gravar() as c:
            Ac.guardar_ajuste(c, BOAS_VINDAS, "mostrar" if corpo().get("mostrar") is True else "feita")
        return jsonify({"ok": True})

    @bp.get("/api/config")
    def config():
        c = banco()
        ligadas, mu = Ac.ajuste(c, "lojas", {}), est.musica
        tem = {r[0] for r in c.execute("SELECT chave FROM segredos")}
        conta = lambda onde: c.execute(f"SELECT count(*) FROM tocadas WHERE tirada IS {onde}").fetchone()[0]
        return jsonify({"lojas": sum(ligadas.get(x, True) for x in lojas.ORDEM), "de_lojas": len(lojas.ORDEM), "pastas": len(est.jogos.pastas()), "wand": bool(wand.pasta()),
                        "musica": {"ligado": mu.ajuste("ligado"), "internet": mu.ajuste("internet"), "historico": conta("NULL"), "tiradas": conta("NOT NULL")},
                        "chaves": [{"chave": k, "nome": n, "tem": k in tem} for k, n in CHAVES.items()], "pasta": str(est.dados)})

    @bp.put("/api/config/chave")
    def chave():
        """Guarda ou tira a chave de um serviço. Ela entra protegida pelo Windows e nunca volta para a tela."""
        banco()
        b = corpo()
        nome, valor = b.get("chave"), b.get("valor")
        if nome not in CHAVES or not isinstance(valor, str):
            raise Ac.NaoDa("A Estante não entendeu esse pedido.")
        valor = valor.strip()
        if valor and not re.fullmatch(r"[\x21-\x7e]{8,300}", valor):
            raise Ac.NaoDa("Isso não parece uma chave. Copie ela inteira, sem espaços.")
        vale = testar_chave(est, nome, valor) if valor else None
        if vale is False:
            raise Ac.NaoDa(f"O {CHAVES[nome]} não aceitou essa chave. Confira se ela foi copiada inteira.")
        with est.banco.gravar() as c:
            if valor:
                c.execute("INSERT OR REPLACE INTO segredos VALUES (?,?)", (nome, segredos.proteger(valor)))
            else:
                c.execute("DELETE FROM segredos WHERE chave=?", (nome,))
            Ac.anotar(c, "", "segredo:" + nome)
        return jsonify({"ok": True, "conferida": bool(vale)})

    @bp.post("/api/config/pasta")
    def pasta():
        os.startfile(est.dados)
        return jsonify({"ok": True})

    return bp

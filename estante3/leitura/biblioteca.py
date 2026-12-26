"""A biblioteca: a lista, a nota, as favoritas e as categorias de cada obra, para uma ou para várias de uma vez, e o histórico do que foi lido.

O que muda aqui fica anotado em `mudancas` (com "serie:" antes do número da obra), para continuar valendo se os dados da Estante 2 forem trazidos de novo."""
from flask import Blueprint, jsonify, request

from ..jogos import acervo as Ac
from . import novos as N
from .repositorios import NaoDa

LISTAS = ("Lendo", "Quero ler", "Pausado", "Terminado", "Larguei")


TEXTOS = ("nome", "autor", "publicacao", "descricao")


def anotar(c, serie, *campos):
    for k in campos:
        Ac.anotar(c, "serie:" + serie, k)


def etiquetas(c, serie):
    return [r[0] for r in c.execute("SELECT valor FROM etiquetas WHERE tipo='serie' AND obra=? AND grupo='etiqueta' ORDER BY ordem", (serie,))]


def por_etiquetas(c, serie, l):
    c.execute("DELETE FROM etiquetas WHERE tipo='serie' AND obra=? AND grupo='etiqueta'", (serie,))
    c.executemany("INSERT INTO etiquetas VALUES ('serie', ?, 'etiqueta', ?, ?)", [(serie, i, x) for i, x in enumerate(l)])


def _nomes(l):
    if not isinstance(l, list) or not all(isinstance(x, str) for x in l):
        raise NaoDa("Escreva o nome da categoria.")
    return list(dict.fromkeys(x for x in (" ".join(x.split())[:60] for x in l) if x))


def mudar(c, o):
    """Muda uma obra e devolve como ela estava, no mesmo formato: mandar de volta desfaz."""
    s = c.execute("SELECT lista, favorito, nota, nome, autor, publicacao, descricao FROM series WHERE id=? AND tirada_em IS NULL", (o.get("id"),)).fetchone()
    if not s:
        raise NaoDa("Essa obra não está mais na estante.")
    antes, novo = {"id": o["id"]}, {}
    if "lista" in o:
        if o["lista"] and o["lista"] not in LISTAS and o["lista"] != s["lista"]:
            raise NaoDa("Essa lista não existe.")
        novo["lista"] = o["lista"] or None
    if "favorito" in o:
        novo["favorito"] = int(bool(o["favorito"]))
    if "nota" in o:
        n = o["nota"]
        if n is not None and (type(n) not in (int, float) or not 0 <= n <= 10):
            raise NaoDa("A nota vai de 0 a 10.")
        novo["nota"] = n or None
    for k in TEXTOS:
        if k in o:
            if o[k] is not None and not isinstance(o[k], str):
                raise NaoDa("Escreva em texto.")
            novo[k] = " ".join((o[k] or "").split())[:300] if k != "descricao" else (o[k] or "").strip()[:20_000]
    if novo.get("nome") == "":
        raise NaoDa("A obra precisa de um nome.")
    for k in [k for k, x in novo.items() if (s[k] or None) == (x or None)]:
        del novo[k]
    antes |= {k: s[k] for k in novo}
    if novo:
        c.execute(f"UPDATE series SET {', '.join(k + '=?' for k in novo)} WHERE id=?", (*novo.values(), o["id"]))
    if any(k in o for k in ("etiquetas", "por", "tirar")):
        tem = etiquetas(c, o["id"])
        fica = _nomes(o["etiquetas"]) if "etiquetas" in o else [x for x in dict.fromkeys(tem + _nomes(o.get("por") or [])) if x not in _nomes(o.get("tirar") or [])]
        if fica != tem:
            por_etiquetas(c, o["id"], fica)
            antes["etiquetas"] = tem
            novo["etiquetas"] = fica
    anotar(c, o["id"], *novo)
    return antes if novo else None


def rotas(est, banco):
    bp = Blueprint("biblioteca", __name__, url_prefix="/api/biblioteca")

    @bp.errorhandler(NaoDa)
    def nao_da(e):
        return jsonify({"erro": str(e)}), 409

    @bp.put("")
    def guardar():
        b = request.get_json(silent=True)
        l = b.get("obras") if isinstance(b, dict) else None
        if not isinstance(l, list) or not l or not all(isinstance(o, dict) for o in l):
            raise NaoDa("Escolha as obras antes.")
        banco()
        with est.banco.gravar() as c:  # ou mudam todas, ou nenhuma
            antes = [x for x in (mudar(c, o) for o in l) if x]
        if antes:
            est.avisos.mandar("mudou")
            est.sinc.acordar()
        return jsonify({"antes": antes})

    @bp.post("/categoria")
    def categoria():
        """{"de": "Curtas", "para": "Contos"}. Sem "para", a categoria acaba e as obras ficam."""
        b = request.get_json(silent=True)
        b = b if isinstance(b, dict) else {}
        de, para = (_nomes([b.get("de")]) or [""])[0], (_nomes([b.get("para", "")]) or [""])[0]
        if not de or de == para:
            raise NaoDa("Escolha outro nome para a categoria.")
        banco()
        with est.banco.gravar() as c:
            ids = [r[0] for r in c.execute("SELECT DISTINCT e.obra FROM etiquetas e JOIN series s ON s.id = e.obra WHERE e.tipo='serie' AND e.grupo='etiqueta' AND e.valor=? AND s.tirada_em IS NULL", (de,))]
            antes = [x for x in (mudar(c, {"id": i, "etiquetas": [para if x == de else x for x in etiquetas(c, i) if para or x != de]}) for i in ids) if x]
        est.avisos.mandar("mudou")
        return jsonify({"antes": antes})

    @bp.get("/novos")
    def novos():
        n = est.novos
        return jsonify({"horas": Ac.ajuste(banco(), N.AJUSTE) if Ac.ajuste(banco(), N.AJUSTE) in N.HORAS else 12, "conta": n.conta})

    @bp.put("/novos")
    def quando():
        h = (request.get_json(silent=True) or {}).get("horas")
        if h not in N.HORAS:
            raise NaoDa("Escolha de quanto em quanto tempo.")
        banco()
        with est.banco.gravar() as c:
            Ac.guardar_ajuste(c, N.AJUSTE, h)
        est.novos.acordar()
        return jsonify({"ok": True})

    @bp.post("/novos/agora")
    def procurar_agora():
        banco()
        for v in (est.novos, est.lancamentos):
            v.pediu = True
            v.acordar()
        return jsonify({"ok": True})

    @bp.get("/historico")
    def historico():
        """Os capítulos lidos, do mais novo para o mais velho, em partes."""
        antes, i = request.args.get("antes", 1e12, float), request.args.get("id", 1 << 62, int)
        l = [dict(r) for r in banco().execute(
            "SELECT l.id, l.serie, l.capitulo, l.em, s.nome, (SELECT c.id FROM caps c JOIN edicoes e ON e.cap = c.id JOIN obra_fontes o ON o.id = e.obra_fonte "
            "WHERE c.serie = l.serie AND c.numero = l.capitulo AND o.fonte NOT LIKE 'site:%' LIMIT 1) AS cap FROM leituras l LEFT JOIN series s ON s.id = l.serie WHERE (l.em, l.id) < (?, ?) ORDER BY l.em DESC, l.id DESC LIMIT 200", (antes, i))]
        return jsonify({"lidos": l, "mais": len(l) == 200})

    return bp

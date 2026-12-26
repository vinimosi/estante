"""As contas: o que a pessoa leu, a lista e a nota iguais na Estante e nos serviços, sem nunca trocar um valor pelo outro no escuro.

A regra (decisão 006) compara três valores: o daqui, o de lá e a base, que é o último em que os dois concordavam.
  mudou só aqui: manda.  mudou só lá, para mais: traz.  mudou só lá para menos, sumiu de lá, ou mudou nos dois: pergunta.
  sem base (a primeira vez): qualquer diferença pergunta.  Capítulo nunca diminui, aqui ou lá, sem perguntar.
O que falta mandar é a própria diferença entre a obra e a base. Por isso nada se perde sem internet, e mandar duas vezes não muda nada."""
import json
import threading
import time
import traceback

from flask import Blueprint, Response, jsonify, request
from markupsafe import escape

from ..jogos import acervo as Ac
from ..nucleo.segredos import Cofre
from . import biblioteca as Bi
from . import capitulos as C
from . import obras as O
from .motor import Falha
from .repositorios import NaoDa
from .servicos import ForaDoAr, Recusou, Vencido
from .servicos.mal import MyAnimeList
from .servicos.mangaupdates import MangaUpdates
from .vigia import Vigia

CAMPOS, CONTAS, CLIENTE = ("lista", "cap", "nota"), "estante3.contas", "estante3.mal_cliente"
LER, POUCAS = 3600, 5  # lê a lista de lá de hora em hora; até cinco obras, pergunta uma a uma em vez de ler tudo
ATIVAS = "NOT s.guardada AND s.tirada_em IS NULL"
ESCAPE = {"Relendo": "Lendo"}


# ---------------------------------------------------------------- a regra
def comparar(campo, aqui, la, base):
    """base: [] quando os dois nunca concordaram; [valor] quando já."""
    if aqui == la:
        return "igual"
    if base and base[0] == la:
        return "perguntar" if campo == "cap" and aqui < la else "mandar"
    if base and base[0] == aqui and (campo == "lista" and la or campo != "lista" and (la or 0) > (aqui or 0)):
        return "trazer"
    return "perguntar"


def decidir(aqui, la, base):
    """{base, mandar, trazer, perguntar}. aqui e la: {lista, cap, nota}; la None: não está na lista de lá. base None: nunca vista."""
    base = dict(base or {})
    escolhas = base.get("escolhas") or {}
    r = {"base": base, "mandar": {}, "trazer": {}, "perguntar": {}}
    if la is None:
        inteira = {"lista": aqui["lista"], "cap": aqui["cap"] or 0, **({"nota": aqui["nota"]} if aqui["nota"] else {})}
        if not base:
            r["base"] = {"fora": 1, "cap": aqui["cap"] or 0}  # nunca esteve lá: só entra se a pessoa pedir, ou quando ela ler mais um capítulo
        elif base.get("fora"):
            if aqui["lista"] and (base.get("por") or (aqui["cap"] or 0) > base["cap"]):
                r["mandar"] = inteira
        elif escolhas.get("saiu") == [aqui["cap"], None] and aqui["lista"]:
            r["mandar"] = inteira
        else:
            r["perguntar"]["saiu"] = [aqui["cap"], None]
        return r
    if base.get("fora"):
        base = r["base"] = {}
    for k in CAMPOS:
        if k == "cap" and aqui[k] is None:
            continue  # a obra conta os capítulos por temporada, e o serviço não
        faz = comparar(k, aqui[k], la[k], [base[k]] if k in base else [])
        if faz == "perguntar" and escolhas.get(k) == [aqui[k], la[k]]:
            faz = "mandar"
        if faz == "igual":
            base[k] = la[k]
        elif faz == "trazer":
            r["trazer"][k] = base[k] = la[k]
        elif faz == "perguntar":
            r["perguntar"][k] = [aqui[k], la[k]]
        elif aqui[k] or k != "lista":  # ficar sem lista aqui não tira a obra da lista de lá
            r["mandar"][k] = aqui[k]
    if escolhas:
        base["escolhas"] = {k: v for k, v in escolhas.items() if k in r["mandar"]}
        if not base["escolhas"]:
            del base["escolhas"]
    return r


# ---------------------------------------------------------------- o banco
def aqui_de(s, servico):
    return {"lista": ESCAPE.get(s["lista"], s["lista"]) or None, "cap": None if s["por_temporada"] else servico.cap(s["lido"]), "nota": servico.nota(s["nota"])}


def ligadas(c, servico):
    """As obras com o código deste serviço, e os códigos que estão em mais de uma obra (essas ficam paradas até a pessoa resolver)."""
    por = {}
    for s in c.execute(f"SELECT s.id, s.nome, s.lista, s.lido, s.nota, s.{servico.coluna} AS codigo, EXISTS (SELECT 1 FROM caps k WHERE k.serie = s.id AND k.leitura = 'lido' AND k.temporada IS NOT NULL) AS por_temporada "
                       f"FROM series s WHERE s.{servico.coluna} > 0 AND {ATIVAS} ORDER BY s.ordem"):
        por.setdefault(s["codigo"], []).append(s)
    return {k: l[0] for k, l in por.items() if len(l) == 1}, {k: l for k, l in por.items() if len(l) > 1}


def vinculos(c, servico):
    """{(obra, código): linha}. A obra que recebeu outra numa união herda o que já se sabia da que saiu."""
    r = {(v["serie"], v["codigo"]): dict(v) for v in c.execute("SELECT * FROM vinculos WHERE servico=?", (servico.chave,))}
    for u in c.execute("SELECT fica, sai FROM unioes WHERE situacao='unida'"):
        for (s, k), v in list(r.items()):
            if s == u["sai"]:
                r.setdefault((u["fica"], k), {**v, "serie": u["fica"], "nova": True})
    return r


_j = lambda t: json.loads(t) if t else None
_t = lambda x: json.dumps(x, ensure_ascii=False, sort_keys=True) if x else None


def trazer(c, serie, campos, agora):
    if "cap" in campos:
        C.por_ate(c, serie, campos["cap"], agora)
    for k in ("lista", "nota"):
        if k in campos:
            c.execute(f"UPDATE series SET {k}=? WHERE id=?", (campos[k], serie))
            Bi.anotar(c, serie, k)


def acertar(c, servico, la=None, so=None, agora=None, gravar=True):
    """Aplica a regra às obras ligadas. la: {código: item} do que acabou de ser lido (so: quais foram lidas); sem ele, vale o que já se sabia.
    Devolve [(código, o que mandar, o que está lá)] e quantas obras mudaram aqui."""
    agora, mandar, mudaram, tem = agora or time.time(), [], 0, vinculos(c, servico)
    for codigo, s in ligadas(c, servico)[0].items():
        v = tem.get((s["id"], codigo))
        li = la is not None and (so is None or codigo in so)
        if not v and not li:
            continue
        item = la.get(codigo) if li else _j(v["la"])
        r = decidir(aqui_de(s, servico), item, _j(v["base"]) if v else None)
        erro = _j(v["erro"]) if v else None
        if erro and erro.get("mandei") != r["mandar"]:
            erro = None  # mudou desde a recusa: vale tentar de novo
        if r["mandar"] and not erro:
            mandar.append((codigo, r["mandar"], item))
        if not gravar:
            continue
        novo = (_t(r["base"]), _t(item), _t(r["perguntar"]), _t(erro))
        if not v or v.get("nova") or novo != (v["base"], v["la"], v["perguntar"], v["erro"]):
            c.execute("INSERT OR REPLACE INTO vinculos VALUES (?,?,?,?,?,?,?,?)", (s["id"], servico.chave, codigo, *novo, agora))
        if r["trazer"]:
            trazer(c, s["id"], r["trazer"], agora)
            mudaram += 1
    return mandar, mudaram


def foi(c, servico, codigo, mandado, motivo, agora=None):
    """O serviço respondeu sobre uma obra: o que ele aceitou vira a base nova."""
    v = c.execute("SELECT * FROM vinculos WHERE servico=? AND codigo=? ORDER BY em DESC", (servico.chave, codigo)).fetchone()
    if not v:
        return
    if motivo is not None:
        c.execute("UPDATE vinculos SET erro=?, em=? WHERE serie=? AND servico=?", (_t({"motivo": motivo, "mandei": mandado}), agora or time.time(), v["serie"], servico.chave))
        return
    base, la = _j(v["base"]) or {}, _j(v["la"])
    if la is None:  # entrou inteira na lista de lá
        base, la = {"nota": None}, {"lista": None, "cap": 0, "nota": None, "volume": 0, "titulo": ""}
    base |= mandado
    base["escolhas"] = {k: x for k, x in (base.get("escolhas") or {}).items() if k not in mandado and k != "saiu"}
    if not base["escolhas"]:
        del base["escolhas"]
    c.execute("UPDATE vinculos SET base=?, la=?, erro=NULL, em=? WHERE serie=? AND servico=?", (_t(base), _t({**la, **mandado}), agora or time.time(), v["serie"], servico.chave))


def responder(c, servico, respostas, agora=None):
    """[{serie, campo, valores: [aqui, lá], fica: "aqui" ou "la"}]. Só vale se os dois valores ainda são os que a pessoa viu. Devolve quantas valeram."""
    agora, valeram = agora or time.time(), 0
    for x in respostas:
        v = c.execute("SELECT * FROM vinculos WHERE serie=? AND servico=?", (x.get("serie"), servico.chave)).fetchone()
        s = c.execute(f"SELECT s.*, EXISTS (SELECT 1 FROM caps k WHERE k.serie = s.id AND k.leitura = 'lido' AND k.temporada IS NOT NULL) AS por_temporada FROM series s WHERE s.id=? AND s.{servico.coluna}=? AND {ATIVAS}", (x.get("serie"), v["codigo"] if v else None)).fetchone()
        campo, valores = x.get("campo"), x.get("valores")
        perg = _j(v["perguntar"]) if v else None
        if not s or x.get("fica") not in ("aqui", "la") or (perg or {}).get(campo) != valores or aqui_de(s, servico)["cap" if campo == "saiu" else campo] != valores[0]:
            continue
        base = _j(v["base"]) or {}
        if x["fica"] == "aqui":
            base.setdefault("escolhas", {})[campo] = valores
        elif campo == "saiu":
            base = {"fora": 1, "cap": valores[0] or 0}
        else:
            base[campo] = valores[1]
            trazer(c, s["id"], {campo: valores[1]}, agora)
        del perg[campo]
        c.execute("UPDATE vinculos SET base=?, perguntar=?, em=? WHERE serie=? AND servico=?", (_t(base), _t(perg), agora, s["id"], servico.chave))
        valeram += 1
    return valeram


# ---------------------------------------------------------------- quem faz andar
class Sinc(Vigia):
    ESPERA, PRIMEIRA, JUNTAR = 300, 20, 15  # JUNTAR: espera a pessoa terminar de mexer antes de mandar

    def __init__(self, est):
        super().__init__(est)
        cofre = Cofre(est.dados / "contas")
        self.servicos = {s.chave: s for s in (MangaUpdates(cofre), MyAnimeList(cofre))}
        self.agora_ = {k: {"fazendo": False, "erro": None, "ate": 0, "lida": 0, "trazendo": None} for k in self.servicos}

    def conta(self, chave):
        x = Ac.ajuste(self.est.banco.ler(), CONTAS, {}).get(chave)
        return x if isinstance(x, dict) else {}

    def anotar(self, chave, **campos):
        with self.est.banco.gravar() as c:
            t = Ac.ajuste(c, CONTAS, {})
            t[chave] = {**(t.get(chave) or {}), **campos}
            Ac.guardar_ajuste(c, CONTAS, t)

    def volta(self, quais=None, ler=False):
        for k, s in self.servicos.items():
            if (quais is None or k in quais) and s.ligado() and not self.conta(k).get("vencida") and (ler or time.time() >= self.agora_[k]["ate"]):
                self._um(s, ler)

    def _um(self, s, ler):
        e, est = self.agora_[s.chave], self.est
        ler = ler or time.time() - e["lida"] > LER
        try:
            la, mudaram = None, 0
            if ler:
                e.update(fazendo=True)
                est.avisos.mandar("contas")
                la = s.lista(self.parar.is_set)
                if la is None:
                    return
                e["lida"] = time.time()
            with est.banco.gravar() as c:
                mandar, mudaram = acertar(c, s, la)
            if mandar and la is None:  # antes de mandar, olha como está lá agora
                e.update(fazendo=True)
                frescas = {m[0]: s.um(m[0]) for m in mandar} if len(mandar) <= POUCAS else s.lista(self.parar.is_set)
                if frescas is None:
                    return
                with est.banco.gravar() as c:
                    mandar, mais = acertar(c, s, frescas, {m[0] for m in mandar} if len(mandar) <= POUCAS else None)
                mudaram += mais
            o_que = {m[0]: m[1] for m in mandar}
            for codigo, motivo in s.mandar(mandar, self.parar.is_set):
                with est.banco.gravar() as c:
                    foi(c, s, codigo, o_que[codigo], motivo)
            if la is not None:
                self._de_fora(s, la)
            e.update(erro=None, ate=0)
            if ler or mandar:
                self.anotar(s.chave, ultima=time.time())
            if mudaram:
                est.avisos.mandar("mudou")
        except Vencido:
            if not s.ligado():  # a pessoa saiu da conta no meio
                return
            self.anotar(s.chave, vencida=True)
            est.avisos.mandar("recado", texto=f"O {s.nome} pediu para você entrar de novo. O que você ler continua anotado aqui.")
        except (ForaDoAr, Falha) as x:
            e.update(erro=f"O {s.nome} não respondeu. A Estante tenta de novo sozinha, e nada se perde.", ate=time.time() + getattr(x, "espera", 300))
            print(f"[contas] {s.chave}: {x}")
        finally:
            if e["fazendo"]:
                e["fazendo"] = False
                est.avisos.mandar("contas")

    def _de_fora(self, s, la):
        """O que está na lista de lá e em nenhuma obra daqui. Quando o nome bate, só sugere: quem liga é a pessoa."""
        c = self.est.banco.ler()
        ja = {r[0] for r in c.execute(f"SELECT {s.coluna} FROM series WHERE {s.coluna} > 0")}  # as que você tirou da estante também: elas não voltam sozinhas
        nomes = {}
        for r in c.execute(f"SELECT s.id, s.nome, n.nome AS outro FROM series s LEFT JOIN serie_nomes n ON n.serie = s.id WHERE {ATIVAS} AND coalesce(s.{s.coluna}, 0) = 0 ORDER BY s.ordem"):
            for x in (r["nome"], r["outro"]):
                if x:
                    nomes.setdefault(O._igual(x), {})[r["id"]] = 1
        self.anotar(s.chave, fora=[{"codigo": k, "titulo": x["titulo"], "lista": x["lista"], "cap": x["cap"], "nota": x["nota"], "parecidas": list(nomes.get(O._igual(x["titulo"]), ()))[:4]} for k, x in la.items() if k not in ja])

    # ------------------------------------------------------------ o que a pessoa pede
    def entrou(self, chave, usuario):
        with self.est.banco.gravar() as c:
            if (self.conta(chave).get("usuario") or usuario).casefold() != usuario.casefold():
                c.execute("DELETE FROM vinculos WHERE servico=?", (chave,))  # outra conta: o que se sabia da anterior não vale
            self.anotar(chave, usuario=usuario, vencida=False, desde=time.time(), fora=[])
        self.agora_[chave].update(erro=None, ate=0, lida=0)
        self.sincronizar(chave)

    def sincronizar(self, chave):
        def fazer():
            for _ in range(600):  # se já há uma volta andando, espera a vez
                if self.agora({chave}, True) or self.parar.wait(.5):
                    return
        threading.Thread(target=fazer, daemon=True).start()

    def ligar_obra(self, chave, serie, codigo):
        s = self.servicos[chave]

        def pode(c):
            if not c.execute(f"SELECT 1 FROM series s WHERE s.id=? AND {ATIVAS}", (serie,)).fetchone():
                raise NaoDa("Essa obra não está mais na estante.")
            tem = c.execute(f"SELECT nome FROM series s WHERE {s.coluna}=? AND id<>? AND {ATIVAS}", (codigo, serie)).fetchone()
            if tem:
                raise NaoDa(f"Essa já está ligada a {tem[0]}. Se forem a mesma obra, junte as duas.")
        pode(self.est.banco.ler())
        if chave == "mu":
            O.ligar_catalogo(self.est, serie, codigo)
        with self.est.banco.gravar() as c:
            pode(c)
            c.execute(f"UPDATE series SET {s.coluna}=? WHERE id=?", (codigo, serie))
            c.execute("DELETE FROM vinculos WHERE serie=? AND servico=?", (serie, chave))
            Bi.anotar(c, serie, s.coluna)
            t = Ac.ajuste(c, CONTAS, {})
            item = next((x for x in (t.get(chave) or {}).get("fora") or [] if x["codigo"] == codigo), None)
            if item:
                t[chave]["fora"].remove(item)
                Ac.guardar_ajuste(c, CONTAS, t)
                acertar(c, s, {codigo: {"volume": 0, **{k: item[k] for k in ("titulo", *CAMPOS)}}}, {codigo})
            else:
                self.agora_[chave]["lida"] = 0  # a próxima volta lê a lista de lá e descobre como ela está
        self.acordar()

    def desligar_obra(self, chave, serie):
        """Desfaz a ligação. O que está na lista de lá fica como está."""
        s = self.servicos[chave]
        with self.est.banco.gravar() as c:
            c.execute(f"UPDATE series SET {s.coluna}=NULL{', pagina_mu=NULL, nota_mu=NULL, votos_mu=NULL' if chave == 'mu' else ''} WHERE id=?", (serie,))
            c.execute("DELETE FROM vinculos WHERE serie=? AND servico=?", (serie, chave))
            Bi.anotar(c, serie, s.coluna)
        self.agora_[chave]["lida"] = 0

    def trazer_obras(self, chave, codigos):
        """Guarda na estante obras que só estão na lista de lá, uma por vez, com a lista, o capítulo e a nota."""
        s, e = self.servicos[chave], self.agora_[chave]
        itens = [x for x in self.conta(chave).get("fora") or [] if x["codigo"] in codigos]
        if not itens or e["trazendo"]:
            raise NaoDa("A Estante já está trazendo obras." if e["trazendo"] else "Escolha as obras antes.")
        e["trazendo"] = [0, len(itens)]

        def fazer():
            falhou = parou = 0
            try:
                for i, x in enumerate(itens):
                    if self.parar.is_set() or not self.est.banco:
                        parou = len(itens) - i
                        break
                    e["trazendo"] = [i, len(itens)]
                    self.est.avisos.mandar("contas")
                    try:
                        o = s.obra(self.est, x["codigo"])
                    except (Falha, ForaDoAr, Recusou):
                        falhou += 1
                        if falhou >= 5:
                            parou = len(itens) - i - 1
                            break
                        continue
                    with self.est.banco.gravar() as c:
                        if c.execute(f"SELECT 1 FROM series WHERE {s.coluna}=?", (x["codigo"],)).fetchone():
                            continue
                        novo = O.criar_obra(c, o)
                        trazer(c, novo, {k: x[k] for k in CAMPOS if x[k]}, time.time())
                        acertar(c, s, {x["codigo"]: {"volume": 0, **{k: x[k] for k in ("titulo", *CAMPOS)}}}, {x["codigo"]})
                        t = Ac.ajuste(c, CONTAS, {})
                        t[chave]["fora"] = [y for y in t[chave].get("fora") or [] if y["codigo"] != x["codigo"]]
                        Ac.guardar_ajuste(c, CONTAS, t)
                    try:
                        O._por_capa(self.est, novo, s.nome, lambda: s.capa(self.est, o))
                    except (ForaDoAr, Recusou):
                        pass
                    self.est.avisos.mandar("mudou")
            except Vencido:
                self.anotar(chave, vencida=True)
            except Exception:
                traceback.print_exc()
            finally:
                e["trazendo"] = None
                if q := falhou + parou:
                    self.est.avisos.mandar("recado", texto=f"{q} obras não vieram agora. Elas continuam na lista para trazer." if q > 1 else "Uma obra não veio agora. Ela continua na lista para trazer.")
                self.est.avisos.mandar("contas")
                if self.est.banco:
                    self.est.banco.soltar()
        threading.Thread(target=fazer, daemon=True).start()

    # ------------------------------------------------------------ o que a tela mostra
    def avisos(self, c):
        """O que a Leitura precisa dizer, sem abrir a tela das contas."""
        on = [k for k, s in self.servicos.items() if s.ligado()]
        perg = 0
        for k in on:
            perg += sum(len(json.loads(r[0])) for r in c.execute(f"SELECT v.perguntar FROM vinculos v JOIN series s ON s.id = v.serie AND s.{self.servicos[k].coluna} = v.codigo WHERE v.servico=? AND v.perguntar IS NOT NULL AND {ATIVAS}", (k,)))
        return {"perguntas": perg, "vencida": any(self.conta(k).get("vencida") for k in on)}

    def da_obra(self, c, o):
        r = []
        for k, s in self.servicos.items():
            on, codigo = s.ligado(), o[s.coluna] or None
            if on or codigo:
                v = c.execute("SELECT la, perguntar FROM vinculos WHERE serie=? AND servico=? AND codigo=?", (o["id"], k, codigo)).fetchone()
                r.append({"chave": k, "nome": s.nome, "ligada": on, "codigo": codigo, "la": _j(v["la"]) if v and on else None, "perguntas": bool(v and on and v["perguntar"])})
        return [x for x in r if x["codigo"] or x["chave"] != "mu"]  # sem código do MangaUpdates, a página já tem o "Achar no MangaUpdates"

    def situacao(self):
        c, r = self.est.banco.ler(), []
        for k, s in self.servicos.items():
            conta, e, ligada = self.conta(k), self.agora_[k], s.ligado()
            d = {"chave": k, "nome": s.nome, "ligada": ligada, "usuario": conta.get("usuario") if ligada else "", "vencida": ligada and bool(conta.get("vencida")), "fazendo": e["fazendo"], "erro": e["erro"], "trazendo": e["trazendo"], "ultima": conta.get("ultima")}
            if ligada:
                certas, repetidas = ligadas(c, s)
                vs = [v for (serie, cod), v in vinculos(c, s).items() if cod in certas and certas[cod]["id"] == serie]
                fora = conta.get("fora") or []
                d |= {"ligadas": len(certas), "la": sum(bool(v["la"]) for v in vs), "faltam": sum(not v["la"] and bool((_j(v["base"]) or {}).get("fora")) and bool(certas[v["codigo"]]["lista"]) for v in vs),
                      "perguntas": sum(len(_j(v["perguntar"])) for v in vs if v["perguntar"]), "esperando": len(acertar(c, s, gravar=False)[0]), "fora": len(fora), "iguais": sum(len(x["parecidas"]) == 1 for x in fora),
                      "repetidas": [[{"id": x["id"], "nome": x["nome"]} for x in l] for l in repetidas.values()],
                      "recusadas": [{"id": v["serie"], "nome": certas[v["codigo"]]["nome"], "motivo": _j(v["erro"])["motivo"]} for v in vs if v["erro"]]}
            if k == "mal":
                d["cliente"] = Ac.ajuste(c, CLIENTE) or ""
            r.append(d)
        return r

    def perguntas(self, chave):
        """Por grupo, para dar para responder várias iguais de uma vez."""
        s, c = self.servicos[chave], self.est.banco.ler()
        certas, grupos = ligadas(c, s)[0], {}
        for (serie, codigo), v in vinculos(c, s).items():
            if codigo not in certas or certas[codigo]["id"] != serie or not v["perguntar"]:
                continue
            for campo, (a, b) in _j(v["perguntar"]).items():
                g = campo if campo in ("saiu", "lista") else campo + ("_so_la" if not a else "_so_aqui" if not b else "_la" if b > a else "_aqui")
                grupos.setdefault(g, []).append({"serie": serie, "nome": certas[codigo]["nome"], "campo": campo, "valores": [a, b]})
        return grupos


def rotas(est, banco):
    bp = Blueprint("contas", __name__)
    si, api = est.sinc, "/api/contas"

    @bp.before_request
    def com_dados():
        banco()

    @bp.errorhandler(NaoDa)
    @bp.errorhandler(Recusou)
    def nao_da(e):
        return jsonify({"erro": str(e)}), 409

    @bp.errorhandler(Falha)
    def falha(e):
        return jsonify({"erro": str(e)}), 502

    @bp.errorhandler(ForaDoAr)
    def fora_do_ar(e):
        return jsonify({"erro": "O serviço não respondeu agora. Confira a internet e tente de novo daqui a pouco."}), 502

    @bp.errorhandler(Vencido)
    def vencido(e):
        return jsonify({"erro": "Entre de novo na conta."}), 409

    def corpo():
        b = request.get_json(silent=True)
        return b if isinstance(b, dict) else {}

    def qual(chave):
        if chave not in si.servicos:
            raise NaoDa("Essa conta não existe.")
        return si.servicos[chave]

    @bp.get(api)
    def ver():
        return jsonify(si.situacao())

    @bp.post(api + "/mu/entrar")
    def entrar():
        b = corpo()
        u, senha = str(b.get("usuario") or "").strip(), b.get("senha")
        if not u or not isinstance(senha, str) or not senha:
            raise NaoDa("Escreva o usuário e a senha.")
        si.entrou("mu", si.servicos["mu"].entrar(u, senha))
        return jsonify({"ok": True})

    @bp.post(api + "/mal/entrar")
    def comecar():
        b = corpo()
        cliente = str(b.get("cliente") or "").strip()
        if not cliente.isalnum() or not 16 <= len(cliente) <= 64:
            raise NaoDa("Cole o código do aplicativo (Client ID) como o MyAnimeList mostra, só com letras e números.")
        if b.get("aceito") is not True:
            raise NaoDa("Leia o que a Estante guarda e marque que concorda, antes de entrar.")
        with est.banco.gravar() as c:
            Ac.guardar_ajuste(c, CLIENTE, cliente)
        O.abrir_no_navegador(si.servicos["mal"].endereco(cliente, f"http://127.0.0.1:{request.environ['SERVER_PORT']}/volta/mal"))
        return jsonify({"ok": True})

    @bp.get("/volta/mal")
    def volta():
        """O navegador chega aqui vindo do MyAnimeList. Só conta com o segredo da entrada que a pessoa começou."""
        try:
            if request.args.get("error"):
                raise Recusou("Você não deu a permissão, então nada mudou.")
            si.entrou("mal", si.servicos["mal"].voltou(request.args.get("state", ""), request.args.get("code", "")))
            t, x = "Pronto, a conta está ligada.", "Pode fechar esta página e voltar para a Estante."
        except (Recusou, ForaDoAr, Vencido) as e:
            t, x = "A conta não foi ligada.", str(e) if isinstance(e, Recusou) else "O MyAnimeList não respondeu agora. Tente de novo daqui a pouco."
        return Response(f'<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Estante</title><body style="font:18px/1.5 system-ui;max-width:34em;margin:18vh auto;padding:0 24px"><h1 style="font-size:28px">{escape(t)}</h1><p>{escape(x)}</p>', mimetype="text/html", headers={"Cache-Control": "no-store"})

    @bp.post(api + "/<chave>/sair")
    def sair(chave):
        s = qual(chave)
        try:
            s.sair()
        except (ForaDoAr, Recusou, Vencido):
            pass  # o acesso já foi apagado daqui
        si.anotar(chave, vencida=False, fora=[])
        si.agora_[chave].update(erro=None, ate=0, lida=0)
        return jsonify({"ok": True})

    @bp.post(api + "/<chave>/sincronizar")
    def ja(chave):
        if not qual(chave).ligado():
            raise NaoDa("Entre na conta antes.")
        si.sincronizar(chave)
        return jsonify({"ok": True})

    @bp.get(api + "/<chave>/perguntas")
    def perguntas(chave):
        qual(chave)
        return jsonify(si.perguntas(chave))

    @bp.post(api + "/<chave>/responder")
    def respostas(chave):
        l, s = corpo().get("respostas"), qual(chave)
        if not isinstance(l, list) or not all(isinstance(x, dict) for x in l):
            raise NaoDa("Escolha qual valor fica.")
        with est.banco.gravar() as c:
            q = responder(c, s, l)
        est.avisos.mandar("mudou")
        si.acordar()
        return jsonify({"valeram": q})

    @bp.post(api + "/<chave>/por")
    def por(chave):
        """Põe na lista de lá as obras daqui que não estão nela."""
        s = qual(chave)
        with est.banco.gravar() as c:
            certas, q = ligadas(c, s)[0], 0
            for (serie, codigo), v in vinculos(c, s).items():
                b = _j(v["base"]) or {}
                if codigo in certas and certas[codigo]["id"] == serie and certas[codigo]["lista"] and not v["la"] and b.get("fora"):
                    c.execute("UPDATE vinculos SET base=?, erro=NULL WHERE serie=? AND servico=?", (_t({**b, "por": 1}), serie, chave))
                    q += 1
        si.sincronizar(chave)
        return jsonify({"quantas": q})

    @bp.get(api + "/<chave>/fora")
    def de_fora(chave):
        qual(chave)
        return jsonify(si.conta(chave).get("fora") or [])

    @bp.post(api + "/<chave>/trazer")
    def trazer_(chave):
        qual(chave)
        l = corpo().get("codigos")
        si.trazer_obras(chave, set(l) if isinstance(l, list) and all(type(x) is int for x in l) else set())
        return jsonify({"ok": True})

    @bp.post(api + "/<chave>/ligar")
    def ligar(chave):
        qual(chave)
        l = corpo().get("pares")
        if not isinstance(l, list) or not l or not all(isinstance(x, list) and len(x) == 2 and isinstance(x[0], str) and type(x[1]) is int for x in l):
            raise NaoDa("Escolha a obra antes.")
        for serie, codigo in l:
            si.ligar_obra(chave, serie, codigo)
        est.avisos.mandar("mudou")
        return jsonify({"ok": True})

    @bp.post(api + "/<chave>/desligar")
    def desligar(chave):
        qual(chave)
        si.desligar_obra(chave, str(corpo().get("serie")))
        est.avisos.mandar("mudou")
        return jsonify({"ok": True})

    @bp.get(api + "/mal/procurar")
    def procurar():
        t = request.args.get("texto", "").strip()
        if len(t) < 3:
            raise NaoDa("Escreva pelo menos três letras do nome.")
        return jsonify(si.servicos["mal"].procurar(t))

    return bp

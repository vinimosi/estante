"""A fila de downloads. Ela mora no banco: fechar a Estante no meio não perde nada, e uma página pronta nunca é pedida de novo.

Ritmo: 2 fontes ao mesmo tempo; em cada uma, 1 capítulo e 2 páginas. Se a fonte pede verificação, tudo dela para e a pessoa é avisada.
Situações: fila, baixando, pausado, erro e completo. Um capítulo só é "completo" com o CBZ pronto e conferido."""
import errno
import json
import os
import secrets
import shutil
import subprocess
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from flask import Blueprint, jsonify, request

from ..jogos import acervo as Ac
from ..jogos import pastas as P
from ..jogos import servico as jogos
from . import deposito as D
from . import imagens
from .motor import Falha
from .repositorios import NaoDa
from .servico import limpar

FONTES, PAGINAS = 2, 2
ESPERAS, ESPERAS_LIMITE = (2, 8, 30), (30, 60, 120)
SEGUIDAS = 3  # capítulos seguidos que falham até a fila deixar a fonte em paz
FOLGA, MAIS = 500 << 20, 60 << 20
INSISTE = ("rede", "prazo", "http", "limite", "motor", "imagem", "extensao", "mudou", "sumiu", "fora", "site")  # os outros não mudam por tentar de novo
PARA_TUDO = ("verificacao", "ausente", "desligada", "incompativel", "recusado", "sem_navegador", "abrir_site", "venceu")  # nenhum capítulo desta fonte vai dar certo agora
PASTA, PARADOS = "estante3.pasta_leitura", "estante3.downloads_parados"
FILA = "SELECT b.*, k.serie, o.fonte FROM baixados b JOIN caps k ON k.id = b.cap LEFT JOIN edicoes e ON e.id = b.edicao LEFT JOIN obra_fontes o ON o.id = e.obra_fonte"


class Parou(Exception):
    """A pessoa pausou ou cancelou, ou a Estante está fechando."""


class SemEspaco(Exception):
    pass


@contextmanager
def _no_disco():
    """Disco cheio e pasta que sumiu param a fila inteira: não é culpa do capítulo."""
    try:
        yield
    except OSError as e:
        if e.errno == errno.ENOSPC or getattr(e, "winerror", None) in (39, 112):
            raise SemEspaco("O disco encheu. Os downloads pararam, e as páginas prontas estão guardadas.") from None
        raise SemEspaco("A Estante não conseguiu gravar na pasta dos capítulos. Veja se o disco dela está ligado.") from None


class Downloads:
    def __init__(self, est):
        self.est, self.esperas, self.esperas_limite = est, ESPERAS, ESPERAS_LIMITE
        self._trava, self._acorda, self._vivo, self._segura = threading.RLock(), threading.Event(), False, 0
        self.ativos, self.motivo, self.achados, self.tarefa, self._avisado, self._seguidas = {}, None, {"fora": False, "soltos": [], "sobras": []}, None, 0, {}
        self._trava_aviso, self._guardados, self._marcado = threading.Lock(), {}, False  # os avisos de página que esperam a vez de ir para a tela

    # ---------------------------------------------------------------- pastas
    def pasta(self):
        p = Ac.ajuste(self.est.banco.ler(), PASTA)
        return Path(p) if isinstance(p, str) and p else self.est.dados / "Leitura"

    def _temp(self, b):
        return self.pasta() / D.TEMP / b["codigo"]

    def caminho(self, b):
        return self.pasta() / D.BAIXADOS / b["arquivo"]

    # ---------------------------------------------------------------- ligar, segurar e fechar
    def ligar(self):
        self._vivo = True
        self._recomecar()
        threading.Thread(target=self._andar, daemon=True).start()

    def _recomecar(self):
        """O que estava no meio quando a Estante fechou volta para a fila."""
        if self.est.banco:
            with self.est.banco.gravar() as c:
                c.execute("UPDATE baixados SET situacao='fila' WHERE situacao='baixando'")
            threading.Thread(target=self._conferir_quieto, daemon=True).start()
        self._acorda.set()

    def _conferir_quieto(self):
        try:
            self.conferir()
        except Exception as e:
            print(f"[baixar] a conferência não terminou: {type(e).__name__}: {e}")
        finally:
            if self.est.banco:
                self.est.banco.soltar()

    def segurar(self, espera=70):
        """Para tudo e espera cada um terminar: o banco ou a pasta vão ser trocados."""
        with self._trava:
            self._segura += 1
            ts = [a["thread"] for a in self.ativos.values()]
            for a in self.ativos.values():
                a["para"].set()
        ate = time.time() + espera
        for t in ts:
            t.join(max(0, ate - time.time()))
        return not any(t.is_alive() for t in ts)

    def soltar(self):
        with self._trava:
            self._segura -= 1
        self._recomecar()

    def fechar(self):
        self._vivo = False
        self.segurar(4)

    def trabalhando(self):
        if self.ativos or self.tarefa:
            return True
        return bool(self.est.banco and not self.motivo and not self.parados() and self.est.banco.ler().execute("SELECT 1 FROM baixados WHERE situacao='fila'").fetchone())

    def parados(self):
        return bool(Ac.ajuste(self.est.banco.ler(), PARADOS, False))

    def _avisar(self, sempre=True, **k):
        """Uma página pronta por vez é aviso demais: no máximo quatro por segundo. O que não pôde ir na hora vai em seguida, já com o número mais novo."""
        with self._trava_aviso:
            if sempre:  # a tela lê tudo de novo: o que esperava já não vale
                self._guardados.clear()
                self.est.avisos.mandar("baixou", **k)
                self._avisado = time.time()
                return
            self._guardados[k.get("id")] = k
            falta = self._avisado + .25 - time.time()
            if falta <= 0:
                self._mandar_guardados()
            elif not self._marcado:
                self._marcado = True
                t = threading.Timer(falta, self._na_hora)
                t.daemon = True
                t.start()

    def _na_hora(self):
        with self._trava_aviso:
            self._marcado = False
            self._mandar_guardados()

    def _mandar_guardados(self):
        for k in self._guardados.values():
            self.est.avisos.mandar("baixando", **k)
        if self._guardados:
            self._avisado = time.time()
        self._guardados.clear()

    # ---------------------------------------------------------------- quem é o próximo
    def _andar(self):
        while self._vivo:
            self._acorda.wait(5)
            self._acorda.clear()
            try:
                self._distribuir()
            except Exception as e:
                print(f"[baixar] a fila tropeçou: {type(e).__name__}: {e}")
            finally:
                if self.est.banco:
                    self.est.banco.soltar()

    def _distribuir(self):
        with self._trava:
            if self._segura or self.motivo or not self.est.banco or self.parados():
                return
            for b in self.est.banco.ler().execute(FILA + " WHERE b.situacao='fila' ORDER BY b.ordem, b.id").fetchall():
                ocupados = {a["grupo"] for a in self.ativos.values()}
                if len(ocupados) >= FONTES:
                    return
                grupo = self.est.fontes.grupo(b["fonte"]) if b["fonte"] else None
                if grupo in ocupados or b["id"] in self.ativos:
                    continue
                with self.est.banco.gravar() as c:
                    if not c.execute("UPDATE baixados SET situacao='baixando', erro=NULL WHERE id=? AND situacao='fila'", (b["id"],)).rowcount:
                        continue
                para = threading.Event()
                t = threading.Thread(target=self._um, args=(dict(b), grupo, para), daemon=True)
                self.ativos[b["id"]] = {"grupo": grupo, "para": para, "thread": t}
                t.start()

    def _um(self, b, grupo, para):
        erro, tudo = None, False
        try:
            self._baixar(b, para)
            self._seguidas[grupo] = 0
        except Parou:
            pass
        except SemEspaco as e:
            self.motivo = str(e)
        except Falha as f:
            erro, tudo = str(f), f.codigo in PARA_TUDO
            self._seguidas[grupo] = self._seguidas.get(grupo, 0) + 1
            if f.codigo == "cancelado":
                erro = None
            elif self._seguidas[grupo] >= SEGUIDAS:  # a fonte não está bem: os outros capítulos dela esperam a pessoa
                self._seguidas[grupo], tudo = 0, True
        except Exception as e:
            print(f"[baixar] {type(e).__name__}: {e}")
            erro = "Algo deu errado aqui dentro. O registro da Estante tem os detalhes."
        finally:
            try:
                with self.est.banco.gravar() as c:
                    c.execute("UPDATE baixados SET situacao=?, erro=? WHERE id=? AND situacao='baixando'", ("erro" if erro else "fila", erro, b["id"]))
                    if tudo:  # insistir com os outros capítulos seria teimar com o site
                        c.execute("UPDATE baixados SET situacao='pausado', erro=? WHERE situacao='fila' AND id IN (SELECT x.id FROM (" + FILA + ") x WHERE x.fonte=?)", (erro, b["fonte"]))
                    sumiu = not c.execute("SELECT 1 FROM baixados WHERE id=?", (b["id"],)).fetchone()
                if sumiu:  # cancelado enquanto baixava
                    shutil.rmtree(self._temp(b), ignore_errors=True)
            except Exception as e:
                print(f"[baixar] não consegui anotar: {type(e).__name__}: {e}")
            with self._trava:
                self.ativos.pop(b["id"], None)
            if self.est.banco:
                self.est.banco.soltar()
            self._acorda.set()
            self._avisar()

    # ---------------------------------------------------------------- um capítulo
    def _espaco(self, precisa=MAIS):
        base = self.pasta()
        if not base.is_dir() and base != self.est.dados / "Leitura":  # a que a pessoa escolheu sumiu: não cria outra vazia no lugar
            raise SemEspaco("A pasta dos capítulos não está no lugar. Se ela fica num disco de fora, ligue o disco e continue.")
        with _no_disco():
            if D.livre(base) < FOLGA + precisa:
                raise SemEspaco("Sobra pouco espaço no disco. Os downloads pararam; libere pelo menos 1 GB e continue.")

    def _baixar(self, b, para):
        e = b["edicao"] and self.est.banco.ler().execute("SELECT * FROM edicoes WHERE id=?", (b["edicao"],)).fetchone()
        if not e or not b["fonte"]:
            raise Falha("desligada")
        self._espaco()
        temp = self._temp(b)
        with _no_disco():
            temp.mkdir(parents=True, exist_ok=True)
        cap = {"url": e["chave"], "nome": e["nome"], "numero": None if e["numero"] is None else f"{e['numero']:g}", "memo": json.loads(e["memo"] or "null")}
        self._listar(b, cap, para)
        falhou = self._paginas(b, temp, para)
        if falhou and falhou.codigo not in PARA_TUDO + ("trancado",):  # o endereço das imagens pode ter vencido desde que a lista veio
            if self._listar(b, cap, para, de_novo=True):
                falhou = self._paginas(b, temp, para)
        if falhou:
            raise falhou
        if para.is_set():
            raise Parou
        self._fechar_capitulo(b, e, temp)

    def _listar(self, b, cap, para, de_novo=False):
        """A lista de páginas fica no banco. De novo: só se o endereço das que faltam mudou."""
        ler = lambda: self.est.banco.ler().execute("SELECT * FROM baixar_paginas WHERE baixado=? ORDER BY n", (b["id"],)).fetchall()
        tem = ler()
        if tem and not de_novo:
            return False
        l = self._insistir(lambda: limpar(self.est.fontes.pedir(b["fonte"], "paginas", {"capitulo": cap}, 40, para)), para)
        if not isinstance(l, list) or not all(isinstance(x, dict) for x in l) or len(l) > 3000:
            raise Falha("extensao", "lista de páginas estranha")
        if not l:
            raise Falha("vazio")
        novas = [(str(x.get("url") or ""), x.get("imagem") if isinstance(x.get("imagem"), str) else None) for x in l]
        if tem and [(x["url"], x["imagem"]) for x in tem] == novas:
            return False
        with self.est.banco.gravar() as c:
            self._existe(c, b)
            if len(tem) == len(novas):  # as prontas continuam valendo
                c.executemany("UPDATE baixar_paginas SET url=?, imagem=? WHERE baixado=? AND n=?", [(*x, b["id"], i) for i, x in enumerate(novas, 1)])
            else:
                c.execute("DELETE FROM baixar_paginas WHERE baixado=?", (b["id"],))
                c.executemany("INSERT INTO baixar_paginas (baixado, n, url, imagem) VALUES (?,?,?,?)", [(b["id"], i, *x) for i, x in enumerate(novas, 1)])
            c.execute("UPDATE baixados SET paginas=?2, prontas=(SELECT count(*) FROM baixar_paginas WHERE baixado=?1 AND arquivo IS NOT NULL) WHERE id=?1", (b["id"], len(novas)))
        return True

    @staticmethod
    def _existe(c, b):
        if not c.execute("SELECT 1 FROM baixados WHERE id=? AND situacao='baixando'", (b["id"],)).fetchone():
            raise Parou

    def _insistir(self, f, para):
        for i in range(len(self.esperas) + 1):
            if para.is_set():
                raise Parou
            try:
                return f()
            except Falha as e:
                if e.codigo == "cancelado" or para.is_set():
                    raise Parou from None
                if e.codigo not in INSISTE or i == len(self.esperas):
                    raise
                if para.wait((self.esperas_limite if e.codigo == "limite" else self.esperas)[i]):
                    raise Parou from None

    def _paginas(self, b, temp, para):
        """Baixa as que faltam, duas por vez. Devolve a falha que impediu, ou None."""
        faltam, falhas, tropeco, trava = [], [], [], threading.Lock()
        for p in self.est.banco.ler().execute("SELECT * FROM baixar_paginas WHERE baixado=? ORDER BY n", (b["id"],)).fetchall():
            if not (p["arquivo"] and self._confere(temp / p["arquivo"], p["sha256"])):
                faltam.append(dict(p))
        with self.est.banco.gravar() as c:  # anotada, mas o arquivo não está lá ou mudou
            c.executemany("UPDATE baixar_paginas SET arquivo=NULL WHERE baixado=? AND n=?", [(b["id"], p["n"]) for p in faltam])
            c.execute("UPDATE baixados SET prontas=paginas-? WHERE id=?", (len(faltam), b["id"]))
        faltam.reverse()

        def anda():
            try:
                while True:
                    with trava:
                        # duas páginas que não vieram: a fonte não está bem, e insistir em cada uma levaria muito tempo
                        if not faltam or tropeco or len(falhas) > 1 or any(f.codigo in PARA_TUDO for f in falhas):
                            return
                        p = faltam.pop()
                    try:
                        self._insistir(lambda: self._pagina(b, temp, p, para), para)
                    except Falha as f:
                        with trava:
                            falhas.append(f)
            except BaseException as e:
                tropeco.append(e)
            finally:
                self.est.banco.soltar()

        ts = [threading.Thread(target=anda, daemon=True) for _ in range(PAGINAS)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        if tropeco:
            raise next((e for e in tropeco if not isinstance(e, Parou)), tropeco[0])
        return next((f for f in falhas if f.codigo in PARA_TUDO), falhas[0] if falhas else None)

    @staticmethod
    def _confere(arq, sha):
        try:
            return D.resumo_do_arquivo(arq) == sha
        except OSError:
            return False

    def _pagina(self, b, temp, p, para):
        bruto = self.est.fontes.imagem(b["fonte"], p["url"], p["imagem"], 60, para)[0]
        ext, _, _ = imagens.conferir(bruto)
        nome = f"{p['n']:04}{ext}"
        with _no_disco():
            parte = temp / (nome + ".parte")
            parte.write_bytes(bruto)
            D.trocar(parte, temp / nome)
        with self.est.banco.gravar() as c:
            self._existe(c, b)
            c.execute("UPDATE baixar_paginas SET arquivo=?, sha256=? WHERE baixado=? AND n=?", (nome, D.resumo(bruto), b["id"], p["n"]))
            c.execute("UPDATE baixados SET prontas=prontas+1 WHERE id=?", (b["id"],))
            r = c.execute("SELECT prontas, paginas FROM baixados WHERE id=?", (b["id"],)).fetchone()
            self._avisar(False, id=b["id"], prontas=r[0], paginas=r[1])  # aqui dentro, uma página de cada vez: o número nunca anda para trás

    def _fechar_capitulo(self, b, e, temp):
        c = self.est.banco.ler()
        ps = [(p["arquivo"], p["sha256"]) for p in c.execute("SELECT * FROM baixar_paginas WHERE baixado=? ORDER BY n", (b["id"],))]
        k, s = c.execute("SELECT * FROM caps WHERE id=(SELECT cap FROM baixados WHERE id=?)", (b["id"],)).fetchone(), None
        s = k and c.execute("SELECT * FROM series WHERE id=?", (k["serie"],)).fetchone()
        if not s or not ps or any(not n for n, _ in ps):
            raise Parou
        tem_fonte = c.execute("SELECT * FROM obra_fontes WHERE id=?", (e["obra_fonte"],)).fetchone()
        info = D.comic_info({
            "Title": e["nome"], "Series": s["nome"], "Number": None if k["numero"] is None else f"{k['numero']:g}", "Volume": None if k["volume"] is None else f"{k['volume']:g}",
            "Writer": s["autor"], "Genre": ", ".join(r[0] for r in c.execute("SELECT valor FROM etiquetas WHERE tipo='serie' AND obra=? AND grupo='genero' ORDER BY ordem", (s["id"],))),
            "Web": json.loads(tem_fonte["dados"] or "{}").get("endereco"), "PageCount": len(ps), "LanguageISO": e["idioma"] or self.est.fontes.idioma(b["fonte"]) or None,
            "Manga": {"Mangá": "YesAndRightToLeft", "Manhwa": "No", "Manhua": "No"}.get(s["tipo"])})
        base = self.pasta()
        obra, arq = D.caber(base, D.pasta_da_obra(s["id"], s["nome"]), D.arquivo_do_capitulo(k, e["nome"], f"{b['fonte']}|{e['chave']}"))
        self._espaco(2 * sum((temp / n).stat().st_size for n, _ in ps))
        with _no_disco():
            destino = base / D.BAIXADOS / obra / arq
            i = 1
            if b["arquivo"] and destino == self.caminho(b) and destino.exists() and D.paginas_do_cbz(destino) != dict(ps):
                D.para_lixeira([destino])  # é o estragado, que a pessoa pediu para baixar de novo
            while destino.exists() and D.paginas_do_cbz(destino) != dict(ps):  # outro arquivo com o mesmo nome: nunca grava por cima
                i += 1
                destino = destino.with_name(f"{arq[:-4]} ({i}).cbz")
            havia = destino.exists()
            tamanho = D.fechar_cbz(temp, ps, info, destino)
        with self.est.banco.gravar() as g:
            if not g.execute("SELECT 1 FROM baixados WHERE id=?", (b["id"],)).fetchone() and not havia:
                destino.unlink(missing_ok=True)  # cancelado no último instante: o arquivo acabou de nascer
            self._existe(g, b)
            g.execute("UPDATE baixados SET situacao='completo', arquivo=?, bytes=?, paginas=?, prontas=?, erro=NULL, problema=NULL, pronto_em=? WHERE id=?",
                      (destino.relative_to(base / D.BAIXADOS).as_posix(), tamanho, len(ps), len(ps), time.time(), b["id"]))
            g.execute("DELETE FROM baixar_paginas WHERE baixado=?", (b["id"],))
        shutil.rmtree(temp, ignore_errors=True)

    # ---------------------------------------------------------------- o que a pessoa pede
    def pedir(self, serie, ids):
        """Põe capítulos na fila, cada um uma vez só."""
        r = {"entraram": 0, "ja": 0, "trancados": 0, "sem_fonte": 0}
        with self.est.banco.gravar() as c:
            ordem = c.execute("SELECT coalesce(max(ordem), 0) FROM baixados").fetchone()[0]
            for i in dict.fromkeys(ids):
                if not c.execute("SELECT 1 FROM caps WHERE id=? AND serie=?", (i, serie)).fetchone():
                    continue
                b = c.execute("SELECT * FROM baixados WHERE cap=? ORDER BY situacao='completo' DESC, id", (i,)).fetchone()
                if b and (b["situacao"] in ("fila", "baixando") or b["situacao"] == "completo" and not b["problema"]):
                    r["ja"] += 1
                    continue
                eds = [e for e in c.execute("SELECT e.*, o.fonte FROM edicoes e JOIN obra_fontes o ON o.id = e.obra_fonte WHERE e.cap=? AND e.na_fonte <> 'removido' ORDER BY e.na_fonte='disponivel' DESC, o.principal DESC, e.ordem", (i,))
                       if e["fonte"] != "pc" and "paginas" in self.est.fontes.sabe(e["fonte"])]
                e = next((e for e in eds if e["acesso"] != "trancado"), None)
                if not e:
                    r["trancados" if eds else "sem_fonte"] += 1
                    continue
                ordem += 1
                if b and b["edicao"] == e["id"]:
                    c.execute("UPDATE baixados SET situacao='fila', erro=NULL, problema=NULL, ordem=? WHERE id=?", (ordem, b["id"]))
                elif b and b["situacao"] != "completo":  # estava parado noutra fonte: as páginas de lá não servem para esta
                    c.execute("DELETE FROM baixar_paginas WHERE baixado=?", (b["id"],))
                    c.execute("UPDATE baixados SET situacao='fila', erro=NULL, edicao=?, codigo=?, paginas=NULL, prontas=0, ordem=? WHERE id=?", (e["id"], secrets.token_hex(8), ordem, b["id"]))
                else:
                    if b:
                        c.execute("DELETE FROM baixados WHERE id=?", (b["id"],))  # só o registro de um arquivo que não está mais inteiro
                    c.execute("INSERT INTO baixados (cap, edicao, situacao, ordem, codigo, prontas, pedido_em) VALUES (?,?,'fila',?,?,0,?)", (i, e["id"], ordem, secrets.token_hex(8), time.time()))
                r["entraram"] += 1
        self.acordar()
        return r

    def acordar(self):
        self._acorda.set()
        self._avisar()

    def pausar(self, ids=None):
        with self.est.banco.gravar() as c:
            if ids is None:
                Ac.guardar_ajuste(c, PARADOS, True)
            else:
                c.executemany("UPDATE baixados SET situacao='pausado', erro=NULL WHERE id=? AND situacao IN ('fila','baixando')", [(i,) for i in ids])
        with self._trava:
            for i, a in self.ativos.items():
                if ids is None or i in ids:
                    a["para"].set()
        self.acordar()

    def continuar(self, ids=None):
        with self.est.banco.gravar() as c:
            if ids is None:
                Ac.guardar_ajuste(c, PARADOS, False)
            else:
                c.executemany("UPDATE baixados SET situacao='fila', erro=NULL WHERE id=? AND situacao IN ('pausado','erro')", [(i,) for i in ids])
        self.motivo = None
        self.acordar()

    def confirmou(self, fontes):
        """A pessoa concluiu no WebView visível: o que parou por verificação/sessão volta para a fila."""
        if self.est.banco and fontes:
            erros = tuple(str(Falha(c)) for c in ("verificacao", "abrir_site", "venceu", "http"))
            l = [r[0] for r in self.est.banco.ler().execute(f"SELECT x.id FROM ({FILA}) x WHERE x.situacao IN ('erro','pausado') AND x.erro IN ({','.join('?' * len(erros))}) AND x.fonte IN ({','.join('?' * len(fontes))})", (*erros, *fontes))]
            if l:
                self.continuar(l)

    def cancelar(self, ids):
        """Tira da fila e apaga as páginas soltas. Quem quer guardar as páginas pausa."""
        with self.est.banco.gravar() as c:
            bs = [dict(b) for i in ids for b in c.execute("SELECT * FROM baixados WHERE id=? AND situacao<>'completo'", (i,))]
            for b in bs:
                c.execute("DELETE FROM baixar_paginas WHERE baixado=?", (b["id"],))
                c.execute("DELETE FROM baixados WHERE id=?", (b["id"],))
        with self._trava:
            andando = {i for i in self.ativos if i in {b["id"] for b in bs}}
            for i in andando:
                self.ativos[i]["para"].set()
        for b in bs:
            if b["id"] not in andando:  # quem está baixando limpa ao parar
                shutil.rmtree(self._temp(b), ignore_errors=True)
        self.acordar()

    def mover(self, i, para):
        """para: "topo", "cima", "baixo" ou "fim"."""
        with self.est.banco.gravar() as c:
            l = [r[0] for r in c.execute("SELECT id FROM baixados WHERE situacao='fila' ORDER BY ordem, id")]
            if i not in l or para not in ("topo", "cima", "baixo", "fim"):
                raise NaoDa("Esse capítulo não está mais na fila.")
            p = l.index(i)
            l.remove(i)
            l.insert({"topo": 0, "cima": max(0, p - 1), "baixo": p + 1, "fim": len(l)}[para], i)
            c.executemany("UPDATE baixados SET ordem=? WHERE id=?", [(n, x) for n, x in enumerate(l, 1)])
        self.acordar()

    def apagar(self, ids):
        """Manda os arquivos para a Lixeira. O que foi lido continua marcado."""
        c = self.est.banco.ler()
        bs = [b for i in ids for b in c.execute("SELECT * FROM baixados WHERE id=? AND situacao='completo'", (i,))]
        if not self.pasta().is_dir():
            raise NaoDa("A pasta dos capítulos não está no lugar.")
        try:
            D.para_lixeira([self.caminho(b) for b in bs])
        except OSError:
            raise NaoDa("O Windows não conseguiu mandar para a Lixeira. Veja se algum arquivo está aberto.") from None
        with self.est.banco.gravar() as g:
            for b in bs:
                if not self.caminho(b).exists():
                    g.execute("DELETE FROM baixados WHERE id=?", (b["id"],))
        for p in {self.caminho(b).parent for b in bs}:
            try:
                p.rmdir()  # só some se ficou vazia
            except OSError:
                pass
        self._avisar()
        return len(bs)

    def esquecer(self, ids):
        with self.est.banco.gravar() as c:
            c.executemany("DELETE FROM baixados WHERE id=? AND problema IS NOT NULL", [(i,) for i in ids])
        self._avisar()

    # ---------------------------------------------------------------- banco contra disco
    def conferir(self, fundo=False):
        """Compara o que está anotado com o que há na pasta. Só anota e mostra: nada é apagado. fundo: lê página por página."""
        base, c = self.pasta(), self.est.banco.ler()
        bs = c.execute("SELECT * FROM baixados WHERE situacao='completo'").fetchall()
        fora = not base.is_dir() and bool(bs)
        soltos, sobras = [], []
        if not fora:
            achou = {}
            for b in bs:
                p = self.caminho(b)
                x = D.olhar_cbz(p, b["bytes"])
                achou[b["id"]] = "estragado" if fundo and not x and len(D.paginas_do_cbz(p) or ()) != b["paginas"] else x
            with self.est.banco.gravar() as g:
                g.executemany("UPDATE baixados SET problema=? WHERE id=?", [(x, i) for i, x in achou.items()])
            nomes = {os.path.normcase(str(self.caminho(b))) for b in bs}
            soltos = sorted(str(p) for p in (base / D.BAIXADOS).rglob("*.cbz") if os.path.normcase(str(p)) not in nomes)
            codigos = {r[0] for r in c.execute("SELECT codigo FROM baixados WHERE situacao<>'completo'")}
            sobras = [p.name for p in (base / D.TEMP).iterdir() if p.name not in codigos] if (base / D.TEMP).is_dir() else []
        self.achados = {"fora": fora, "soltos": soltos, "sobras": sobras}
        self._avisar()
        return self.achados

    def limpar_sobras(self):
        """Pastas temporárias de capítulos que não estão mais na fila."""
        self.conferir()
        D.para_lixeira([self.pasta() / D.TEMP / n for n in self.achados["sobras"]])
        self.conferir()

    # ---------------------------------------------------------------- trabalhos longos: um por vez, em segundo plano
    def _comecar(self, nome, f):
        with self._trava:
            if self.tarefa:
                raise NaoDa("Espere a Estante terminar o que está fazendo com os capítulos.")
            self.tarefa = {"nome": nome, "feitos": 0, "total": 0}

        def anda():
            fim = {"certo": False, "texto": "Algo deu errado aqui dentro. O registro da Estante tem os detalhes."}
            try:
                fim = {"certo": True, "texto": f(self.tarefa)}
            except (NaoDa, SemEspaco) as e:
                fim["texto"] = str(e)
            except Exception as e:
                print(f"[baixar] {nome}: {type(e).__name__}: {e}")
            finally:
                self.tarefa = None
                if self.est.banco:
                    self.est.banco.soltar()
                self._avisar()
                self.est.avisos.mandar("recado", texto=fim["texto"])
        threading.Thread(target=anda, daemon=True).start()
        self._avisar()

    def _passo(self, t):
        t["feitos"] += 1
        self._avisar(False, tarefa=t)

    @staticmethod
    def _copiar(de, para):
        """Copia, confere byte por byte pelo resumo e só então dá o nome."""
        para.parent.mkdir(parents=True, exist_ok=True)
        parte = para.with_name(para.name + ".parte")
        sha = D.resumo_do_arquivo(de)
        shutil.copyfile(de, parte)
        if D.resumo_do_arquivo(parte) != sha:
            parte.unlink(missing_ok=True)
            raise NaoDa("Uma cópia não ficou igual ao original. Nada foi trocado; os arquivos de antes continuam valendo.")
        D.trocar(parte, para)
        return sha

    def mudar_pasta(self, nova):
        nova, velha = Path(nova), self.pasta()
        if not nova.is_dir() or nova.parent == nova:
            raise NaoDa("Escolha uma pasta, e não o disco inteiro.")
        if P.norm_path(nova) == P.norm_path(velha):
            raise NaoDa("Os capítulos já ficam nessa pasta.")
        if P.dentro(str(nova / "x"), [str(self.est.antiga)]):
            raise NaoDa("Essa pasta é da Estante 2. Escolha outra.")
        if P.dentro(str(nova), [str(velha)]) or P.dentro(str(velha), [str(nova)]):
            raise NaoDa("Escolha uma pasta que não esteja dentro da atual, nem a atual dentro dela.")

        def anda(t):
            if not self.segurar():
                self.soltar()
                raise NaoDa("Um download não parou a tempo. Tente de novo daqui a pouco.")
            try:
                bs = self.est.banco.ler().execute("SELECT * FROM baixados WHERE situacao='completo'").fetchall()
                tem = [b for b in bs if self.caminho(b).exists()]
                t["total"] = len(tem)
                with _no_disco():
                    if D.livre(nova) < FOLGA + sum(b["bytes"] or 0 for b in tem):
                        raise NaoDa("Não há espaço nessa pasta para os capítulos.")
                    for b in tem:
                        para = nova / D.BAIXADOS / b["arquivo"]
                        if para.exists() and D.resumo_do_arquivo(para) != D.resumo_do_arquivo(self.caminho(b)):
                            raise NaoDa("Nessa pasta já há um arquivo diferente com o mesmo nome. Nada foi trocado.")
                        if not para.exists():
                            self._copiar(self.caminho(b), para)
                        self._passo(t)
                    # as páginas soltas dos capítulos pela metade vão junto
                    for p in (velha / D.TEMP).iterdir() if (velha / D.TEMP).is_dir() else ():
                        shutil.copytree(p, nova / D.TEMP / p.name, dirs_exist_ok=True)
                with self.est.banco.gravar() as c:
                    Ac.guardar_ajuste(c, PASTA, str(nova))
                    Ac.guardar_ajuste(c, "estante3.pasta_leitura_antiga", str(velha) if tem else None)
                shutil.rmtree(velha / D.TEMP, ignore_errors=True)  # as páginas soltas já estão na pasta nova
            finally:
                self.soltar()
            return "Os capítulos agora ficam na pasta nova. Os da pasta antiga continuam lá até você decidir."
        self._comecar("Copiando para a pasta nova", anda)

    def apagar_antiga(self):
        """Só os arquivos que foram copiados e continuam iguais na pasta nova."""
        c = self.est.banco.ler()
        velha = Ac.ajuste(c, "estante3.pasta_leitura_antiga")
        if not velha:
            raise NaoDa("Não há pasta antiga para apagar.")
        velha = Path(velha)

        def anda(t):
            l = [(velha / D.BAIXADOS / b["arquivo"], self.caminho(b)) for b in self.est.banco.ler().execute("SELECT * FROM baixados WHERE situacao='completo'")]
            l = [x for x in l if x[0].exists()]
            t["total"], vai = len(l), []
            for a, b in l:
                if b.exists() and D.resumo_do_arquivo(a) == D.resumo_do_arquivo(b):
                    vai.append(a)
                self._passo(t)
            try:
                D.para_lixeira(vai)
            except OSError:
                raise NaoDa("O Windows não conseguiu mandar para a Lixeira. Veja se algum arquivo está aberto.") from None
            for p in [*{a.parent for a in vai}, velha / D.BAIXADOS]:
                try:
                    p.rmdir()
                except OSError:
                    pass
            with self.est.banco.gravar() as g:
                Ac.guardar_ajuste(g, "estante3.pasta_leitura_antiga", None)
            return "A pasta antiga foi para a Lixeira." if len(vai) == len(l) else "O que estava igual foi para a Lixeira. O que mudou ficou onde estava."
        self._comecar("Conferindo a pasta antiga", anda)

    # ---------------------------------------------------------------- os que a Estante 2 já tinha baixado
    @staticmethod
    def _quem_ficou(c, s):
        """A obra que está na estante, quando esta foi juntada a outra."""
        while r := c.execute("SELECT fica FROM unioes WHERE situacao='unida' AND sai=?", (s,)).fetchone():
            s = r[0]
        return s

    def da_antiga(self):
        """[(arquivo, série, número, quando, nome)] do que ainda não foi copiado. A pasta da Estante 2 só é lida."""
        c, base, l = self.est.banco.ler(), self.est.antiga / "baixados", []
        for r in c.execute("SELECT obra, valor FROM obra_dados WHERE tipo='serie' AND chave='baixados'").fetchall():
            s = self._quem_ficou(c, r["obra"])
            d = json.loads(r["valor"])
            for k, x in d.items() if isinstance(d, dict) else ():
                try:
                    n, p = float(k), base / r["obra"] / f"{k}.cbz"
                except ValueError:
                    continue
                if p.is_file() and not c.execute("SELECT 1 FROM baixados b JOIN caps k ON k.id = b.cap WHERE k.serie=? AND k.numero=? AND b.situacao='completo'", (s, n)).fetchone():
                    x = x if isinstance(x, dict) else {}
                    l.append((p, r["obra"], s, n, x.get("t") if isinstance(x.get("t"), (int, float)) else None, str(x.get("nome") or "")))
        return l

    def copiar_da_antiga(self):
        def anda(t):
            l, ruins = self.da_antiga(), 0
            t["total"], base = len(l), self.pasta()
            with _no_disco():
                if D.livre(base) < FOLGA + sum(x[0].stat().st_size for x in l):
                    raise NaoDa("Não há espaço para copiar os capítulos.")
            for p, obra, s, n, em, nome in l:
                ps = D.paginas_do_cbz(p)
                if not ps:
                    ruins += 1
                    self._passo(t)
                    continue
                c = self.est.banco.ler()
                serie = c.execute("SELECT * FROM series WHERE id=?", (s,)).fetchone()
                k = c.execute("SELECT * FROM caps WHERE serie=? AND numero=? ORDER BY temporada IS NOT NULL, id", (s, n)).fetchone()
                pasta, arq = D.caber(base, D.pasta_da_obra(s, serie["nome"]), D.arquivo_do_capitulo(k or {"temporada": None, "volume": None, "numero": n, "rotulo": nome}, nome, f"estante2|{obra}|{n:g}"))
                para = base / D.BAIXADOS / pasta / arq
                with _no_disco():
                    self._copiar(p, para)
                with self.est.banco.gravar() as g:
                    cap = k["id"] if k else g.execute("INSERT INTO caps (serie, numero, rotulo, leitura, leitura_de) VALUES (?,?,?,?,?)",
                                                      (s, n, nome or f"Capítulo {n:g}", *(("lido", "trazido") if n <= (serie["lido"] or -1) else ("nao_lido", None)))).lastrowid
                    g.execute("DELETE FROM baixados WHERE cap=? AND problema IS NOT NULL", (cap,))
                    g.execute("INSERT INTO baixados (cap, situacao, ordem, codigo, arquivo, bytes, paginas, prontas, pedido_em, pronto_em) VALUES (?,'completo',0,?,?,?,?,?,?,?)",
                              (cap, secrets.token_hex(8), para.relative_to(base / D.BAIXADOS).as_posix(), para.stat().st_size, len(ps), len(ps), em or time.time(), em or time.time()))
                self._passo(t)
            with self.est.banco.gravar() as g:  # a ligação com a WeebCentral que a Estante 2 usava para baixar
                for r in g.execute("SELECT o.obra, o.valor FROM obra_dados o JOIN series s ON s.id = o.obra WHERE o.tipo='serie' AND o.chave='weebcentral'").fetchall():
                    w = json.loads(r["valor"])
                    if isinstance(w, dict) and isinstance(w.get("id"), str) and w["id"]:
                        g.execute("INSERT OR IGNORE INTO obra_fontes (serie, fonte, chave, titulo, origem) VALUES (?,'weebcentral',?,?,'pessoa')", (self._quem_ficou(g, r["obra"]), w["id"], w.get("titulo") or None))
            self.est.avisos.mandar("mudou")
            certos = len(l) - ruins
            return (f"{certos} {'capítulo copiado' if certos == 1 else 'capítulos copiados'}. Os originais continuam na Estante 2."
                    + (f" {ruins} não {'abriu e ficou' if ruins == 1 else 'abriram e ficaram'} de fora." if ruins else ""))
        self._comecar("Copiando da Estante 2", anda)

    # ---------------------------------------------------------------- para a tela
    def situacao(self):
        c, base = self.est.banco.ler(), self.pasta()
        linhas = [dict(r) for r in c.execute("SELECT b.id, b.situacao, b.paginas, b.prontas, b.erro, b.problema, b.bytes, b.ordem, b.cap, k.serie, k.temporada, k.numero, k.rotulo, k.leitura, s.nome, o.fonte "
                                             "FROM baixados b JOIN caps k ON k.id = b.cap JOIN series s ON s.id = k.serie LEFT JOIN edicoes e ON e.id = b.edicao LEFT JOIN obra_fontes o ON o.id = e.obra_fonte ORDER BY b.situacao='baixando' DESC, b.ordem, b.id")]
        nomes = {f: self.est.fontes.nome(f) for f in {x["fonte"] for x in linhas} if f}
        obras = {}
        for x in linhas:
            x["jeito"] = {str(Falha(c)): c for c in ("verificacao", "abrir_site", "venceu", "http")}.get(x["erro"])
            x["jeito_fonte"], x["fonte"] = x["fonte"], nomes.get(x["fonte"])
            if x["situacao"] == "completo" and not x["problema"]:
                o = obras.setdefault(x["serie"], {"id": x["serie"], "nome": x["nome"], "capitulos": 0, "lidos": 0, "bytes": 0})
                o["capitulos"] += 1
                o["lidos"] += x["leitura"] == "lido"
                o["bytes"] += x["bytes"] or 0
        try:
            livre = D.livre(base)
        except OSError:
            livre = None
        antiga = self.da_antiga()
        return {"fila": [x for x in linhas if x["situacao"] in ("fila", "baixando", "pausado", "erro")], "problemas": [x for x in linhas if x["problema"]], "obras": sorted(obras.values(), key=lambda o: -o["bytes"]),
                "parados": self.parados(), "motivo": self.motivo, "tarefa": self.tarefa, "achados": {**self.achados, "soltos": self.achados["soltos"][:50], "quantos_soltos": len(self.achados["soltos"])},
                "pasta": str(base), "livre": livre, "antiga": Ac.ajuste(c, "estante3.pasta_leitura_antiga"), "copiar": {"capitulos": len(antiga), "bytes": sum(x[0].stat().st_size for x in antiga)}}


def dos_capitulos(c, serie):
    """{capítulo: o download dele}, para a página da obra."""
    return {r["cap"]: {"id": r["id"], "situacao": r["problema"] or r["situacao"], "paginas": r["paginas"], "prontas": r["prontas"], "erro": r["erro"]}
            for r in c.execute("SELECT b.* FROM baixados b JOIN caps k ON k.id = b.cap WHERE k.serie=? ORDER BY b.situacao='completo'", (serie,))}


def rotas(est, banco):
    bp = Blueprint("downloads", __name__, url_prefix="/api/downloads")
    d = est.downloads

    @bp.errorhandler(NaoDa)
    def nao_da(e):
        return jsonify({"erro": str(e)}), 409

    @bp.before_request
    def com_dados():
        banco()

    def corpo():
        b = request.get_json(silent=True)
        return b if isinstance(b, dict) else {}

    def ids(obrigatorio=True):
        l = corpo().get("ids")
        if l is None and not obrigatorio:
            return None
        if not isinstance(l, list) or not all(type(i) is int for i in l):
            raise NaoDa("Escolha os capítulos antes.")
        return l

    @bp.get("")
    def tudo():
        return jsonify(d.situacao())

    @bp.post("/pedir")
    def pedir():
        s, l, quais = corpo().get("serie"), corpo().get("caps"), corpo().get("quais")
        if quais in ("nao_lidos", "proximos"):
            l = [r[0] for r in banco().execute("SELECT k.id FROM caps k WHERE k.serie=? AND k.leitura<>'lido' AND EXISTS (SELECT 1 FROM edicoes e JOIN obra_fontes o ON o.id = e.obra_fonte WHERE e.cap = k.id AND e.na_fonte='disponivel' "
                                               "AND coalesce(e.acesso, '')<>'trancado' AND o.fonte NOT LIKE 'site:%') AND NOT EXISTS (SELECT 1 FROM baixados b WHERE b.cap = k.id AND b.problema IS NULL) ORDER BY coalesce(k.temporada, 1), k.numero IS NULL, k.numero, k.id", (s,))]
            l = l[:5] if quais == "proximos" else l
        if not isinstance(l, list) or not all(type(i) is int for i in l):
            raise NaoDa("Escolha os capítulos antes.")
        return jsonify(d.pedir(s, l))

    @bp.post("/pausar")
    def pausar():
        d.pausar(ids(False))
        return jsonify({"ok": True})

    @bp.post("/continuar")
    def continuar():
        d.continuar(ids(False))
        return jsonify({"ok": True})

    @bp.post("/cancelar")
    def cancelar():
        d.cancelar(ids())
        return jsonify({"ok": True})

    @bp.post("/mover")
    def mover():
        d.mover(corpo().get("id"), corpo().get("para"))
        return jsonify({"ok": True})

    @bp.post("/apagar")
    def apagar():
        b = corpo()
        if b.get("serie"):
            so = " AND k.leitura='lido'" if b.get("lidos") else ""
            return jsonify({"foram": d.apagar([r[0] for r in banco().execute(f"SELECT b.id FROM baixados b JOIN caps k ON k.id = b.cap WHERE k.serie=? AND b.situacao='completo'{so}", (b["serie"],))])})
        return jsonify({"foram": d.apagar(ids())})

    @bp.post("/esquecer")
    def esquecer():
        d.esquecer(ids())
        return jsonify({"ok": True})

    @bp.post("/conferir")
    def conferir():
        d._comecar("Conferindo os capítulos", lambda t: d.conferir(True) and "A conferência terminou.")
        return jsonify({"ok": True})

    @bp.post("/sobras")
    def sobras():
        d.limpar_sobras()
        return jsonify({"ok": True})

    @bp.post("/pasta")
    def pasta():
        p = jogos.escolher("pasta", "Escolha onde guardar os capítulos baixados")
        if not p:
            return jsonify({"desistiu": True})
        d.mudar_pasta(p)
        return jsonify({"ok": True})

    @bp.post("/pasta/antiga")
    def antiga():
        if corpo().get("deixar"):
            with est.banco.gravar() as c:
                Ac.guardar_ajuste(c, "estante3.pasta_leitura_antiga", None)
        else:
            d.apagar_antiga()
        return jsonify({"ok": True})

    @bp.post("/copiar")
    def copiar():
        d.copiar_da_antiga()
        return jsonify({"ok": True})

    @bp.post("/mostrar")
    def mostrar():
        """Abre a pasta no Explorador, com o arquivo escolhido."""
        b = banco().execute("SELECT * FROM baixados WHERE id=? AND situacao='completo'", (corpo().get("id"),)).fetchone()
        p = d.caminho(b) if b else d.pasta()
        if not p.exists():
            raise NaoDa("Isso não está mais no lugar." if b else "A pasta ainda não existe: ela nasce no primeiro download.")
        mostrar_no_explorador(p)
        return jsonify({"ok": True})

    return bp


def mostrar_no_explorador(p):
    subprocess.Popen(["explorer", str(p)] if p.is_dir() else f'explorer /select,"{p}"')

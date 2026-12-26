"""Capítulos novos pelo MangaUpdates, para as obras lidas em sites do navegador ou ainda sem fonte: elas não têm uma lista que a Estante possa olhar.
De hora em hora, uma página só, com os lançamentos recentes de todas as obras do mundo. Entre uma e outra, obra por obra, no ritmo de cada uma,
para pegar o que escapou e saber se ela acabou. As obras com fonte própria ficam de fora: nelas vale o que a fonte tem."""
import re
import time

from ..jogos import acervo as Ac
from . import catalogo as Ca
from . import novos as N
from . import obras as O
from .motor import Falha
from .vigia import Vigia

HORA, POR_VOLTA = 3600, 200
SEM_FONTE = "NOT EXISTS (SELECT 1 FROM obra_fontes f WHERE f.serie = s.id AND f.fonte NOT LIKE 'site:%')"
SEUS = {"nome": "nome", "autor": "autor", "publicacao": "situacao", "descricao": "descricao"}  # o que a pessoa pode escrever, e o nome disso no catálogo


def recentes(catalogo):
    """{obra do MangaUpdates: o maior capítulo que saiu}. "12-13" conta como 13."""
    r = {}
    for x in catalogo.lancamentos():
        serie = ((x.get("metadata") or {}).get("series") or {}).get("series_id") if isinstance(x, dict) else None
        ns = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", str((x.get("record") or {}).get("chapter") or ""))] if serie else []
        if ns:
            r[serie] = max(r.get(serie, 0), *ns)
    return r


def subiu(c, serie, n, agora, avisar=True):
    """Saiu o capítulo n. True se é novidade para a pessoa."""
    s = c.execute("SELECT lido, disponivel FROM series WHERE id=?", (serie,)).fetchone()
    if not n or s["disponivel"] is not None and n <= s["disponivel"]:
        return False
    c.execute("UPDATE series SET disponivel=? WHERE id=?", (n, serie))
    if not avisar or s["disponivel"] is None or s["lido"] is not None and n <= s["lido"]:
        return False
    c.execute("UPDATE series SET novo_desde=? WHERE id=?", (agora, serie))
    c.execute("INSERT INTO novidades (serie, capitulo, em, aqui) VALUES (?,?,?,1)", (serie, n, agora))
    return True


def renovar(est, serie, tudo=False):
    """Lê a obra de novo no MangaUpdates: se acabou, a nota e até onde saiu. Com tudo, também o resumo, o autor, os gêneros, os outros nomes e a capa.
    O que a pessoa escreveu ou escolheu não muda, nem o nome da obra. Devolve se há capítulo novo."""
    s = est.banco.ler().execute(f"SELECT s.*, {SEM_FONTE} AS sem_fonte FROM series s WHERE id=? AND tirada_em IS NULL", (serie,)).fetchone()
    if not s or not s["mu_id"]:
        raise O.NaoDa("Esta obra não está ligada ao MangaUpdates.")
    if tudo:
        est.catalogo.esquecer(s["mu_id"])
    o, agora = est.catalogo.obra(s["mu_id"]), time.time()
    with est.banco.gravar() as c:
        dela = {r[0] for r in c.execute("SELECT campo FROM mudancas WHERE jogo=?", ("serie:" + serie,))}
        poe = {"verificado_em": agora, "publicacao": o["situacao"], "traducao_completa": o["traduzida"], "nota_mu": o["nota"], "votos_mu": o["votos"]}
        if tudo:
            poe |= {"descricao": o["descricao"], "autor": o["autor"], "tipo": o["tipo"], "ano": o["ano"], "pagina_mu": o["pagina"]}
        poe = {k: x for k, x in poe.items() if x is not None and k not in dela}
        c.execute(f"UPDATE series SET {', '.join(k + '=?' for k in poe)} WHERE id=?", (*poe.values(), serie))
        if tudo:
            if o["outros_nomes"]:
                c.execute("DELETE FROM serie_nomes WHERE serie=?", (serie,))
            if o["generos"]:
                c.execute("DELETE FROM etiquetas WHERE tipo='serie' AND obra=? AND grupo='genero'", (serie,))
            O.nomes_e_generos(c, serie, o)
        novo = bool(s["sem_fonte"]) and subiu(c, serie, o["ultimo"], agora, bool(s["verificado_em"]))
    if tudo and o["capa"] and not s["capa_manual"] and "capa" not in dela:
        O.por_capa(est, serie, "MangaUpdates", lambda: est.catalogo.capa(o["capa"])[0])
    return novo


def vencidas(c, horas, agora, tentadas={}):
    """As obras que já vale olhar no MangaUpdates, as que a pessoa está lendo primeiro."""
    saiu, r = N.lancamentos(c), []
    for s in c.execute(f"SELECT s.id, s.lista, s.lido_em, coalesce(s.verificado_em, 0) AS visto FROM series s WHERE s.mu_id IS NOT NULL AND {SEM_FONTE} AND {N.PODE_TER_NOVO}"):
        if max(s["visto"], tentadas.get(s["id"], 0)) < agora - horas * 3600 and N.na_hora(saiu.get(s["id"], ()), s["visto"], agora):
            r.append((s["lista"] != "Lendo", -sum(t > agora - 60 * 86400 for t in saiu.get(s["id"], ())), -(s["lido_em"] or 0), s["id"]))
    return [x[-1] for x in sorted(r)]


class Lancamentos(Vigia):
    ESPERA, PRIMEIRA = 600, 40

    def __init__(self, est):
        super().__init__(est)
        self._recentes, self._tentadas, self.pediu = 0, {}, False

    def volta(self):
        est, pediu, self.pediu = self.est, self.pediu, False
        h, achou = est.novos.horas(), 0
        if not h and not pediu:
            return
        try:
            if pediu or time.time() - self._recentes > HORA:
                m, self._recentes = recentes(est.catalogo), time.time()
                with est.banco.gravar() as c:
                    for s in c.execute(f"SELECT s.id, s.mu_id FROM series s WHERE s.mu_id IS NOT NULL AND {SEM_FONTE} AND NOT s.guardada AND s.tirada_em IS NULL").fetchall():
                        achou += subiu(c, s["id"], m.get(s["mu_id"]), time.time())
                if achou:
                    est.avisos.mandar("mudou")
            for i, s in enumerate(vencidas(est.banco.ler(), h or 12, time.time(), self._tentadas)[:POR_VOLTA]):
                if self.parar.is_set():
                    break
                self._tentadas[s] = time.time()
                try:
                    achou += renovar(est, s)
                except O.NaoDa:
                    continue
                except Falha as f:
                    if f.codigo in ("rede", "prazo", "limite"):
                        self._tentadas.pop(s, None)
                        raise
                if i % 20 == 19:
                    est.avisos.mandar("mudou")
        except Falha as f:  # sem internet, ou o MangaUpdates pediu calma: a próxima volta continua daqui
            print("[lancamentos]", f)
            if pediu and not achou:
                est.avisos.mandar("recado", texto=f"Não deu para procurar capítulos novos: {str(f)[0].lower()}{str(f).split('.')[0][1:]}. A Estante tenta de novo sozinha.")
        if achou:
            est.avisos.mandar("mudou")
            est.avisos.mandar("recado", texto=f"{achou} obras têm capítulo novo." if achou > 1 else "Uma obra tem capítulo novo.")

"""Procurar capítulos novos sozinha, no ritmo de cada obra: perto de quando o próximo costuma sair, e pelo menos uma vez por semana.
Só as fontes ligadas à obra são olhadas, uma obra de cada vez. Uma fonte que falha é deixada em paz até a próxima volta."""
import json
import time

from ..jogos import acervo as Ac
from . import obras
from .vigia import Vigia

JUNTOS = 6 * 3600                          # capítulos que saem com menos de 6 horas de diferença contam como um lançamento só
RITMO_MIN, RITMO_MAX = 86400, 28 * 86400
OLHAR_AO_MENOS, PARADA_OLHAR = 7 * 86400, 3 * 86400  # parada: sem nada novo há mais de 3 ritmos
HORAS, AJUSTE, PAUSA = (0, 6, 12, 24), "estante3.procurar_novos", 2


def ritmo(quando):
    """(intervalo típico entre os lançamentos, quando foi o último). Sem pelo menos três lançamentos, o intervalo é None."""
    eventos = []
    for t in sorted(quando):
        if not eventos or t - eventos[-1] >= JUNTOS:
            eventos.append(t)
    eventos = eventos[-9:]
    if len(eventos) < 3:
        return None, eventos[-1] if eventos else None
    vaos = sorted(b - a for a, b in zip(eventos, eventos[1:]))
    return min(max(vaos[len(vaos) // 2], RITMO_MIN), RITMO_MAX), eventos[-1]


def na_hora(quando, visto, agora):
    r, ultimo = ritmo(quando)
    if not r or agora - visto >= OLHAR_AO_MENOS:
        return True
    if agora > ultimo + 3 * r:
        return agora - visto >= PARADA_OLHAR
    return agora >= ultimo + .8 * r


def lancamentos(c):
    """{obra: [quando saiu cada capítulo novo]}, com o que a Estante 2 já tinha aprendido."""
    r = {}
    for s, t in c.execute("SELECT serie, em FROM novidades WHERE em IS NOT NULL"):
        r.setdefault(s, []).append(t)
    for s, v in c.execute("SELECT obra, valor FROM obra_dados WHERE tipo='serie' AND chave='lancamentos'"):
        r.setdefault(s, []).extend(x[1] for x in json.loads(v) or [] if isinstance(x, list) and len(x) == 2)
    return r


PODE_TER_NOVO = ("NOT s.guardada AND s.tirada_em IS NULL AND NOT coalesce(s.escondido, 0) AND coalesce(s.lista, '') NOT IN ('Terminado', 'Larguei') AND coalesce(s.publicacao, '') <> 'Cancelada' "
                 "AND NOT (coalesce(s.publicacao, '') = 'Completa' AND coalesce(s.traducao_completa, coalesce(s.lista, '') <> 'Lendo'))")


def vencidas(c, horas, agora, tentadas={}):
    """As obras que já vale olhar, as que a pessoa está lendo primeiro. Terminadas, largadas, canceladas e com a tradução completa ficam de fora."""
    saiu, r = lancamentos(c), []
    for s in c.execute("SELECT s.id, s.lista, s.lido_em, min(coalesce(o.vista_em, 0)) AS visto FROM series s JOIN obra_fontes o ON o.serie = s.id WHERE o.fonte NOT LIKE 'site:%' AND " + PODE_TER_NOVO + " GROUP BY s.id"):
        visto = max(s["visto"], tentadas.get(s["id"], 0))
        if visto < agora - horas * 3600 and na_hora(saiu.get(s["id"], ()), s["visto"], agora):
            r.append((s["lista"] != "Lendo", -sum(t > agora - 60 * 86400 for t in saiu.get(s["id"], ())), -(s["lido_em"] or 0), s["id"]))
    return [x[-1] for x in sorted(r)]


class Novos(Vigia):
    ESPERA, PRIMEIRA = 900, 60

    def __init__(self, est):
        super().__init__(est)
        self._tentadas, self.conta, self.pediu = {}, None, False  # conta: [feitas, total] enquanto procura

    def horas(self):
        h = Ac.ajuste(self.est.banco.ler(), AJUSTE)
        return h if h in HORAS else 12

    def volta(self):
        h, pediu, self.pediu = self.horas(), self.pediu, False
        ids = vencidas(self.est.banco.ler(), 1 if pediu else h, time.time(), {} if pediu else self._tentadas) if h or pediu else []
        achou, vistas, cansadas, sem_rede = 0, 0, set(), set()
        for i, s in enumerate(ids):
            if self.parar.is_set() or not (pediu or self.horas()):
                break
            self.conta = [i, len(ids)]
            self._tentadas[s] = time.time()
            r = obras.atualizar(self.est, s, cansadas, avisar=False)
            cansadas |= {f["id"] for f in r["falhas"]}  # caiu ou pediu verificação: insistir com as outras obras só atrapalha
            sem_rede |= {f["id"] for f in r["falhas"] if f["codigo"] in ("rede", "prazo")}
            vistas += r["vistas"]
            quais = {f["id"] for f in r["falhas"]} | set(r["puladas"])
            if not r["vistas"] and quais and quais <= sem_rede:
                self._tentadas.pop(s, None)  # ninguém respondeu, talvez por falta de internet: não conta como olhada, e a próxima volta tenta de novo
                if not r["falhas"]:
                    continue  # nada saiu para a internet: não há por que esperar
            achou += bool(r["novos"])
            if r["novos"]:
                self.est.avisos.mandar("mudou")
            self.parar.wait(PAUSA)
        self.conta = None
        if achou:
            self.est.avisos.mandar("recado", texto=f"{achou} obras têm capítulo novo." if achou > 1 else "Uma obra tem capítulo novo.")
        elif pediu and sem_rede and not vistas:
            self.est.avisos.mandar("recado", texto="Não deu para procurar capítulos novos: ninguém respondeu. Veja a internet. A Estante tenta de novo sozinha.")

"""Procurar um nome em várias fontes ao mesmo tempo. Cada uma responde quando pode; a que demora é cortada sem atrapalhar as outras."""
import threading
import time

from .motor import Falha
from .servico import limpar

PRAZO, VALE, JUNTAS = 20, 600, 5


class Pesquisa:
    def __init__(self, fontes, avisos):
        self.fontes, self.avisos = fontes, avisos
        self._trava, self._n, self.atual, self._guardadas = threading.Lock(), 0, None, {}

    def comecar(self, titulos, quais):
        """titulos: o nome procurado e, se ele não achar nada, até mais dois. Uma procura nova abandona a anterior."""
        with self._trava:
            self._largar()
            self._n += 1
            b = {"id": self._n, "texto": titulos[0], "titulos": titulos[:3], "para": threading.Event(), "vagas": threading.Semaphore(JUNTAS),
                 "fontes": [{"fonte": f, "nome": self.fontes.nome(f), "idioma": self.fontes.idioma(f), "situacao": "procurando", "obras": [], "erro": None, "com": titulos[0]} for f in quais]}
            self.atual = b
        for f in b["fontes"]:
            self._soltar(b, f)
        return b["id"]

    def _soltar(self, b, f):
        threading.Thread(target=self._uma, args=(b, f), daemon=True).start()

    def _largar(self):
        b = self.atual
        if b:
            b["para"].set()
            for f in b["fontes"]:
                if f["situacao"] == "procurando":
                    f["situacao"] = "parada"

    def parar(self):
        with self._trava:
            self._largar()
        self.avisos.mandar("procura")

    def de_novo(self, fonte):
        with self._trava:
            b = self.atual
            f = next((f for f in b["fontes"] if f["fonte"] == fonte and f["situacao"] != "procurando"), None) if b else None
            if not f:
                return
            if b["para"].is_set():
                b["para"] = threading.Event()
            f.update(situacao="procurando", erro=None, codigo=None)
        self._soltar(b, f)

    def _uma(self, b, f):
        para = b["para"]
        while not b["vagas"].acquire(timeout=.05):
            if para.is_set():
                return
        try:
            obras, com = [], b["texto"]
            for t in b["titulos"]:
                obras = self._pedir(f["fonte"], t, para)
                if obras:
                    com = t
                    break
            novo = {"situacao": "pronta", "obras": obras, "com": com}
        except Falha as e:
            novo = {"situacao": "falhou", "erro": str(e), "codigo": e.codigo}
        except Exception as e:  # uma fonte com resposta estranha não derruba as outras
            print(f"[fontes] {f['fonte']} respondeu algo estranho: {type(e).__name__}: {e}")
            novo = {"situacao": "falhou", "erro": str(Falha("extensao"))}
        finally:
            b["vagas"].release()
        with self._trava:
            if para.is_set():
                return
            f.update(novo)
        self.avisos.mandar("procura")

    def _pedir(self, fonte, t, para):
        chave, agora = (self.fontes.vez, fonte, t), time.time()
        with self._trava:
            tem = self._guardadas.get(chave)
        if tem and agora - tem[0] < VALE:
            return tem[1]
        for tenta in (1, 2):
            try:
                r = limpar(self.fontes.pedir(fonte, "buscar", {"texto": t, "pagina": 1}, PRAZO, para))
                break
            except Falha as e:
                if e.codigo != "motor" or tenta == 2:  # o motor parou, talvez por causa de outra fonte: uma tentativa a mais
                    raise
        obras = [o for o in r["obras"] if isinstance(o, dict) and isinstance(o.get("url"), str)][:40]
        with self._trava:
            self._guardadas = {k: x for k, x in self._guardadas.items() if agora - x[0] < VALE} | {chave: (agora, obras)}
        return obras

    def situacao(self):
        with self._trava:
            b = self.atual
            return {"id": b["id"], "texto": b["texto"], "fontes": [dict(f) for f in b["fontes"]]} if b else None

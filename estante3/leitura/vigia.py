"""Um trabalho que anda sozinho em segundo plano, um por vez, e que sabe parar para os dados serem trocados."""
import threading
import time
import traceback


class Vigia:
    ESPERA, PRIMEIRA, JUNTAR, VEZ = 300, 30, 0, .5  # segundos entre as voltas, até a primeira, depois de ser chamado, e até tentar de novo se a vez está ocupada

    def __init__(self, est):
        self.est, self.fazendo, self.parar = est, threading.Lock(), threading.Event()
        self._chama, self._linha = threading.Event(), None

    def ligar(self):
        if not self._linha:
            self._linha = threading.Thread(target=self._andar, daemon=True)
            self._linha.start()

    def acordar(self):
        self._chama.set()

    def _andar(self):
        chamado = self._chama.wait(self.PRIMEIRA)
        while True:
            self._chama.clear()
            while not self.agora() and chamado:  # quem está com a vez pode já ter passado do que mudou: o chamado espera, não se perde
                time.sleep(self.VEZ)
            chamado = self._chama.wait(self.ESPERA)
            if chamado:
                self.parar.wait(self.JUNTAR)

    def agora(self, *a):
        """Uma volta. False se já há uma andando ou se a Estante está sem dados."""
        if self.parar.is_set() or not self.fazendo.acquire(blocking=False):
            return False
        try:
            if self.est.banco and not self.parar.is_set():
                self.volta(*a)
            return True
        except Exception:  # nunca derruba o programa; a próxima volta tenta de novo
            traceback.print_exc()
            return True
        finally:
            if self.est.banco:
                self.est.banco.soltar()
            self.fazendo.release()

    def volta(self):
        raise NotImplementedError

    def segurar(self, prazo=60):
        """Para no próximo passo e não recomeça até soltar()."""
        self.parar.set()
        if self.fazendo.acquire(timeout=prazo):
            return True
        self.parar.clear()
        return False

    def soltar(self):
        self.parar.clear()
        self.fazendo.release()

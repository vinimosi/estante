"""O canal do programa para a tela (Server-Sent Events). A tela não precisa perguntar de tempos em tempos, e enquanto
houver uma tela ligada aqui o programa sabe que a janela está aberta."""
import json
import queue
import threading
import time

BATIDA = 10  # segundos entre os sinais de vida: é assim que uma janela fechada é percebida


class Avisos:
    def __init__(self):
        self._telas, self._trava = set(), threading.Lock()
        self.sem_tela_desde = time.time()

    def mandar(self, tipo, **dados):
        texto = f"event: {tipo}\ndata: {json.dumps(dados, ensure_ascii=False)}\n\n"
        with self._trava:
            for f in self._telas:
                try:
                    f.put_nowait(texto)
                except queue.Full:
                    pass  # tela parada: ao voltar, ela lê tudo de novo

    def ligar(self):
        """Gerador com o que uma tela recebe."""
        f = queue.Queue(200)
        with self._trava:
            self._telas.add(f)
            self.sem_tela_desde = None
        try:
            yield "retry: 2000\n\nevent: oi\ndata: {}\n\n"
            while True:
                try:
                    yield f.get(timeout=BATIDA)
                except queue.Empty:
                    yield ": \n\n"
        finally:
            with self._trava:
                self._telas.discard(f)
                if not self._telas:
                    self.sem_tela_desde = time.time()

    def telas(self):
        return len(self._telas)

    def sozinho_ha(self):
        """Segundos sem nenhuma tela ligada (0 se há alguma)."""
        d = self.sem_tela_desde
        return time.time() - d if d is not None else 0

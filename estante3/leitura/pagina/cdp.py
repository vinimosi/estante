"""A conversa com o navegador, por um cano só dele: nenhuma porta fica aberta no computador, e nenhum outro programa entra na conversa."""
import json
import msvcrt
import os
import subprocess
import threading

MENSAGEM = 96 << 20  # a maior resposta aceita


class Recusou(Exception):
    """O navegador respondeu que não dá."""


class Fechou(Exception):
    """O navegador não está mais lá."""


class Cano:
    def __init__(self, comando, ouvir=lambda sessao, metodo, dados: None, caiu=lambda: None):
        """ouvir roda na linha que lê: não pode esperar resposta do navegador."""
        self._ouvir, self._caiu = ouvir, caiu
        self._n, self._trava, self._espera, self.vivo = 0, threading.Lock(), {}, True
        le, dele_g = os.pipe()
        dele_l, escreve = os.pipe()
        try:
            cabos = [msvcrt.get_osfhandle(dele_l), msvcrt.get_osfhandle(dele_g)]
            for c in cabos:
                os.set_handle_inheritable(c, True)
            # só estes dois cabos passam para ele, e não o que mais a Estante tiver aberto
            inicio = subprocess.STARTUPINFO(lpAttributeList={"handle_list": cabos})
            args = list(comando)
            pipe_flags = ["--remote-debugging-pipe", f"--remote-debugging-io-pipes={cabos[0]},{cabos[1]}"]
            pos = next((k for k in range(1, len(args)) if not str(args[k]).startswith("-")), len(args))
            args[pos:pos] = pipe_flags
            self.p = subprocess.Popen(args, startupinfo=inicio, close_fds=True,
                                      stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        except BaseException:
            os.close(le), os.close(escreve)
            raise
        finally:
            os.close(dele_l), os.close(dele_g)
        self._sai, self._entra = os.fdopen(escreve, "wb", 0), os.fdopen(le, "rb", 1 << 16)
        self._erros = bytearray()
        threading.Thread(target=self._ler_erros, daemon=True).start()
        threading.Thread(target=self._ler, daemon=True).start()

    def _ler_erros(self):
        err = self.p.stderr
        if not err:
            return
        try:
            while b := err.read1(4096):
                self._erros += b
                if len(self._erros) > 4096:
                    del self._erros[:-4096]
        except OSError:
            pass
        finally:
            try:
                err.close()
            except OSError:
                pass

    def diagnostico(self):
        rc = self.p.poll()
        txt = " ".join(self._erros.decode("utf-8", "replace").split())[:300]
        return f"codigo={rc}" + (f" stderr={txt}" if txt else "")

    def _ler(self):
        resto = bytearray()
        try:
            while b := self._entra.read1(1 << 16):
                resto += b
                while (i := resto.find(b"\0")) >= 0:
                    linha = bytes(resto[:i])
                    del resto[:i + 1]
                    self._chegou(json.loads(linha))
                if len(resto) > MENSAGEM:
                    raise ValueError("mensagem grande demais")
        except (OSError, ValueError):
            pass
        self._morreu()
        try:
            self._entra.close()
        except OSError:
            pass

    def _chegou(self, m):
        if "id" in m:
            with self._trava:
                depois = self._espera.pop(m["id"], None)
            if depois:
                depois(m.get("result") or {}, m.get("error"))
        elif "method" in m:
            self._ouvir(m.get("sessionId"), m["method"], m.get("params") or {})

    def _morreu(self):
        with self._trava:
            if not self.vivo:
                return
            self.vivo, presos, self._espera = False, list(self._espera.values()), {}
        for depois in presos:
            depois({}, {"message": "o navegador fechou"})
        self._caiu()

    def mandar(self, metodo, sessao=None, depois=None, **k):
        """Não espera. depois(resultado, erro) roda na linha que lê."""
        with self._trava:
            if not self.vivo:
                raise Fechou("o navegador fechou")
            self._n += 1
            i = self._n
            if depois:
                self._espera[i] = depois
            m = {"id": i, "method": metodo, "params": k, **({"sessionId": sessao} if sessao else {})}
            try:
                self._escrever(json.dumps(m).encode() + b"\0")
            except OSError:
                self._espera.pop(i, None)
                raise Fechou("o navegador fechou") from None

    def _escrever(self, b):
        v = memoryview(b)
        while v:  # sem reserva, uma escrita grande pode sair em partes
            v = v[self._sai.write(v):]

    def pedir(self, metodo, sessao=None, prazo=10, **k):
        """Espera a resposta. Nunca chamar na linha que lê."""
        pronto, r = threading.Event(), []
        self.mandar(metodo, sessao, lambda certo, erro: (r.extend((certo, erro)), pronto.set()), **k)
        if not pronto.wait(prazo):
            raise Recusou(f"{metodo}: sem resposta")
        if r[1]:
            if not self.vivo:
                raise Fechou("o navegador fechou")
            raise Recusou(f"{metodo}: {str(r[1].get('message'))[:200]}")
        return r[0]

    def _despedir(self):
        try:
            self.mandar("Browser.close")
        except Fechou:
            pass

    def fechar(self, forcar=lambda: None):
        """Pede para sair; quem não sai é fechado por forcar(). Nunca dá erro nem fica preso: com o navegador congelado, até escrever no cano pode não voltar."""
        threading.Thread(target=self._despedir, daemon=True).start()
        for espera, fazer in ((4, forcar), (2, self.p.kill), (5, None)):
            try:
                self.p.wait(espera)
                break
            except subprocess.TimeoutExpired:
                try:
                    fazer and fazer()
                except OSError:
                    pass
        else:  # o Windows ainda não terminou de encerrar: quem lê o cano avisa quando ele sair
            print("[pagina] o navegador está demorando para fechar")
            return
        self._morreu()
        try:
            self._sai.close()
        except OSError:
            pass

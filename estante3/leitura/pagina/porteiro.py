"""Por onde sai a rede das páginas invisíveis. Só passa o que uma extensão pediu, e só para a internet: nunca para este computador
nem para a rede da casa. O endereço conferido é o mesmo em que se liga, para um nome não trocar de endereço no meio."""
import ipaddress
import select
import socket
import threading
import time
import urllib.parse

ESPERA, LIGACOES, PARADA = 1.5, 128, 90  # segundos até o pedido ser liberado; ligações ao mesmo tempo; segundos sem movimento


def da_internet(ip):
    a = ipaddress.ip_address(ip.partition("%")[0])
    dentro = getattr(a, "ipv4_mapped", None) or getattr(a, "sixtofour", None) or (a.teredo[1] if getattr(a, "teredo", None) else None)
    if isinstance(a, ipaddress.IPv6Address) and a in ipaddress.ip_network("64:ff9b::/96"):  # um endereço antigo dentro de um novo
        dentro = ipaddress.ip_address(int(a) & 0xffffffff)
    return a.is_global and not a.is_multicast and (dentro is None or dentro.is_global)


def resolver(host, porta):
    """Os endereços do nome, ou nenhum se qualquer um deles for de dentro."""
    try:
        ips = list(dict.fromkeys(x[4][0] for x in socket.getaddrinfo(host, porta, type=socket.SOCK_STREAM)))
    except (OSError, UnicodeError):
        return []
    return ips if ips and all(da_internet(i) for i in ips) else []


class Porteiro:
    def __init__(self, resolver=resolver):
        self._resolver, self._pode, self._muda, self.recusados = resolver, set(), threading.Condition(), 0
        self._vagas = threading.BoundedSemaphore(LIGACOES)
        self.s = socket.create_server(("127.0.0.1", 0), backlog=64)
        self.porta = self.s.getsockname()[1]
        threading.Thread(target=self._receber, daemon=True).start()

    def permitir(self, url):
        """Uma página pediu este endereço e a extensão deixou."""
        try:
            u = urllib.parse.urlsplit(url)
            quem = (u.hostname or "").lower().rstrip("."), u.port or (443 if u.scheme in ("https", "wss") else 80)
        except ValueError:
            return
        with self._muda:
            if quem not in self._pode:
                if len(self._pode) > 5000:
                    self._pode.clear()
                self._pode.add(quem)
                self._muda.notify_all()

    def esquecer(self):
        with self._muda:
            self._pode.clear()

    def _liberado(self, host, porta):
        """O navegador às vezes liga antes de o pedido ser conferido: espera um pouco por ele."""
        with self._muda:
            return self._muda.wait_for(lambda: (host, porta) in self._pode, ESPERA)

    def _receber(self):
        while True:
            try:
                c, _ = self.s.accept()
            except OSError:
                return
            if not self._vagas.acquire(blocking=False):
                c.close()
                continue
            threading.Thread(target=self._atender, args=(c,), daemon=True).start()

    def _atender(self, c):
        fora = None
        try:
            c.settimeout(20)
            cab = b""
            while b"\r\n\r\n" not in cab:
                b = c.recv(65536)
                if not b or len(cab) > 256 << 10:
                    return
                cab += b
            cab, _, corpo = cab.partition(b"\r\n\r\n")
            linha, _, resto = cab.partition(b"\r\n")
            metodo, alvo, versao = linha.decode("latin-1").split(" ", 2)
            tunel = metodo == "CONNECT"
            u = urllib.parse.urlsplit("//" + alvo if tunel else alvo)
            if not tunel and u.scheme != "http" or not u.hostname:
                return self._recusar(c, False)
            host, porta = u.hostname.lower().rstrip("."), u.port or (443 if tunel else 80)
            if not self._liberado(host, porta):
                return self._recusar(c, tunel)
            ips = self._resolver(host, porta)
            if not ips:
                return self._recusar(c, tunel)
            for ip in ips[:4]:
                try:
                    fora = socket.create_connection((ip, porta), 10)
                    break
                except OSError:
                    pass
            if not fora:
                return self._recusar(c, tunel)
            if tunel:
                c.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
                if corpo:
                    fora.sendall(corpo)
            else:
                # uma ligação por pedido: a próxima passa pela conferência de novo
                linhas = [x for x in resto.split(b"\r\n") if not x.lower().startswith((b"proxy-", b"connection:", b"keep-alive:"))]
                caminho = urllib.parse.urlunsplit(("", "", u.path or "/", u.query, ""))
                fora.sendall(b"\r\n".join([f"{metodo} {caminho} {versao}".encode("latin-1"), *linhas, b"Connection: close"]) + b"\r\n\r\n" + corpo)
            self._levar(c, fora)
        except (OSError, ValueError):
            pass
        finally:
            for s in (c, fora):
                if s:
                    s.close()
            self._vagas.release()

    def _recusar(self, c, tunel):
        """Fora de um túnel, uma resposta daqui pareceria ser do site: a ligação só fecha."""
        self.recusados += 1
        if tunel:
            c.sendall(b"HTTP/1.1 403 Recusado\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")

    @staticmethod
    def _levar(a, b):
        a.settimeout(PARADA), b.settimeout(PARADA)
        outro, ultimo = {a: b, b: a}, time.time()
        while outro and time.time() - ultimo < PARADA:
            for s in select.select(list(outro), [], [], 10)[0]:
                d, ultimo = s.recv(65536), time.time()
                para = b if s is a else a
                if d:
                    para.sendall(d)
                    continue
                try:
                    para.shutdown(socket.SHUT_WR)
                except OSError:
                    return
                del outro[s]
                if s is b:  # o site terminou de responder
                    return

    def fechar(self):
        self.s.close()

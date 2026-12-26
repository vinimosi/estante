"""O motor das extensões: um processo Java preso (isolamento.py), que conversa por linhas de JSON. Aqui ele é aberto, vigiado e fechado.

O que vem dele é tratado como conteúdo de fora: uma extensão mal-intencionada pode responder qualquer coisa."""
import base64
import hashlib
import json
import os
import re
import secrets
import shutil
import socket
import stat
import threading
import time
from collections import deque
from pathlib import Path

PROTOCOLO, LINHA, IMAGEM = 1, 8 << 20, 100 << 20
ESPERAS, QUEDAS, JANELA, OCIOSO = (1, 4, 15), 3, 600, 300
TRAVADO, TUNEIS = 15, 32  # segundos com a entrada cheia até o motor ser fechado; ligações locais ao mesmo tempo
FRASES = {"rede": "A fonte não respondeu. Veja a internet e tente de novo.", "prazo": "A fonte demorou demais.", "limite": "A fonte pediu para ir mais devagar.", "http": "A fonte recusou o pedido.",
          "verificacao": "O site pede verificação no navegador. Abra no WebView para concluir manualmente.",
          "sem_endereco": "Tente abrir a fonte de novo: a Estante ainda não sabe o endereço do site.", "incompativel": "Esta fonte usa algo que a Estante não tem.",
          "extensao": "A extensão não conseguiu fazer isso.", "mudou": "A extensão não achou no site o que esperava. Quase sempre foi o site que mudou, e o conserto vem numa atualização dela.",
          "sumiu": "O site não tem mais essa página. Ele pode ter mudado, e a extensão ainda não acompanhou.", "fora": "O site está com problema agora. Tente mais tarde.",
          "pais": "Este site só funciona em alguns países, e o seu não é um deles.", "motor": "O motor das extensões parou no meio do pedido.", "desligada": "Esta fonte não está instalada.",
          "recusado": "A extensão foi recusada.", "ausente": "O motor das extensões não está instalado.", "cancelado": "Pedido cancelado.",
          "site": "O site respondeu algo que a Estante não entendeu.", "lugar": "A pasta não está no lugar. Se ela fica num disco de fora, ligue o disco.",
          "arquivo": "A Estante não conseguiu abrir esse arquivo. Ele pode estar estragado.", "pdf": "Falta a parte da Estante que abre PDF. Instale a Estante de novo.",
          "sete_zip": "O Windows não conseguiu abrir esse arquivo. Com o 7-Zip instalado, a Estante tenta por ele.",
          "imagem": "Uma página não veio inteira.", "vazio": "A fonte não mostrou nenhuma página deste capítulo.", "trancado": "Este capítulo está trancado na fonte.",
          "sem_navegador": "Esta fonte precisa de um navegador, e a Estante não achou o Edge nem o Chrome neste computador.",
          "abrir_site": "Esta fonte precisa que você abra o site no WebView: para entrar na sua conta ou passar pela verificação.",
          "venceu": "O site está pedindo a entrada novamente: a sessão venceu ou não foi concluída. Abra no WebView.",
          "pagina": "A página que a extensão abriu parou no meio. Tente de novo.",
          "pasta": "O caminho da pasta ficou comprido demais para o Windows. Escolha uma pasta mais perto do começo do disco."}


SEM_ACHAR = re.compile(r"NullPointer|IndexOutOfBounds|NoSuchElement|JsonDecoding|Serialization|MissingField|NumberFormat|ClassCast")
PAIS = re.compile(r"(?:only|not) (?:be )?(?:available|used|accessible)[^.]{0,30}\b(?:country|region|from japan|in japan|in korea)|日本国内でのみ", re.I)


def motivo(codigo, detalhe, prova):
    """O nome mais certo para uma falha genérica, pelo que o motor contou."""
    if codigo == "http":
        return "sumiu" if detalhe in ("404", "410") else "fora" if detalhe[:1] == "5" else codigo
    if codigo == "extensao":
        return "pais" if PAIS.search(detalhe) else "mudou" if SEM_ACHAR.search(str(prova.get("erro", ""))) else codigo
    return codigo


PROVA, PASSO = ("erro", "disse", "onde", "endereco"), ("metodo", "site", "caminho", "codigo", "tipo", "servidor", "barreira", "para", "titulo", "pagina", "erro")


def prova(p):
    """O que o motor contou sobre a falha, conferido: só estes nomes, e só texto curto e número."""
    if not isinstance(p, dict):
        return {}
    curto = lambda d, nomes: {k: d[k] if isinstance(d[k], int) else str(d[k])[:300] for k in nomes if isinstance(d.get(k), (str, int))}
    return {**curto(p, PROVA), "passos": [curto(x, PASSO) for x in (p.get("passos") if isinstance(p.get("passos"), list) else [])[-12:] if isinstance(x, dict)]}


class Falha(Exception):
    def __init__(self, codigo, detalhe="", quem="", prova=None):
        frase = FRASES.get(codigo, FRASES["extensao"])
        super().__init__(re.sub("^(A fonte|O site) ", quem + " ", frase) if quem else frase)
        self.codigo, self.detalhe = codigo if codigo in FRASES else "extensao", str(detalhe)[:2000 if codigo == "verificacao" else 400]
        self.prova = prova or {}
        self.fonte = None  # quem falhou, para a tela oferecer a confirmação


class Processo:
    """Um motor ligado. Quando ele morre, os pedidos em andamento falham com "motor"."""

    def __init__(self, abrir, locais=(), preferiu=None, registro=print, troca=None, lado=None):
        """troca: a pasta que os dois dividem. lado(falar, deixar, recolher): as páginas deste motor (pagina/ponte.py); sem ele, nenhuma página abre."""
        self._abrir, self.locais, self.preferiu, self._registro, self.troca, self.lado = abrir, locais, preferiu, registro, troca, None
        self._n, self._trava, self._escreve = 0, threading.Lock(), threading.Lock()
        self._pedidos, self._tuneis, self.vivo, self.usado, self.pacotes, self.confirmado = {}, {}, False, time.time(), {}, {}
        self.paginas, self.vazio = False, {}
        self._ola, self._linhas, self._recusas, self._abrindo, self._escrevendo = threading.Event(), 0, 0, 0, 0
        self.p = abrir()
        self.vivo = True
        threading.Thread(target=self._ler, daemon=True).start()
        threading.Thread(target=self._erros, daemon=True).start()
        threading.Thread(target=self._vigiar, daemon=True).start()
        if not self._ola.wait(20) or not self.vivo:
            self.matar()
            raise Falha("motor", "não abriu em 20 segundos")
        if lado and self.paginas:  # um motor de antes não conhece estas mensagens
            from .desenho import deixar
            self.lado = lado(self._mandar, lambda b: deixar(troca, b), self._pegar)
            nome, versao = lado.navegador()
            self._mandar({"navegador": {"nome": nome, "versao": versao}})
            self._mandar({"biscoitos": {"por": self.lado.sessao.lista(), "tirar": []}})
            if self.lado.sessao.agentes:
                self._mandar({"agentes": self.lado.sessao.agentes})
        elif self.paginas:  # só para a conferência: sem ouvir isto, o motor acha que fala com uma Estante de antes
            self._mandar({"navegador": {"nome": "", "versao": ""}})

    def _pegar(self, nome):
        if not str(nome).isalnum():
            raise Falha("extensao", "nome de arquivo")
        return recolher(self.troca / str(nome))

    # ---------------------------------------------------------------- conversa
    def _mandar(self, m):
        b = json.dumps(m, ensure_ascii=False).encode() + b"\n"
        try:
            with self._escreve:
                self._escrevendo = time.time()
                try:
                    self.p.entrada.write(b)
                    self.p.entrada.flush()
                finally:
                    self._escrevendo = 0
        except (OSError, ValueError):
            raise Falha("motor", "a conversa fechou") from None

    def _vigiar(self):
        """Um motor que para de ler deixaria quem escreve esperando para sempre."""
        while self.vivo:
            time.sleep(1)
            desde = self._escrevendo
            if desde and time.time() - desde > TRAVADO:
                self._registro("[extensoes] o motor parou de ouvir e foi fechado")
                self.matar()

    def _ler(self):
        porque = "fechou"
        try:
            while linha := self.p.saida.readline(LINHA + 1):
                if len(linha) > LINHA:
                    raise ValueError("linha grande demais")
                try:
                    m = json.loads(linha)
                except ValueError:
                    # quase sempre é o Java contando por que caiu: três segundos para ele terminar
                    threading.Timer(3, self.p.matar).start()
                    resto = [linha, *(x for x, _ in zip(iter(lambda: self.p.saida.readline(2000), b""), range(40)))]
                    self._registro("[extensoes] resposta ilegível:", b"".join(resto).decode("utf-8", "replace"))
                    raise
                self._chegou(m)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError, OverflowError, Falha) as e:
            porque = f"{type(e).__name__}: {e}"
        self._morreu(porque)

    def _chegou(self, m):
        if "ola" in m:
            if m["ola"]["protocolo"] != PROTOCOLO:
                raise ValueError("versão da conversa")
            self.paginas = m["ola"].get("paginas") is True
            self._ola.set()
        elif "tunel" in m:
            self._tunel(int(m["tunel"]), m)
        elif "pagina" in m or "biscoitos" in m:
            if self.lado:
                self.lado.chegou(m)
            elif m.get("faz") == "abrir":
                self._mandar({"pagina": m["pagina"], "chegou": "caiu", "porque": "sem página durante a conferência", "travou": False})
        elif "imagem" in m:
            if self.troca:
                from .desenho import pedido
                pedido(self.troca, m, self._mandar)
            else:
                self._mandar({"imagem": m["imagem"], "erro": "sem pasta de troca"})
        elif "preferencias" in m:
            if self.preferiu and isinstance(m["preferencias"], str) and isinstance(m["valores"], dict):
                self.preferiu(m["preferencias"][:200], m["valores"])
        else:
            with self._trava:
                quem = self._pedidos.pop(m["id"], None)
            if quem:
                quem["falha" if "falha" in m else "fim"] = m.get("falha", m.get("fim"))
                if isinstance(m.get("prova"), dict):  # veio, mas sem nada dentro
                    self.vazio = prova(m["prova"])
                    self._registro("[extensoes] resposta vazia:", "; ".join(f"{p.get('site', '')} {p.get('codigo', '')} {p.get('erro', '')}".strip() for p in self.vazio["passos"][-3:]))
                quem["pronto"].set()

    def _erros(self):
        """O que a extensão imprime vai para o registro, com limite."""
        try:
            while linha := self.p.erros.readline(2000):
                self._linhas += 1
                if self._linhas <= 400:
                    self._registro("[extensoes]", linha.decode("utf-8", "replace").rstrip()[:500])
        except (OSError, ValueError):
            pass

    def _morreu(self, porque):
        with self._trava:
            self.vivo, presos, self._pedidos = False, list(self._pedidos.values()), {}
        self.porque = porque
        self._ola.set()
        for q in presos:
            q["falha"] = {"codigo": "motor", "detalhe": porque}
            q["pronto"].set()
        for s in list(self._tuneis.values()):
            _calar(s)
        self._tuneis.clear()
        if self.lado:
            self.lado.morreu()
        self.p.matar()

    def matar(self):
        self._morreu("fechado pela Estante")

    def pedir(self, faz, dados=None, prazo=30, cancela=None):
        """cancela: um threading.Event; quando ligado, o pedido é abandonado."""
        eu = {"pronto": threading.Event()}
        with self._trava:
            if not self.vivo:
                raise Falha("motor", "desligado")
            self._n += 1
            i = self._n
            self._pedidos[i] = eu
        self.usado = time.time()
        self._mandar({"id": i, "faz": faz, "prazo_ms": int(prazo * 1000), "dados": dados or {}})
        ate = time.time() + prazo + 5
        while not eu["pronto"].wait(0.05 if cancela else max(0, ate - time.time())):
            if cancela and cancela.is_set():
                with self._trava:
                    self._pedidos.pop(i, None)
                self._mandar({"cancela": i})
                raise Falha("cancelado")
            if time.time() >= ate:  # nem respondeu que o prazo venceu: está travado
                self.matar()
                raise Falha("prazo", "o motor travou")
        self.usado = time.time()
        if "falha" in eu:
            f = eu["falha"] if isinstance(eu["falha"], dict) else {}
            raise Falha(f.get("codigo", "extensao"), f.get("detalhe", ""), prova=prova(f.get("prova")))
        return eu["fim"]

    # ---------------------------------------------------------------- túnel até o endereço local que a pessoa digitou
    def _tunel(self, n, m):
        if "abre" in m:
            with self._trava:
                cabe = len(self._tuneis) + self._abrindo < TUNEIS
                self._abrindo += cabe
            if not cabe:
                return self._mandar({"tunel": n, "erro": "ligações demais"})
            threading.Thread(target=self._abrir_tunel, args=(n, str(m["abre"]), int(m["porta"])), daemon=True).start()
        elif "b" in m:
            s = self._tuneis.get(n)
            if s:
                try:
                    s.sendall(base64.b64decode(m["b"]))
                except OSError:
                    _calar(s)
        else:
            _calar(self._tuneis.pop(n, None))

    def _abrir_tunel(self, n, ip, porta):
        try:
            try:
                if (ip, porta) not in enderecos(self.locais):
                    self._recusas += 1
                    if self._recusas <= 20:
                        self._registro(f"[extensoes] recusado: uma extensão pediu {ip[:60]}:{porta}, que a pessoa não configurou")
                    return self._mandar({"tunel": n, "erro": "endereço local não configurado"})
                try:
                    s = socket.create_connection((ip, porta), 10)
                except OSError:
                    return self._mandar({"tunel": n, "erro": "o servidor não respondeu"})
                s.settimeout(None)
                _calar(self._tuneis.pop(n, None))
                self._tuneis[n] = s
            finally:
                with self._trava:
                    self._abrindo -= 1
            self._mandar({"tunel": n, "ok": True})
            try:
                while b := s.recv(65536):
                    self._mandar({"tunel": n, "b": base64.b64encode(b).decode()})
            except OSError:
                pass
            if self._tuneis.pop(n, None):
                _calar(s)
                self._mandar({"tunel": n, "fim": True})
        except Falha:
            _calar(self._tuneis.pop(n, None))


def _calar(s):
    if s:
        try:
            s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        s.close()


def enderecos(locais):
    """(ip, porta) de cada "servidor:porta" que a pessoa digitou. As portas da própria Estante nunca entram."""
    r = set()
    for l in locais:
        host, _, porta = l.rpartition(":")
        if int(porta) in (8765, 8766, int(os.environ.get("ESTANTE3_PORTA") or 0)):
            continue
        try:
            r |= {(x[4][0].partition("%")[0], int(porta)) for x in socket.getaddrinfo(host.strip("[]"), int(porta), type=socket.SOCK_STREAM)}
        except OSError:
            pass
    return r


class Motores:
    """Um motor para as extensões comuns e um só para cada extensão com senha ou endereço local: assim nenhuma outra alcança esses dados."""

    def __init__(self, abrir, extensao, preferiu, avisar=lambda s: None, registro=print, esperas=ESPERAS, confirmacao=lambda pacote: None, troca=lambda escopo: None, lado=lambda escopo: None, carregou=lambda pacote, fontes: None):
        # carregou(pacote, fontes): o que a extensão disse ao entrar no motor. abrir(escopo) devolve o processo; extensao(pacote) devolve {arquivo, chave, preferencias, locais, senha} ou None
        self._abrir, self._ext, self._preferiu, self._avisar, self._registro, self._esperas = abrir, extensao, preferiu, avisar, registro, esperas
        self._confirmacao, self._troca, self._lado, self._carregou = confirmacao, troca, lado, carregou
        self._ps, self._quedas, self._trava, self._travas = {}, {}, threading.Lock(), {}
        threading.Thread(target=self._ociosos, daemon=True).start()

    def escopo(self, pacote):
        e = self._ext(pacote)
        if not e:
            raise Falha("desligada")
        return pacote if e.get("senha") or e.get("locais") else "comum"

    def _ligado(self, escopo, locais):
        p = self._ps.get(escopo)
        if p and p.vivo:
            return p
        agora = time.time()
        quedas = self._quedas.setdefault(escopo, deque(maxlen=QUEDAS))
        if p:  # existia e morreu sozinho (quem é desligado de propósito sai da lista)
            quedas.append(agora)
            self._ps.pop(escopo)
        if len(quedas) == QUEDAS and agora - quedas[0] < JANELA:
            raise Falha("motor", "parou três vezes em dez minutos")
        if p:
            self._avisar("religando")
            time.sleep(self._esperas[min(len(quedas), len(self._esperas)) - 1])
        self._ps[escopo] = Processo(lambda: self._abrir(escopo), locais, lambda n, v: self._preferiu(escopo, n, v), self._registro, self._troca(escopo), self._lado(escopo))
        self._avisar("ligado")
        return self._ps[escopo]

    def pedir(self, pacote, faz, dados=None, prazo=30, cancela=None):
        escopo = self.escopo(pacote)
        with self._trava:
            t = self._travas.setdefault(escopo, threading.Lock())
        with t:
            e = self._ext(pacote)
            p = self._ligado(escopo, e.get("locais") or ())
            if p.pacotes.get(pacote) != e["arquivo"]:
                if pacote in p.pacotes:
                    p.pedir("descarregar", {"pacote": pacote})
                self._carregou(pacote, p.pedir("carregar", {"arquivo": e["arquivo"], "chave": e["chave"], "preferencias": e.get("preferencias") or {}}, 30))
                p.pacotes[pacote] = e["arquivo"]
            c = self._confirmacao(pacote)  # o que a pessoa confirmou na janela do site
            if (c or {}).get("versao") != p.confirmado.get(pacote):
                p.pedir("confirmado", {"pacote": pacote, "nome": c["nome"] if c else "", "passes": c["passes"] if c else [], "hosts": c.get("hosts", []) if c else []})
                p.confirmado[pacote] = (c or {}).get("versao")
        return p.pedir(faz, dados, prazo, cancela)

    def tentar_de_novo(self):
        self._quedas.clear()

    def sincronizar(self, escopo, postos=(), agentes=None):
        """Envia cookies e User-Agents atualizados para um motor já ligado neste escopo."""
        p = self._ps.get(escopo)
        if p and p.vivo and p.lado:
            p.lado.sincronizar(postos, agentes)

    def soltar(self, pacote):
        """Mudou a senha, o endereço ou a versão: o próximo pedido carrega de novo, no processo certo."""
        for escopo, p in list(self._ps.items()):
            if escopo == pacote:
                self._ps.pop(escopo, None)
                p.matar()
            elif p.pacotes.pop(pacote, None) and p.vivo:
                try:
                    p.pedir("descarregar", {"pacote": pacote})
                except Falha:
                    pass
                if not p.pacotes and not p._pedidos:  # ficou sem nada para fazer
                    self._ps.pop(escopo, None)
                    p.matar()

    def situacao(self):
        parado = any(len(q) == QUEDAS and time.time() - q[0] < JANELA for q in self._quedas.values())
        return "parado" if parado else "ligado" if any(p.vivo for p in self._ps.values()) else "desligado"

    def _ociosos(self):
        while True:
            time.sleep(20)
            for escopo, p in list(self._ps.items()):
                if p.vivo and not p._pedidos and time.time() - p.usado > OCIOSO:
                    self._ps.pop(escopo, None)
                    p.matar()

    def fechar(self):
        for p in list(self._ps.values()):
            p.matar()
        self._ps.clear()


CAIXA = "Estante.Extensoes"


def caixa_de(escopo):
    """Cada escopo tem a sua caixa. Na mesma caixa, um programa lê a memória e os arquivos do outro, e a senha de uma extensão ficaria ao alcance das comuns."""
    return CAIXA if escopo == "comum" else CAIXA + ".Prova" if escopo.startswith("prova-") else f"{CAIXA}.{hashlib.sha256(escopo.encode()).hexdigest()[:24]}"


class Caixa:
    """Abre o motor de verdade, preso. `motor` é a pasta com java/ e motor/."""

    def __init__(self, java, jars, dados, memoria=900):
        self.java, self.jars, self.dados, self.memoria = Path(java), Path(jars), Path(dados), memoria
        self.trocas, self.pacotes, self._pronta, self._trava = self.dados / "troca", self.dados / "pacotes", set(), threading.Lock()

    def preparar(self, escopo="comum"):
        """A caixa deste escopo lê o Java, o motor e os pacotes. Gravar, só na pasta de troca dela (veja abrir)."""
        from . import isolamento as I
        with self._trava:
            if not self._pronta:
                shutil.rmtree(self.trocas, ignore_errors=True)  # sobras de quando a Estante fechou
                for p in (self.trocas, self.pacotes):
                    p.mkdir(parents=True, exist_ok=True)
            nome = caixa_de(escopo)
            if nome not in self._pronta:
                I.criar_perfil(nome)
                for p in (self.java, self.jars, self.pacotes):
                    I.conceder(nome, p)
                self._pronta.add(nome)
            return nome

    def esquecer(self, escopo):
        """A extensão saiu: a caixa e a pasta de troca dela também."""
        from . import isolamento as I
        nome = caixa_de(escopo)
        with self._trava:
            self._pronta.discard(nome)
        for _ in range(30):  # o motor dela pode ainda estar terminando de fechar
            shutil.rmtree(self.troca(escopo), ignore_errors=True)
            if not self.troca(escopo).exists():
                break
            time.sleep(.1)
        try:
            I.apagar_perfil(nome)
        except OSError:
            pass  # nunca teve uma só dela

    def troca(self, escopo):
        return self.trocas / f"{escopo.replace('eu.kanade.tachiyomi.extension.', '')[:60]}-{hashlib.sha256(escopo.encode()).hexdigest()[:12]}"

    def abrir(self, escopo):
        from .isolamento import Preso, conceder
        nome = self.preparar(escopo)
        t = self.troca(escopo)
        (t / "tmp").mkdir(parents=True, exist_ok=True)
        conceder(nome, t, True)
        return Preso(nome, [self.java / "bin/java.exe", "-Xms16m", "-Xmx512m", "-XX:+UseSerialGC", "-XX:TieredStopAtLevel=1", "-XX:-UsePerfData", "-XX:+DisplayVMOutputToStderr", f"-XX:ErrorFile={t / 'tmp' / 'java.log'}", "-Dfile.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
                             f"-Djava.io.tmpdir={t / 'tmp'}", "-cp", f"{self.jars}{os.sep}*", "estante.MotorKt", t], t, memoria=self.memoria << 20)


TIPOS = ((b"\xff\xd8\xff", "image/jpeg"), (b"\x89PNG\r\n\x1a\n", "image/png"), (b"GIF8", "image/gif"))


def tipo_da_imagem(b):
    """O tipo pelo conteúdo, nunca pelo que a fonte disse."""
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "image/webp"
    if b[4:12] in (b"ftypavif", b"ftypavis"):
        return "image/avif"
    return next((t for m, t in TIPOS if b.startswith(m)), None)


def recolher(arq):
    """Pega o arquivo que o motor deixou na troca. Um atalho para outro lugar do computador é recusado."""
    try:
        s = os.lstat(arq)
        if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1 or getattr(s, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or s.st_size > IMAGEM:
            raise Falha("extensao", "arquivo estranho na troca")
        return arq.read_bytes()
    except OSError as e:
        raise Falha("extensao", type(e).__name__) from None
    finally:
        try:
            arq.unlink(missing_ok=True)
        except OSError:
            pass  # a extensão ainda segura o arquivo: sai com a pasta, quando o motor fechar


def nome_de_troca():
    return secrets.token_hex(12)

"""Abrir um jogo e contar o tempo dele.

A sessão é gravada no banco enquanto o jogo roda (a cada GRAVAR segundos), então não existe "perder a sessão": se a Estante
fechar ou a luz cair, o que já passou está lá. Ao abrir de novo com o jogo ainda rodando, a mesma sessão continua.

- Só conta com um programa do jogo rodando de verdade. A loja abrindo, uma atualização ou um atalho que não deu em nada não contam.
- O relógio para com o computador suspenso.
- Menos de MINIMO segundos é abrir e fechar: fica a data, sem sessão."""
import ctypes
import os
import subprocess
import threading
import time
from pathlib import Path

import psutil

from . import acervo as Ac
from . import lojas, wand
from . import pastas as P

PASSO, GRAVAR, MINIMO = 3, 20, 30
ESPERA, ESPERA_LOJA = 60, 240  # segundos até desistir de ver o jogo aparecer
FOLGA = 12                     # alguns jogos fecham um programa e abrem outro: só acaba depois disto sem nenhum


def relogio():
    """Segundos com o computador acordado desde que ele ligou."""
    if os.name == "nt":
        v = ctypes.c_ulonglong()
        if ctypes.WinDLL("kernel32").QueryUnbiasedInterruptTime(ctypes.byref(v)):
            return v.value / 1e7
    return time.monotonic()


def pasta_so_do_jogo(pasta, raizes=()):
    """A pasta serve para reconhecer o jogo? A área de trabalho ou D:\\Jogos têm programas de vários jogos."""
    if not pasta:
        return ""
    p, casa = P.norm_path(pasta), P.norm_path(str(Path.home()))
    comuns = {casa, *(os.path.join(casa, x) for x in ("desktop", "downloads", "documents", "onedrive", os.path.join("onedrive", "desktop"))),
              *(P.norm_path(os.environ.get(x)) for x in ("ProgramFiles", "ProgramFiles(x86)", "SystemRoot", "PUBLIC", "LOCALAPPDATA", "APPDATA")),
              *(P.norm_path(r) for r in raizes)}
    win = P.norm_path(os.environ.get("SystemRoot")) or "\0"
    return "" if p in comuns or p.startswith(win + os.sep) or Path(p).parent == Path(p) else pasta


def programas():
    """[(número, caminho em minúsculas, quando abriu)] de tudo o que está rodando."""
    eu, out = os.getpid(), []
    for p in psutil.process_iter(["pid", "exe", "create_time"]):
        exe = p.info.get("exe")
        if exe and p.info["pid"] != eu:
            out.append((p.info["pid"], P.norm_path(exe), p.info.get("create_time") or 0))
    return out


def do_jogo(rodando, pasta, exe="", ate=None):
    """Tem algum programa desta pasta (ou este executável) rodando? Com `ate`, só vale o que já estava aberto naquela hora."""
    base = P.norm_path(pasta) + os.sep if pasta else None
    exe = P.norm_path(exe)
    return any((base and c.startswith(base) or exe and c == exe) and (ate is None or quando <= ate) for _, c, quando in rodando)


def abrir_link(link):
    if link.lower().startswith("shell:"):
        subprocess.Popen(["explorer.exe", link])  # jogos do app Xbox
    else:
        os.startfile(link)


def abrir_programa(exe, argumentos, pasta):
    """Devolve o processo, ou None quando o Windows abriu por conta própria (atalhos, pedido de administrador)."""
    if Path(exe).suffix.lower() != ".exe":
        os.startfile(exe)
        return None
    try:
        return subprocess.Popen(f'"{exe}" {argumentos}'.strip(), cwd=pasta)
    except OSError as e:
        if getattr(e, "winerror", None) != 740:  # 740: o jogo pede permissão de administrador
            raise
        os.startfile(exe, "open", argumentos, pasta)
        return None


class Sessoes:
    """Os jogos abertos agora. Uma linha de execução só olha todos."""

    def __init__(self, banco, mandar=lambda *a, **k: None, raizes=lambda: ()):
        self._banco, self.mandar, self.raizes = banco, mandar, raizes  # _banco(): o banco em uso, ou None
        self._trava = threading.RLock()
        self.abertos = {}  # id do jogo -> o que a Estante sabe da sessão
        self._vivo = threading.Event()

    def ids(self):
        with self._trava:
            return set(self.abertos)

    def lista(self):
        with self._trava:
            return [{"id": k, "nome": s["nome"], "desde": s["inicio"] if s["visto"] else None, "segundos": round(s["base"]) if s["visto"] else 0} for k, s in self.abertos.items()]

    # -------------------------------------------------------- abrir
    def abrir(self, jid, fonte=0, pelo_wand=None):
        with self._trava:
            if jid in self.abertos:
                raise Ac.NaoDa("Esse jogo já está aberto.")
            j = Ac.pegar(self._banco().ler(), jid)
            fs = Ac.fontes(j)
            if not 0 <= fonte < len(fs):
                raise Ac.NaoDa("Esse jeito de abrir não existe mais.")
            f = fs[fonte]
            t = self._trainer(j) if pelo_wand or (pelo_wand is None and j["pelo_wand"] and fonte == 0) else None
            if pelo_wand and not t:
                raise Ac.NaoDa("O Impulse não tem trainer para este jogo.")
            pasta, exe = f["pasta_jogo"], f["exe"]
            if not f["loja"] and exe:
                pasta = pasta if pasta and P.dentro(exe, [pasta]) else str(Path(exe).parent)
            pasta = pasta_so_do_jogo(pasta, self.raizes())
            proc, direto = None, False
            if not t and not f["abrir"] and (not exe or not os.path.exists(exe)):
                raise Ac.NaoDa(f"A Estante não achou o programa da loja ({lojas.LOJAS[f['loja']]}). O jogo ainda está instalado?" if f["loja"] in lojas.LOJAS
                               else "O arquivo do jogo não está mais no lugar. Mostre onde ele está, na página do jogo.")
            try:
                if t:
                    wand.abrir_jogo(f, t)
                elif f["abrir"]:
                    abrir_link(f["abrir"])
                else:
                    proc = abrir_programa(exe, f["args"], f["workdir"] if os.path.isdir(f["workdir"]) else str(Path(exe).parent))
                    # abriu pelo programa da loja (GOG Galaxy, Battle.net): quem conta é o jogo, não a loja
                    direto = proc is not None and not (f["loja"] and pasta and not P.dentro(exe, [pasta]))
            except OSError as e:
                print(f"[jogos] não abriu: {type(e).__name__}")
                quem = "o Impulse" if t else lojas.LOJAS.get(f["loja"]) or "o jogo"
                raise Ac.NaoDa(f"O Windows não conseguiu abrir {quem}. {e.strerror or ''}".strip()) from e
            agora = time.time()
            if not direto and not pasta:  # um atalho solto na área de trabalho: abre, mas não há como saber quando fecha
                self._data(jid, agora)
                self.mandar("mudou")
                return {"conta": False}
            self.abertos[jid] = {"nome": j["nome"], "pasta": pasta, "exe": exe if direto else "", "proc": proc if direto else None, "inicio": agora, "pedido": agora, "visto": False,
                                 "relogio": relogio(), "base": 0.0, "gravado": 0.0, "linha": None, "sem": None, "espera": ESPERA if direto or not f["loja"] and not t else ESPERA_LOJA}
        self._ligar()
        self.mandar("abertos", lista=self.lista())
        return {"conta": True}

    def _trainer(self, j):
        return wand.trainer({"loja": j["loja"], "loja_id": j["loja_id"], "exe": j["exe"], "pasta_jogo": j["pasta"], "outras_fontes": j["outras"]})

    # -------------------------------------------------------- contar
    def _ligar(self):
        with self._trava:
            if not self._vivo.is_set():
                self._vivo.set()
                threading.Thread(target=self._olhar, daemon=True).start()

    def _olhar(self):
        while True:
            time.sleep(PASSO)
            try:
                self.passo()
            except Exception as e:  # um passo que falha (disco cheio, banco ocupado) não pode parar a contagem
                print("[tempo]", type(e).__name__, e)
            with self._trava:
                if not self.abertos:
                    self._vivo.clear()
                    if self._banco():
                        self._banco().soltar()
                    return

    def passo(self):
        rodando = programas()
        mudou, acabou = False, []
        with self._trava:
            for jid, s in list(self.abertos.items()):
                r, agora = relogio(), time.time()
                if s["proc"] is not None and not s["visto"]:
                    s["visto"] = mudou = True  # a própria Estante abriu o programa: ele existiu, mesmo que já tenha fechado
                vivo = s["proc"] is not None and s["proc"].poll() is None or do_jogo(rodando, s["pasta"], s["exe"])
                if vivo:
                    if not s["visto"]:
                        s["visto"] = mudou = True
                        if s["proc"] is None:
                            s["inicio"], s["relogio"] = agora, r  # pela loja: conta de quando o jogo apareceu
                    s["base"] += max(0, r - s["relogio"])
                    s["relogio"], s["sem"] = r, None
                    if s["base"] - s["gravado"] >= GRAVAR and s["base"] >= MINIMO:
                        self._gravar(jid, s)
                    continue
                s["sem"] = s["sem"] if s["sem"] is not None else r
                if s["visto"] and r - s["sem"] >= (FOLGA if s["base"] >= MINIMO else ESPERA) or not s["visto"] and agora - s["pedido"] >= s["espera"]:
                    try:
                        self._fim(jid, s)
                    except Exception as e:
                        print("[tempo] vou tentar gravar de novo:", type(e).__name__, e)
                        continue
                    del self.abertos[jid]
                    acabou.append((jid, s))
        if mudou or acabou:
            self.mandar("abertos", lista=self.lista())
        for jid, s in acabou:
            self.mandar("fechou", id=jid, nome=s["nome"], segundos=round(s["base"]), visto=s["visto"])

    def _gravar(self, jid, s, aberta=1):
        """Põe no banco o que já passou. A sessão e o total do jogo mudam juntos, ou nenhum muda."""
        with self._banco().gravar() as c:
            mais = s["base"] - s["gravado"]
            if s["linha"] is None:
                s_linha = c.execute("INSERT INTO jogo_sessoes (jogo, inicio, segundos, aqui) VALUES (?,?,0,1)", (jid, int(s["inicio"]))).lastrowid
            else:
                s_linha = s["linha"]
            if aberta:
                c.execute("UPDATE jogo_sessoes SET segundos = segundos + ?, aberta=1, ate=?, relogio=?, pasta=? WHERE id=?", (mais, time.time(), s["relogio"], s["pasta"] or s["exe"], s_linha))
            else:
                c.execute("UPDATE jogo_sessoes SET segundos = round(segundos + ?), aberta=NULL, ate=NULL, relogio=NULL, pasta=NULL WHERE id=?", (mais, s_linha))
            c.execute("UPDATE jogos SET segundos = coalesce(segundos, 0) + ?, jogado_em = max(coalesce(jogado_em, 0), ?) WHERE id=?", (mais, time.time(), jid))
        s["linha"], s["gravado"] = s_linha, s["base"]

    def _data(self, jid, quando):
        with self._banco().gravar() as c:
            c.execute("UPDATE jogos SET jogado_em = max(coalesce(jogado_em, 0), ?) WHERE id=?", (quando, jid))

    def _fim(self, jid, s):
        if s["base"] >= MINIMO:
            self._gravar(jid, s, aberta=0)
        elif s["visto"]:
            self._data(jid, s["inicio"])

    # -------------------------------------------------------- fechar e abrir a Estante com um jogo rodando
    def retomar(self):
        """Ao abrir: a sessão que ficou aberta continua, se o jogo ainda é o mesmo que estava rodando. Senão, ela termina onde parou."""
        b = self._banco()
        if not b:
            return
        linhas = [dict(r) for r in b.ler().execute("SELECT s.*, j.nome FROM jogo_sessoes s JOIN jogos j ON j.id = s.jogo WHERE s.aberta")]
        rodando = programas() if linhas else []
        with self._trava:
            for l in linhas:
                if l["jogo"] in self.abertos:
                    continue
                pasta, exe = (("", l["pasta"]) if (l["pasta"] or "").lower().endswith(".exe") else (l["pasta"], ""))
                r = relogio()
                if (pasta or exe) and do_jogo(rodando, pasta, exe, l["ate"]):
                    anda = max(0, r - l["relogio"]) if r >= l["relogio"] else 0  # o relógio menor quer dizer que o computador reiniciou
                    self.abertos[l["jogo"]] = {"nome": l["nome"], "pasta": pasta, "exe": exe, "proc": None, "inicio": l["inicio"], "pedido": l["inicio"], "visto": True, "relogio": r,
                                               "base": l["segundos"] + anda, "gravado": l["segundos"], "linha": l["id"], "sem": None, "espera": FOLGA}
                else:
                    with b.gravar() as c:
                        c.execute("UPDATE jogo_sessoes SET segundos = round(segundos), aberta=NULL, ate=NULL, relogio=NULL, pasta=NULL WHERE id=?", (l["id"],))
        if self.abertos:
            self._ligar()

    def guardar(self):
        """A Estante vai fechar: põe no banco tudo até agora. As sessões continuam marcadas como abertas."""
        with self._trava:
            for jid, s in self.abertos.items():
                if s["visto"]:
                    r = relogio()
                    if s["sem"] is None:
                        s["base"] += max(0, r - s["relogio"])
                    s["relogio"] = r
                    if s["base"] >= MINIMO:
                        self._gravar(jid, s)
                    else:
                        self._data(jid, s["inicio"])

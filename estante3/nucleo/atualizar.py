"""Versão nova da Estante 3 e o motor das extensões, pelos lançamentos do GitHub.

Instalada, ela fica assim: <lugar>/app (o programa), <lugar>/python (o Python portátil) e <lugar>/motor (o Java só dela e o motor).
Uma vez por dia olha se saiu versão nova. Só troca quando a pessoa pede, com os jogos fechados, e a de antes fica guardada ao lado.
A versão nova precisa estar assinada: entrar na conta do GitHub não basta para trocar o programa de ninguém.
O motor vem à parte: só é baixado quando falta ou mudou. app/motor.json diz qual é, e o arquivo precisa ter exatamente aquela impressão digital."""
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

from flask import Blueprint, jsonify

from .. import VERSAO
from ..jogos import acervo as Ac
from . import assinatura, internet, troca

REPOSITORIO = "vinimosi/estante"
CHAVE = "2618069ec424a47f44862fd778bd32bc723464e06eaa04af53cb66e7d516f98fcb23e9ec1b2f1806bdd76993f86c0dd70ec6127e817fbb0cbaf5a36ff311fb7a"  # a pública: só vale a versão assinada com a outra metade, que nunca sai do computador de quem publica (empacotar/assinar.py)
APP = Path(__file__).resolve().parents[2]
LUGAR = APP.parent
GUARDA, DIA, MAIOR = "estante3.atualizacao", 86400, 400 << 20
AGENTE = f"Estante/{VERSAO}"
PARTES = ("app", "python", "motor")


class NaoDeu(Exception):
    pass


def tupla(v):
    """"v3.0.10" é (3, 0, 10, 1). Uma versão de ensaio ("3.0.0-etapa5") vem antes da 3.0.0."""
    m = re.match(r"[vV]?(\d+)\.?(\d*)\.?(\d*)(.*)", str(v or ""))
    return (*(int(x or 0) for x in m.groups()[:3]), 0 if m[4] else 1) if m else (0, 0, 0, 0)


def instalada():
    """Rodando pela pasta do código, com o Python do computador, ela só avisa que há versão nova."""
    return APP.name == "app" and (LUGAR / "python" / "pythonw.exe").exists()


def abrir(url, prazo=30):
    """O único caminho daqui para a internet."""
    if not url.startswith("https://"):
        raise NaoDeu("o endereço do arquivo não é https")
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENTE, "Accept": "application/vnd.github+json, application/octet-stream"}), timeout=prazo)


def baixar(url, destino, sha256, tamanho=None, andou=lambda p: None):
    h, feito = hashlib.sha256(), 0
    if not re.fullmatch(r"[0-9a-f]{64}", sha256 or ""):
        raise NaoDeu("a publicação não diz a impressão digital do arquivo")
    with internet.caiu(), abrir(url, 60) as r, open(destino, "wb") as f:
        while b := r.read(256 << 10):
            f.write(b)
            h.update(b)
            feito += len(b)
            if feito > MAIOR:
                raise NaoDeu("o arquivo é grande demais")
            if tamanho:
                andou(min(1, feito / tamanho))
        internet.conferir(r)
    if h.hexdigest() != sha256:
        raise NaoDeu("o arquivo não é igual ao publicado")


def soltar(arquivo, destino, pastas):
    """Abre o zip conferindo que tudo cai dentro das pastas esperadas."""
    with zipfile.ZipFile(arquivo) as z:
        total = 0
        for i in z.infolist():
            p, total = Path(i.filename), total + i.file_size
            if p.is_absolute() or p.drive or ".." in p.parts or not p.parts or p.parts[0] not in pastas or "\\" in i.orig_filename or total > 4 * MAIOR:
                raise NaoDeu("o arquivo tem algo fora do lugar")
        z.extractall(destino)


def motor_certo():
    """O que o motor desta versão deve ser: {versao, url, sha256, bytes}, ou None na pasta do código."""
    try:
        d = json.loads((APP / "motor.json").read_text("utf-8"))
        return d if isinstance(d, dict) and {"versao", "url", "sha256", "bytes"} <= d.keys() else None
    except (OSError, ValueError):
        return None


def versao_do_motor(lugar):
    try:
        return (lugar / "motor" / "VERSAO.txt").read_text("utf-8").strip()
    except OSError:
        return None


TROCAR = r"""
# Troca o programa da Estante 3 pela versão nova, depois que ela fechar. Escrito por ela mesma (atualizar.py).
param([int]$Quem, [string]$Lugar, [string]$Abrir, [switch]$SemAbrir)
$ErrorActionPreference = 'Stop'
function Anota($t) { Add-Content -LiteralPath (Join-Path $Lugar 'atualizacao.log') -Value ((Get-Date -Format 'dd/MM/yyyy HH:mm:ss') + '  ' + $t) -Encoding UTF8 }
function Insiste($fazer) {  # um antivírus pode segurar uma pasta por alguns segundos
  for ($n = 1; ; $n++) { try { & $fazer; return } catch { if ($n -ge 20) { throw }; Start-Sleep -Milliseconds 500 } }
}
$partes, $trocadas = @('app', 'python', 'motor'), @()
Set-Content -LiteralPath (Join-Path $Lugar 'atualizar.comecou') -Value $PID
try {
  for ($i = 0; $i -lt 120 -and (Get-Process -Id $Quem -ErrorAction SilentlyContinue); $i++) { Start-Sleep -Milliseconds 500 }
  if (Get-Process -Id $Quem -ErrorAction SilentlyContinue) { throw 'a Estante não fechou' }
  Start-Sleep -Seconds 1
  foreach ($parte in $partes) {
    $de = Join-Path $Lugar "nova\$parte"; $atual = Join-Path $Lugar $parte; $velha = Join-Path $Lugar "$parte-anterior"
    if (-not (Test-Path -LiteralPath $de)) { continue }
    if (Test-Path -LiteralPath $velha) { Insiste { Remove-Item -LiteralPath $velha -Recurse -Force } }
    $trocadas += $parte
    if (Test-Path -LiteralPath $atual) { Insiste { Rename-Item -LiteralPath $atual "$parte-anterior" } }
    Insiste { Move-Item -LiteralPath $de $atual }
  }
  foreach ($nome in @('Estante3', 'Estante')) {  # a segunda é de quem veio da Estante 2, que é trocada no mesmo lugar
    $reg = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$nome"
    if ((Test-Path $reg) -and (Get-ItemProperty $reg).InstallLocation -eq $Lugar) { Set-ItemProperty $reg DisplayVersion ((Get-Content -LiteralPath (Join-Path $Lugar 'app\VERSAO.txt') -Raw).Trim()) }
  }
  Anota 'Estante 3 atualizada.'
} catch {
  Anota ('Não deu para atualizar: ' + $_)
  foreach ($parte in $trocadas) {  # ou troca tudo, ou nada: programa novo com Python velho não abre
    $atual = Join-Path $Lugar $parte; $velha = Join-Path $Lugar "$parte-anterior"
    if (-not (Test-Path -LiteralPath $velha)) { continue }
    try { if (Test-Path -LiteralPath $atual) { Remove-Item -LiteralPath $atual -Recurse -Force }; Rename-Item -LiteralPath $velha $parte } catch { Anota ('Também não deu para voltar ' + $parte + ': ' + $_) }
  }
}
Remove-Item -LiteralPath (Join-Path $Lugar 'nova') -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath (Join-Path $Lugar 'atualizar.comecou') -ErrorAction SilentlyContinue
if (-not $SemAbrir) { Start-Process -FilePath (Join-Path $Lugar 'python\pythonw.exe') -ArgumentList ('"' + (Join-Path $Lugar "app\$Abrir") + '"') -WorkingDirectory (Join-Path $Lugar 'app') }
"""


class Atualizacao:
    def __init__(self, est, lugar=LUGAR):
        self.est, self.lugar, self.sair = est, Path(lugar), lambda: None  # sair: quem abre o programa diz como ele fecha
        self.agora, self.parte, self.erro, self._trava = None, 0, None, threading.Lock()  # agora: "programa" ou "motor", enquanto baixa

    def ligar(self):
        def olhar():
            if instalada():
                try:
                    troca.acertar(self.lugar)
                except (OSError, subprocess.SubprocessError) as e:
                    print("[troca] os atalhos não mudaram agora:", type(e).__name__)
            time.sleep(60)
            while True:
                if self.est.banco and time.time() - (self._guardado().get("ultima") or 0) > DIA:
                    self.ver()
                    self.est.avisos.mandar("atualizacao")
                    self.est.banco.soltar()
                time.sleep(3600)
        threading.Thread(target=olhar, daemon=True).start()

    def _guardado(self):
        b = self.est.banco
        try:
            return Ac.ajuste(b.ler(), GUARDA, {}) if b else {}
        except sqlite3.ProgrammingError:  # os dados estão sendo trocados neste instante
            return {}

    def ver(self):
        """Pergunta qual é a versão mais nova. True se conseguiu."""
        nova, certo = self._guardado().get("nova"), False
        try:
            with internet.caiu(), abrir(f"https://api.github.com/repos/{REPOSITORIO}/releases/latest") as r:
                d = json.loads(r.read(2 << 20))
            v = str(d.get("tag_name") or "").lstrip("vV")
            z = next((a for a in d.get("assets") or [] if re.fullmatch(r"Estante-[\d.]+\.zip", str(a.get("name")))), None)
            nova, certo = None, True
            a = next((a for a in d.get("assets") or [] if z and a.get("name") == f"{z['name']}.assinatura"), {})
            if z and tupla(v) > tupla(VERSAO):
                nova = {"versao": v, "url": z["browser_download_url"], "bytes": z.get("size"), "sha256": str(z.get("digest") or "").removeprefix("sha256:"), "assinatura": a.get("browser_download_url"), "notas": str(d.get("body") or "")[:3000]}
        except (OSError, ValueError, KeyError, TypeError, AttributeError, NaoDeu) as e:
            print("[atualizacao] não consegui ver se há versão nova:", type(e).__name__)
        if certo and self.est.banco:  # sem resposta, "olhou hoje" seria mentira: tenta de novo na próxima hora
            with self.est.banco.gravar() as c:
                Ac.guardar_ajuste(c, GUARDA, {"ultima": time.time(), "nova": nova})
        return certo

    def _novo_motor(self, certo, pasta, destino):
        a = pasta / "motor.zip"
        baixar(certo["url"], a, certo["sha256"], certo["bytes"], self._andou)
        soltar(a, destino, ("motor",))
        if not (destino / "motor/java/bin/java.exe").exists() or not (destino / "motor/motor/motor.jar").exists():
            raise NaoDeu("o motor veio incompleto")

    def _andou(self, p):
        if (n := round(p * 100)) != self.parte:
            self.parte = n
            self.est.avisos.mandar("atualizacao")

    def _fazer(self, o_que, f):
        with self._trava:
            if self.agora:
                return False
            self.agora, self.parte, self.erro = o_que, 0, None
        self.est.avisos.mandar("atualizacao")

        def rodar():
            pasta = self.est.dados / "atualizacao"
            try:
                shutil.rmtree(pasta, ignore_errors=True)
                pasta.mkdir(parents=True)
                f(pasta)
            except Exception as e:
                import traceback
                traceback.print_exc()
                self.erro = f"Não deu para baixar agora: {e}." if isinstance(e, NaoDeu) else "Não deu para baixar agora. Veja a internet e tente de novo." if isinstance(e, OSError) else f"Não deu para terminar ({type(e).__name__})."
            finally:
                shutil.rmtree(pasta, ignore_errors=True)
                self.agora = None
                self.est.avisos.mandar("atualizacao")
        threading.Thread(target=rodar, daemon=True).start()
        return True

    # ---------------------------------------------------------------- o motor, quando falta
    def pegar_motor(self):
        certo = motor_certo()
        if not certo or not instalada():
            raise Ac.NaoDa("Esta Estante roda pela pasta do código. Monte o motor na pasta Motor.")

        def fazer(pasta):
            self._novo_motor(certo, pasta, pasta / "novo")
            alvo = self.lugar / "motor"
            if alvo.exists():
                raise NaoDeu("o motor já está no lugar")
            for _ in range(20):
                try:
                    shutil.move(pasta / "novo/motor", alvo)
                    break
                except PermissionError:
                    time.sleep(.5)
            self.est.fontes.achar_motor()
        return self._fazer("motor", fazer)

    # ---------------------------------------------------------------- a versão nova
    def _assinada(self, nova):
        """Antes de baixar: a versão, o tamanho e a impressão digital são os que foram assinados?"""
        if not nova.get("assinatura"):
            raise NaoDeu("a versão nova não veio assinada")
        with internet.caiu(), abrir(nova["assinatura"]) as r:
            a = r.read(1000).decode("ascii", "replace").strip()
        if not assinatura.confere(CHAVE, a, nova["versao"], nova["sha256"], nova["bytes"]):
            raise NaoDeu("a assinatura da versão nova não confere")

    def preparar(self, nova, pasta):
        """Deixa app, python e, se mudou, motor em <lugar>/nova."""
        destino = self.lugar / "nova"
        shutil.rmtree(destino, ignore_errors=True)
        self._assinada(nova)
        baixar(nova["url"], pasta / "estante.zip", nova["sha256"], nova["bytes"], self._andou)
        soltar(pasta / "estante.zip", destino, ("app", "python"))
        app = destino / "app"
        if not (app / "Estante3.pyw").exists() or not (destino / "python/pythonw.exe").exists():
            raise NaoDeu("a versão nova veio incompleta")
        try:
            certo = json.loads((app / "motor.json").read_text("utf-8"))
        except (OSError, ValueError):
            certo = None
        if certo and versao_do_motor(self.lugar) not in (None, certo["versao"]):  # quem não tem o motor continua sem
            self.parte = 0
            self._novo_motor(certo, pasta, destino)
        return destino

    def abrir_troca(self, sem_abrir=False):
        script, comecou = self.lugar / "atualizar.ps1", self.lugar / "atualizar.comecou"
        comecou.unlink(missing_ok=True)
        script.write_text(TROCAR, "utf-8-sig")  # com BOM, o PowerShell do Windows lê os acentos certo
        args = ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Quem", str(os.getpid()), "-Lugar", str(self.lugar), "-Abrir", "Estante3.pyw"]
        # grupo próprio e sem janela: continua vivo quando a Estante fecha. A pasta de trabalho não pode ser a "app", que vai mudar de nome
        p = subprocess.Popen(args + ["-SemAbrir"] * sem_abrir, creationflags=0x00000200 | 0x08000000, close_fds=True, cwd=self.lugar, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        fim = time.time() + 30
        while time.time() < fim and not comecou.exists() and p.poll() is None:
            time.sleep(.1)
        if not comecou.exists():
            p.kill()
            raise NaoDeu("o Windows não deixou abrir a troca. Baixe o instalador na página da Estante no GitHub")

    def atualizar(self):
        nova = self._guardado().get("nova")
        if not instalada():
            raise Ac.NaoDa("Esta Estante roda pela pasta do código. Baixe a versão nova na página do GitHub.")
        if not nova or tupla(nova["versao"]) <= tupla(VERSAO):
            raise Ac.NaoDa("Você já tem a versão mais nova.")
        self._livre()

        def fazer(pasta):
            self.preparar(nova, pasta)
            try:
                self._livre()  # um jogo pode ter sido aberto enquanto a versão nova baixava
            except Ac.NaoDa as e:
                raise NaoDeu(str(e).rstrip(".")) from None
            self.abrir_troca()
            time.sleep(1)
            self.sair()
        return self._fazer("programa", fazer)

    def _livre(self):
        if self.est.jogos.sessoes.ids():
            raise Ac.NaoDa("Feche o jogo que está aberto antes de atualizar.")
        if self.est.trazendo:
            raise Ac.NaoDa("Espere a Estante terminar de trazer os dados.")

    def outra(self):
        """A Estante 2 (ou uma 3 repetida) que ainda está instalada. Pela pasta do código, não olha."""
        o = troca.outra(self.lugar) if instalada() else None
        if o and o["tipo"] == "2":
            c = self._conferencia()
            o["trouxe"] = bool(c and c.get("certo"))
            o["usada_depois"] = o["trouxe"] and troca.usada_depois(self.est.antiga, c["quando"])
        return o

    def _conferencia(self):
        b = self.est.banco
        try:
            return Ac.ajuste(b.ler(), "estante3.conferencia") if b else None
        except sqlite3.ProgrammingError:
            return None

    def pode_trazer(self):
        """Trazer os dados da Estante 2 vale até ela sair do computador. Depois, seria só dado velho."""
        return not instalada() or not self._conferencia() or bool((o := self.outra()) and o["tipo"] == "2")

    def tirar_a_2(self):
        troca.tirar(self.lugar, lambda: self.est.avisos.mandar("atualizacao"))

    def situacao(self):
        g, m = self._guardado(), motor_certo()
        nova = g.get("nova")
        return {"versao": VERSAO, "instalada": instalada(), "nova": {k: nova.get(k) for k in ("versao", "notas", "bytes")} if nova and tupla(nova.get("versao")) > tupla(VERSAO) else None,
                "ultima": g.get("ultima"), "agora": self.agora, "parte": self.parte, "erro": self.erro, "motor": m["bytes"] if m and instalada() else None, "outra": self.outra(), "pode_trazer": self.pode_trazer()}


def rotas(est):
    bp, A = Blueprint("atualizacao", __name__, url_prefix="/api/atualizacao"), est.atualizacao

    @bp.errorhandler(Ac.NaoDa)
    def nao_da(e):
        return jsonify({"erro": str(e)}), 409

    @bp.get("")
    def como_esta():
        return jsonify(A.situacao())

    @bp.post("/ver")
    def ver():
        if not A.ver():
            raise Ac.NaoDa("Não consegui falar com o GitHub agora. Veja a internet e tente de novo.")
        return jsonify(A.situacao())

    @bp.post("")
    def atualizar():
        return jsonify({"comecou": A.atualizar()}), 202

    @bp.post("/tirar-a-2")
    def tirar_a_2():
        A.tirar_a_2()
        return jsonify({"ok": True}), 202

    @bp.post("/motor")
    def motor():
        return jsonify({"comecou": A.pegar_motor()}), 202

    return bp

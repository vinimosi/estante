"""Cópias de segurança do banco: uma por dia, sozinha, e as que a pessoa pedir.

Ficam em `copias/`, na pasta de dados: um zip com o banco inteiro. As capas e os capítulos baixados não entram, e os acessos das contas
nunca entram. Voltar a uma cópia guarda antes o que está valendo; um banco estragado também é guardado, com a data no nome."""
import os
import re
import shutil
import threading
import time
import traceback
import zipfile
from contextlib import contextmanager
from pathlib import Path

from flask import Blueprint, jsonify, request

from .banco import Banco, BancoEstragado, BancoMaisNovo
from .conversao import ATUAL
from .lugares import trocar

NOME = re.compile(r"estante-(\d{4}-\d\d-\d\d-\d{6})(?:-\d+)?-(sozinha|pedida|antes)\.zip")
FICAM = {"sozinha": 10, "antes": 5}  # as pedidas ficam até a pessoa tirar
DIA, MAIOR = 20 * 3600, 4 << 30


class NaoVoltou(Exception):
    """O texto vai para a tela."""


class Copias:
    def __init__(self, est):
        self.est, self.pasta, self._uma, self._fim = est, est.dados / "copias", threading.Lock(), threading.Event()

    def lista(self):
        r = []
        for p in self.pasta.glob("estante-*.zip") if self.pasta.is_dir() else ():
            m = NOME.fullmatch(p.name)
            if m:
                s = p.stat()
                r.append({"nome": p.name, "tipo": m[2], "em": s.st_mtime, "tamanho": s.st_size})
        return sorted(r, key=lambda x: (x["em"], x["nome"]), reverse=True)

    def guardar(self, tipo="pedida"):
        """Só aparece na lista depois de pronta e conferida."""
        with self._uma:
            if not self.est.banco:
                raise NaoVoltou("Não há dados abertos para guardar.")
            self.pasta.mkdir(parents=True, exist_ok=True)
            for resto in self.pasta.glob("*.tmp*"):
                resto.unlink(missing_ok=True)
            base = f"estante-{time.strftime('%Y-%m-%d-%H%M%S')}"
            nome = next(n for n in (f"{base}{i}-{tipo}.zip" for i in ("", *(f"-{k}" for k in range(1, 100)))) if not (self.pasta / n).exists())
            solto, tmp = self.pasta / "copiando.tmp.db", self.pasta / (nome + ".tmp")
            try:
                self.est.banco.copiar(solto)
                with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
                    z.write(solto, "estante.db")
                with zipfile.ZipFile(tmp) as z:
                    if z.testzip():
                        raise OSError("a cópia não saiu inteira")
                trocar(tmp, self.pasta / nome)
            finally:
                for x in self.pasta.glob("*.tmp*"):
                    x.unlink(missing_ok=True)
            quantas = {}
            for x in self.lista():  # da mais nova para a mais velha
                quantas[x["tipo"]] = quantas.get(x["tipo"], 0) + 1
                if quantas[x["tipo"]] > FICAM.get(x["tipo"], 1 << 30):
                    (self.pasta / x["nome"]).unlink(missing_ok=True)
            return nome

    def _soltar(self, nome):
        """Abre e confere a cópia fora do lugar. Devolve o banco pronto para entrar."""
        arq = self.pasta / nome if NOME.fullmatch(str(nome)) else None
        if not arq or not arq.is_file():
            raise NaoVoltou("Essa cópia não está mais na pasta.")
        novo = self.est.dados / "voltando.db"
        for x in self.est.dados.glob("voltando.db*"):
            x.unlink()
        try:
            with zipfile.ZipFile(arq) as z:
                if z.getinfo("estante.db").file_size > MAIOR:
                    raise zipfile.BadZipFile
                with z.open("estante.db") as de, open(novo, "wb") as para:
                    shutil.copyfileobj(de, para, 1 << 20)
            b = Banco(novo)
            try:
                b.ler().execute("PRAGMA wal_checkpoint(TRUNCATE)")
            finally:
                b.fechar()
        except (zipfile.BadZipFile, KeyError, BancoEstragado, EOFError, RuntimeError, NotImplementedError) as e:
            raise NaoVoltou("Essa cópia está estragada. Os dados de agora não mudaram; escolha outra.") from e
        except BancoMaisNovo as e:
            raise NaoVoltou(str(e)) from e
        return novo

    def voltar(self, nome):
        est = self.est
        try:
            novo = self._soltar(nome)
            with est.parada("voltar a uma cópia"):
                atual = est.dados / ATUAL
                if est.banco:
                    self.guardar("antes")
                    est.banco.ler().execute("PRAGMA wal_checkpoint(TRUNCATE)")
                    est._fechar()
                elif atual.exists():
                    base = f"estante-estragada-{time.strftime('%Y-%m-%d-%H%M%S')}.db"
                    for fim in ("-wal", "-shm", ""):
                        if (est.dados / (ATUAL + fim)).exists():
                            trocar(est.dados / (ATUAL + fim), est.dados / (base + fim))
                for fim in ("-wal", "-shm"):  # o resto do banco que saiu não pode se misturar com o que entra
                    (est.dados / (ATUAL + fim)).unlink(missing_ok=True)
                trocar(novo, atual)
                est._abrir()
            if est.problema:
                raise NaoVoltou(est.problema)
        finally:
            for x in est.dados.glob("voltando.db*"):
                x.unlink(missing_ok=True)

    # ------------------------------------------------------------ sozinha
    def se_for_a_hora(self):
        ultima = next((x["em"] for x in self.lista() if x["tipo"] == "sozinha"), 0)
        if self.est.banco and not self.est.trazendo and not 0 <= time.time() - ultima < DIA:
            return self.guardar("sozinha")

    def ligar(self):
        def anda():
            while not self._fim.wait(60):
                try:
                    self.se_for_a_hora()
                except Exception:
                    traceback.print_exc()
                finally:
                    if self.est.banco:
                        self.est.banco.soltar()
                if self._fim.wait(3600):
                    return
        threading.Thread(target=anda, daemon=True).start()

    def fechar(self):
        self._fim.set()


def rotas(est):
    bp = Blueprint("copias", __name__)

    @bp.errorhandler(NaoVoltou)
    def nao(e):
        return jsonify({"erro": str(e)}), 409

    @bp.errorhandler(OSError)
    def disco(e):
        traceback.print_exc()
        return jsonify({"erro": "O Windows não deixou gravar a cópia. Veja se há espaço no disco. Os dados de agora continuam valendo."}), 409

    @bp.get("/api/copias")
    def lista():
        return jsonify(est.copias.lista())

    @bp.post("/api/copias")
    def guardar():
        return jsonify({"nome": est.copias.guardar()})

    @bp.post("/api/copias/voltar")
    def voltar():
        b = request.get_json(silent=True)
        est.copias.voltar(b.get("nome") if isinstance(b, dict) else None)
        return jsonify({"ok": True})

    @bp.post("/api/copias/pasta")
    def pasta():
        est.copias.pasta.mkdir(parents=True, exist_ok=True)
        os.startfile(est.copias.pasta)
        return jsonify({"ok": True})

    return bp

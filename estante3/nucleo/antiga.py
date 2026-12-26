"""Leitura dos dados da Estante 2 (JSON). Só lê: nada é criado, trocado ou apagado na pasta dela."""
import json
import shutil
import time
from pathlib import Path

FORMATO_JOGOS = 3
ARQUIVOS = {"library.json": dict, "leitura.json": dict, "config.json": dict, "musicas.json": list}
# o que fica de fora de propósito, com o motivo que aparece na tela
DE_FORA = {
    "wand.json": "lista do Wand, buscada de novo quando for preciso",
    "mangaupdates.acesso": "acesso à conta do MangaUpdates: não é copiado; entre de novo em Leitura, Contas",
    "copias": "cópias de segurança da Estante 2: continuam lá",
    "baixados": "capítulos baixados: conferidos no lugar; são copiados em Leitura, Downloads",
    "estante.log": "registro de funcionamento",
}


class NaoDaParaTrazer(Exception):
    """Mensagem pronta para a tela."""


def _bytes(arq):
    for i in range(60):  # a Estante 2 pode estar trocando o arquivo neste instante
        try:
            return arq.read_bytes()
        except FileNotFoundError:
            return None
        except PermissionError:
            if i == 59:
                raise NaoDaParaTrazer(f"O arquivo {arq.name} da Estante 2 está ocupado. Tente de novo daqui a pouco.")
            time.sleep(0.05)


def existe(pasta):
    return any((Path(pasta) / n).exists() for n in ("library.json", "leitura.json"))


def copiar(antiga, destino):
    """Copia os arquivos de dados para `destino`. A conversão trabalha só com esta cópia."""
    antiga, destino = Path(antiga), Path(destino)
    if not existe(antiga):
        raise NaoDaParaTrazer("Não achei os dados da Estante 2 neste computador.")
    shutil.rmtree(destino, ignore_errors=True)
    (destino / "letras").mkdir(parents=True)
    for n in ARQUIVOS:
        b = _bytes(antiga / n)
        if b is not None:
            (destino / n).write_bytes(b)
    for a in sorted((antiga / "letras").glob("*.json")):
        b = _bytes(a)
        if b is not None:
            (destino / "letras" / a.name).write_bytes(b)
    return destino


def abrir(copia):
    """Lê a cópia. Devolve {"library": ..., "leitura": ..., "config": ..., "musicas": ..., "letras": {nome: dados}}."""
    copia, tudo = Path(copia), {}
    for n, tipo in ARQUIVOS.items():
        arq = copia / n
        if not arq.exists():
            dados = tipo()
        else:
            try:
                dados = json.loads(arq.read_text("utf-8"))
                if not isinstance(dados, tipo):
                    raise ValueError
            except ValueError:
                raise NaoDaParaTrazer(f"O arquivo {n} da Estante 2 está estragado. Abra a Estante 2: ela mostra como voltar uma cópia.")
        tudo[n.split(".")[0]] = dados
    lib = tudo["library"]
    if lib.get("games") and lib.get("versao") != FORMATO_JOGOS:
        raise NaoDaParaTrazer("Os dados são de uma Estante mais antiga. Atualize e abra a Estante 2 uma vez, e tente de novo.")
    tudo["letras"] = {}
    for a in sorted((copia / "letras").glob("*.json")):
        try:
            tudo["letras"][a.stem] = json.loads(a.read_text("utf-8"))
        except ValueError:
            tudo["letras"][a.stem] = None  # letra estragada: é buscada de novo (aparece na conferência)
    return tudo

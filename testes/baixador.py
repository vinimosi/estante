"""Uma fonte de mentira que anota cada pedido, e a fila de verdade em cima dela. Também roda sozinho, para o teste matar no meio."""
import io
import os
import sys
import threading
import time
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from estante3.leitura.motor import Falha


def foto(n, tipo="JPEG"):
    b = io.BytesIO()
    Image.new("RGB", (60, 90), (n * 9 % 255, n * 31 % 255, 80)).save(b, tipo)
    return b.getvalue()


class Paginas:
    """Capítulo "c5" tem 5 páginas; "c20 trava7" para na página 7. O registro vai para um arquivo, para sobreviver ao processo."""
    idioma, sabe = "pt-BR", frozenset(("buscar", "obra", "paginas", "imagem"))

    def __init__(self, id, registro, demora=0.0):
        self.id, self.nome, self.registro, self.demora = id, f"Fonte {id}", Path(registro), demora
        self.trava, self.agora, self.maximo, self.vezes, self.muda, self.preso = threading.Lock(), 0, 0, {}, False, 60

    def anotar(self, t):
        with self.trava, open(self.registro, "a", encoding="utf-8") as f:
            f.write(f"{self.id} {t}\n")

    def pedir(self, faz, dados=None, prazo=30, cancela=None):
        url = dados["capitulo"]["url"]
        self.anotar(f"lista {url}")
        if "verifica" in url:
            raise Falha("verificacao")
        self.vezes[url] = self.vezes.get(url, 0) + 1
        return [{"url": f"{url}/{i}", "imagem": f"{url}/{i}" + (f"?{self.vezes[url]}" if "vence" in url else "")} for i in range(1, int(url.split()[0].strip("c").split("-")[0]) + 1)]

    def imagem(self, url, imagem, prazo):
        cap, n = url.rsplit("/", 1)
        n = int(n)
        with self.trava:
            self.agora += 1
            self.maximo = max(self.maximo, self.agora)
        try:
            self.anotar(f"pagina {url}")
            time.sleep(self.demora)
            if "trava7" in cap and n >= 7 and not self.muda and not self.registro.with_suffix(".livre").exists():
                time.sleep(self.preso)
                raise Falha("prazo")
            if "vence" in cap and n == 3 and not imagem.endswith("?2"):
                raise Falha("http")
            ruim = n == 3 and not self.muda and (("sempre" in cap) or self.vezes.setdefault(url, 0) < 1)
            self.vezes[url] = self.vezes.get(url, 0) + 1
            if ruim and "html" in cap:
                return b"<html>Volte mais tarde</html>"
            if ruim and "corrompida" in cap:
                return foto(n)[:-200]
            if ruim and "falta" in cap:
                raise Falha("http")
            return foto(n, "PNG" if n % 2 else "JPEG")
        finally:
            with self.trava:
                self.agora -= 1


def por(est, fontes, n_caps):
    """Obras com capítulos em cada fonte. n_caps: {fonte: [chaves]}. Devolve {fonte: (série, [caps])}."""
    fora = {}
    for f in fontes:
        est.fontes.proprias[f.id] = f
    with est.banco.gravar() as c:
        for k, chaves in n_caps.items():
            s = f"serie-{k}"
            c.execute("INSERT INTO series (id, ordem, nome, autor, tipo, aqui) VALUES (?, 900, ?, 'Alguém & Outro', 'Mangá', 1)", (s, f"Obra: {k}?"))
            of = c.execute("INSERT INTO obra_fontes (serie, fonte, chave, origem, principal) VALUES (?,?,?,'pessoa',1)", (s, k, "/o")).lastrowid
            l = []
            for i, ch in enumerate(chaves, 1):
                l.append(c.execute("INSERT INTO caps (serie, numero, rotulo) VALUES (?,?,?)", (s, i, f"Capítulo {i}")).lastrowid)
                c.execute("INSERT INTO edicoes (cap, obra_fonte, chave, nome, numero, ordem, acesso, na_fonte) VALUES (?,?,?,?,?,?,?,'disponivel')", (l[-1], of, ch, f"Capítulo {i}: Título", i, i, "trancado" if "pago" in ch else "livre"))
            fora[k] = (s, l)
    return fora


def main(dados, registro, demora):
    os.environ["ESTANTE3_SO_LOCAL"] = "1"
    from estante3.servidor import criar
    est = criar(dados, Path(dados) / "nao-ha").estante
    est.fontes.proprias["um"] = Paginas("um", registro, float(demora))
    est.downloads.ligar()
    print("ligou", flush=True)
    while est.downloads.trabalhando() or not est.banco.ler().execute("SELECT NOT EXISTS (SELECT 1 FROM baixados WHERE situacao <> 'completo')").fetchone()[0]:
        time.sleep(.02)
    print("acabou", flush=True)
    est.downloads.fechar()
    os._exit(0)


if __name__ == "__main__":
    main(*sys.argv[1:])

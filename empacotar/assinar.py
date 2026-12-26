"""A chave que assina as versões novas. Fica em ../Assinatura/estante.chave, fora do git, protegida pelo Windows: só esta conta, neste computador, abre.

    python empacotar/assinar.py criar      uma vez só; mostra a chave pública, que vai em estante3/nucleo/atualizar.py (CHAVE)

O empacotar.py assina sozinho. Se a chave se perder, crie outra e troque a CHAVE: quem já tem a Estante precisa baixar o instalador uma vez."""
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from estante3.nucleo import assinatura, segredos  # noqa: E402
from estante3.nucleo.atualizar import CHAVE  # noqa: E402

ARQ = RAIZ.parent / "Assinatura" / "estante.chave"


def criar():
    if ARQ.exists():
        raise SystemExit("A chave já existe. Trocar de chave obriga todo mundo a baixar o instalador de novo.")
    privada, publica = assinatura.criar()
    ARQ.parent.mkdir(exist_ok=True)
    with open(ARQ, "xb") as f:
        f.write(segredos.proteger(privada))
    print(publica)


def assinar(z, versao, sha256):
    """Escreve <zip>.assinatura ao lado, já conferida como o programa vai conferir."""
    if not ARQ.exists():
        raise SystemExit("Falta a chave de assinatura (../Assinatura/estante.chave).")
    n = z.stat().st_size
    a = assinatura.assinar(segredos.abrir(ARQ.read_bytes()), versao, sha256, n)
    if not assinatura.confere(CHAVE, a, versao, sha256, n):
        raise SystemExit("A chave guardada não é a que o programa espera (CHAVE, em nucleo/atualizar.py).")
    s = z.with_name(z.name + ".assinatura")
    s.write_text(a + "\n", "ascii")
    return s


if __name__ == "__main__":
    criar() if sys.argv[1:] == ["criar"] else print(__doc__)

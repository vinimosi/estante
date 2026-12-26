"""O empacotador diz qual motor usou e só aceita o desta Estante. Com motores de mentira; o pacote de verdade é provado pelo empacotar/conferir.py."""
import hashlib
import shutil
import sys
import zipfile
from pathlib import Path

from apoio import RAIZ, check, fim

PROGRAMA = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROGRAMA / "empacotar"))
import empacotar as E


def motor(nome, paginas=True, codigo="fun a() = 1\n"):
    m = RAIZ / nome
    (m / "src/motor").mkdir(parents=True)
    (m / "src/motor/A.kt").write_bytes(codigo.encode())
    (m / "dist/motor").mkdir(parents=True)
    with zipfile.ZipFile(m / "dist/motor/motor.jar", "w") as z:
        z.writestr("estante/Motor.class", b"x")
        if paginas:
            z.writestr("estante/Pagina.class", b"x")
    (m / "dist/motor/FONTE.txt").write_text(E.fonte_do_motor(m))
    return m


def recusa(m, fonte):
    try:
        E.conferir_motor(m, fonte)
    except SystemExit as e:
        return str(e)


print("Qual motor")
check(E.pasta_do_motor(Path("X:/a/Estante3")) == Path("X:/a/Motor") and E.pasta_do_motor(Path("X:/a/Estante3-integracao")) == Path("X:/a/Motor-integracao"), "cada pasta da Estante usa o motor que é par dela, e não sempre o Motor/")
certo = motor("Motor-certo")
f = E.fonte_do_motor(certo)
check(E.conferir_motor(certo, f) == f, "o motor desta Estante é aceito")
check("Não achei" in (recusa(RAIZ / "não há", f) or ""), "sem motor montado, recusa e diz")
check("de antes" in (recusa(motor("Motor-antigo", False), f) or ""), "o motor de antes, que não abre páginas, é recusado")
check("não é o desta Estante" in (recusa(motor("Motor-outro", codigo="fun a() = 2\n"), f) or ""), "um motor de outro código é recusado")
velho = motor("Motor-velho")
(velho / "src/motor/A.kt").write_text("fun a() = 3\n")
check("montar.py" in (recusa(velho, E.fonte_do_motor(velho)) or ""), "código mudado depois de montar: pede para montar de novo")
(velho / "dist/motor/FONTE.txt").unlink()
check("montar.py" in (recusa(velho, E.fonte_do_motor(velho)) or ""), "e uma montagem que não diz de onde saiu também")
crlf = motor("Motor-crlf", codigo="fun a() = 1\r\n")
check(E.fonte_do_motor(crlf) == f, "o fim de linha do Windows não muda o código")

print("Recusar antes de mexer em qualquer coisa")
E.SAIDA = RAIZ / "dist"
E.SAIDA.mkdir()
(E.SAIDA / "de antes.exe").write_text("o instalador de antes")
E.programa = lambda *a: check(False, "não podia ter começado")
E.MOTOR = RAIZ / "Motor-antigo"
try:
    E.main()
    parou = False
except SystemExit:
    parou = True
check(parou and (E.SAIDA / "de antes.exe").exists(), "o que já estava em dist/ continua lá")

print("O que está guardado aqui")
real = E.pasta_do_motor(PROGRAMA)
if (real / "dist/motor/motor.jar").exists():
    check(E.conferir_motor(real, E.FONTE.read_text("ascii").strip()), f"a Estante {E.VERSAO} aponta para o motor de {real.name}/")
fim()

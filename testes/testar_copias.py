"""As cópias de segurança: a de cada dia, a pedida, voltar, e o banco que estragou. Nada sai desta pasta de teste."""
import os
import sqlite3
import threading
import time
import zipfile

from apoio import RAIZ, check, esperar, fim, montar_antiga

from estante3.nucleo import conversao
from estante3.nucleo.banco import Banco
from estante3.nucleo.copias import NaoVoltou
from estante3.servidor import criar

velha, nova = montar_antiga(), RAIZ / "nova"
conversao.trazer(velha, nova)
app = criar(nova, velha)
est = app.estante
cl = app.test_client()
pede = lambda p, c=None, m="POST": cl.open(p, method=m, json=c, base_url="http://127.0.0.1:8766", headers={"X-Estante": "1"})
nome = lambda i="s001": est.banco.ler().execute("SELECT nome FROM series WHERE id=?", (i,)).fetchone()[0]


def mudar(t, i="s001"):
    with est.banco.gravar() as c:
        c.execute("UPDATE series SET nome=? WHERE id=?", (t, i))


print("Guardar")
antes = nome()
check(est.copias.se_for_a_hora() and est.copias.se_for_a_hora() is None, "guarda uma por dia, sozinha")
p = pede("/api/copias", {}).json["nome"]
l = pede("/api/copias", m="GET").json
check([x["tipo"] for x in l] == ["pedida", "sozinha"] and all(x["tamanho"] > 1000 for x in l), "a pessoa também guarda quando quiser")
with zipfile.ZipFile(nova / "copias" / p) as z:
    check(z.namelist() == ["estante.db"], "a cópia é só o banco: nenhum acesso de conta vai junto")
for i in range(12):
    os.utime(nova / "copias" / est.copias.guardar("sozinha"), (time.time() - (12 - i) * 86400,) * 2)
l = est.copias.lista()
check(sum(x["tipo"] == "sozinha" for x in l) == 10 and any(x["nome"] == p for x in l), "ficam as dez últimas, e a pedida não sai")
check(not list((nova / "copias").glob("*.tmp*")), "nenhum resto pela metade")

print("Voltar")
mudar("Mudou depois")
check(pede("/api/copias/voltar", {"nome": p}).status_code == 200 and nome() == antes, "volta a como estava")
guardada = next(x["nome"] for x in est.copias.lista() if x["tipo"] == "antes")
check(pede("/api/copias/voltar", {"nome": guardada}).status_code == 200 and nome() == "Mudou depois", "e dá para voltar atrás: o de antes foi guardado")
mudar("Ainda grava")
check(nome() == "Ainda grava" and est.trazendo is None and est.downloads._segura == 0 and all(not v.parar.is_set() for v in (est.sinc, est.novos, est.navegador, est.lancamentos)), "tudo volta a andar")
for ruim in ("../estante.db", "estante-2026-01-01-000000-pedida.zip", None, 5, "..\\copias\\" + p):
    check(pede("/api/copias/voltar", {"nome": ruim}).status_code == 409 and nome() == "Ainda grava", f"{ruim!r}: recusado, e nada muda")
(nova / "copias" / "estante-2026-01-02-000000-pedida.zip").write_bytes(b"PK\x03\x04lixo")
with zipfile.ZipFile(nova / "copias" / "estante-2026-01-03-000000-pedida.zip", "w") as z:
    z.writestr("estante.db", b"SQLite format 3\0" + b"lixo" * 5000)
for d in (2, 3):
    r = pede("/api/copias/voltar", {"nome": f"estante-2026-01-0{d}-000000-pedida.zip"})
    check(r.status_code == 409 and "estragada" in r.json["erro"] and nome() == "Ainda grava", "cópia estragada: avisa, e os dados de agora continuam")
b = sqlite3.connect(nova / "futuro.db")
b.execute("PRAGMA user_version=999")
b.execute("CREATE TABLE x(y)")
b.commit()
b.close()
with zipfile.ZipFile(nova / "copias" / "estante-2026-01-04-000000-pedida.zip", "w") as z:
    z.write(nova / "futuro.db", "estante.db")
r = pede("/api/copias/voltar", {"nome": "estante-2026-01-04-000000-pedida.zip"})
check(r.status_code == 409 and "mais nova" in r.json["erro"], "cópia de uma versão mais nova: diz para atualizar")
check(not list(nova.glob("voltando.db*")), "sem restos na pasta de dados")

print("Quando algo está ocupado")
est.novos.fazendo.acquire()
segura = est.novos.segurar
est.novos.segurar = lambda prazo=60: segura(.1)
check(pede("/api/copias/voltar", {"nome": p}).status_code == 409 and nome() == "Ainda grava" and est.trazendo is None and est.downloads._segura == 0, "um trabalho que não para: desiste sem trocar")
est.novos.segurar = segura
est.novos.fazendo.release()
check(pede("/api/trazer").status_code == 202 and esperar(lambda: not est.trazendo) and est.downloads._segura == 0, "trazer os dados continua certo")

print("Fechar com gente usando")
erros = set()
for v in range(15):
    b, vai = Banco(nova / "junto.db"), True

    def anda(i, b=b, v=v):
        k = 0
        while vai:
            try:
                if i % 2:
                    with b.gravar() as c:
                        for q in "ab":
                            c.execute("INSERT INTO ajustes VALUES (?, ?)", (f"{v}-{i}-{k}{q}", q))
                    k += 1
                else:
                    list(b.ler().execute("SELECT * FROM ajustes"))
            except Exception as e:
                erros.add(type(e).__name__)
                return
    ts = [threading.Thread(target=anda, args=(i,)) for i in range(6)]
    for x in ts:
        x.start()
    time.sleep(.05)
    b.fechar()
    vai = False
    for x in ts:
        x.join(20)
b = Banco(nova / "junto.db")
qa, qb = (b.ler().execute("SELECT count(*) FROM ajustes WHERE valor=?", (q,)).fetchone()[0] for q in "ab")
check(erros == {"ProgrammingError"} and qa == qb > 0, "quem estava lendo recebe um erro comum, e nenhuma gravação fica pela metade")
b.fechar()

print("O banco estragou")
bom = nome()
est.copias.guardar()
ultima = est.copias.lista()[0]["nome"]
est._fechar()
bruto = bytearray((nova / "estante.db").read_bytes())
bruto[:4096] = os.urandom(4096)
(nova / "estante.db").write_bytes(bruto)
est.problema = None
app = criar(nova, velha)
est, cl = app.estante, app.test_client()
e = pede("/api/estado", m="GET").json
check(e["situacao"] == "problema" and e["copias"][0]["nome"] == ultima, "a tela diz que não abriu e mostra as cópias")
try:
    est.copias.guardar()
    check(False, "não guarda cópia de banco estragado")
except NaoVoltou:
    check(True, "não guarda cópia de banco estragado")
check(est.copias.se_for_a_hora() is None, "nem sozinha")
check(pede("/api/copias/voltar", {"nome": ultima}).status_code == 200 and nome() == bom, "volta da cópia")
fora = [x for x in nova.glob("estante-estragada-*.db")]
check(len(fora) == 1 and fora[0].read_bytes() == bytes(bruto), "e o arquivo estragado fica guardado como estava")
est._fechar()
fim()

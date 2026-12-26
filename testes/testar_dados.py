"""O banco e a conversão: nada se perde, nada muda na Estante 2 e a conferência acusa qualquer diferença."""
import json
import sqlite3
import threading
import time

from apoio import CHAVE, RAIZ, check, esperar, fim, foto, montar_antiga  # noqa: F401
from estante3.nucleo import antiga as A
from estante3.nucleo import banco as B
from estante3.nucleo import conversao as C
from estante3.nucleo import segredos

print("Banco")
b = B.Banco(RAIZ / "b.db")
inserir = "INSERT INTO tocadas (em, titulo) VALUES (?, ?)"
conta = lambda bb: bb.ler().execute("SELECT count(*) FROM tocadas").fetchone()[0]
try:
    with b.gravar() as c:
        c.execute(inserir, (1, "a"))
        raise RuntimeError
except RuntimeError:
    pass
check(conta(b) == 0, "gravação que falha no meio não deixa nada pela metade")
with b.gravar() as c:
    c.execute(inserir, (1, "a"))
    with b.gravar() as d:
        d.execute(inserir, (2, "b"))
check(conta(b) == 2, "gravação dentro de outra entra junto")


def varias(i):
    for k in range(25):
        with b.gravar() as c:
            c.execute(inserir, (i, str(k)))
        conta(b)
    b.soltar()


ts = [threading.Thread(target=varias, args=(i,)) for i in range(8)]
[t.start() for t in ts]
[t.join() for t in ts]
check(conta(b) == 202, "oito partes gravando ao mesmo tempo: nada se perde")
check(len(b._abertas) == 1, "cada parte fecha a conexão que abriu")
b.copiar(RAIZ / "copia.db")
k = B.Banco(RAIZ / "copia.db")
check(conta(k) == 202 and not list(RAIZ.glob("*.tmp")), "a cópia sai inteira com o banco em uso")
k.fechar()
passos = B.PASSOS[:]
B.PASSOS.append("ALTER TABLE tocadas ADD COLUMN nova TEXT;")
b.fechar()
b = B.Banco(RAIZ / "b.db")
check(conta(b) == 202 and (RAIZ / f"b-antes-do-formato-{len(B.PASSOS)}.db").exists(), "mudança de formato converte sozinha e guarda uma cópia de antes")
b.fechar()
B.PASSOS[:] = passos
for nome, erro in (("b.db", B.BancoMaisNovo), ("ruim.db", B.BancoEstragado)):
    (RAIZ / "ruim.db").write_bytes(b"isto nao e um banco" * 500)
    antes = (RAIZ / nome).read_bytes()
    try:
        B.Banco(RAIZ / nome)
        check(False, nome)
    except erro:
        check((RAIZ / nome).read_bytes() == antes, f"banco {'de versão mais nova' if nome == 'b.db' else 'estragado'} é recusado e fica como está")

print("Trazer os dados")
velha, nova = montar_antiga(), RAIZ / "nova"
nova.mkdir()
antes, etapas = foto(velha), []
rel = C.trazer(velha, nova, lambda e, p: etapas.append(e))
check(rel["certo"] and not rel["diferencas"], f"a conferência bate {rel['diferencas']} {[i for i in rel['itens'] if i['antes'] != i['agora']]}")
check(foto(velha) == antes, "nada mudou na pasta da Estante 2: mesmos arquivos, conteúdos e horas")
it = {i["nome"]: (i["antes"], i["agora"]) for i in rel["itens"]}
check(it["Jogos"] == (5, 5) and it["Jogos guardados"] == (1, 1) and it["Segundos jogados"] == (5562, 5562) and it["Sessões de jogo"] == (3, 3), "jogos, guardados, tempo e sessões")
check(it["Séries"] == (60, 60) and it["Links de capítulos"] == (6, 6) and it["Histórico de leitura"] == (5, 5) and it["Capas"] == (3, 3), "séries, links, histórico e capas")
check(sorted(p.name for p in nova.iterdir()) == ["capas", "estante.db"], "não sobra arquivo temporário")
check(list(dict.fromkeys(etapas)) == ["copiando", "jogos", "series", "historico", "capas", "conferindo"], "avisa cada etapa")
check(rel["baixados"] == {"registrados": 2, "no_lugar": 1, "sem_registro": 0}, "conta os capítulos baixados que estão no lugar")
check({x["nome"] for x in rel["de_fora"]} >= {"mangaupdates.acesso", "wand.json", "baixados"}, "diz o que ficou de fora e por quê")
b = B.Banco(nova / "estante.db")
um = lambda sql, *a: b.ler().execute(sql, a).fetchone()
j = um("SELECT * FROM jogos WHERE id='j001'")
check(j["nota"].endswith("🎮") and j["segundos"] == 5400 and [r[0] for r in b.ler().execute("SELECT valor FROM etiquetas WHERE obra='j001' AND grupo='etiqueta' ORDER BY ordem")] == ["RPG/Ação", "Curtos"], "acentos, notas e coleções na ordem")
check(um("SELECT loja_id FROM jogos WHERE id='j002'")[0] == "000440", "código da loja continua texto (não perde os zeros)")
check(json.loads(um("SELECT valor FROM obra_dados WHERE obra='j005' AND chave='year'")[0]) == "2020?" and um("SELECT ano FROM jogos WHERE id='j005'")[0] is None, "valor com formato inesperado é guardado como veio")
check(json.loads(um("SELECT valor FROM obra_dados WHERE obra='j005' AND chave='campo_do_futuro'")[0])["a"][2]["b"] == "ç", "campo desconhecido não se perde")
check(um("SELECT count(*) FROM leituras WHERE serie='sumiu'")[0] == 1, "leitura de uma série que não existe mais continua no histórico")
check(um("SELECT numero FROM capitulos WHERE rotulo='75.5'")[0] == 75.5 and um("SELECT numero FROM capitulos WHERE rotulo='especial'")[0] is None, "capítulos com meio número e sem número")
check(um("SELECT largura, matiz IS NOT NULL FROM capas WHERE arquivo='j001.jpg'")[:] == (300, 1) and um("SELECT largura FROM capas WHERE arquivo='sem-uso.jpg'")[0] is None, "mede as capas; a que não abre é trazida mesmo assim")
bruto = b"".join(p.read_bytes() for p in nova.glob("estante.db*"))
check(CHAVE.encode() not in bruto and b"segredo-do-mu" not in bruto, "as chaves de serviço não ficam em texto comum, e o acesso do MangaUpdates não é trazido")
check(segredos.abrir(um("SELECT valor FROM segredos WHERE chave='musica.genius_key'")[0]) == CHAVE + "-2", "e continuam valendo para esta conta do Windows")

print("A conferência acusa")
tudo = A.abrir(A.copiar(velha, RAIZ / "olhar"))
for oque, sql in (("um segundo a menos", "UPDATE jogos SET segundos = segundos - 1 WHERE id='j001'"), ("um link trocado", "UPDATE capitulos SET caminho='/b' WHERE rotulo='74'"),
                  ("duas etiquetas fora de ordem", "UPDATE etiquetas SET ordem = 9 WHERE valor='RPG/Ação'"), ("um registro a menos", "DELETE FROM leituras WHERE id=1"),
                  ("um campo desconhecido perdido", "DELETE FROM obra_dados WHERE chave='campo_do_futuro'"), ("uma capa a menos", "DELETE FROM capas WHERE arquivo='sem-uso.jpg'")):
    b.copiar(RAIZ / "mexido.db")
    m = B.Banco(RAIZ / "mexido.db")
    with m.gravar() as c:
        check(c.execute(sql).rowcount == 1, f"(mexi: {oque})")
    r = C.conferir(m, tudo, (), velha)
    m.fechar()
    check(not r["certo"], f"{oque}: percebe")
check(CHAVE not in json.dumps(C.diferencas({"sgdb_key": CHAVE}, {"sgdb_key": "x"})), "o relatório diz onde difere, sem mostrar o conteúdo")

print("Trazer de novo e falhas")
with b.gravar() as c:
    c.execute("INSERT OR REPLACE INTO ajustes VALUES ('estante3.tela', '{\"tema\": \"escuro\"}')")
b.fechar()
time.sleep(1.1)
check(C.trazer(velha, nova)["certo"], "dá para trazer de novo")
b = B.Banco(nova / "estante.db")
check("escuro" in b.ler().execute("SELECT valor FROM ajustes WHERE chave='estante3.tela'").fetchone()[0], "o tema escolhido continua")
b.fechar()
guardados = list(nova.glob("estante-antes-*.db"))
check(len(guardados) == 1 and sqlite3.connect(guardados[0]).execute("SELECT count(*) FROM jogos").fetchone()[0] == 6, "e o banco de antes fica guardado")
em_uso = (nova / "estante.db").read_bytes()
lib = json.loads((velha / "library.json").read_text("utf-8"))


def recusa(muda, parte, msg):
    muda()
    a = foto(velha)
    try:
        C.trazer(velha, nova)
        check(False, msg)
    except A.NaoDaParaTrazer as e:
        check(parte in str(e) and (nova / "estante.db").read_bytes() == em_uso and foto(velha) == a and not (nova / "trazendo").exists(), msg)


recusa(lambda: (velha / "library.json").write_text("{quebrado", "utf-8"), "estragado", "arquivo estragado: explica, e tudo fica como estava")
recusa(lambda: (velha / "library.json").write_text(json.dumps({**lib, "versao": 2}), "utf-8"), "mais antiga", "dados de formato antigo: pede para abrir a Estante 2")
recusa(lambda: (velha / "library.json").write_text(json.dumps({**lib, "games": [lib["games"][0]] * 2}), "utf-8"), "mesma identificação", "identificação repetida: não escolhe um e perde o outro")
montar_antiga()
original = C._serie
C._serie = lambda c, d, i, g: original(c, {**d, "ultimo_lido": 1.0} if d["id"] == "s001" else d, i, g)
r = C.trazer(velha, nova)
C._serie = original
check(not r["certo"] and any("ultimo_lido" in x for x in r["diferencas"]) and (nova / "estante.db").read_bytes() == em_uso, "conversão com defeito não troca o banco em uso")
(nova / "estante.db").write_bytes(b"estragou" * 999)
check(C.trazer(velha, nova)["certo"] and any(p.read_bytes()[:8] == b"estragou" for p in nova.glob("estante-antes-*.db")), "com o banco novo estragado, dá para trazer de novo e o estragado fica guardado")
outra = RAIZ / "mesmo-segundo"
outra.mkdir()
relogio, C.time.strftime = C.time.strftime, lambda *a: "20260101-000000"
for i in range(3):
    (outra / "estante.db").write_bytes(b"banco %d " % i * 900)
    C._guardar_o_de_antes(outra / "estante.db")
C.time.strftime = relogio
check({p.read_bytes()[:7] for p in outra.glob("estante-antes-*.db")} == {b"banco 0", b"banco 1", b"banco 2"}, "guardados no mesmo segundo não vão um por cima do outro")
try:
    C.trazer(velha, velha)
    check(False, "mesma pasta")
except A.NaoDaParaTrazer:
    check(True, "recusa usar a pasta da Estante 2 como sua")
fim()

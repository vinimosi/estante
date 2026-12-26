"""Os arquivos dos capítulos: nomes, quedas no meio, juntar obras, trazer os dados de novo e a cópia dos que a Estante 2 baixou."""
from apoio_baixar import *  # noqa: F403

print("Nomes de arquivo e imagens")
check([D.nome_seguro(x) for x in ("A/B: C?", "CON", "com1.txt", "fim. . ", "", "..")] == ["A B C", "_CON", "_com1.txt", "fim", "Sem nome", "Sem nome"] and len(D.nome_seguro("ã" * 300)) == 80, "nomes que servem em qualquer sistema")
k = lambda n, t=None, v=None: {"temporada": t, "volume": v, "numero": n, "rotulo": "Extra"}
check(D.arquivo_do_capitulo(k(12.5), "Chapter 12.5: A volta", "x")[:-11] == "Cap. 0012,5 - A volta" and D.arquivo_do_capitulo(k(3, 2), "S2 Cap 3", "x").startswith("T2 Cap. 0003") and D.arquivo_do_capitulo(k(None), "", "x").startswith("Extra ["), "o número vem antes, com zeros, e o título depois")
check(D.arquivo_do_capitulo(k(1), "", "a") != D.arquivo_do_capitulo(k(1), "", "b"), "dois capítulos com o mesmo nome não brigam pelo arquivo")
o, a = D.caber(Path("C:/" + "x" * 90), "Obra " + "o" * 75 + " [abcdef]", "Cap " + "c" * 76 + " [abcd].cbz")
check(len(str(Path("C:/" + "x" * 90) / "Baixados" / o / a)) <= 250 and o.endswith(" [abcdef]") and a.endswith(" [abcd].cbz"), "caminho comprido encolhe sem perder o código")


def ruim(b):
    try:
        imagens.conferir(b)
    except Falha as f:
        return f.codigo


check(imagens.conferir(BX.foto(1)) == (".jpg", 60, 90) and [ruim(x) for x in (b"<html>", BX.foto(1)[:-200], BX.foto(1, "PNG")[:-30], b"\x89PNG\r\n\x1a\n", b"")] == ["imagem"] * 5, "HTML, meia imagem e arquivo vazio não passam por página")

print("Juntar obras, separar e trazer os dados de novo")
app, est, d, F, tem = nova("volta", {"um": ["c3", "c3-1", "c20 trava7"], "dois": ["c3", "c3-1"]})
usar(app)
F["um"].preso = 3
d.ligar()
d.pedir(*tem["um"])
d.pedir(*tem["dois"])
check(esperar(lambda: len(linhas(est, "WHERE situacao='completo'")) == 4 and linhas(est, "WHERE situacao='baixando'")[0]["prontas"] == 6, 15), "quatro prontos e um pela metade")
foto = lambda: {(b["codigo"], b["cap"]) for b in linhas(est)}
antes = foto()
with est.banco.gravar() as g:
    u = U.unir(g, tem["um"][0], tem["dois"][0], 5)["id"]
check({r[0] for r in est.banco.ler().execute("SELECT DISTINCT k.serie FROM baixados b JOIN caps k ON k.id = b.cap")} == {tem["um"][0]}, "juntar leva os baixados da que sai")
with est.banco.gravar() as g:
    U.desfazer(g, u, 6)
check(foto() == antes, "desfazer devolve cada um")
codigos = {b["codigo"]: (b["situacao"], b["arquivo"], b["prontas"]) for b in linhas(est)}
ped("POST", "/api/trazer")
check(esperar(lambda: not est.trazendo and est.banco, 30) and est.relatorio["certo"], "traz os dados de novo com um download andando")
agora = {b["codigo"]: (b["situacao"] if b["situacao"] != "fila" else "baixando", b["arquivo"], b["prontas"]) for b in linhas(est)}
check(agora == codigos and est.banco.ler().execute("SELECT count(*) FROM baixar_paginas WHERE arquivo IS NOT NULL").fetchone()[0] == 6, "a fila, os prontos e as páginas da metade continuam")
F["um"].muda = True
check(calmo(est, d) and len(linhas(est, "WHERE situacao='completo'")) == 5, "e o download termina de onde estava")
d.segurar(1)

print("Copiar os que a Estante 2 baixou")
lei = json.loads((velha / "leitura.json").read_text("utf-8"))
sid = lei["series"][0]["id"]
lei["series"][0]["baixados"] = {"1": {"nome": "Chapter 1", "paginas": 2, "t": 1793591324.0}, "2.5": {"nome": "", "paginas": 2, "t": 1}, "7": {"nome": "sumiu"}, "8": {"nome": "ruim"}}
lei["series"][0]["weebcentral"] = {"id": "01ABC", "slug": "x", "titulo": "Nome lá"}
v2 = RAIZ / "antiga2"
shutil.copytree(velha, v2)
(v2 / "leitura.json").write_text(json.dumps(lei), "utf-8")
(v2 / "baixados" / sid).mkdir(parents=True, exist_ok=True)
for k_ in ("1", "2.5"):
    with zipfile.ZipFile(v2 / "baixados" / sid / f"{k_}.cbz", "w") as z:
        z.writestr("001.png", BX.foto(1, "PNG"))
        z.writestr("002.png", BX.foto(2, "PNG"))
(v2 / "baixados" / sid / "8.cbz").write_bytes(b"nada")
marca = lambda: {str(x): (x.stat().st_mtime_ns, x.stat().st_size) for x in v2.rglob("*") if x.is_file()}
antes = marca()
conversao.trazer(v2, RAIZ / "copia")
app = criar(RAIZ / "copia", v2)
est, d = app.estante, app.estante.downloads
usar(app)
check(ped("GET", "")[1]["copiar"]["capitulos"] == 3, "conta os que estão no lugar")
ped("POST", "/copiar")
check(esperar(lambda: not d.tarefa, 15) and len(linhas(est, "WHERE situacao='completo' AND paginas=2")) == 2 and all(d.caminho(b).exists() for b in linhas(est)), "copia os inteiros; o que não abre fica de fora")
check(marca() == antes, "a pasta da Estante 2 fica igual")
check(est.banco.ler().execute("SELECT chave FROM obra_fontes WHERE serie=? AND fonte='weebcentral'", (sid,)).fetchone()[0] == "01ABC", "a obra fica ligada à WeebCentral, como lá")
ped("POST", "/copiar")
check(esperar(lambda: not d.tarefa, 15) and len(linhas(est)) == 2, "copiar de novo não repete")

print("Cenário 9 e 20 quedas: matar o programa no meio")


def filho(nome, demora):
    return subprocess.Popen([sys.executable, str(AQUI / "baixador.py"), str(RAIZ / nome), str(RAIZ / f"{nome}.txt"), str(demora)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"})


def olhar_banco(nome, sql):
    x = sqlite3.connect(RAIZ / nome / "estante.db")
    try:
        return x.execute(sql).fetchall()
    finally:
        x.close()


FEITAS = "SELECT e.chave || '/' || p.n FROM baixar_paginas p JOIN baixados b ON b.id = p.baixado JOIN edicoes e ON e.id = b.edicao WHERE p.arquivo IS NOT NULL"
app, est, d, F, tem = nova("nove", {"um": ["c20 trava7"]}, trazer=False)
d.pedir(*tem["um"])
est._fechar()
p = filho("nove", 0)
check(esperar(lambda: len(olhar_banco("nove", FEITAS)) >= 6, 20), "seis páginas prontas, a sétima no meio")
time.sleep(.2)
p.kill()
p.wait()
antes = len(pedidos("nove"))
(RAIZ / "nove.livre").touch()  # agora a página 7 responde
p = filho("nove", 0)
check(p.wait(30) == 0 and set(pedidos("nove")[antes:]) == {f"pagina c20 trava7/{i}" for i in range(7, 21)}, "ao reabrir, pede só da 7 à 20")
random.seed(int(os.environ.get("SORTE", "7")))
problemas, quedas = [], [0]


def castigo(nome):
    CAPS = [f"c12-{i}" for i in range(6)]
    for _ in range(5):
        q = filho(nome, .06)
        q.stdout.readline()
        inicio = len(pedidos(nome))
        prontas = {x[0] for x in olhar_banco(nome, FEITAS)}
        completos = {x[0] for x in olhar_banco(nome, "SELECT e.chave FROM baixados b JOIN edicoes e ON e.id=b.edicao WHERE b.situacao='completo'")}
        time.sleep(random.uniform(.05, .75))
        q.kill()
        q.wait()
        quedas[0] += 1
        novos = pedidos(nome)[inicio:]
        problemas.extend(x for x in novos if x[7:] in prontas or x.split(" ", 1)[1].split("/")[0] in completos)
        for f, in olhar_banco(nome, "SELECT arquivo FROM baixados WHERE situacao='completo'"):
            if len(D.paginas_do_cbz(RAIZ / nome / "Leitura" / D.BAIXADOS / f) or ()) != 12:
                problemas.append("incompleto: " + f)
        for f in (RAIZ / nome / "Leitura" / D.BAIXADOS).rglob("*.cbz"):
            if len(D.paginas_do_cbz(f) or ()) != 12:
                problemas.append("arquivo falso: " + f.name)
    q = filho(nome, 0)
    if q.wait(40) or len(olhar_banco(nome, "SELECT 1 FROM baixados WHERE situacao='completo'")) != len(CAPS) or len(list((RAIZ / nome).rglob("*.cbz"))) != len(CAPS):
        problemas.append("não terminou: " + nome)


for i in range(4):
    app, est, d, F, tem = nova(f"queda{i}", {"um": [f"c12-{j}" for j in range(6)]}, trazer=False)
    d.pedir(*tem["um"])
    est._fechar()
ts = [threading.Thread(target=castigo, args=(f"queda{i}",)) for i in range(4)]
[t.start() for t in ts]
[t.join() for t in ts]
print("   ", problemas[:5]) if problemas else None
check(quedas[0] == 20 and not problemas, "20 quedas sorteadas: nenhuma página pronta pedida de novo, nenhum completo falso, e tudo termina")
fim()

"""O leitor por dentro: abrir de cada lugar, medidas, pedaços, internet que cai, posição, vizinhos e ajustes."""
from apoio_leitor import *  # noqa: F403

print("Abrir")
st, d = ler(MG[10])
check(st == 200 and [(p["l"], p["a"]) for p in d["paginas"]][4:7] == [(600, 905), (1400, 906), (600, 907)] and not d["online"], "as medidas de todas as páginas vêm antes das páginas")
check((d["obra"]["modo"], d["obra"]["direcao"]) == ("pagina", "de") and (ler(TO[1])[1]["obra"]["modo"], ler(TO[1])[1]["obra"]["direcao"]) == ("tira", "ed"), "mangá em páginas, da direita para a esquerda; manhwa em tira")
check(A.medir(io.BytesIO(ped("GET", f"/api/ler/pagina/{d['vez']}/5")[1])) == (1400, 906), "entrega a página pedida")
check([ped("GET", f"/api/ler/pagina/{d['vez']}/{x}")[0] for x in (10, 99)] == [404, 404] and ped("GET", "/api/ler/pagina/nada/0")[0] == 404 and ler(999999)[0] == 404, "o que não existe não abre")
st, d = ler(TO[2])
check(d["paginas"][0] == {"l": 400, "a": 41000, "p": 21} and "p" not in d["paginas"][1], "uma página de 41 mil pontos vai em 21 pedaços")
q = [Image.open(io.BytesIO(ped("GET", f"/api/ler/pagina/{d['vez']}/0?p={x}")[1])) for x in (0, 7, 20)]
check([x.size for x in q] == [(400, 2000), (400, 2000), (400, 1000)] and q[1].convert("RGB").getpixel((5, 5)) == (84, 100, 0) and q[2].convert("RGB").getpixel((5, 5)) == (240, 100, 0), "cada pedaço é a parte certa, sem perda")
check(ped("GET", f"/api/ler/pagina/{d['vez']}/0?p=21")[0] == 404, "e não há pedaço a mais")
st, d = ler(TO[3])
check(d["paginas"][1] is None and ped("GET", f"/api/ler/medida/{d['vez']}/1")[0] == 502 and ped("GET", f"/api/ler/medida/{d['vez']}/2")[0] == 200, "uma página estragada não impede as outras")
st, d = ler(TO[4])
check(st == 200 and [round(p["a"] / p["l"], 2) for p in d["paginas"]] == [1.5, .67] and Image.open(io.BytesIO(ped("GET", f"/api/ler/pagina/{d['vez']}/1")[1])).convert("RGB").getpixel((50, 50))[2] > 200, "PDF")
check(ler(TO[5])[0] == 502 and ler(TO[5])[1]["codigo"] in ("arquivo", "sete_zip"), "arquivo estragado: diz, e não abre")
x = A.abrir(RAIZ / "x.7z", RAIZ / "cache7")
check(x.nomes == [] and len(list((RAIZ / "cache7").iterdir())) == 1 and A.abrir(RAIZ / "x.7z", RAIZ / "cache7") and len(list((RAIZ / "cache7").iterdir())) == 1, "7z abre pelo Windows, uma vez só")

print("Da internet")
st, d = ler(L[0])
check(st == 200 and d["online"] and d["paginas"] == [None] * 12 and longe.pedidos == ["lista"], "abre na hora, sem baixar o capítulo inteiro")
longe.demora = .15
fios = [threading.Thread(target=lambda i=i: app.test_client().get(f"/api/ler/medida/{d['vez']}/{i % 6}", base_url="http://127.0.0.1:8766")) for i in range(12)]
[t.start() for t in fios], [t.join() for t in fios]
check(longe.maximo == 2 and sorted(longe.pedidos[1:]) == list("123456"), "duas páginas por vez, e nenhuma pedida duas vezes")
longe.demora, antes = 0, len(longe.pedidos)
check(ped("GET", f"/api/ler/medida/{d['vez']}/3")[1] == {"l": 600, "a": 904} and ped("GET", f"/api/ler/pagina/{d['vez']}/3")[0] == 200 and len(longe.pedidos) == antes, "página já vista vem do computador")
longe.falha = "rede"
check(ped("GET", f"/api/ler/medida/{d['vez']}/9")[0] == 502 and ped("GET", f"/api/ler/pagina/{d['vez']}/2")[0] == 200 and ler(L[1])[1]["codigo"] == "rede", "sem internet: o que já veio abre, e o resto diz o motivo")
longe.falha = None
k = P.Cache(RAIZ / "cachinho", 1000)
for i in range(9):
    k.guardar(f"a{i}", b"x" * 200)
    os.utime(RAIZ / "cachinho" / f"a{i}", (time.time() - 9000 + i,) * 2)
k.guardar("fim", b"x" * 200)
check(sum(x.stat().st_size for x in (RAIZ / "cachinho").iterdir()) <= 1000 and k.pegar("fim") and not k.pegar("a0"), "o que é guardado para ler tem limite, e o mais antigo sai")

print("Onde parou")
parou = lambda k, **d: ped("POST", f"/api/ler/{k}/parou", d)[0]
n_l = um("SELECT count(*) FROM leituras")
check(parou(MG[11], pagina=2, parte=.25, paginas=4, edicao=None) == 200 and leitura(MG[11]) == "andamento" and leitura(MG[10]) == "nao_lido", "abrir o 11 não marca o 10")
check(ler(MG[11])[1]["posicao"] == {"pagina": 2, "parte": .25}, "volta ao mesmo ponto")
check([parou(MG[11], **x) for x in ({}, {"pagina": 9, "parte": 0, "paginas": 4}, {"pagina": 1, "parte": 3, "paginas": 4}, {"pagina": True, "parte": 0, "paginas": 4})] == [400] * 4, "posição impossível é recusada")
with est.banco.gravar() as g:
    g.execute("UPDATE cap_posicoes SET paginas=8, pagina=4, parte=0 WHERE cap=?", (MG[11],))
check(ler(MG[11])[1]["posicao"] == {"geral": .5}, "a outra edição tem outro número de páginas: vale a parte do capítulo")
parou(MG[11], pagina=3, parte=1, paginas=4, fim=True), parou(MG[11], pagina=3, parte=1, paginas=4, fim=True)
check(leitura(MG[11]) == "lido" and not um("SELECT count(*) FROM cap_posicoes WHERE cap=?", MG[11]) and um("SELECT count(*) FROM leituras") == n_l + 1 and leitura(MG[10]) == "nao_lido", "ao chegar ao fim: lido, uma vez só no histórico")
s = ped("GET", f"/api/serie/{ids['Papel']}")[1]
check(s["continuar"]["id"] == MG[12] and not s["continuar"]["metade"], "a obra oferece o próximo")
parou(MG[11], pagina=0, parte=0, paginas=4)
check(leitura(MG[11]) == "lido", "reler não desmarca")

print("Vizinhos")
v = {n: ler(MG[n])[1] for n in (10, 11, 12, 15)}
check(v[10]["anterior"] is None and v[10]["proximo"]["id"] == MG[11] and v[11]["anterior"]["id"] == MG[10] and v[15]["proximo"] is None, "o primeiro e o último")
check(v[12]["faltam"] == [13, 14] and v[12]["proximo"]["id"] == MG[15] and v[11]["faltam"] == [], "entre o 12 e o 15: faltam o 13 e o 14")
check(ler(L[1])[1]["vai"] == 3, "a obra vai além do que a fonte tem: diz")

print("Ajustes")
check([ped("PUT", "/api/ler/ajustes", x)[0] for x in ({"fundo": "x"}, {"teclas": {"avancar": "a", "voltar": "a"}}, {"nada": 1}, {}, [])] == [400] * 5, "ajuste impossível é recusado")
check(ped("PUT", f"/api/ler/obra/{ids['Papel']}", {"direcao": "ed"})[0] == 200 and ler(MG[10])[1]["obra"]["direcao"] == "ed" and ler(TO[1])[1]["obra"]["modo"] == "tira" and ped("PUT", "/api/ler/obra/nao", {"direcao": "ed"})[0] == 404, "o modo e a direção são de cada obra")
ped("PUT", f"/api/ler/obra/{ids['Papel']}", {"direcao": "de"})

print("Trazer os dados da Estante 2 de novo")
parou(MG[12], pagina=1, parte=.4, paginas=3)
tudo = lambda: ([tuple(x) for x in est.banco.ler().execute("SELECT k.serie, k.numero, k.leitura, p.pagina, p.parte, p.paginas FROM caps k LEFT JOIN cap_posicoes p ON p.cap = k.id WHERE k.serie=? ORDER BY k.numero", (ids["Papel"],))],
                um("SELECT count(*) FROM leituras"), um("SELECT count(*) FROM leituras WHERE aqui"), um("SELECT valor FROM ajustes WHERE chave='estante3.leitor_obras'"))
antes = tudo()
r = conversao.trazer(velha, nova, lambda *a: None, est._fechar)
est._abrir()
check(r["certo"] and tudo() == antes and antes[2] == 1, f"o que foi lido aqui, o ponto e o jeito de ler continuam {r['diferencas']}")
fim()

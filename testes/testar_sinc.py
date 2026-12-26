"""As contas (cenário 14): a regra dos três valores, a fila sem internet, acesso vencido, serviço fora do ar, 429, os dois lados mudados, e onde o acesso fica guardado."""
import json
import os
import re
import threading
import time

from apoio import RAIZ, check, esperar, fim, montar_antiga
from contas_falsas import Falsos
from estante3.leitura import capitulos as C, obras as O, sinc as S
from estante3.leitura.servicos import mal as A, mangaupdates as M
from estante3.nucleo import conversao
from estante3.servidor import criar

for x in (M.MangaUpdates, A.MyAnimeList):
    x.PAUSA = 0
M.ESPERA = 0
O.abrir_no_navegador = lambda u, *_: abertos.append(u)
abertos, falsos = [], Falsos()

print("A regra")
K = S.comparar
check([K("cap", 5, 5, []), K("cap", 6, 5, [5]), K("cap", 5, 6, [5]), K("cap", 6, 6, [5])] == ["igual", "mandar", "trazer", "igual"], "mudou só aqui manda, só lá e para mais traz, e nos dois igual não faz nada")
check([K("cap", 5, 4, [5]), K("cap", 6, 7, [5]), K("cap", 5, 6, []), K("cap", 4, 5, [5])] == ["perguntar"] * 4, "diminuiu, mudou nos dois lados ou é a primeira vez: pergunta")
check([K("nota", 8, 7, [8]), K("nota", 8, None, [8]), K("nota", 8, 9, [8]), K("nota", None, 8, [8]), K("lista", "Lendo", "Pausado", ["Lendo"]), K("lista", "Lendo", None, ["Lendo"])] == ["perguntar", "perguntar", "trazer", "mandar", "trazer", "perguntar"], "a nota e a lista seguem a mesma regra")
D = S.decidir
a = {"lista": "Lendo", "cap": 5, "nota": None}
check(D(a, None, None)["base"] == {"fora": 1, "cap": 5} and not D(a, None, None)["mandar"], "o que não está na lista de lá não entra sozinho na primeira vez")
check(D({**a, "cap": 6}, None, {"fora": 1, "cap": 5})["mandar"] == {"lista": "Lendo", "cap": 6}, "mas entra quando a pessoa lê mais um capítulo")
check(D(a, None, {"lista": "Lendo", "cap": 5})["perguntar"] == {"saiu": [5, None]}, "sumiu de lá: pergunta, e não apaga nada aqui")
check(D({**a, "cap": None}, {**a, "cap": 90}, {})["perguntar"] == {}, "obra contada por temporada não compara capítulo")

velha, nova = montar_antiga(), RAIZ / "nova"
conversao.trazer(velha, nova)
app = criar(nova, velha)
est, si = app.estante, app.estante.sinc
est.catalogo = type("C", (), {"obra": lambda s, i: {"mu_id": i, "titulo": f"Obra {i}", "outros_nomes": [], "descricao": "Um resumo.", "generos": ["Action"], "autor": None, "situacao": None, "tipo": "Mangá", "ano": 2020, "nota": 7.1, "votos": 3, "pagina": None, "capa": None, "ultimo": 80}})()
cl = app.test_client()
ir = lambda m, c, corpo=None: cl.open(c, method=m, json=corpo, headers={"X-Estante": "1"}, base_url="http://127.0.0.1:8766")
um = lambda s, *p: est.banco.ler().execute(s, p).fetchone()
with est.banco.gravar() as c:
    c.execute("UPDATE series SET mu_id=NULL, mal_id=NULL, nota=NULL")
    for i in range(1, 9):  # oito obras: capítulos 1 a 60 numa fonte, lidas até o 10
        s = f"t{i}"
        c.execute("INSERT INTO series (id, ordem, nome, lista, mu_id, mal_id, aqui) VALUES (?,?,?,'Lendo',?,?,1)", (s, 900 + i, f"Teste {i}", 100 + i, 200 + i))
        of = c.execute("INSERT INTO obra_fontes (serie, fonte, chave, origem) VALUES (?,'f',?,'pessoa')", (s, "/" + s)).lastrowid
        C.aplicar(c, of, [{"url": f"/{n}", "nome": f"Chapter {n}"} for n in range(1, 61)], 1)
        c.execute("UPDATE caps SET leitura='lido', leitura_de='pessoa' WHERE serie=? AND numero<=10", (s,))
        C.resumir(c, s)


def ler(s, n, **campos):
    with est.banco.gravar() as c:
        c.execute("UPDATE caps SET leitura='lido', leitura_de='pessoa' WHERE serie=? AND numero<=?", (s, n))
        C.resumir(c, s)
        for k, v in campos.items():
            c.execute(f"UPDATE series SET {k}=? WHERE id=?", (v, s))


conta = lambda k="mu": next(x for x in ir("GET", "/api/contas").json if x["chave"] == k)
item = lambda t, cap=10, lista="Lendo", **k: {"titulo": t, "cap": cap, "lista": lista, "nota": None, "volume": 2, **k}
volta = lambda k="mu", tudo=False: si.agora({k}, tudo)
perg = lambda k="mu": {(x["serie"], x["campo"]): x["valores"] for l in ir("GET", f"/api/contas/{k}/perguntas").json.values() for x in l}
resp = lambda s, campo, fica, k="mu": ir("POST", f"/api/contas/{k}/responder", {"respostas": [{"serie": s, "campo": campo, "valores": perg(k)[s, campo], "fica": fica}]}).json["valeram"]
mandou = lambda parte: [json.loads(p[2]) if p[2] else None for p in falsos.pedidos if parte in p[1] and p[0] != "GET"]

print("Entrar no MangaUpdates")
falsos.mu = {101: item("Teste 1"), 102: item("Teste 2", 25), 103: item("Teste 3", 4), 104: item("Teste 4", 10, "Pausado"), 105: item("Teste 5", nota=8.5), 900: item("Obra de fora", 33, nota=9), 901: item(um("SELECT nome FROM series WHERE id='s001'")[0], 3)}
r = ir("POST", "/api/contas/mu/entrar", {"usuario": "Leitora", "senha": "errada"})
check(r.status_code == 409 and "não aceitou" in r.json["erro"] and not conta()["ligada"], "senha errada diz isso e não liga nada")
falsos.cai = "rede"
check(ir("POST", "/api/contas/mu/entrar", {"usuario": "Leitora", "senha": "Senha-Boa-77"}).status_code == 502, "sem internet, avisa")
falsos.cai = None
check(ir("POST", "/api/contas/mu/entrar", {"usuario": "Leitora", "senha": "Senha-Boa-77"}).status_code == 200 and esperar(lambda: conta()["la"] == 5 and not conta()["fazendo"]), "entra e lê a lista de lá")
x = conta()
check(x["usuario"] == "Leitora" and x["ligadas"] == 8 and x["faltam"] == 3 and x["fora"] == 2 and x["iguais"] == 1, "conta as ligadas, as que faltam lá e as que só estão lá, com a sugestão pelo nome")
check(perg() == {("t2", "cap"): [10, 25], ("t3", "cap"): [10, 4], ("t4", "lista"): ["Lendo", "Pausado"], ("t5", "nota"): [None, 8.5]}, "na primeira vez toda diferença vira pergunta, com os dois valores")
check(um("SELECT lido FROM series WHERE id='t2'")[0] == 10 and not mandou("/lists/series"), "e nada muda, nem aqui nem lá, até a pessoa responder")
g = ir("GET", "/api/contas/mu/perguntas").json
check(set(g) == {"cap_la", "cap_aqui", "lista", "nota_so_la"}, "as perguntas iguais vêm juntas, para responder de uma vez")

print("Responder")
check(resp("t2", "cap", "la") == 1 and um("SELECT lido FROM series WHERE id='t2'")[0] == 25 and um("SELECT count(*) FROM caps WHERE serie='t2' AND leitura='lido'")[0] == 25, "ficar com o de lá marca os capítulos até ali")
check(resp("t3", "cap", "aqui") == 1 and resp("t4", "lista", "la") == 1 and resp("t5", "nota", "la") == 1, "cada pergunta aceita um dos dois")
check(ir("POST", "/api/contas/mu/responder", {"respostas": [{"serie": "t3", "campo": "cap", "valores": [1, 2], "fica": "la"}]}).json["valeram"] == 0, "resposta sobre valores que já mudaram não vale")
volta()
check(falsos.mu[103]["cap"] == 10 and falsos.mu[103]["volume"] == 2 and not perg(), "o escolhido daqui vai para lá, sem mexer no volume, e as perguntas acabam")
check(tuple(um("SELECT lista, nota FROM series WHERE id='t4'"))[0] == "Pausado" and um("SELECT nota FROM series WHERE id='t5'")[0] == 8.5, "e o escolhido de lá vale aqui")

print("O dia a dia")
falsos.pedidos.clear()
volta()
check(not falsos.pedidos, "sem nada novo, nenhum pedido sai")
ler("t1", 12)
volta()
check(falsos.mu[101]["cap"] == 12 and len(falsos.pedidos) == 3, "leu aqui: olha como está lá e manda, com três pedidos")
falsos.mu[101]["cap"] = 15
volta(tudo=True)
check(um("SELECT lido FROM series WHERE id='t1'")[0] == 15 and not perg(), "leu em outro lugar: a Estante acompanha")
with est.banco.gravar() as c:
    c.execute("INSERT INTO caps (serie, numero, rotulo, leitura, leitura_de) VALUES ('t1', 15.5, 'Capítulo 15,5', 'lido', 'pessoa')")
    C.resumir(c, "t1")
volta(tudo=True)
check(um("SELECT lido FROM series WHERE id='t1'")[0] == 15.5 and falsos.mu[101]["cap"] == 15 and not perg(), "capítulo 15,5 vale 15 lá, e não volta como 15")
ler("t6", 11)
volta()
check(falsos.mu[106]["cap"] == 11 and 107 not in falsos.mu, "quem lê mais um capítulo entra na lista de lá; o resto não entra sozinho")
check(ir("POST", "/api/contas/mu/por").json["quantas"] == 2 and esperar(lambda: {107, 108} <= set(falsos.mu) and not conta()["fazendo"] and conta()["faltam"] == 0), "e o resto entra quando a pessoa pede")
r = ir("PUT", "/api/biblioteca", {"obras": [{"id": "t5", "nota": 9, "lista": "Terminado"}]})
volta()
check(falsos.mu[105]["nota"] == 9 and falsos.mu[105]["lista"] == "Terminado", "a nota e a lista mudadas aqui também vão")
r = ir("PUT", "/api/biblioteca", {"obras": r.json["antes"]})
volta()
check(falsos.mu[105]["nota"] == 8.5 and falsos.mu[105]["lista"] == "Lendo", "e desfazer aqui desfaz lá")

print("Os dois lados mudaram")
ler("t1", 20)
falsos.mu[101]["cap"] = 18
volta()
check(perg() == {("t1", "cap"): [20, 18]} and falsos.mu[101]["cap"] == 18 and um("SELECT lido FROM series WHERE id='t1'")[0] == 20, "mudou nos dois entre uma volta e outra: olha antes de mandar, e pergunta")
resp("t1", "cap", "aqui")
volta()
falsos.mu[101]["cap"] = 3
volta(tudo=True)
check(perg() == {("t1", "cap"): [20, 3]} and um("SELECT lido FROM series WHERE id='t1'")[0] == 20, "diminuiu lá: pergunta, e aqui continua")
resp("t1", "cap", "aqui")
volta()
check(falsos.mu[101]["cap"] == 20, "e volta ao certo quando a pessoa diz")
del falsos.mu[106]
volta(tudo=True)
check(perg() == {("t6", "saiu"): [11, None]} and um("SELECT lista FROM series WHERE id='t6'")[0] == "Lendo", "apagada lá: pergunta, e a obra daqui fica como está")
resp("t6", "saiu", "la")
volta(tudo=True)
check(106 not in falsos.mu and not perg(), "deixar fora fica decidido")

print("Quando algo falha")
falsos.cai = "rede"
ler("t2", 30)
ler("t2", 31)
antes = len(falsos.pedidos)
volta()
check("nada se perde" in conta()["erro"] and conta()["esperando"] == 1 and falsos.mu[102]["cap"] == 25, "sem internet, o que falta mandar espera, só com o último valor")
volta()
check(len(falsos.pedidos) == antes + 1, "e a Estante não insiste a cada volta")
cap = um("SELECT id FROM caps WHERE serie='t3' AND numero=11")[0]
t = time.time()
check(ir("POST", "/api/leitura/t3/marcar", {"caps": [cap], "leitura": "lido"}).status_code == 200 and time.time() - t < 1, "marcar um capítulo continua na hora")
falsos.cai = None
si.agora_["mu"]["ate"] = 0
volta()
check(falsos.mu[102]["cap"] == 31 and falsos.mu[103]["cap"] == 11 and conta()["erro"] is None and conta()["esperando"] == 0, "voltou a internet: tudo vai")
falsos.perde_resposta = True
ler("t2", 33)
volta()
check(conta()["esperando"] == 1 and falsos.mu[102]["cap"] == 33, "chegou lá, mas a resposta se perdeu: a Estante ainda não conta como mandado")
si.agora_["mu"]["ate"] = 0
falsos.pedidos.clear()
volta()
check(conta()["esperando"] == 0 and not mandou("/lists/series") and not perg(), "e ao olhar de novo vê que já está igual, sem mandar outra vez nem perguntar")
falsos.cai = 429
ler("t2", 34)
t = time.time()
volta()
check(35 < si.agora_["mu"]["ate"] - t < 45, "pedido demais (429): espera o tempo que o serviço pediu")
falsos.cai, si.agora_["mu"]["ate"] = 503, 0
volta()
check(conta()["erro"] and not conta()["vencida"], "serviço fora do ar não é acesso vencido")
falsos.cai, si.agora_["mu"]["ate"], falsos.recusa = None, 0, {102}
ler("t1", 22)
volta()
x = conta()
check(falsos.mu[101]["cap"] == 22 and [r["id"] for r in x["recusadas"]] == ["t2"] and "não existe mais" in x["recusadas"][0]["motivo"], "uma obra recusada não segura as outras, e aparece com o motivo")
falsos.pedidos.clear()
volta()
check(not mandou("/lists") and conta()["esperando"] == 0, "e não é mandada de novo enquanto nada mudar")
falsos.recusa = set()
ler("t2", 35)
volta()
check(falsos.mu[102]["cap"] == 35 and not conta()["recusadas"], "mudou: tenta de novo")
falsos.validos = {"mal-1"}
ler("t2", 36)
volta()
check(conta()["vencida"] and conta()["ligada"], "acesso vencido: diz para entrar de novo")
falsos.pedidos.clear()
volta(tudo=True)
check(not falsos.pedidos and ir("GET", "/api/serie/t2").json["lido"] == 36, "e a Estante para de pedir, com a leitura seguindo")
falsos.validos = {"mu-1", "mal-1"}
ir("POST", "/api/contas/mu/entrar", {"usuario": "leitora", "senha": "Senha-Boa-77"})
check(esperar(lambda: falsos.mu[102]["cap"] == 36 and not conta()["fazendo"]) and not perg(), "entrou de novo: manda o que esperava, sem perguntar o que já estava combinado")
falsos.mu = {i: x for i, x in falsos.mu.items()}
real, M.MangaUpdates._json = M.MangaUpdates._json, lambda *a, **k: {"status": "success"}
volta(tudo=True)
M.MangaUpdates._json = real
check(not perg() and conta()["erro"], "resposta estranha nunca vira 'você tirou tudo de lá'")
si.agora_["mu"]["ate"] = 0

print("Ligar, desligar e trazer")
check(ir("POST", "/api/contas/mu/ligar", {"pares": [["s001", 901]]}).status_code == 200 and um("SELECT mu_id FROM series WHERE id='s001'")[0] == 901, "a sugestão é aceita pela pessoa")
check(ir("POST", "/api/contas/mu/ligar", {"pares": [["s002", 901]]}).status_code == 409, "um código não serve para duas obras")
ir("POST", "/api/contas/mu/desligar", {"serie": "s001"})
volta(tudo=True)
check(um("SELECT mu_id FROM series WHERE id='s001'")[0] is None and 901 in falsos.mu and conta()["fora"] == 2, "desligar não apaga nada lá")
ir("POST", "/api/contas/mu/trazer", {"codigos": [900]})
check(esperar(lambda: conta()["trazendo"] is None and um("SELECT 1 FROM series WHERE mu_id=900")), "traz para a estante o que só estava lá")
x = um("SELECT * FROM series WHERE mu_id=900")
check((x["lido"], x["lista"], x["nota"], x["descricao"]) == (33, "Lendo", 9, "Um resumo.") and conta()["fora"] == 1 and not perg(), "com o capítulo, a lista e a nota, e sem perguntar nada")
with est.banco.gravar() as c:
    c.execute("UPDATE series SET mu_id=107 WHERE id='t8'")
ler("t8", 40)
volta(tudo=True)
check([y["id"] for y in conta()["repetidas"][0]] == ["t7", "t8"] and falsos.mu[107]["cap"] == 10, "o mesmo código em duas obras: as duas esperam a pessoa resolver")
with est.banco.gravar() as c:
    c.execute("UPDATE series SET mu_id=108 WHERE id='t8'")
with est.banco.gravar() as c:
    c.execute("UPDATE series SET tirada_em=1 WHERE id='t7'")
volta(tudo=True)
check(107 in falsos.mu and conta()["fora"] == 1, "tirar uma obra da estante não apaga nada lá, nem faz ela voltar como nova")

print("MyAnimeList")
falsos.mal, falsos.pagina = {201: item("Teste 1", 22), 202: item("Teste 2", 40, nota=8), 299: item("Só no MAL", 7, "Quero ler")}, 2
r = ir("POST", "/api/contas/mal/entrar", {"cliente": "a" * 32})
check(r.status_code == 409 and "concorda" in r.json["erro"] and not abertos, "antes de entrar, a pessoa lê e aceita o que fica guardado")
check(ir("POST", "/api/contas/mal/entrar", {"cliente": "não é", "aceito": True}).status_code == 409, "um código do aplicativo estranho é recusado")
ir("POST", "/api/contas/mal/entrar", {"cliente": "a" * 32, "aceito": True})
q = dict(re.findall(r"[?&](\w+)=([^&]*)", abertos[-1]))
check(abertos[-1].startswith("https://myanimelist.net/v1/oauth2/authorize?") and q["code_challenge_method"] == "plain" and 43 <= len(q["code_challenge"]) <= 128 and q["redirect_uri"].endswith("8766%2Fvolta%2Fmal"), "abre o site dele no navegador, no formato que ele pede")
de_fora = lambda c, **h: cl.get(c, base_url="http://127.0.0.1:8766", headers={"Sec-Fetch-Site": "cross-site", **h})
check("não foi ligada" in de_fora("/volta/mal?state=inventado&code=codigo-bom").text and not conta("mal")["ligada"], "outro site não consegue ligar uma conta")
check(de_fora("/api/contas").status_code == 403 and de_fora("/").status_code == 403, "e continua sem alcançar o resto")
check("está ligada" in de_fora(f"/volta/mal?state={q['state']}&code=codigo-bom").text and esperar(lambda: conta("mal").get("la") == 2 and not conta("mal")["fazendo"]), "a volta com o segredo certo liga, e lê a lista em partes")
check("não foi ligada" in de_fora(f"/volta/mal?state={q['state']}&code=codigo-bom").text, "o mesmo segredo não serve duas vezes")
troca = next(p for p in falsos.pedidos if p[1].endswith("/token"))
check(f"code_verifier={q['code_challenge']}".encode() in troca[2] and b"client_secret" not in troca[2], "a troca leva o verificador, sem segredo do aplicativo")
check(perg("mal") == {("t2", "cap"): [36, 40], ("t2", "nota"): [None, 8]} and conta("mal")["usuario"] == "leitora", "a primeira vez pergunta as diferenças")
check(resp("t2", "cap", "la", "mal") and resp("t2", "nota", "la", "mal"), "e aceita a resposta")
volta("mal")
volta("mu")
check(falsos.mu[102]["cap"] == 40 and falsos.mu[102]["nota"] == 8, "o que veio de uma conta segue para a outra")
ir("PUT", "/api/biblioteca", {"obras": [{"id": "t2", "nota": 7.5}]})
volta("mal"), volta("mu"), volta("mal", True)
check(falsos.mal[202]["nota"] == 8 and falsos.mu[102]["nota"] == 7.5 and um("SELECT nota FROM series WHERE id='t2'")[0] == 7.5 and not perg("mal"), "nota 7,5 vale 8 onde só cabem inteiros, e não volta como 8")
falsos.validos = {"mu-1"}
ler("t1", 23)
volta("mal")
check(falsos.mal[201]["cap"] == 23 and falsos.renovacoes == 1, "acesso vencido se renova sozinho")
falsos.validos, falsos.renova = {"mu-1"}, "outra"
ler("t1", 24)
volta("mal")
check(conta("mal")["vencida"] and not conta("mu")["vencida"], "sem renovação, pede para entrar, e a outra conta segue")
falsos.renova = "ren-1"
ir("POST", "/api/contas/mal/entrar", {"cliente": "a" * 32, "aceito": True})
de_fora(f"/volta/mal?state={re.search(r'state=([^&]+)', abertos[-1])[1]}&code=codigo-bom")
check(esperar(lambda: falsos.mal[201]["cap"] == 24 and not conta("mal")["fazendo"]), "entrou de novo: manda o que esperava")
falsos.obras[299] = {"id": 299, "title": "Só no MAL", "alternative_titles": {"synonyms": ["Outro nome"], "en": "", "ja": "日本"}, "media_type": "manhwa", "status": "currently_publishing", "genres": [{"id": 1, "name": "Drama"}], "start_date": "2021-03", "synopsis": "Uma história.", "authors": [{"node": {"first_name": "Ana", "last_name": "Lima"}}]}
ir("POST", "/api/contas/mal/trazer", {"codigos": [299]})
check(esperar(lambda: conta("mal")["trazendo"] is None and um("SELECT 1 FROM series WHERE mal_id=299")) and tuple(um("SELECT nome, tipo, autor, ano, publicacao, lido, lista FROM series WHERE mal_id=299")) == ("Só no MAL", "Manhwa", "Ana Lima", 2021, "Em andamento", 7, "Quero ler"), "traz uma obra do MyAnimeList")
check(ir("GET", "/api/contas/mal/procurar?texto=torre").json == [{"codigo": 77, "titulo": "Torre", "tipo": "Manhwa", "ano": 2020}], "e procura uma obra para ligar à mão")
real = falsos._mal
falsos._mal = lambda m, u, c, h: {"data": [], "paging": {"next": "https://outro.exemplo/lista"}} if "mangalist" in u else real(m, u, c, h)
volta("mal", True)
check(not any("outro.exemplo" in p[1] for p in falsos.pedidos), "o acesso nunca vai para um endereço que não é o dele")
falsos._mal, si.agora_["mal"]["ate"] = real, 0

print("Onde o acesso fica")
est.banco.copiar(RAIZ / "copia.db")
segredos = [b"mu-1", b"mal-1", b"mal-r1", b"ren-1", b"Senha-Boa-77"]
arqs = [p for p in [*nova.rglob("*"), RAIZ / "copia.db"] if p.is_file()]
check(not any(s in p.read_bytes() for p in arqs for s in segredos), "nem a senha nem o acesso aparecem em nenhum arquivo, nem na cópia do banco")
check(sorted(p.name for p in (nova / "contas").iterdir()) == ["mal.acesso", "mu.acesso"], "o acesso mora num arquivo à parte, protegido pelo Windows")
check(all(s not in json.dumps(ir("GET", "/api/contas").json).encode() for s in segredos), "e a tela nunca o recebe")

print("Trazer os dados da Estante 2 de novo")
ler("t1", 26)
falsos.cai = "rede"
b1 = {r["serie"]: r["base"] for r in est.banco.ler().execute("SELECT * FROM vinculos WHERE servico='mu'")}
ir("PUT", "/api/biblioteca", {"obras": [{"id": "s001", "lista": "Pausado", "nota": 6, "favorito": True, "por": ["minha"]}]})
check(ir("POST", "/api/trazer").status_code == 202 and esperar(lambda: not est.trazendo, 60) and est.relatorio["certo"], "traz de novo")
check({r["serie"]: r["base"] for r in est.banco.ler().execute("SELECT * FROM vinculos WHERE servico='mu'")} == b1, "o que já estava combinado com a conta continua")
check(tuple(um("SELECT lista, nota, favorito FROM series WHERE id='s001'")) == ("Pausado", 6, 1) and um("SELECT 1 FROM etiquetas WHERE obra='s001' AND valor='minha'"), "a lista, a nota, a favorita e a categoria mudadas aqui também")
falsos.cai, si.agora_["mu"]["ate"] = None, 0
volta("mu", True)
check(falsos.mu[101]["cap"] == 26 and not perg(), "e o que esperava vai, sem perguntar de novo")

print("Marcar enquanto a conta sincroniza")
esperas = si.PRIMEIRA, si.JUNTAR
si.PRIMEIRA = si.JUNTAR = 0
si.ligar()
check(esperar(lambda: not si._chama.is_set() and not si.fazendo.locked() and not conta()["esperando"]), "o trabalho em segundo plano está em dia")
no_meio, segue = threading.Event(), threading.Event()
falsos.antes_de_mandar = lambda: (no_meio.set(), segue.wait(20))
ler("t2", 50)
si.sincronizar("mu")
check(no_meio.wait(10), "uma sincronização pedida pela pessoa está no meio, mandando")
ler("t3", 51)
si.acordar()
check(esperar(lambda: not si._chama.is_set(), 5), "a pessoa marca outro capítulo, e o chamado chega com a vez ocupada")
time.sleep(.3)
segue.set()
check(esperar(lambda: falsos.mu[102]["cap"] == 50 and falsos.mu[103]["cap"] == 51, 8), "a marca vai logo que a vez fica livre, sem esperar os 5 minutos")
check(si.segurar(), "os dados vão ser trocados: o trabalho para")
ler("t3", 52)
si.acordar()
check(esperar(lambda: not si._chama.is_set(), 5) and falsos.mu[103]["cap"] == 51, "um chamado nessa hora espera")
si.soltar()
check(esperar(lambda: falsos.mu[103]["cap"] == 52, 8), "e é atendido quando o trabalho recomeça")
voltas, volta_real = [], si.volta
si.volta = lambda *a: (voltas.append(1), volta_real(*a))[1]
time.sleep(1.5)
check(not voltas, "sem chamado, não fica dando voltas à toa")
si.volta = volta_real
si.PRIMEIRA, si.JUNTAR = esperas

print("Sair")
ir("POST", "/api/contas/mu/sair")
check(not conta()["ligada"] and not (nova / "contas/mu.acesso").exists() and any(p[1].endswith("/account/logout") for p in falsos.pedidos), "sair avisa o serviço e apaga o acesso")
n = um("SELECT count(*) FROM vinculos WHERE servico='mu'")[0]
falsos.mu = {101: item("Teste 1", 2)}
ir("POST", "/api/contas/mu/entrar", {"usuario": "Outra pessoa", "senha": "Senha-Boa-77"})
check(n > 5 and esperar(lambda: conta().get("la") == 1 and not conta()["fazendo"]) and perg() == {("t1", "cap"): [26, 2]}, "outra conta começa do zero: pergunta, em vez de usar o que valia para a anterior")
fim()

"""O que a extensão do navegador conta para a Estante: endereços, obras, capítulos, posição, novidades, lista e busca de um site, e quem pode falar."""
import json
import time

from apoio import PROGRAMA, RAIZ, check, fim, montar_antiga
from estante3.leitura import navegador as N
from estante3.leitura import obras as O
from estante3.leitura.motor import Falha
from estante3.nucleo import conversao
from estante3.servidor import criar

velha, nova = montar_antiga(series=40), RAIZ / "nova"
conversao.trazer(velha, nova)
app = criar(nova, velha)
est, cl = app.estante, app.test_client()
BASE, EXT = "http://127.0.0.1:8766", {"Origin": "chrome-extension://" + N.ID, "X-Estante-Extensao": "1", "Sec-Fetch-Site": "none"}
um = lambda s, *p: est.banco.ler().execute(s, p).fetchone()
todos = lambda s, *p: [tuple(r) for r in est.banco.ler().execute(s, p)]
abertos, EXTENSAO = [], json.loads((PROGRAMA / "extensao/manifest.json").read_text("utf-8"))["version"]
O.abrir_no_navegador = lambda u, *_: abertos.append(u)


def manda(cam, corpo, h=EXT):
    return cl.post(cam, json=corpo, headers=h, base_url=BASE)


def pega(cam, h=EXT):
    return cl.post(cam, headers=h, base_url=BASE) if h.get("Origin") else cl.get(cam, headers=h, base_url=BASE)


leu = lambda url, **k: manda("/api/leitura/progresso", {"url": url, "quando": time.time() * 1000, **k})
tela = lambda cam, corpo, metodo="POST": cl.open(cam, method=metodo, json=corpo, headers={"X-Estante": "1"}, base_url=BASE)

print("Quem pode falar")
with est.banco.gravar() as c:
    N.Ac.guardar_ajuste(c, N.SITES, [])
check(pega("/api/leitura/sites").status_code == 200, "a extensão da Estante lê os sites")
check(pega("/api/acervo").status_code == 403 and pega("/api/estado").status_code == 403, "e não lê mais nada além do que é dela")
check(cl.put("/api/tela", json={"tema": "claro"}, headers={**EXT, "X-Estante": "1"}, base_url=BASE).status_code == 403, "nem grava fora dos caminhos dela")
outra = {**EXT, "Origin": "chrome-extension://" + "a" * 32}
check(pega("/api/leitura/minhas", outra).status_code == 403 and manda("/api/leitura/progresso", {}, outra).status_code == 403, "outra extensão do navegador é recusada")
check(manda("/api/leitura/progresso", {}, {"Origin": "https://comix.to", "X-Estante-Extensao": "1"}).status_code == 403, "um site também")
check(manda("/api/leitura/progresso", {}, {"Origin": EXT["Origin"]}).status_code == 403, "sem o cabeçalho dela, nada é gravado")
le = {"Sec-Fetch-Site": "none", "Sec-Fetch-Mode": "cors"}
check(pega("/api/acervo", le).status_code == 403 and pega("/", {**le, "Sec-Fetch-Mode": "navigate"}).status_code == 200, "extensão que lê sem dizer quem é não vê a biblioteca; abrir a janela continua valendo")
check(all(pega(x, le).status_code == 403 for x in N.ROTAS) and all(cl.get(x, headers=EXT, base_url=BASE).status_code == 403 for x in N.ROTAS), "nem o que é da extensão da Estante")
check(cl.post("/api/leitura/sites", headers=EXT, base_url="http://exemplo.com:8766").status_code == 403, "nem por um endereço de fora apontado para cá")

print("Os sites")
check(pega("/api/leitura/sites").json["sites"] == [], "a lista começa vazia: nenhum site vem pronto")
check(tela("/api/navegador/sites", {"endereco": "https://www.Asurascans.com/comics"}).status_code == 200, "o endereço colado vira o site")
s = pega(f"/api/leitura/sites?v={EXTENSAO}&nav=edge").json["sites"][0]
check(s["nome"] == "Asura Scans" and "chapter" in s["capitulo"], "um site conhecido já vem com as regras dele")
for e in ("comix.to", "demonicscans.org", "leitor.exemplo.com"):
    tela("/api/navegador/sites", {"endereco": e})
check(tela("/api/navegador/sites", {"endereco": "comix.to"}).status_code == 409, "o endereço antigo de um site da lista não entra de novo")
check(tela("/api/navegador/sites", {"endereco": "não é site"}).status_code == 409, "o que não é endereço é recusado")
d = cl.get("/api/navegador", base_url=BASE).json
check(len(d["sites"]) == 4 and d["versao"] == EXTENSAO and d["nova"] is None and d["vista"], "a tela sabe os sites, a versão da extensão e quando ela falou")
pega("/api/leitura/sites?v=1.3.6&nav=edge")
check(cl.get("/api/navegador", base_url=BASE).json["nova"] == EXTENSAO, "extensão velha: a tela avisa")

print("Endereços")
ss = N.sites(est.banco.ler())
quem = lambda u: (lambda i: i and (i["site"]["chave"], i["tipo"], i["slug"], i["num"]))(N.entender(ss, u))
check(quem("https://asurascans.com/comics/solo-leveling-059befe1/chapter/108.5") == ("asura", "capitulo", "solo-leveling", 108.5), "capítulo com meio e código no fim")
check(quem("https://www.comix.to/title/rm2xv-omni/5531781-chapter-228") == ("comix", "capitulo", "rm2xv-omni", 228), "endereço antigo do mesmo site")
check(quem("https://comix.ws/title/rm2xv-omni") == ("comix", "serie", "rm2xv-omni", None) and next(s for s in ss if s["chave"] == "comix")["dominio"] == "comix.ws", "quem entrou com o endereço antigo passa para o novo")
check(quem("https://demonicscans.org/chaptered.php?manga=12&chapter=7") == ("demonic", "capitulo", "12", 7), "o outro jeito de escrever o capítulo")
check(quem("https://leitor.exemplo.com/obra-boa-chapter-12/") == ("leitor", "capitulo", "obra-boa", 12), "um site sem regra própria")
check(quem("https://asurascans.com.maldoso.com/comics/x/chapter/1") is None and quem("https://outro.com/chapter/1") is None and quem("http://[") is None, "outro site, ou endereço quebrado, não")
check(N.limpar_titulo("Solo Leveling Chapter 108 - Read Online | Asura Scans") == "Solo Leveling", "o nome sem o resto do título da página")

print("Abrir, ler e terminar")
A = "https://asurascans.com/comics/obra-nova-aa11bb22/chapter/"
r = leu(A + "12", titulo="Obra Nova Chapter 12 | Asura Scans", lendo=True, proximo=A + "13", capa="https://cdn.exemplo/x.jpg")
o = r.json["id"]
check(r.json["nova"] and r.json["nome"] == "Obra Nova" and r.json["capitulo"] == "12", "o primeiro capítulo aberto põe a obra na estante")
caps = lambda i=o: dict(todos("SELECT numero, leitura FROM caps WHERE serie=? ORDER BY numero", i))
check(caps() == {11: "lido", 12: "andamento", 13: "nao_lido"}, "o anterior está lido, o aberto está em andamento e o próximo já aparece")
check(um("SELECT lido, disponivel FROM series WHERE id=?", o)[:] == (11, 13), "a lista mostra até onde leu e até onde vai")
leu(A + "12", capitulo=12, posicao={"pct": .4, "pagina": 5, "total": 20})
p = pega("/api/leitura/posicao?url=" + A + "12").json
check(p == {"pagina": 5, "pct": .4, "total": 20}, "guarda a página, e devolve para o site rolar até lá")
check(len(todos("SELECT 1 FROM leituras WHERE serie=?", o)) == 1, "andar pelo capítulo não enche o histórico")
k = um("SELECT id FROM caps WHERE serie=? AND numero=12", o)[0]
g = est.leitor._posicao(est.banco.ler(), k, 20)
check(g == {"geral": .4}, "e o leitor da Estante continua do mesmo ponto")
with est.banco.gravar() as c:
    c.execute("UPDATE cap_posicoes SET edicao=NULL, pagina=9, parte=.5, paginas=19 WHERE cap=?", (k,))
check(pega("/api/leitura/posicao?url=" + A + "12").json == {"pagina": 9, "pct": .5, "total": 19}, "o que foi lido dentro da Estante também volta no site")
leu(A + "12", capitulo=12, terminou=True)
check(caps()[12] == "lido" and not todos("SELECT 1 FROM cap_posicoes WHERE cap=?", k) and um("SELECT lido FROM series WHERE id=?", o)[0] == 12, "no fim do capítulo ele fica lido")
q = time.time() * 1000 - 9e6
for _ in range(2):
    r = manda("/api/leitura/progresso", {"url": A + "3", "lendo": True, "quando": q})
check(caps()[12] == "lido" and um("SELECT lido FROM series WHERE id=?", o)[0] == 12 and caps()[3] == "lido", "reler um capítulo antigo não anda para trás")
check(len(todos("SELECT 1 FROM leituras WHERE serie=? AND capitulo=3", o)) == 1, "a mesma entrega repetida conta uma vez")
check(abs(um("SELECT em FROM leituras WHERE serie=? AND capitulo=3", o)[0] - q / 1000) < .01, "com a hora em que foi lido, não a em que chegou")

print("O que a pessoa desmarcou")
cid = um("SELECT id FROM caps WHERE serie=? AND numero=11", o)[0]
tela(f"/api/leitura/{o}/marcar", {"caps": [cid], "leitura": "nao_lido"})
leu(A + "14", lendo=True)
check(caps()[11] == "nao_lido" and caps()[13] == "lido", "continua desmarcado quando ela segue lendo")

print("Capítulos novos")
lista = [{"url": A + str(n)} for n in range(1, 15)]
leu("https://asurascans.com/comics/obra-nova-aa11bb22", capitulos=lista)
check(not todos("SELECT 1 FROM novidades WHERE serie=?", o) and len(caps()) == 14, "a lista da página da obra completa os capítulos, sem virar novidade")
leu("https://asurascans.com/comics/obra-nova-aa11bb22", capitulos=lista + [{"url": A + "16"}, {"url": "https://outro.com/chapter/99"}], verificacao=True, novo=True)
check(todos("SELECT capitulo, site FROM novidades WHERE serie=?", o) == [(16, "site:asura")] and um("SELECT novo_desde FROM series WHERE id=?", o)[0], "um capítulo novo vira novidade, com o site onde saiu")
leu("https://asurascans.com/comics/desconhecida-aa11bb22", capitulos=[{"url": "https://asurascans.com/comics/desconhecida-aa11bb22/chapter/5"}])
check(not um("SELECT 1 FROM series WHERE nome LIKE 'Desconhecida%'"), "passar pela página de uma obra não põe ela na estante")
m = next(x for x in pega("/api/leitura/minhas").json if x["id"] == o)
check(m["ultimo"] == 16 and m["sites"]["asura"] == {"slug": "obra-nova", "url": "https://asurascans.com/comics/obra-nova-aa11bb22"}, "a extensão recebe a obra com o endereço da página dela")
leu(A + "16", terminou=True)
check(um("SELECT novo_desde FROM series WHERE id=?", o)[0] is None, "lido o último, a novidade some")

print("A mesma obra em dois sites, tirada e devolvida")
r = leu("https://comix.to/title/zz1-obra-nova/900-chapter-17", titulo="Obra Nova · Ch.17", lendo=True)
check(r.json["id"] == o and len(todos("SELECT 1 FROM obra_fontes WHERE serie=?", o)) == 2, "o mesmo nome em outro site é a mesma obra")
with est.banco.gravar() as c:
    c.execute("UPDATE series SET tirada_em=1 WHERE id=?", (o,))
check(leu(A + "16", posicao={"pct": .1}).json.get("ignorado") and um("SELECT tirada_em FROM series WHERE id=?", o)[0], "obra tirada não volta sozinha")
check(leu(A + "18", lendo=True).json["id"] == o and um("SELECT tirada_em FROM series WHERE id=?", o)[0] is None, "abrir um capítulo dela traz de volta, com o que já tinha")

print("Obras que vieram da Estante 2")
antes = um("SELECT o.serie, o.chave, o.fonte, s.lido FROM obra_fontes o JOIN series s ON s.id = o.serie WHERE o.fonte LIKE 'site:%' AND o.chave <> '' AND s.lido > 1 AND s.tirada_em IS NULL AND NOT s.guardada LIMIT 1")
site = next((x for x in ss if "site:" + x["chave"] == antes["fonte"]), None)
check(site and site["modelo_capitulo"], f"há uma, no {antes['fonte']}")
u = "https://" + site["dominio"] + site["modelo_capitulo"].replace("{slug}", antes["chave"]).replace("{n}", str(int(antes["lido"]) + 1))
fontes = len(todos("SELECT 1 FROM obra_fontes WHERE serie=?", antes["serie"]))
check(leu(u, terminou=True).json["id"] == antes["serie"] and um("SELECT lido FROM series WHERE id=?", antes["serie"])[0] == int(antes["lido"]) + 1, "o capítulo seguinte entra na mesma obra")
check(len(todos("SELECT 1 FROM obra_fontes WHERE serie=?", antes["serie"])) == fontes, "sem repetir a ligação com o site")

print("A lista e a busca de um site")
cards = [{"slug": "ca1-serie-5", "titulo": "Série 5", "lido": 9, "ultimo": 12}, {"slug": "cb2-nada", "titulo": "Não Tenho Essa"}, {"slug": "zz1-obra-nova", "titulo": "Obra Nova"}, "lixo", {}]
um5 = um("SELECT id, nome FROM series WHERE id='s005'")
cards[0]["titulo"] = um5["nome"]
r = manda("/api/leitura/lista-site", {"site": "comix", "cartoes": cards}).json
check((r["ligadas"], r["ja"], r["nomes_sem_par"]) == (1, 1, ["Não Tenho Essa"]), "liga pelo nome, reconhece a que já estava e diz a que não achou")
check(um("SELECT lido FROM series WHERE id='s005'")[0] >= 9, "e o lido de lá anda para a frente aqui")
with est.banco.gravar() as c:
    for i, nome in enumerate(("Memorize", "Gêmeas", "The Magic Tower's Problem Child")):
        O.obra_vazia(c, nome, time.time())
b = pega("/api/leitura/para-buscar?site=comix").json["series"]
qual = {x["nomes"][0]: x["id"] for x in b}
check({"Memorize", "Gêmeas"} <= set(qual), "as obras sem fonte vão para a busca")
acha = lambda nome, *rs: manda("/api/leitura/busca-site", {"site": "comix", "id": qual[nome], "resultados": [dict(zip(("slug", "texto"), x)) for x in rs]}).json
check(acha("Memorize", ("19wgn-memorize", "MemorizeMANHWA·Ch.5"), ("x9-memorial", "Memorial"))["ligada"], "um único nome igual: liga")
check(acha("Gêmeas", ("d1-gemeas", "Gêmeas"), ("d2-gemeas", "Gêmeas"))["motivo"] == "varios", "dois iguais: não chuta")
check(acha("The Magic Tower's Problem Child", ("ab1-the-magic-towers-problem-child", "The Magic Tower's Problem ChildMANHWA"))["ligada"], "apóstrofo no nome não atrapalha")
check("Gêmeas" not in {x["nomes"][0] for x in pega("/api/leitura/para-buscar?site=comix").json["series"]}, "a que não deu só é procurada de novo depois de uma semana")
check(tela("/api/navegador/abrir", {"faz": "lista", "site": "comix"}).status_code == 200 and abertos == ["https://comix.ws/user?tab=titles#estante-ligar"], "a tela abre a lista de lá")
check(tela("/api/navegador/abrir", {"faz": "lista", "site": "asura"}).status_code == 409, "num site sem lista, avisa")

print("Pelo endereço, na tela")
check(tela("/api/navegador/link", {"url": A + "20"}).json["capitulo"] == "20" and caps()[20] == "lido", "um endereço colado marca como lido")
check(tela("/api/navegador/link", {"url": "https://asurascans.com/comics/obra-nova-aa11bb22"}).status_code == 409, "o da obra não serve")
check(leu("https://outro.com/chapter/1").status_code == 400, "um site fora da lista: a extensão desiste do endereço")

print("Lixo")
for x in ({}, {"url": 5}, {"url": A + "1", "capitulos": "x", "posicao": "y", "quando": "z", "titulo": 7}, {"url": A + "1", "capitulo": "1e999"}, {"url": A + "1", "posicao": {"pct": "nan", "pagina": -4, "total": 1e30}}, [1]):
    check(manda("/api/leitura/progresso", x).status_code in (200, 400), f"{json.dumps(x)[:60]}: nada quebra")

print("Nome, resumo e capa")
pedidos = []


class Cat:
    cai = True

    def buscar(self, t, pagina=1):
        pedidos.append(t)
        if self.cai:
            raise Falha("rede")
        return {"obras": [{"mu_id": 71}, {"mu_id": 72}]}

    def obra(self, i):
        return {"mu_id": i, "titulo": "The New Work" if i == 72 else "Outra", "outros_nomes": ["Obra Nova"] if i == 72 else [], "descricao": "Um resumo.", "generos": ["Drama"], "autor": "A", "situacao": "Em andamento",
                "tipo": "Manhwa", "ano": 2020, "nota": 8, "votos": 9, "pagina": None, "capa": None, "ultimo": 15}


est.catalogo = Cat()
N.R.buscar = lambda u, m, **k: pedidos.append(u)
est.navegador.agora()
check(um("SELECT mu_id FROM series WHERE id=?", o)[0] is None and len(pedidos) == 1, "sem internet, para no primeiro e tenta depois")
Cat.cai = False
est.navegador.agora()
check(um("SELECT mu_id, descricao, nome FROM series WHERE id=?", o)[:] == (72, "Um resumo.", "Obra Nova"), "a obra nova acha a do MangaUpdates por um dos outros nomes")
check("https://cdn.exemplo/x.jpg" in pedidos, "sem capa lá, tenta a do site")
n = len(pedidos)
est.navegador.agora()
check(len(pedidos) == n, "e não fica perguntando de novo")

print("O próximo capítulo, no site")
B, cx = "https://asurascans.com/comics/segue-aa11bb22", "https://comix.to/title/ab12-segue"
seg = leu(B + "/chapter/5", titulo="Segue Assim", terminou=True).json["id"]
prox = lambda: N.proximo(est.banco.ler(), seg)
nome_ed = lambda p: um("SELECT memo FROM edicoes WHERE id=?", p["ed"])[0] if p and p["ed"] else None
with est.banco.gravar() as c:
    c.execute("UPDATE series SET disponivel=5 WHERE id=?", (seg,))
check(prox() is None, "em dia: não oferece capítulo que não saiu")
with est.banco.gravar() as c:
    c.execute("UPDATE series SET disponivel=7 WHERE id=?", (seg,))
p = prox()
check((p["numero"], p["ed"], p["nome"]) == (6, None, "Asura Scans"), "saiu, mas a Estante não viu o endereço: abre a página da obra")
leu(B, capitulos=[{"url": f"{B}/chapter/{i}"} for i in (5, 6, 7)])
leu(cx, titulo="Segue Assim", capitulos=[{"url": f"{cx}/{900 + i}-chapter-{i}"} for i in (5, 6)])
tela("/api/navegador/preferido", {"chave": ""}, "PUT")
p = prox()
check(p["numero"] == 6 and "/comics/segue" in nome_ed(p), "visto o endereço, abre o capítulo no site principal")
check(tela("/api/navegador/preferido", {"chave": "nada"}, "PUT").status_code == 409 and tela("/api/navegador/preferido", {"chave": "comix"}, "PUT").status_code == 200, "a pessoa escolhe o site preferido")
check("906-chapter-6" in nome_ed(prox()), "e o capítulo passa a abrir nele")
leu(B + "/chapter/7", lendo=True, posicao={"pagina": 3, "pct": .4, "total": 10})
p = prox()
check(p["metade"] and p["numero"] == 7 and "/comics/segue" in nome_ed(p), "parou no meio: continua no site onde estava, mesmo não sendo o preferido")

print("Trazer os dados de novo")
est.trazendo = {"etapa": "x"}
check(leu(A + "21", lendo=True).status_code == 503, "enquanto traz, a extensão guarda e manda depois")
est.trazendo = None
antes = todos("SELECT numero, leitura FROM caps WHERE serie=? ORDER BY numero", o)
# a extensão entregou à Estante 3 um capítulo novo de uma obra que veio da Estante 2, e que ninguém leu ainda
with est.banco.gravar() as c:
    t = c.execute("SELECT * FROM obra_fontes WHERE serie='s001' AND origem='trazido' AND fonte='site:comix'").fetchone()
    N._capitulos(c, t, {90.0: "/a/90"}, 1_799_999_999, True)
novo = lambda: (todos("SELECT k.numero, k.leitura, e.memo, e.na_fonte FROM caps k JOIN edicoes e ON e.cap = k.id WHERE k.serie='s001' AND k.numero=90"), tuple(um("SELECT disponivel, novo_desde FROM series WHERE id='s001'")), um("SELECT count(*) FROM novidades WHERE serie='s001' AND capitulo=90")[0])
tinha = novo()
est._fechar()
conversao.trazer(velha, nova)
est._abrir()
check(todos("SELECT numero, leitura FROM caps WHERE serie=? ORDER BY numero", o) == antes and len(todos("SELECT 1 FROM obra_fontes WHERE serie=?", o)) == 2, "o que foi lido nos sites continua")
check(len(N.sites(est.banco.ler())) == 4, "e a lista de sites também")
check(tinha[0] and novo() == tinha, f"o capítulo novo que só a Estante 3 conhecia continua, com o endereço e o aviso {tinha} {novo()}")
tela("/api/navegador/sites", {"chave": "comix"}, "DELETE")
check(len(N.sites(est.banco.ler())) == 3 and len(todos("SELECT 1 FROM obra_fontes WHERE serie=?", o)) == 2, "tirar um site não tira o que foi lido nele")
est._fechar()
fim()

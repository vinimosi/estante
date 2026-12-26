"""O que junta as partes, sem tela: Hoje, Arquivo, busca nas músicas, chaves, começar do zero, atalhos, vários jogos de uma vez,
coleções, zerar o tempo, a página do jogo e as versões. Todas as páginas são de mentira."""
import json
import shutil
import time
import urllib.error

from apoio import RAIZ, check, esperar, fim, montar_antiga
from estante3 import conjunto
from estante3.jogos import acervo as Ac
from estante3.jogos import capas, pagina, servico
from estante3.leitura import obras
from estante3.nucleo import conversao, segredos
from estante3.servidor import criar

velha, nova = montar_antiga(), RAIZ / "nova"
conversao.trazer(velha, nova)
app = criar(nova, velha)
est, cli = app.estante, app.test_client()
CAB, BASE = {"X-Estante": "1"}, "http://127.0.0.1:8766"


def ped(metodo, url, corpo=None):
    r = cli.open(url, method=metodo, json=corpo, headers=CAB, base_url=BASE)
    return r.status_code, r.get_json(silent=True) if r.mimetype == "application/json" else r.get_data()


um = lambda sql, *a: est.banco.ler().execute(sql, a).fetchone()
hoje, DIA = time.time(), 86400

print("Hoje e Arquivo")
with est.banco.gravar() as c:
    Ac.guardar_ajuste(c, "estante3.sites", [{"chave": "comix", "nome": "Comix", "dominio": "comix.to"}])
    meio = conjunto._entre(time.strftime("%Y-%m-%d"), "dia")[0] + 12 * 3600
    for d, jogo in ((1, "j001"), (2, "j002"), (400, "j003")):
        c.execute("INSERT INTO jogo_sessoes (jogo, inicio, segundos, aqui) VALUES (?,?,600,1)", (jogo, meio - d * DIA))
    for d, cap in ((1, 80), (1, 80), (1, 81)):
        c.execute("INSERT INTO leituras (serie, capitulo, em, aqui) VALUES ('s001',?,?,1)", (cap, meio - d * DIA))
    for d, k in ((1, "x|y"), (1, "x|y"), (3, "canção nova|banda çã")):
        c.execute("INSERT INTO tocadas (em, chave, titulo, artista, fonte, duracao, aqui) VALUES (?,?,?,?,'Spotify',200,1)", (meio - d * DIA, k, *[x.capitalize() for x in k.split("|")]))
    c.execute("INSERT INTO jogo_sessoes (jogo, inicio, segundos, aqui) VALUES ('j004', ?, 60, 1)", (meio - DIA,))
s, r = ped("GET", "/api/hoje?serie=s001")
ontem = time.strftime("%Y-%m-%d", time.localtime(meio - DIA))
check(s == 200 and r["dias"][0] == {"dia": ontem, "jogou": [{"id": "j001", "nome": "ValeEncantado-0.5-pc", "escrito": 0}], "leu": 2, "ouviu": 1}, "os últimos dias: o que foi jogado, lido e ouvido, sem repetir e sem mostrar jogo escondido")
check(len(r["dias"]) == 4 and all(a["dia"] > b["dia"] for a, b in zip(r["dias"], r["dias"][1:])), "quatro dias, do mais novo para o mais velho")
check(r["site"] and r["site"]["numero"] == 74 and ped("GET", "/api/hoje?serie=nada")[1]["site"] is None, "e por onde seguir a obra da manchete")
s, r = ped("GET", "/api/arquivo")
check(r["mes"] == r["meses"][0]["mes"] == time.strftime("%Y-%m", time.localtime(max(x["em"] for x in r["jogou"] + r["leu"] + r["ouviu"]))), "o Arquivo abre no mês mais novo que tem alguma coisa")
total = {"jogou": 0, "leu": 0, "ouviu": 0}
for m in r["meses"]:
    x = ped("GET", "/api/arquivo?mes=" + m["mes"])[1]
    check(all(len(x[k]) == m[k] for k in total), f"{m['mes']} traz tudo o que a conta diz")
    for k in total:
        total[k] += len(x[k])
VE = lambda t, k: um(f"SELECT count(*) FROM {t} WHERE {k} NOT IN (SELECT id FROM {'jogos' if k == 'jogo' else 'series'} WHERE escondido)")[0]
check(total == {"jogou": VE("jogo_sessoes", "jogo"), "leu": VE("leituras", "serie"), "ouviu": um("SELECT count(*) FROM tocadas WHERE tirada IS NULL")[0]}, "somando os meses, nenhum registro ficou de fora")
with est.banco.gravar() as c:
    era = c.execute("SELECT escondido FROM series WHERE id='s001'").fetchone()[0]
    c.execute("UPDATE series SET escondido=1 WHERE id='s001'")
    nome_j, nome_s = c.execute("SELECT nome FROM jogos WHERE id='j004'").fetchone()[0], c.execute("SELECT nome FROM series WHERE id='s001'").fetchone()[0]
tudo = [ped("GET", "/api/arquivo?mes=" + m["mes"])[1] for m in ped("GET", "/api/arquivo")[1]["meses"]]
check(um("SELECT escondido FROM jogos WHERE id='j004'")[0] and not any(x["id"] in ("j004", "s001") or x.get("nome") in (nome_j, nome_s) for m in tudo for x in m["jogou"] + m["leu"]), "jogo e obra escondidos não aparecem no Arquivo")
check(ped("GET", "/api/hoje")[1]["dias"][0]["leu"] == 0, "nem na conta dos últimos dias")
check(any(x["id"] == "sumiu" and x["nome"] is None for m in tudo for x in m["leu"]), "a leitura de uma obra que já não existe continua no histórico")
with est.banco.gravar() as c:
    c.execute("UPDATE series SET escondido=? WHERE id='s001'", (era,))
check(ped("GET", "/api/arquivo?mes=2026-99")[1]["mes"] == r["mes"], "um mês que não existe abre o mais novo")

print("Achar músicas")
s, r = ped("GET", "/api/achar?q=CANCAO")
check(s == 200 and {x["titulo"] for x in r["musicas"]} >= {"Canção", "Canção nova"} and r["musicas"][0]["vezes"] >= 1, "acha pelo nome, sem se importar com acento")
check(ped("GET", "/api/achar?q=banda+ca")[1]["musicas"][0]["artista"] == "Banda çã" and not ped("GET", "/api/achar?q=a")[1]["musicas"], "acha pelo artista, e uma letra só não procura nada")

print("Vários jogos de uma vez e coleções")
s, r = ped("PUT", "/api/jogos", {"jogos": [{"id": i, "situacao": "zerei", "por": ["Favoritos do ano", "RPG/Ação"]} for i in ("j001", "j002")]})
tem = lambda i: Ac.ler_etiquetas(est.banco.ler(), i, "etiqueta")
check(s == 200 and um("SELECT situacao FROM jogos WHERE id='j002'")[0] == "zerei" and tem("j001") == ["RPG/Ação", "Curtos", "Favoritos do ano"], "mudam todos juntos, e a coleção não se repete")
s, z = ped("PUT", "/api/jogos", {"jogos": r["antes"]})
check(s == 200 and um("SELECT situacao FROM jogos WHERE id='j001'")[0] == "jogando" and tem("j001") == ["RPG/Ação", "Curtos"] and tem("j002") == [], "mandar de volta desfaz")
s, r = ped("PUT", "/api/jogos", {"jogos": [{"id": "j001", "favorito": True}, {"id": "nao-existe", "favorito": True}]})
check(s == 400 and not um("SELECT favorito FROM jogos WHERE id='j001'")[0], "se um não existe, nenhum muda")
s, r = ped("POST", "/api/jogos/colecao", {"de": "RPG", "para": "Aventuras / de papel"})
check(s == 200 and tem("j001") == ["Aventuras/de papel/Ação", "Curtos"], "mudar o nome de uma coleção leva as de dentro")
ped("PUT", "/api/jogos", {"jogos": r["antes"]})
s, r = ped("POST", "/api/jogos/colecao", {"de": "RPG"})
check(tem("j001") == ["Curtos"] and ped("PUT", "/api/jogos", {"jogos": r["antes"]})[0] == 200 and tem("j001") == ["RPG/Ação", "Curtos"], "acabar com uma coleção mantém os jogos, e dá para desfazer")
check(ped("POST", "/api/jogos/colecao", {"de": "Não há", "para": "x"})[0] == 400 and ped("POST", "/api/jogos/colecao", {"de": "RPG", "para": "RPG/x"})[0] == 400, "coleção que não existe, ou dentro dela mesma: recusa")
ped("PUT", "/api/jogos", {"jogos": [{"id": "j001", "tirar": ["RPG"]}]})
check(tem("j001") == ["Curtos"], "tirar de uma coleção tira também das de dentro")
s, r = ped("PUT", "/api/biblioteca", {"obras": [{"id": i, "por": ["Curtas", "Outra"]} for i in ("s001", "s005")]})
s, r = ped("POST", "/api/biblioteca/categoria", {"de": "Curtas", "para": "Contos"})
cat = lambda i: [x[0] for x in est.banco.ler().execute("SELECT valor FROM etiquetas WHERE tipo='serie' AND grupo='etiqueta' AND obra=? ORDER BY ordem", (i,))]
check(s == 200 and cat("s005") == ["Contos", "Outra"] and len(r["antes"]) == 2, "as categorias da Leitura também mudam de nome")
ped("POST", "/api/biblioteca/categoria", {"de": "Contos"})
check(cat("s005") == ["Outra"] and ped("POST", "/api/biblioteca/categoria", {"de": "", "para": "x"})[0] == 409, "e acabam, sem tirar a obra")

print("Zerar o tempo")
antes = um("SELECT segundos, jogado_em FROM jogos WHERE id='j001'")
ns = um("SELECT count(*) FROM jogo_sessoes WHERE jogo='j001'")[0]
check(ped("POST", "/api/jogo/j001/zerar")[0] == 200 and tuple(um("SELECT segundos, jogado_em FROM jogos WHERE id='j001'")) == (0, None) and ped("GET", "/api/jogo/j001")[1]["zerado"], "zera o tempo e as sessões")
with est.banco.gravar() as c:
    c.execute("INSERT INTO jogo_sessoes (jogo, inicio, segundos, aqui) VALUES ('j001', ?, 100, 1)", (time.time() + 5,))
    c.execute("UPDATE jogos SET segundos=100, jogado_em=? WHERE id='j001'", (time.time() + 105,))
conversao.trazer(velha, nova, ao_trocar=est._fechar)
est._abrir()
check(um("SELECT segundos FROM jogos WHERE id='j001'")[0] == 100 and um("SELECT count(*) FROM jogo_sessoes WHERE jogo='j001'")[0] == 1, "trazer os dados de novo não devolve o tempo zerado, e o que foi jogado depois fica")
check(tem("j001") == ["Curtos"], "e as coleções mudadas aqui continuam")
ped("POST", "/api/jogo/j001/zerar", {"voltar": True})
check(um("SELECT segundos FROM jogos WHERE id='j001'")[0] == antes[0] + 100 and um("SELECT count(*) FROM jogo_sessoes WHERE jogo='j001'")[0] == ns + 1 and ped("POST", "/api/jogo/j001/zerar", {"voltar": True})[0] == 400, "voltar atrás soma o que havia, uma vez só")

print("A página do jogo")
PNG = (RAIZ / "antiga" / "covers" / "s001.png").read_bytes()
TOPICO = """<html><head><title>VN - Ren'Py - Completed - Casa do Lago [v0.6] [Quem Fez] | F95zone</title><meta property="og:title" content="VN - Ren'Py - Completed - Casa do Lago [v0.6] [Quem Fez]">
<meta property="og:image" content="https://f95zone.to/logo.png"></head><body><div class="bbWrapper"><b>Overview</b>: Uma casa &amp; um lago.<br>Com <i>mistério</i>.<br><b>Release Date</b>: 2025-03-01<br><b>Genre</b>: Drama, Mistério
<img src="https://attachments.f95zone.to/2025/capa.png"><div><b>Download</b>: dentro</div></div><div class="bbWrapper">Outro post</div></body></html>"""
WEB, pedidos = {"https://f95zone.to/threads/casa.1/": TOPICO.encode(), "https://attachments.f95zone.to/2025/capa.png": PNG,
       "https://quem.itch.io/jogo": b"<title>Jogo by Quem</title><meta name=description content='Um jogo curto'>", "https://quem.itch.io/jogo/data.json": json.dumps({"title": "Jogo Bonito", "cover_image": "https://img.itch.zone/a.png", "authors": [{"name": "Quem Faz"}]}).encode(),
       "https://robo.exemplo/": b"<title>Just a moment...</title>", "https://img.exemplo/direto.png": PNG}, []


def web(url, limite=0):
    pedidos.append(url)
    if url not in WEB:
        raise Ac.NaoDa("Não achei essa página. Confira o endereço.")
    return WEB[url]


pagina.baixar, pagina.PAUSA = web, 0
s, r = ped("POST", "/api/jogo/j003/pagina", {"url": "http://f95zone.to/threads/casa.1/"})
check(s == 200 and [r[k] for k in ("nome", "versao", "estudio", "estado", "motor", "ano")] == ["Casa do Lago", "v0.6", "Quem Fez", "Completo", "Ren'Py", 2025] and r["generos"] == ["Drama", "Mistério"], "lê nome, versão, quem fez, situação, motor e gêneros")
check(r["descricao"] == "Uma casa & um lago.\nCom mistério." and r["imagens"] == 1, "o texto do primeiro post, e só as imagens dele")
check(um("SELECT nome FROM jogos WHERE id='j003'")[0] == "Fora do lugar" and ped("GET", "/api/jogo/j003/pagina/0") == (200, PNG) and ped("GET", "/api/jogo/j003/pagina/9")[0] == 404, "ler não muda o jogo: primeiro mostra")
check(ped("POST", "/api/jogo/j003/pagina/usar", {"nome": True, "dados": True, "imagem": 0})[0] == 200, "usar")
j = ped("GET", "/api/jogo/j003")[1]
check(j["nome"] == "Casa do Lago" and j["versao"] == j["versao_nova"] == "v0.6" and j["dados_de"] == "voce" and j["capa_de"] == "voce" and j["pagina"].startswith("https://f95zone.to/"), "nome, dados, capa e página entram no jogo")
WEB["https://f95zone.to/threads/casa.1/"] = TOPICO.replace("v0.6", "v0.7").encode()
check(ped("POST", "/api/jogo/j003/versao")[1]["versao"] == "v0.7" and next(x for x in ped("GET", "/api/acervo")[1]["jogos"] if x["id"] == "j003")["sai_nova"], "a versão nova aparece, e o jogo fica marcado")
ped("POST", "/api/jogo/j003/versao", {"tenho": True})
check(not next(x for x in ped("GET", "/api/acervo")[1]["jogos"] if x["id"] == "j003")["sai_nova"], "depois de dizer que já tem, a marca sai")
avisos, mandar = [], est.avisos.mandar
est.avisos.mandar = lambda t, **k: (avisos.append((t, k)), mandar(t, **k))[1]
WEB["https://f95zone.to/threads/casa.1/"] = TOPICO.replace("v0.6", "v0.8").encode()
check(ped("POST", "/api/jogos/versoes")[1]["paginas"] == 1 and esperar(lambda: any(t == "recado" and k["texto"] == "Um jogo tem versão nova." for t, k in avisos)), "ver todos de uma vez diz quantos têm versão nova")
s, r = ped("POST", "/api/jogo/j002/pagina", {"url": "quem.itch.io/jogo"})
check([r["nome"], r["estudio"], r["descricao"], r["imagens"]] == ["Jogo Bonito", "Quem Faz", "Um jogo curto", 1], "uma página do itch.io, mesmo sem o https no começo")
s, r = ped("POST", "/api/jogo/j002/pagina", {"url": "https://robo.exemplo/"})
check(s == 400 and "verificação" in r["erro"], "página que pede verificação: para e avisa")
check(ped("POST", "/api/jogo/j002/pagina", {"url": "https://img.exemplo/direto.png"})[1]["imagens"] == 1 and ped("POST", "/api/jogo/j002/pagina/usar", {"imagem": 0})[0] == 200 and ped("GET", "/api/jogo/j002")[1]["capa_de"] == "voce", "o endereço de uma imagem vira capa")
check(ped("POST", "/api/jogo/j002/pagina", {"url": ""})[0] == 400 and ped("POST", "/api/jogo/j001/pagina/usar", {"dados": True})[0] == 400, "sem endereço, ou sem ler antes: recusa")
capas.steam_dados = lambda i: {"nome": "Da Steam", "descricao": "D", "estudio": "E", "ano": 2020, "generos": ["Ação"], "pagina": f"https://store.steampowered.com/app/{i}/", "deitada": ""}
check(ped("POST", "/api/jogo/j002/pagina", {"url": "https://store.steampowered.com/app/440/Nome/"})[1]["nome"] == "Da Steam", "da Steam, usa os dados públicos da loja")

print("Dados de outro jogo")
est.jogos.capas.pedir = lambda *a, **k: 0
with est.banco.gravar() as c:
    c.execute("UPDATE jogos SET dados_de='steam', descricao='errada', capa_de='steam', capa='x.jpg' WHERE id='j005'")
check(ped("POST", "/api/jogo/j005/nao-e-este")[0] == 200 and tuple(um("SELECT descricao, capa, dados_de FROM jogos WHERE id='j005'")) == ("", "", "") and Ac.dado(est.banco.ler(), "j005", "nunca_steam"), "os dados saem, e a Steam não é mais procurada para ele")
check(ped("POST", "/api/jogo/j001/nao-e-este")[0] == 400, "só vale para o que veio de uma busca")

print("Chaves e música")
conjunto.testar_chave = lambda e, nome, valor: {"chave-certa-1": True, "chave-errada": False}.get(valor)
check(ped("PUT", "/api/config/chave", {"chave": "sgdb_key", "valor": "chave-errada"})[0] == 409, "chave que o serviço recusa não entra")
s, r = ped("PUT", "/api/config/chave", {"chave": "sgdb_key", "valor": " chave-certa-1 "})
b = um("SELECT valor FROM segredos WHERE chave='sgdb_key'")[0]
check(s == 200 and r["conferida"] and b"chave-certa" not in bytes(b) and segredos.abrir(b) == "chave-certa-1", "a certa entra protegida pelo Windows")
ped("PUT", "/api/config/chave", {"chave": "tocando.genius_key", "valor": "ainda-nao-sei"})
check("chave-certa" not in json.dumps(ped("GET", "/api/config")[1]) and all(x["tem"] for x in ped("GET", "/api/config")[1]["chaves"]), "a tela só sabe que ela existe")
check(ped("PUT", "/api/config/chave", {"chave": "outra", "valor": "12345678"})[0] == 409 and ped("PUT", "/api/config/chave", {"chave": "sgdb_key", "valor": "com espaço dentro"})[0] == 409, "nome que não existe ou texto que não é chave: recusa")
n = um("SELECT count(*) FROM tocadas WHERE tirada IS NULL")[0]
r = ped("POST", "/api/musica/historico/limpar")[1]
check(r["quantas"] == n and ped("GET", "/api/config")[1]["musica"]["historico"] == 0 and ped("POST", "/api/musica/historico/desfazer", {"vez": r["vez"]})[1]["quantas"] == n, "limpar o histórico de música dá para desfazer")
ped("POST", "/api/musica/historico/limpar")
check(ped("POST", "/api/musica/historico/apagar")[1]["quantas"] >= n and um("SELECT count(*) FROM tocadas")[0] == 0, "apagar de vez apaga mesmo")
conversao.trazer(velha, nova, ao_trocar=est._fechar)
est._abrir()
check(um("SELECT count(*) FROM tocadas")[0] == 0 and segredos.abrir(um("SELECT valor FROM segredos WHERE chave='sgdb_key'")[0]) == "chave-certa-1", "trazer os dados de novo não traz a música apagada, e a chave posta aqui continua")
check(Ac.dado(est.banco.ler(), "j005", "nunca_steam") and ped("GET", "/api/jogo/j003")[1]["nome"] == "Casa do Lago", "nem desfaz o que foi escolhido nos jogos")

print("Atalhos do ícone")
a = conjunto.atalhos(est)
check([x["id"] for x in a["jogos"]][0] == "j001" and "j004" not in str(a["jogos"]) and a["series"][0] == {"id": "s001", "nome": "Torre de Papel", "cap": "cap. 74"}, "os últimos jogos e as últimas obras, com o próximo capítulo")
abriu, est.jogos.sessoes.abrir, obras.abrir_no_navegador = [], lambda i, *x: abriu.append(i) or {}, lambda u, n="": abriu.append(u)
check(conjunto.seguir(est, "jogo", "j001") is None and abriu == ["j001"], "o jogo abre direto")
check(conjunto.seguir(est, "serie", "s001") is None and abriu[1].endswith("/a/74"), "o capítulo de um site abre no navegador")

from importlib.machinery import SourceFileLoader  # noqa: E402
from importlib.util import module_from_spec, spec_from_loader  # noqa: E402

import pystray  # noqa: E402

from apoio import PROGRAMA  # noqa: E402

carga = SourceFileLoader("programa", str(PROGRAMA / "Estante3.pyw"))
prog = module_from_spec(spec_from_loader("programa", carga))
carga.exec_module(prog)
abriu.clear()
janelas = []
prog.janela = lambda onde="": janelas.append(onde)
menu = {str(i): i for i in pystray.Menu(lambda: prog.itens_do_menu(est, pystray, lambda *_: 0)).items}
check("Torre de Papel, cap. 74" in menu and "Jogar de novo" in menu and list(menu)[0] == "Abrir a Estante 3" and list(menu)[-1] == "Fechar", "o menu do ícone mostra o que dá para seguir")
menu["Torre de Papel, cap. 74"](None)
check(esperar(lambda: abriu and abriu[0].endswith("/a/74"), 5) and not janelas, "e o clique segue de onde parou")
est.jogos.sessoes.abrir = lambda *_: (_ for _ in ()).throw(Ac.NaoDa("O jogo não está mais lá."))
menu[a["jogos"][0]["nome"]](None)
check(esperar(lambda: janelas == ["#/jogo/j001"], 5), "se o jogo não abre, a janela mostra a página dele")

print("Começar do zero")
app2 = criar(RAIZ / "vazia", RAIZ / "nao-ha")
cli2 = app2.test_client()
check(cli2.get("/api/estado", headers=CAB, base_url=BASE).get_json()["situacao"] == "vazia" and cli2.post("/api/comecar", headers=CAB, base_url=BASE).status_code == 200, "sem dados da Estante 2, dá para começar uma vazia")
e = cli2.get("/api/estado", headers=CAB, base_url=BASE).get_json()
check(e["situacao"] == "pronta" and e["boas_vindas"] and cli2.get("/api/acervo", headers=CAB, base_url=BASE).get_json()["jogos"] == [], "ela abre pronta e vazia, com as boas-vindas")
check(all(cli2.get(u, headers=CAB, base_url=BASE).status_code == 200 for u in ("/api/hoje", "/api/arquivo", "/api/achar?q=nada", "/api/config", "/api/numeros", "/api/origens", "/api/musica", "/api/contas", "/api/indicacoes")), "nenhuma parte estranha uma estante vazia")
cli2.put("/api/boas-vindas", json={}, headers=CAB, base_url=BASE)
check(not cli2.get("/api/estado", headers=CAB, base_url=BASE).get_json()["boas_vindas"] and cli2.post("/api/comecar", headers=CAB, base_url=BASE).status_code == 409, "as boas-vindas aparecem uma vez, e não dá para começar por cima do que já existe")
check(not cli.get("/api/estado", headers=CAB, base_url=BASE).get_json()["boas_vindas"], "quem trouxe os dados não vê as boas-vindas")
app2.estante._fechar()
est._fechar()
fim()

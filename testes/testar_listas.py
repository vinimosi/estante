"""Capítulos novos pelo MangaUpdates, lista em arquivo e correção dos dados. O MangaUpdates é de mentira."""
import gzip
import io
import json
import time
import xml.etree.ElementTree as ET

from PIL import Image

from apoio import RAIZ, check, esperar, fim, montar_antiga
from estante3.leitura import catalogo, lancamentos as L, listas as Li, novos as N
from estante3.nucleo import conversao
from estante3.servidor import criar

velha, nova = montar_antiga(series=12), RAIZ / "nova"
conversao.trazer(velha, nova)
app = criar(nova, velha)
est, cl = app.estante, app.test_client()
AQUI = {"headers": {"X-Estante": "1"}, "base_url": "http://127.0.0.1:8766"}
ir = lambda m, c, corpo=None: cl.open(c, method=m, json=corpo, **AQUI)
pega = lambda s, k: est.banco.ler().execute(f"SELECT {k} FROM series WHERE id=?", (s,)).fetchone()[0]
um = lambda q, *a: est.banco.ler().execute(q, a).fetchone()[0]
buf = io.BytesIO(); Image.new("RGB", (300, 450), "red").save(buf, "JPEG"); FOTO = buf.getvalue()
buf = io.BytesIO(); Image.new("RGB", (300, 450), "blue").save(buf, "PNG"); AZUL = buf.getvalue()
MU, DIAS, pedidos, CAIU = {}, [], [], [None]


def obra(i, cap, **k):
    MU[i] = {"series_id": i, "title": f"Obra {i}", "latest_chapter": cap, "status": "10 Volumes (Ongoing)", "completed": False, "description": f"Resumo de {i}", "url": f"https://www.mangaupdates.com/series/{i}", "bayesian_rating": 7.5, "rating_votes": 10,
             "genres": [{"genre": "Drama"}], "associated": [{"title": f"Outro nome {i}"}], "authors": [{"name": "Autora", "type": "Author"}], "image": {"url": {"original": f"https://cdn.mangaupdates.com/image/i{i}.jpg"}}, **k}


def mu(url, corpo=None, prazo=20):
    pedidos.append(url)
    if CAIU[0]:
        raise CAIU[0]
    if "/releases/days" in url:
        return json.dumps({"results": DIAS}).encode()
    if url.startswith("https://cdn."):
        return FOTO
    if url.endswith("/search"):
        return json.dumps({"results": [], "total_hits": 0}).encode()
    return json.dumps(MU[int(url.rsplit("/", 1)[1])]).encode()


catalogo.baixar = mu
est.catalogo._ritmo.pausa = est.catalogo._capas.pausa = 0
saiu = lambda i, cap: DIAS.append({"record": {"chapter": cap}, "metadata": {"series": {"series_id": i}}})
agora = time.time()
with est.banco.gravar() as c:
    c.execute("DELETE FROM novidades"); c.execute("DELETE FROM obra_dados WHERE chave='lancamentos'")
    c.execute("UPDATE series SET mu_id=NULL, mal_id=NULL, anilist_id=NULL, lista='Lendo', publicacao=NULL, traducao_completa=NULL, lido=10, disponivel=10, novo_desde=NULL, verificado_em=?, descricao='antigo', capa=NULL, capa_manual=0, tirada_em=NULL, escondido=0, guardada=0", (agora,))
    ids = [r[0] for r in c.execute("SELECT id FROM series WHERE id LIKE 's0%' ORDER BY ordem LIMIT 8")]
    for i, s in enumerate(ids):
        c.execute("UPDATE series SET mu_id=? WHERE id=?", (100 + i, s))
    c.execute("DELETE FROM obra_fontes WHERE serie IN (SELECT id FROM series)") if not c.execute("SELECT 1 FROM edicoes").fetchone() else None
    c.execute("INSERT INTO obra_fontes (serie, fonte, chave, origem) VALUES (?, 'fonte-qualquer', 'x', 'pessoa')", (ids[1],))
    c.execute("UPDATE series SET lista='Terminado' WHERE id=?", (ids[3],))
for i in range(8):
    obra(100 + i, 10)

print("Capítulos novos sem fonte própria")
saiu(100, "12-13"); saiu(101, "20"); saiu(102, "9"); saiu(999, "5"); saiu(104, None); DIAS.append("lixo")
est.lancamentos.agora()
check(pega(ids[0], "disponivel") == 13 and um("SELECT capitulo FROM novidades WHERE serie=?", ids[0]) == 13 and pega(ids[0], "novo_desde"), "saiu o 12-13: vira novidade, com o 13")
check(pega(ids[1], "disponivel") == 10, "a obra que tem fonte própria segue a fonte dela")
check(pega(ids[2], "disponivel") == 10 and um("SELECT count(*) FROM novidades") == 1, "capítulo antigo não é novidade")
n = len(pedidos)
check(n == 1, "uma página só, para todas as obras")
est.lancamentos.agora()
check(len(pedidos) == n, "e só de hora em hora")
with est.banco.gravar() as c:
    c.execute("UPDATE series SET verificado_em=? WHERE id IN (?,?,?,?)", (agora - 2 * 86400, *ids[2:6]))
obra(102, 14); obra(104, 10, status="Complete", completed=True); obra(105, 10, status="Complete (original)")
est.lancamentos.agora()
check(pega(ids[2], "disponivel") == 14 and um("SELECT count(*) FROM novidades WHERE serie=?", ids[2]) == 1, "obra por obra, acha o que escapou da página")
check((pega(ids[4], "publicacao"), pega(ids[4], "traducao_completa"), pega(ids[5], "traducao_completa")) == ("Completa", 1, 0), "sabe se acabou, e se a tradução também acabou")
check(f"{catalogo.API}/series/103" not in pedidos, "a terminada não é olhada")
check(pega(ids[2], "descricao") == "antigo", "olhar capítulo não troca o resumo")
CAIU[0] = OSError("sem rede")
with est.banco.gravar() as c:
    c.execute("UPDATE series SET verificado_em=0 WHERE mu_id IS NOT NULL")
est.lancamentos._tentadas.clear(); n = len(pedidos)
est.lancamentos.agora()
check(len(pedidos) == n + 1, "sem internet, para no primeiro pedido e deixa para depois")
CAIU[0] = None
ir("PUT", "/api/biblioteca/novos", {"horas": 0}); est.lancamentos._recentes, n = 0, len(pedidos)
est.lancamentos.agora()
check(len(pedidos) == n, "“só quando eu pedir” vale aqui também")
check(ir("POST", "/api/biblioteca/novos/agora", {}).status_code == 200 and est.lancamentos.agora() and len(pedidos) > n, "e “Procurar agora” procura")
obra(106, 15)
est.catalogo.esquecer(106)
check(ir("POST", f"/api/leitura/{ids[6]}/atualizar", {}).json["novos"] == 1 and pega(ids[6], "disponivel") == 15, "na página da obra também")

print("Corrigir os dados")
s = ids[7]
r = ir("PUT", "/api/biblioteca", {"obras": [{"id": s, "nome": "  Nome  certo ", "autor": "Eu"}]}).json
check(pega(s, "nome") == "Nome certo" and pega(s, "autor") == "Eu" and r["antes"][0]["nome"] != "Nome certo", "nome e autor escritos pela pessoa, com desfazer")
check(ir("PUT", "/api/biblioteca", {"obras": [{"id": s, "nome": " "}]}).status_code == 409 and ir("PUT", "/api/biblioteca", {"obras": [{"id": s, "nome": 3}]}).status_code == 409, "sem nome não dá")
check(ir("POST", f"/api/leitura/{s}/dados", {}).status_code == 200 and pega(s, "descricao") == "Resumo de 107" and pega(s, "autor") == "Eu" and pega(s, "nome") == "Nome certo", "buscar de novo troca o resto, e não o que você escreveu")
check(pega(s, "capa_de") == "MangaUpdates", "e traz a capa")
capa = lambda b: cl.post(f"/api/leitura/{s}/capa", data=b, **AQUI)
check(capa(AZUL).status_code == 200 and pega(s, "capa_manual") == 1 and pega(s, "capa").endswith(".png"), "a capa escolhida por você")
minha = pega(s, "capa")
ir("POST", f"/api/leitura/{s}/dados", {})
check(pega(s, "capa") == minha, "não é trocada pela do MangaUpdates")
check(capa(b"<svg xmlns='http://www.w3.org/2000/svg'/>").status_code == 409 and pega(s, "capa") == minha, "o que não é imagem é recusado")
conversao.trazer(velha, nova, lambda *a: None, est._fechar)
app = criar(nova, velha); est, cl = app.estante, app.test_client()
est.catalogo._ritmo.pausa = est.catalogo._capas.pausa = 0
check((pega(s, "nome"), pega(s, "autor"), pega(s, "capa")) == ("Nome certo", "Eu", minha) and (nova / "capas" / minha).exists(), "trazer os dados de novo mantém o que você corrigiu")

print("Lista em arquivo")
with est.banco.gravar() as c:
    c.execute("UPDATE series SET mu_id=NULL, mal_id=NULL, anilist_id=NULL, nota=NULL, lista=NULL, lido=10, favorito=0")
    c.execute("DELETE FROM serie_nomes")
    for i, (s, nome) in enumerate(zip(ids, ("Alfa", "Beta & <Cia>", "Gama", "Igual", "Igual", "Delta", "Épsilon", "Zeta"))):
        c.execute("UPDATE series SET nome=?, mal_id=? WHERE id=?", (nome, 500 + i if i < 3 else None, s))
    c.execute("UPDATE series SET lista='Terminado', nota=8 WHERE id=?", (ids[0],))
r = cl.get("/api/lista", **AQUI)
x = {m.findtext("manga_title"): m for m in ET.fromstring(r.data).iter("manga")}
check("attachment" in r.headers["Content-Disposition"] and (x["Alfa"].findtext("my_status"), x["Alfa"].findtext("my_score"), x["Beta & <Cia>"].findtext("manga_mangadb_id")) == ("Completed", "8", "501"), "guarda no formato do MyAnimeList")
manda = lambda b: cl.post("/api/lista/ver", data=b, **AQUI)
v = manda(r.data).json
check(v["novas"] == 0 and v["avancam"] == 0 and sorted(v["duvida"]) == ["Igual", "Igual"], "a própria lista não muda nada, e nomes repetidos ficam de fora")
m = lambda t, cap, st="Reading", mal=0, nota=0: f"<manga><manga_mangadb_id>{mal}</manga_mangadb_id><manga_title><![CDATA[{t}]]></manga_title><my_read_chapters>{cap}</my_read_chapters><my_score>{nota}</my_score><my_status>{st}</my_status></manga>"
xml = ("<?xml version='1.0' encoding='UTF-8'?><myanimelist>" + m("Outro título", 25, "Dropped", 500, 3) + m("epsilon", 4, "On-Hold", 0, 9) + m("Nova Obra", 7, "Plan to Read", 777) + m("Nova Obra", 9) + "</myanimelist>").encode()
v = manda(gzip.compress(xml)).json
check((v["total"], v["tem"], v["avancam"], v["novas"], v["nomes"]) == (4, 2, 1, 1, ["Nova Obra"]) and um("SELECT count(*) FROM series WHERE nome='Nova Obra'") == 0, "primeiro diz o que vai acontecer, sem mudar nada")
check(ir("POST", "/api/lista/por", {"codigo": "outro"}).status_code == 409, "só vale a lista que você viu")
r = ir("POST", "/api/lista/por", {"codigo": v["codigo"]}).json
check(r["novas"] == 1 and (pega(ids[0], "lido"), pega(ids[0], "lista"), pega(ids[0], "nota")) == (25, "Terminado", 8), "o capítulo avança; a lista e a nota que você já tinha ficam")
check((pega(ids[6], "lido"), pega(ids[6], "lista"), pega(ids[6], "nota")) == (10, "Pausado", 9), "o capítulo nunca volta, e o que estava vazio é preenchido")
novo = um("SELECT id FROM series WHERE nome='Nova Obra'")
check((pega(novo, "lido"), pega(novo, "lista"), pega(novo, "mal_id"), pega(novo, "aqui")) == (7, "Quero ler", 777, 1), "a obra nova entra com tudo")
check(ir("POST", "/api/lista/por", {"codigo": v["codigo"]}).status_code == 409, "e não entra duas vezes")
obra(int("abc", 36), 30)
csv = b"title,chapter,folder,url_mal,url_al,url_mu\r\nDelta,12.5,Favoritos,,,\r\nDo Comix,3,Reading,,https://anilist.co/manga/9,https://www.mangaupdates.com/series/abc/x\r\n"
v = manda(b"\xef\xbb\xbf" + csv).json
ir("POST", "/api/lista/por", {"codigo": v["codigo"]})
novo = um("SELECT id FROM series WHERE nome='Do Comix'")
check((pega(ids[5], "lido"), pega(ids[5], "favorito")) == (12.5, 1) and (pega(novo, "mu_id"), pega(novo, "anilist_id"), pega(novo, "lista")) == (int("abc", 36), 9, "Lendo"), "o CSV do Comix, com os números de cada serviço e a pasta própria como favorita")
est.navegador.agora()
check(pega(novo, "descricao") and pega(novo, "capa"), "e o resumo e a capa chegam depois, em segundo plano")
v = manda(xml.replace(b"Nova Obra", b"Mais Uma")).json
check(ir("POST", "/api/lista/por", {"codigo": v["codigo"], "so_as_minhas": True}).json["novas"] == 0 and um("SELECT count(*) FROM series WHERE nome='Mais Uma'") == 0, "dá para só atualizar as que já tem")
bomba = b"<?xml version='1.0'?><!DOCTYPE a [<!ENTITY x SYSTEM 'file:///C:/Windows/win.ini'>]><myanimelist><manga><manga_title>&x;</manga_title></manga></myanimelist>"
for nome, b in (("com entidade de fora", bomba), ("cortado", xml[:80]), ("vazio", b""), ("que é outra coisa", FOTO), ("comprimido que incha", gzip.compress(b"\0" * (40 << 20))), ("em UTF-16", bomba.decode().encode("utf-16"))):
    check(manda(b).status_code == 409, f"arquivo {nome}: recusado")
est._fechar()
fim()

"""WeebCentral, quadrinhos do computador e sites do navegador, no mesmo contrato das extensões. O site é de mentira; as pastas são de verdade, temporárias."""
import io
import json
import os
import subprocess
import threading
import time
import zipfile

from PIL import Image

from apoio import RAIZ, check, fim, foto
from estante3.leitura import catalogo as K, motor, proprias as F
from estante3.leitura.motor import Falha
from estante3.leitura.numeros import reconhecer
from estante3.leitura.repositorios import NaoDa


def cai(f, *a, **k):
    try:
        f(*a, **k)
    except Falha as e:
        return e.codigo


def png(cor):
    b = io.BytesIO()
    Image.new("RGB", (30, 40), cor).save(b, "PNG")
    return b.getvalue()


print("WeebCentral")
ID, CAP = "01J76XY7E9FNDZ1DBBM6PBJPFK", "01MA3RT1N7VXX75SFVJJNGQJ5W"
BUSCA = f'''<article><a href="https://weebcentral.com/series/{ID}/Torre"><picture><img src="https://img/x.jpg?a=1&amp;b=2" alt="Torre &amp; Papel cover"></picture></a><a href="https://weebcentral.com/series/{ID}/Torre">Torre</a></article>'''
OBRA = '''<h1 class="x">Torre &amp; Papel</h1><ul><li> <strong>Author(s): </strong> <span><a href="/a">ALGUÉM</a></span> </li><li><strong>Tags(s): </strong><span><a href="/t">Action</a>,</span> <span><a href="/t">Drama</a></span></li>
<li><strong>Status: </strong> <a href="/s">Ongoing</a> </li></ul><ul><li><strong>Associated Name(s)</strong><ul class="l"><li>종이탑</li><li>Paper Tower</li></ul></li><li><strong>Description</strong> <p class="w">Um garoto<br>sobe.</p></li></ul>'''
CAPS = f'''<a href="/chapters/{CAP}" class="h"><span class="me-2"></span><span class="grow"><span class="">Chapter 12.5</span></span><time datetime="2026-12-18T05:08:16.167Z">x</time></a><a href="https://weebcentral.com/chapters/{CAP[:-1]}X"><span class="">S2 Episode 3</span></a>'''
IMGS = '<img src="https://fora/anuncio.png"><section id="chapter-images"><img alt="1" src="https://img/1.png"><img src="https://weebcentral.com/static/x.png"><img src="https://img/2.png"></section>'
pedidos, site = [], {"erro": None}


def baixar(url, prazo, cab=None):
    pedidos.append((time.monotonic(), url))
    if site["erro"]:
        e = NaoDa("x")
        if site["erro"] != "rede":
            e.codigo = site["erro"]
        raise e
    if url.startswith("https://img/"):
        return png("red")
    return (site.get("pagina") or (BUSCA if "/search/" in url else CAPS if "full-chapter" in url else IMGS if "/images" in url else OBRA)).encode()


F.baixar = baixar
w = F.WeebCentral(.2, .02)
r = w.pedir("buscar", {"texto": "torre: papel!"})
check(r == {"obras": [{"url": ID, "titulo": "Torre & Papel", "capa": "https://img/x.jpg?a=1&b=2", "memo": None}], "mais": False} and "text=torre++papel" in pedidos[-1][1], "procura")
r = w.pedir("obra", {"obra": {"url": ID}})
check((r["obra"]["titulo"], r["obra"]["autor"], r["obra"]["generos"], r["obra"]["situacao"], r["obra"]["outros_nomes"]) == ("Torre & Papel", "ALGUÉM", ["Action", "Drama"], "Em andamento", ["종이탑", "Paper Tower"]), "os dados da obra")
check([(x["url"], reconhecer(x["nome"])[2], bool(x["data"])) for x in r["capitulos"]] == [(CAP, 12.5, True), (CAP[:-1] + "X", 3, False)] and r["endereco"] == f"https://weebcentral.com/series/{ID}", "e os capítulos")
check([x["imagem"] for x in w.pedir("paginas", {"capitulo": {"url": CAP}})] == ["https://img/1.png", "https://img/2.png"] and w.imagem("", "https://img/1.png", 5)[:4] == b"\x89PNG", "as páginas, sem o que é do site")
no_site = [t for t, u in pedidos if "weebcentral" in u]
check(all(b - a >= .19 for a, b in zip(no_site, no_site[1:])) and F.WeebCentral()._site.pausa == 2, "um pedido de cada vez, com a pausa; de verdade, 2 segundos")
check(w.pedir("populares", {})["obras"] and "sort=Popularity" in pedidos[-1][1], "sem texto, as mais lidas")
q = len(pedidos)
check([cai(w.pedir, "obra", {"obra": {"url": x}}) for x in ("../../x", "https://outro/", "")] == ["site"] * 3 and cai(w.imagem, "", "http://img/1.png", 5) == "site" and len(pedidos) == q, "endereço estranho nem sai daqui")
for cod, diz in ((403, "verificacao"), (429, "limite"), (500, "http"), ("rede", "rede")):
    site["erro"] = cod
    check(cai(w.pedir, "buscar", {"texto": "x"}) == diz, f"erro {cod}: {diz}")
site.update(erro=None, pagina='<form class="challenge-form">')
check(cai(w.pedir, "buscar", {"texto": "x"}) == "verificacao", "pediu verificação: para e avisa")
site["pagina"] = None
lento, para = F.WeebCentral(3), threading.Event()
lento.pedir("buscar", {"texto": "x"})
threading.Timer(.15, para.set).start()
t = time.time()
check(cai(lento.pedir, "buscar", {"texto": "y"}, 20, para) == "cancelado" and time.time() - t < 1 and cai(lento.pedir, "buscar", {"texto": "y"}, .2) == "prazo", "quem desiste ou passa do prazo sai da fila na hora")

print("Quadrinhos do computador")
H = RAIZ / "hq"
(H / "Solo [Scan] Forte" / "Cap 10").mkdir(parents=True)
(H / "vazia").mkdir()
S = H / "Solo [Scan] Forte"
(S / "Cap 10" / "2.png").write_bytes(png("blue"))
(S / "Cap 10" / "10.png").write_bytes(png("red"))
(S / "Cap 10" / "leia.txt").write_text("x")
with zipfile.ZipFile(S / "Cap 2.cbz", "w") as z:
    for n in ("p10.png", "p2.png", "__MACOSX/p1.png", "x.txt"):
        z.writestr(n, png("green") if n == "p2.png" else b"x")
(S / "Cap 3.cbr").write_bytes((S / "Cap 2.cbz").read_bytes())
(S / "Cap 4.pdf").write_bytes(b"%PDF")
(S / "Cap 5.cbz").write_bytes(b"estragado")
(S / "Cap 6.cbr").write_bytes(b"Rar!nada")
(H / "Avulso_01.cbz").write_bytes((S / "Cap 2.cbz").read_bytes())
(RAIZ / "segredo").mkdir()
(RAIZ / "segredo" / "1.png").write_bytes(png("black"))
subprocess.run(["cmd", "/c", "mklink", "/J", str(S / "atalho"), str(RAIZ / "segredo")], capture_output=True)
pastas = [str(H)]
p, antes = F.Pc(lambda: pastas, RAIZ / "cache"), foto(H)
r = p.pedir("buscar", {})
check([o["titulo"] for o in r["obras"]] == ["Avulso 01", "Solo Forte"] and [o["titulo"] for o in p.pedir("buscar", {"texto": "forte solo"})["obras"]] == ["Solo Forte"], "as obras das pastas, com o nome limpo")
solo = r["obras"][1]
r = p.pedir("obra", {"obra": solo})
nomes = [x["nome"] for x in r["capitulos"]]
check(nomes == ["Cap 2", "Cap 3", "Cap 4", "Cap 5", "Cap 6", "Cap 10"] and reconhecer("Cap 10")[2] == 10, f"os capítulos na ordem, arquivos e pastas {nomes}")
cap = {x["nome"]: x for x in r["capitulos"]}
pag = lambda n: p.pedir("paginas", {"capitulo": cap[n]})
check([json.loads(x["imagem"])[2] for x in pag("Cap 2")] == ["p2.png", "p10.png"] == [json.loads(x["imagem"])[2] for x in pag("Cap 3")] and [json.loads(x["imagem"])[2] for x in pag("Cap 10")] == ["2.png", "10.png"], "as páginas na ordem, também num .cbr que é um zip")
check(p.imagem("", pag("Cap 2")[0]["imagem"], 5) == png("green") and p.imagem("", pag("Cap 10")[0]["imagem"], 5) == png("blue") and p.imagem("", solo["capa"], 5) == png("green"), "abre a página certa; a capa é a primeira")
F.A.sete_zip = lambda: None
check([cai(pag, n) for n in ("Cap 4", "Cap 5", "Cap 6")] == ["arquivo", "sete_zip", "sete_zip"] and "7-Zip" in motor.FRASES["sete_zip"], "arquivo estragado: diz o motivo")
fora = [json.dumps([str(RAIZ), "segredo", "1.png"]), json.dumps([str(S), "../../segredo", "1.png"]), json.dumps([str(S), "Cap 10", "../../../segredo/1.png"]), json.dumps([str(H), "..", None]), "lixo", json.dumps([1, 2, 3])]
check(all(cai(p.imagem, "", x, 5) in ("lugar", "arquivo") for x in fora), "nada fora das pastas escolhidas abre")
check((S / "atalho" / "1.png").exists() and "atalho" not in cap and cai(p.pedir, "paginas", {"capitulo": {"url": "atalho", "memo": {"pasta": str(S)}}}) == "lugar", "nem por um atalho de dentro delas")
check(cai(p.pedir, "obra", {"obra": {"url": str(RAIZ / "segredo")}}) == "lugar", "nem a obra")
check(foto(H) == antes, "e nenhum arquivo mudou")
S.rename(H / "Outro nome")
r = p.pedir("obra", {"obra": solo})
check(r["obra"]["url"] == str(H / "Outro nome") and [x["url"] for x in r["capitulos"]] == [cap[n]["url"] for n in nomes], "a pasta trocou de nome: a Estante acha, e os capítulos são os mesmos")
pastas[:] = [str(RAIZ / "nao-existe")]
check(cai(p.pedir, "obra", {"obra": solo}) == "lugar" == cai(p.pedir, "buscar", {}), "disco desligado: avisa, em vez de dizer que está vazia")

print("Sites do navegador")
n = F.Navegador({"chave": "x", "nome": "Site X", "dominio": "x.org", "modelo_serie": "/t/{slug}", "modelo_capitulo": "/t/{slug}/{n}"})
onde = lambda **d: n.pedir("endereco", d)
check(onde(obra={"url": "torre"}) == "https://x.org/t/torre" and onde(obra={"url": "torre"}, capitulo={"numero": 75.5, "memo": {}}) == "https://x.org/t/torre/75.5" and onde(obra={"url": ""}, capitulo={"numero": 1, "memo": {"caminho": "/a/73?x=1"}}) == "https://x.org/a/73?x=1", "o endereço da obra e do capítulo")
check([cai(onde, obra={"url": ""}), cai(onde, obra={"url": "a"}, capitulo={"numero": 1, "memo": {"caminho": "//outro.org/x"}}), cai(F.Navegador({"chave": "x"}).pedir, "endereco", {"obra": {"url": "a"}})] == ["site"] * 3, "sem endereço, ou com um que leva para outro lugar: não abre")
check(cai(n.pedir, "buscar", {"texto": "x"}) == "incompativel" == cai(p.pedir, "endereco", {}), "o que a fonte não sabe fazer, ela não faz")

print("MangaUpdates")
reg = {"series_id": 99, "title": "Torre &amp; Papel", "type": "Manhwa", "year": "2019-2021", "image": {"url": {"original": "https://cdn.mangaupdates.com/image/i1.jpg", "thumb": "x"}}, "bayesian_rating": 7.9, "url": "https://www.mangaupdates.com/series/a/b",
       "description": "Um garoto **sobe**.<br>Veja [aqui](https://x).\n\n**Official Translations:**  \nEnglish", "associated": [{"title": "Paper Tower"}], "genres": [{"genre": "Action"}], "authors": [{"name": "ALGUÉM", "type": "Author"}, {"name": "OUTRO", "type": "Artist"}],
       "status": "80 Chapters (Ongoing)", "completed": False, "latest_chapter": 80, "rating_votes": 12}
mu = []


def baixar_mu(url, corpo=None, prazo=20):
    mu.append((url, corpo))
    return png("red") if url.startswith(K.CAPAS) else json.dumps({"results": [{"record": reg}], "total_hits": 60} if corpo else reg).encode()


K.baixar = baixar_mu
k = K.Catalogo(.05)
r = k.buscar("torre")
check(r == {"obras": [{"mu_id": 99, "titulo": "Torre & Papel", "tipo": "Manhwa", "ano": 2019, "capa": "image/i1.jpg", "nota": 7.9}], "mais": True} and mu[0][1] == {"search": "torre", "page": 1, "perpage": 25}, "procura")
o = k.obra(99)
check((o["descricao"], o["autor"], o["artista"], o["situacao"], o["ultimo"], o["outros_nomes"], o["generos"]) == ("Um garoto sobe.\nVeja aqui.", "ALGUÉM", "OUTRO", "Em andamento", 80, ["Paper Tower"], ["Action"]), f"os dados da obra, só com a história {o['descricao']!r}")
q = len(mu)
k.obra(99), k.buscar("torre")
check(len(mu) == q, "não pergunta duas vezes a mesma coisa")
check(k.capa("image/i1.jpg")[1] == "image/png" and [cai(k.capa, x) for x in ("../x", "https://outro/x.jpg", "", "image/../x")] == ["site"] * 4, "a capa, só do endereço dele")
fim()

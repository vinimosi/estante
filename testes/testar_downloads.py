"""A fila de downloads: só fica completo o que abriu inteiro, nada se repete, e disco cheio ou arquivo mexido nunca passa por certo."""
from apoio_baixar import *  # noqa: F403

print("Cenário 7: só é completo o que abriu inteiro")
app, est, d, F, tem = nova("sete", {"um": ["c5", "c5 corrompida", "c5 html", "c5 falta", "c5 vence", "c5 pago", "c5 corrompida sempre", "c4"]})
usar(app)



s, caps = tem["um"]
d.ligar()
d.pausar()
r = ped("POST", "/pedir", {"serie": s, "caps": caps + caps[:3]})[1]
r2 = ped("POST", "/pedir", {"serie": s, "caps": caps[:3]})[1]
d.continuar()
check(r == {"entraram": 7, "ja": 0, "trancados": 1, "sem_fonte": 0} and r2["ja"] == 3 and not r2["entraram"], "o trancado fica de fora, e pedir duas vezes não repete")
check(calmo(est, d), "a fila termina")
l = {b["cap"]: b for b in linhas(est)}
prontos = [l[caps[i]] for i in (0, 1, 2, 3, 4, 7)]
check(all(b["situacao"] == "completo" and D.paginas_do_cbz(d.caminho(b)) and len(D.paginas_do_cbz(d.caminho(b))) == b["paginas"] for b in prontos), "página estragada, HTML no lugar, falta e endereço vencido são pedidos de novo e o capítulo sai inteiro")
b = l[caps[6]]
check(b["situacao"] == "erro" and "não veio inteira" in b["erro"] and b["prontas"] == 4 and b["arquivo"] is None, "a que vem estragada sempre: fica com erro, 4 de 5 e o motivo")
check(len(list((d.pasta() / D.BAIXADOS).rglob("*.cbz"))) == 6 and not list(d.pasta().rglob("*.parte")), "nenhum arquivo a mais")
with zipfile.ZipFile(d.caminho(prontos[0])) as z:
    import xml.etree.ElementTree as ET
    x = {e.tag: e.text for e in ET.fromstring(z.read("ComicInfo.xml"))}
    check(x["Series"] == "Obra: um?" and x["Number"] == "1" and x["Writer"] == "Alguém & Outro" and x["PageCount"] == "5" and x["Manga"] == "YesAndRightToLeft" and x["LanguageISO"] == "pt-BR", "o ComicInfo diz a obra, o número, a autoria e a direção")
    check(z.namelist()[1:] == ["0001.png", "0002.jpg", "0003.png", "0004.jpg", "0005.png"], "as páginas na ordem, com a extensão certa pelo conteúdo")
F["um"].muda, antes = True, len(pedidos("sete"))
ped("POST", "/continuar", {"ids": [b["id"]]})
check(calmo(est, d) and linhas(est, "WHERE id=?", b["id"])[0]["situacao"] == "completo" and pedidos("sete")[antes:] == ["pagina c5 corrompida sempre/3"], "tentar de novo pede só a página que faltava")
pg = ped("GET", "/api/serie/" + s)[1]
check(pg["baixados"][str(caps[0])]["situacao"] == "completo", "a página da obra mostra o que está baixado")

print("Cenário 8: 30 capítulos em 3 fontes, pedidos duas vezes")
app, est, d, F, tem = nova("oito", {f: [f"c4-{i}" for i in range(10)] for f in ("a", "b", "c")}, demora=.012)
juntas, para = [0], threading.Event()


def olhar():
    while not para.is_set():
        juntas[0] = max(juntas[0], sum(f.agora > 0 for f in F.values()))
        time.sleep(.001)


threading.Thread(target=olhar, daemon=True).start()
ts = [threading.Thread(target=lambda s=s, l=l: d.pedir(s, l)) for s, l in tem.values() for _ in range(2)]
[t.start() for t in ts]
[t.join() for t in ts]
d.ligar()
check(calmo(est, d) and len(linhas(est, "WHERE situacao='completo'")) == 30, "os 30 ficam completos")
para.set()
check(max(f.maximo for f in F.values()) == 2 and juntas[0] == 2, "no máximo 2 páginas por fonte e 2 fontes ao mesmo tempo")
check(len(list((d.pasta() / D.BAIXADOS).rglob("*.cbz"))) == 30 and max(Counter((RAIZ / "oito.txt").read_text("utf-8").splitlines()).values()) == 1, "nenhum arquivo nem pedido repetido")

print("Pausar, ordenar, cancelar e parar de insistir")
app, est, d, F, tem = nova("pausa", {"a": ["c20 trava7"] + [f"c3-{i}" for i in range(4)], "v": ["c2 verifica", "c2", "c2-1"], "q": [f"c4 falta sempre {i}" for i in range(5)]}, demora=.005)
usar(app)
s, caps = tem["a"]
d.pausar()
d.pedir(s, caps)
ditos, mandar = [], est.avisos.mandar
est.avisos.mandar = lambda tipo, **k: (ditos.append((tipo, k)), mandar(tipo, **k))[1]
ids = [b["id"] for b in linhas(est, "ORDER BY ordem")]
ped("POST", "/mover", {"id": ids[4], "para": "topo"})
ped("POST", "/mover", {"id": ids[1], "para": "baixo"})
check([b["id"] for b in linhas(est, "ORDER BY ordem")] == [ids[4], ids[0], ids[2], ids[1], ids[3]], "dá para mudar a ordem")
check(ped("POST", "/mover", {"id": ids[1], "para": "lado"})[0] == 409, "pedido estranho é recusado")
d.ligar()
time.sleep(.3)
check(not d.ativos and not d.trabalhando() and ped("GET", "")[1]["parados"], "tudo pausado: nada anda, e a Estante pode fechar")
ped("POST", "/continuar", {})
check(esperar(lambda: (linhas(est, "WHERE id=?", ids[0])[0]["prontas"]) == 6, 10) and d.trabalhando(), "continuar segue pela ordem nova")
conta6 = lambda: [k["prontas"] for tipo, k in list(ditos) if tipo == "baixando" and k.get("id") == ids[0]]
check(esperar(lambda: conta6()[-1:] == [6], 3) and conta6() == sorted(conta6()), f"o contador da tela chega à última página pronta, sem esperar a seguinte e sem voltar atrás {conta6()}")
ped("POST", "/pausar", {"ids": [ids[0]]})
check(linhas(est, "WHERE id=?", ids[0])[0]["situacao"] == "pausado", "pausar um capítulo")
F["a"].muda = True
d.fechar = lambda: None
check(ped("POST", "/cancelar", {"ids": [ids[3]]})[0] == 200 and not linhas(est, "WHERE id=?", ids[3]), "cancelar tira da fila")
sv, cv = tem["v"]
d.pedir(sv, cv)
check(esperar(lambda: [b["situacao"] for b in linhas(est, "WHERE cap IN (?,?,?) ORDER BY id", *cv)] == ["erro", "pausado", "pausado"], 10), "a fonte pediu verificação: tudo dela para")
check(all("verificação no navegador" in b["erro"] for b in linhas(est, "WHERE cap IN (?,?,?)", *cv)) and [x for x in pedidos("pausa") if x == "lista c2 verifica"] == ["lista c2 verifica"], "com o aviso, e sem insistir com o site")
sq, cq = tem["q"]
d.pedir(sq, cq)
check(esperar(lambda: Counter(b["situacao"] for b in linhas(est, "WHERE cap IN (SELECT id FROM caps WHERE serie=?)", sq)) == {"erro": 3, "pausado": 2}, 15), "três capítulos seguidos sem dar certo: a fila deixa a fonte em paz")

print("Cenário 17: o motor das extensões cai no meio")
rep = FF.Repositorio()
rep.pacotes = {"um.jar": FF.pacote("um")}
real = S.Fontes
S.Fontes = lambda p, av: real(p, av, lambda e: FF.Falso(RAIZ / "motor/extensoes/troca" / e[-60:]), (.05, .1, .15))
app, est, d, F, tem = nova("motor", {})
S.Fontes = real
usar(app)
ped("POST", "/api/fontes/repositorio", {"endereco": rep.url, "chave": FF.CHAVE})
check(ped("POST", "/api/fontes/extensao", {"endereco": rep.url, "pacote": "ext.de.um"})[0] == 200, "instala uma extensão")
fid = FF.fonte_id("um")
i = ped("POST", "/api/leitura/obras", {"fonte": fid, "obra": {"url": "/obra/1", "titulo": "Obra 1", "memo": {"n": 1}}, "nova": True})[1]["id"]
cs = [k["id"] for k in ped("GET", f"/api/serie/{i}")[1]["caps"]]
certo, caiu = est.fontes.imagem, []


def cai(*a, **k):
    if not caiu:
        caiu.append(1)
        for p in list(est.fontes.motores._ps.values()):
            p.matar()  # o processo morre de verdade, com o pedido por fazer
    return certo(*a, **k)


est.fontes.imagem = cai
d.ligar()
r = ped("POST", "/pedir", {"serie": i, "caps": cs})[1]
check(r["entraram"] == 2 and r["trancados"] == 1 and calmo(est, d) and [b["situacao"] for b in linhas(est)] == ["completo"] * 2 and caiu, "o motor volta e o capítulo sai inteiro")
est.fontes.motores.fechar()

print("Cenário 15: disco cheio, arquivo cortado, arquivo apagado e sobra")
app, est, d, F, tem = nova("disco", {"um": ["c4", "c4-1", "c4-2", "c4-3"]})
trocar = D.trocar
usar(app)
s, caps = tem["um"]
n = [0]


def cheio(de, para):
    n[0] += 1
    if n[0] > 2:
        raise OSError(errno.ENOSPC, "cheio")
    trocar(de, para)


D.trocar = cheio
d.ligar()
d.pedir(s, caps)
check(esperar(lambda: d.motivo and not d.ativos, 10) and "disco encheu" in ped("GET", "")[1]["motivo"], "disco cheio: a fila para e avisa")
check([b["situacao"] for b in linhas(est)] == ["fila"] * 4 and not list((d.pasta()).rglob("*.cbz")) and not d.trabalhando(), "nada vira completo, e os capítulos continuam na fila")
D.trocar, antes = trocar, len(pedidos("disco"))
ped("POST", "/continuar", {})
check(calmo(est, d) and len(linhas(est, "WHERE situacao='completo'")) == 4 and "lista c4" not in pedidos("disco")[antes:], "com espaço de novo, segue de onde parou")
livre, D.livre = D.livre, lambda p: 200 << 20
d.apagar([linhas(est)[3]["id"]])
d.pedir(s, [caps[3]])
check(esperar(lambda: d.motivo and "pouco espaço" in d.motivo, 5), "com menos de 500 MB livres, nem começa")
D.livre = livre
ped("POST", "/continuar", {})
calmo(est, d)
bs = linhas(est, "ORDER BY id")
p0, p1 = d.caminho(bs[0]), d.caminho(bs[1])
p0.write_bytes(p0.read_bytes()[:-300])
p1.unlink()
(p0.parent / "meu.cbz").write_bytes(b"de outra pessoa")
(d.pasta() / D.TEMP / "sobra").mkdir(parents=True)
(d.pasta() / D.TEMP / "sobra/0001.jpg").write_bytes(b"x")
arvore = lambda: sorted(str(x) for x in d.pasta().rglob("*"))
antes = arvore()
d.conferir()
r = ped("GET", "")[1]
check({x["id"]: x["problema"] for x in r["problemas"]} == {bs[0]["id"]: "estragado", bs[1]["id"]: "ausente"} and r["achados"]["quantos_soltos"] == 1 and r["achados"]["sobras"] == ["sobra"], "tudo aparece em Precisa de atenção")
check(arvore() == antes, "e nada foi apagado nem mudado")
t = d.caminho(bs[2])
bruto = bytearray(t.read_bytes())
bruto[bruto.find(b"\xff\xd8\xff") + 300] ^= 255
t.write_bytes(bruto)
d.conferir()
check(not linhas(est, "WHERE id=?", bs[2]["id"])[0]["problema"], "a olhada rápida não lê cada página")
ped("POST", "/conferir")
check(esperar(lambda: not d.tarefa, 10) and linhas(est, "WHERE id=?", bs[2]["id"])[0]["problema"] == "estragado", "a conferência pedida pela pessoa lê, e acha o byte trocado")
for b in bs[:3]:
    ped("POST", "/pedir", {"serie": s, "caps": [b["cap"]]})
check(calmo(est, d) and all(not b["problema"] and len(D.paginas_do_cbz(d.caminho(b))) == 4 for b in linhas(est)) and len(list(LIXO.iterdir())) == 3, "baixar de novo conserta; o estragado vai para a Lixeira")
ped("POST", "/sobras")
check(not (d.pasta() / D.TEMP / "sobra").exists() and (p0.parent / "meu.cbz").exists(), "as sobras vão quando a pessoa manda; o arquivo que não é da Estante fica")
with est.banco.gravar() as g:
    g.execute("UPDATE caps SET leitura='lido' WHERE id=?", (caps[0],))
check(ped("POST", "/apagar", {"serie": s, "lidos": True})[1]["foram"] == 1 and est.banco.ler().execute("SELECT leitura FROM caps WHERE id=?", (caps[0],)).fetchone()[0] == "lido", "apagar os lidos não desmarca o que foi lido")
check(ped("POST", "/mostrar", {"id": bs[1]["id"]})[0] == 200 and abriu[-1] == d.caminho(linhas(est, "WHERE id=?", bs[1]["id"])[0]), "mostrar o arquivo na pasta")

print("Mudar de pasta")
from estante3.jogos import servico as J
outra, casa = RAIZ / "outro lugar", d.pasta()
outra.mkdir()
for ruim_, diz in ((Path(RAIZ.anchor), "o disco inteiro"), (casa / D.BAIXADOS, "dentro da atual"), (velha, "da Estante 2")):
    J.escolher = lambda tipo, diz_="", r=ruim_: str(r)
    check(ped("POST", "/pasta")[0] == 409, f"não aceita uma pasta que é {diz}")
J.escolher = lambda tipo, diz="": str(outra)
ped("POST", "/pasta")
check(esperar(lambda: not d.tarefa and d.pasta() == outra, 15) and all(d.caminho(b).exists() for b in linhas(est)) and all((casa / D.BAIXADOS / b["arquivo"]).exists() for b in linhas(est)), "copia, confere e só então troca; os antigos ficam")
ped("POST", "/pasta/antiga")
check(esperar(lambda: not d.tarefa and not ped("GET", "")[1]["antiga"], 10) and not any((casa / D.BAIXADOS / b["arquivo"]).exists() for b in linhas(est)) and all(d.caminho(b).exists() for b in linhas(est)), "a pasta antiga só vai para a Lixeira quando a pessoa manda")
os.rename(outra, RAIZ / "sumiu")
d.conferir()
check(ped("GET", "")[1]["achados"]["fora"] and not linhas(est, "WHERE problema IS NOT NULL"), "pasta fora do lugar: um aviso só, e nenhum capítulo é dado como perdido")
d.pedir(s, [caps[0]])
check(esperar(lambda: d.motivo and "não está no lugar" in d.motivo, 5) and not outra.exists(), "e a fila espera, sem criar uma pasta vazia no lugar dela")
os.rename(RAIZ / "sumiu", outra)
fim()

"""Fontes de leitura: repositório, instalação, busca, obra, página, quedas do motor e o endereço local. Motor e repositório de mentira."""
import json
import socket
import threading
import time

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

import apoio
from apoio import RAIZ, check, esperar, fim, foto, montar_antiga
import fonte_falsa as FF
from estante3.leitura import motor as M, repositorios as R, servico as S
from estante3.nucleo import conversao
from estante3.servidor import criar

velha, nova = montar_antiga(), RAIZ / "nova"
rep = FF.Repositorio()
rep.pacotes = {"um-1.jar": FF.pacote("um"), "dois-1.jar": FF.pacote("dois"), "adulta.jar": FF.pacote("adulta", aviso=3), "antiga.jar": FF.pacote("antiga", lib="1.4"),
               "falsa.jar": FF.pacote("falsa", chave=FF.OUTRA), "mente.jar": FF.pacote("outra", diz="ext.de.mente"), "quebrada.jar": FF.pacote("quebrada", quebra=True)}
F1, F2 = FF.fonte_id("um"), FF.fonte_id("dois")


def recusa(f, *a, **k):
    try:
        f(*a, **k)
    except (R.NaoDa, M.Falha) as e:
        return str(e) + " " + getattr(e, "detalhe", "")
    return None


print("Endereços e índices")
check("https" in recusa(R.buscar, "http://exemplo.com/i.json", 10), "na internet, só com https")
check("rede da sua casa" in recusa(R.buscar, f"https://127.0.0.1:{rep.srv.server_port}/index.json", 10), "um repositório neste computador ou na rede da casa é recusado")
for u in ("file:///c:/x", "https://a:b@c/x", "ftp://a/b", "", "https://[::1", "https://a:99999/"):
    check(recusa(R.buscar, u, 10), f"endereço ruim recusado: {u or 'vazio'}")
R.SO_INTERNET = False
check("vezes demais" in recusa(R.buscar, rep.url.replace("index.json", "volta"), 10), "não segue redirecionamento sem fim")
check("grande demais" in recusa(R.buscar, rep.url, 100), "arquivo maior que o limite é recusado")
for b in (b"", b"<html>", b"{}", b"[1", b'{"extensionList": {"extensions": 5}}', b"\x1f\x8bxx", b"\xaa\x06\xff\xff\xff\xff"):
    check(recusa(R.ler_indice, b, "https://x/i"), f"índice estragado explicado: {b[:14]}")
pb = lambda c, v: bytes([*((lambda k: [k] if k < 128 else [k & 127 | 128, k >> 7])(c << 3 | 2)), len(v)]) + v
ext = pb(1, b"Nome") + pb(2, b"ext.de.x") + pb(3, bytes([0xaa, 0x1f, 8]) + b"a/x.jar\0"[:8].replace(b"\0", b"r")) + pb(4, b"1.6") + b"\x28\x07" + pb(6, b"1.6.7") + b"\x38\x02" + pb(8, b"\x08\x05" + pb(2, b"Site") + pb(3, b"pt-BR"))
i = R.ler_indice(pb(1, b"Loja") + pb(3, FF.CHAVE.encode()) + bytes([0xaa, 6, len(pb(1, ext)) & 127 | 128, len(pb(1, ext)) >> 7] if len(pb(1, ext)) > 127 else [0xaa, 6, len(pb(1, ext))]) + pb(1, ext), "https://x/repo/index.pb")
x = i["extensoes"][0]
check((x["pacote"], x["codigo"], x["conteudo"], x["fontes"][0]["nome"]) == ("ext.de.x", 7, "misto", "Site") and x["jar"].startswith("https://x/repo/a/x.jar"), "lê o índice novo, em protobuf")
i = R.ler_indice(json.dumps([{"name": "Tachiyomi: Velha", "pkg": "a.b", "code": 1, "version": "1.4.1", "nsfw": 1, "sources": []}, {"name": "sem pacote"}, 5]).encode(), "https://x/index.min.json")
check(len(i["extensoes"]) == 1 and i["ilegiveis"] == 1 and "chave" in i["extensoes"][0]["impede"], "índice antigo: lê, conta o que não entendeu e não deixa instalar sem chave")

print("Motor e instalação")
ligados = []


def abrir(escopo):
    p = FF.Falso(RAIZ / "nova" / "extensoes" / "troca" / escopo[-60:])
    ligados.append((escopo, p))
    return p


conversao.trazer(velha, nova, lambda *a: None, lambda: None)
S.pasta_motor = lambda: None
antes = foto(nova)
app = criar(nova, velha)
app.estante.fontes = None
fontes = S.Fontes(nova, app.estante.avisos, abrir, (.05, .1, .15))
app2 = criar(nova, velha)
AQUI = "http://127.0.0.1:8766"
check(app2.test_client().get("/api/fontes", base_url=AQUI).get_json()["motor"] == "ausente", "sem o motor instalado, a Estante diz isso e segue funcionando")
real = S.Fontes
S.Fontes = lambda *a: fontes
app = criar(nova, velha)
S.Fontes = real
c = app.test_client()
H = {"X-Estante": "1"}
ped = lambda m, u, b=None: (lambda r: (r.status_code, r.get_json(silent=True)))(c.open("/api/fontes" + u, method=m.upper(), base_url=AQUI, headers=H, **({"json": b} if b is not None else {})))
check(not (nova / "extensoes").exists() and {k: v for k, v in foto(nova).items() if not k.startswith("estante.db-")} == antes, "abrir a Estante não cria nada na pasta das extensões nem muda os dados")
check(c.post("/api/fontes/repositorio/olhar", base_url=AQUI, json={"endereco": rep.url}).status_code == 403, "um pedido de fora da janela é recusado")
s, o = ped("post", "/repositorio/olhar", {"endereco": rep.url})
check(s == 200 and o["total"] == 7 and o["servem"] == 6 and o["adultas"] == 1 and o["chave"] == FF.CHAVE and not ped("get", "")[1]["repositorios"], "olhar mostra o que há e não guarda nada")
s, b = ped("post", "/repositorio", {"endereco": rep.url, "chave": FF.OUTRA})
check(s == 409 and "mudou de chave" in b["erro"], "só entra com a chave que a pessoa viu")
check(ped("post", "/repositorio", {"endereco": rep.url, "chave": o["chave"]})[0] == 200 and len(ped("get", "")[1]["repositorios"]) == 1, "adicionar o repositório")
q = f"/disponiveis?endereco={rep.url}"
check([x["nome"] for x in ped("get", q + "&texto=UM")[1]["lista"]] == ["Fonte um"] and ped("get", q)[1]["total"] == 6 and ped("get", q + "&adultas=1")[1]["total"] == 7, "procurar pelo nome; as só para adultos aparecem quando a pessoa pede")
ins = lambda n: ped("post", "/extensao", {"endereco": rep.url, "pacote": f"ext.de.{n}"})
check(ins("um")[0] == 200 and all(e.startswith("prova-") for e, _ in ligados) and esperar(lambda: ligados[-1][1].p.poll() is not None), "instalar: confere e experimenta num motor à parte, que fecha em seguida")
for n, m in (("falsa", "assinatura"), ("mente", "não é o que o repositório prometeu"), ("quebrada", "não tem"), ("antiga", "1.4"), ("nada", "não está")):
    s, b = ins(n)
    check(s == 409 and m in b["erro"], f"recusada com o motivo: {n} ({b['erro']})")
check(len(list((nova / "extensoes/pacotes").iterdir())) == 1 and len(ped("get", "")[1]["extensoes"]) == 1, "uma instalação recusada não deixa nada")
check(ins("dois")[0] == 200, "segunda extensão")

print("Buscar, abrir e ver")
bus = lambda f, t="", p=1: ped("post", f"/{f}/buscar", {"texto": t, "pagina": p})
s, b = bus(F1, "torre")
check(s == 200 and len(b["obras"]) == 3 and "<img" not in json.dumps(b), "busca, sem as marcas de página que a fonte mandou")
s, ob = ped("post", f"/{F1}/obra", {"obra": b["obras"][1]})
check(ob["obra"]["titulo"] == "Obra 1" and "mal()" not in ob["obra"]["descricao"] and ob["capitulos"][0]["trancado"] is True, "abre a obra, com os dados que a fonte pediu de volta")
s, pg = ped("post", f"/{F1}/paginas", {"capitulo": ob["capitulos"][1]})
r = c.get(f"/api/fontes/{F1}/imagem?url=/p/1", base_url=AQUI)
check(len(pg) == 2 and r.mimetype == "image/png" and r.data == FF.PNG, "mostra uma página, com o tipo tirado do conteúdo e não do que a fonte disse")
check(c.get(f"/api/fontes/{F1}/imagem?url=html", base_url=AQUI).status_code == 502, "o que não é imagem não chega à tela")
isca = RAIZ / "isca.png"
isca.write_bytes(FF.PNG)
check(c.get(f"/api/fontes/{F1}/imagem?url=atalho {isca}", base_url=AQUI).status_code == 502 and isca.exists(), "um atalho para outro arquivo do computador é recusado")
check(not list((nova / "extensoes/troca/comum").glob("*")), "a pasta de troca fica vazia")
check(bus("12345")[0] == 502, "fonte que não existe")

print("Quedas")
quem = lambda f=F1: bus(f)[1]["obras"][0]["titulo"].split()[-1]
um = quem()
check(quem(F2) == um, "extensões comuns dividem o mesmo motor")
resp = {}
t = threading.Thread(target=lambda: resp.update(lento=bus(F2, "lento")))
t.start()
time.sleep(.3)
s, b = bus(F1, "morre")
t.join()
check(s == 502 and b["codigo"] == "motor" and resp["lento"][1]["codigo"] == "motor", "o motor morreu: os pedidos em andamento terminam com explicação")
dois = quem()
check(dois != um and bus(F1, "torre")[0] == 200, "e volta sozinho no pedido seguinte")
check(ped("get", "")[1]["extensoes"][0]["falhas"] == {}, "a falha sai do diagnóstico quando a fonte volta a responder")
bus(F1, "verifica")
f = ped("get", "")[1]["extensoes"][0]["falhas"][F1]
check(f["codigo"] == "verificacao" and "verificação no navegador" in f["frase"], "pedido de verificação: a Estante para, avisa e guarda no diagnóstico")
check("“Preencha o endereço”" in bus(F1, "falta")[1]["erro"], "quando a extensão explica o que falta, a explicação aparece")
check(bus(F1, "lixo")[1]["codigo"] == "motor" and quem() != dois, "resposta que não dá para entender: fecha o motor e abre outro")
check(bus(F1, "enorme")[1]["codigo"] == "motor", "resposta grande demais também")
s, b = bus(F1, "torre")
check(s == 502 and ped("get", "")[1]["motor"] == "parado", "três quedas seguidas: fica desligado e diz isso")
ped("post", "/motor/tentar")
check(bus(F1, "torre")[0] == 200, "até a pessoa ligar de novo")
t = threading.Thread(target=lambda: resp.update(lento=bus(F1, "lento")))
t.start()
time.sleep(.3)
ini = time.time()
s, b = bus(F1, "nova busca")
t.join()
check(s == 200 and resp["lento"][1]["codigo"] == "cancelado" and time.time() - ini < 3, "uma busca nova abandona a anterior")
antes = quem()
check(recusa(fontes.pedir, F1, "buscar", {"texto": "trava"}, .2) and quem() != antes, "motor travado: passa do prazo, é fechado e volta")
fontes.motores.tentar_de_novo()

print("Senha e endereço da casa")
casa = FF.Repositorio()
casa.pacotes = {"x": FF.pacote("x")}
onde = f"127.0.0.1:{casa.srv.server_port}"
s, b = bus(F1, "tunel " + onde)
check(s == 502 and not casa.pedidos, "sem a pessoa digitar o endereço, a extensão não chega a ele")
check(ped("put", f"/{F1}/campos", {"chave": "endereco", "valor": f"http://{onde}/"})[0] == 200, "a pessoa digita o endereço do servidor dela")
check([e for e, x in ligados if x.p.poll() is None] == ["ext.de.um"], "que passa a rodar num motor só dela, sem deixar o outro aberto à toa")
check(bus(F1, "tunel " + onde)[0] == 200 and casa.pedidos == ["/index.json"], "e a extensão alcança esse endereço")
for o in (f"127.0.0.1:{rep.srv.server_port}", "127.0.0.1:8765", "127.0.0.1:8766", "192.168.0.1:80"):
    check(bus(F1, "tunel " + o)[0] == 502, f"mas nenhum outro: {o}")
check(bus(F2, "tunel " + onde)[0] == 502 and quem(F1) != quem(F2), "as outras extensões continuam sem alcançar, em outro motor")
for v in ("http://127.0.0.1:8765", "http://localhost:8766/x"):
    check(not M.enderecos([R.endereco_local(v)]), f"o endereço da própria Estante não é liberado nem digitado: {v}")
protegido, socket.getaddrinfo = socket.getaddrinfo, apoio._real  # um número não precisa de internet para virar endereço
fora_da_casa = R.endereco_local("https://8.8.8.8/x")
socket.getaddrinfo = protegido
check(fora_da_casa is None and R.endereco_local("texto") is None, "um endereço da internet não precisa de permissão especial")
check(ped("put", f"/{F1}/campos", {"chave": "senha", "valor": "segredo-de-teste"})[0] == 200, "guardar uma senha")
s, b = ped("get", f"/{F1}/campos")
check(b[1]["preenchido"] is True and "segredo-de-teste" not in json.dumps(b), "a senha não volta para a tela")
check(not [p for p in nova.rglob("*") if p.is_file() and b"segredo-de-teste" in p.read_bytes()], "nem fica escrita em arquivo nenhum")
fontes.motores.fechar()
check(ped("get", f"/{F1}/campos")[1][1]["preenchido"] is True, "e continua valendo quando o motor abre de novo")
de_novo = S.Fontes(nova, app.estante.avisos, abrir)
check(de_novo.rep.extensao("ext.de.um")["preferencias"][f"source_{F1}"]["senha"] == "segredo-de-teste", "e quando a Estante abre de novo")

print("Atualizar, voltar e tirar")
del rep.pacotes["um-1.jar"]
rep.pacotes["um-2.jar"] = FF.pacote("um", 2)
ped("post", "/repositorio/reler", {"endereco": rep.url})
eu = lambda: next((e for e in ped("get", "")[1]["extensoes"] if e["pacote"] == "ext.de.um"), None)
check(eu()["nova"] == "1.6.2" and ins("um")[0] == 200 and eu()["versao"] == "1.6.2" and eu()["volta"] == "1.6.1" and eu()["locais"] == [onde], "atualizar guarda a versão anterior e os ajustes")
rep.pacotes["um-3.jar"] = FF.pacote("um", 3, quebra=True)
del rep.pacotes["um-2.jar"]
ped("post", "/repositorio/reler", {"endereco": rep.url})
check(ins("um")[0] == 409 and eu()["versao"] == "1.6.2" and bus(F1)[0] == 200, "atualização que não abre: a versão que funcionava continua")
check(ped("post", "/extensao/voltar", {"pacote": "ext.de.um"})[0] == 200 and eu()["versao"] == "1.6.1" and bus(F1)[0] == 200, "voltar para a anterior")
rep.chave = FF.OUTRA
s, b = ped("post", "/repositorio/reler", {"endereco": rep.url})
check(s == 409 and "mudou de chave" in b["erro"], "repositório que troca de chave não atualiza nada")
rep.chave = FF.CHAVE
check(ped("delete", "/repositorio", {"endereco": rep.url})[0] == 200 and bus(F1)[0] == 200, "tirar o repositório deixa as extensões funcionando")
check(ped("delete", "/extensao", {"pacote": "ext.de.um"})[0] == 200 and eu() is None and bus(F1)[0] == 502, "tirar a extensão")
ped("delete", "/extensao", {"pacote": "ext.de.dois"})
fontes.motores.fechar()
check(esperar(lambda: all(p.p.poll() is not None for _, p in ligados), 5), "nenhum motor fica aberto")

print("Na tela")
rep.pacotes = {"um-1.jar": FF.pacote("um"), "adulta.jar": FF.pacote("adulta", aviso=3), "falsa.jar": FF.pacote("falsa", chave=FF.OUTRA)}
srv = make_server("127.0.0.1", 0, app, threaded=True)
srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_port}/"
FOTOS = RAIZ.parent / "telas"
FOTOS.mkdir(exist_ok=True)
with sync_playwright() as p:
    nav = p.chromium.launch()
    pg = nav.new_context(viewport={"width": 1320, "height": 860}, color_scheme="light").new_page()
    pg.set_default_timeout(9000)
    erros, fora = [], []
    pg.on("pageerror", lambda e: erros.append(str(e)))
    pg.on("console", lambda m: m.type == "error" and "409" not in m.text and "502" not in m.text and erros.append(m.text))
    pg.on("request", lambda r: r.url.startswith((URL, "data:")) or fora.append(r.url))
    def ate(js):
        """Espera sem "eval", que a proteção da página não deixa."""
        check(esperar(lambda: pg.wait_for_timeout(40) or pg.evaluate(js), 9), f"a tela mostra: {js[:60]}")
    tela = lambda n: pg.screenshot(path=str(FOTOS / f"fontes-{n}.png"))
    pg.goto(URL + "#/leitura")
    pg.click("main >> text=Fontes")
    pg.wait_for_selector("h1:text-is('Fontes')")
    check("A Estante não traz nenhum" in pg.inner_text("main").replace("a Estante", "A Estante") and not pg.locator("[data-f-reler], [data-f-tirar]").count(), "começa sem repositório nenhum")
    pg.fill("#f-end", rep.url.replace("index", "nada"))
    pg.press("#f-end", "Enter")
    pg.wait_for_selector(".erro:has-text('404')")
    pg.fill("#f-end", rep.url)
    pg.click("text=Ver o que tem")
    pg.wait_for_selector(".f-visto h3:text-is('Repositório <b>de teste</b>')")
    tela("1-olhar")
    pg.click("text=Adicionar este repositório")
    pg.click("text=Ver extensões")
    pg.wait_for_selector("li:has-text('Fonte um')")
    check(not pg.locator("li:has-text('Fonte adulta')").count(), "extensões só para adultos ficam fora da lista até a pessoa pedir")
    pg.check("[data-v=adultas]")
    pg.wait_for_selector("li:has-text('Fonte adulta')")
    tela("2-repositorio")
    pg.click("li:has-text('Fonte falsa') >> text=Instalar")
    pg.wait_for_selector(".recado:has-text('assinatura')")
    pg.click("li:has-text('Fonte um') >> text=Instalar")
    pg.wait_for_selector("li:has-text('Fonte um'):has-text('Instalada')")
    pg.click("main >> text=Fontes")
    pg.click("li >> a:text-is('Fonte um')")
    pg.wait_for_selector(".item:has-text('Mais lida 2')")
    antes = len(ligados)
    pg.fill("#f-q", "torre de papel")
    app.estante.avisos.mandar("mudou")  # a tela se atualiza enquanto a pessoa escreve
    pg.wait_for_timeout(500)
    check(pg.input_value("#f-q") == "torre de papel", "uma atualização da tela não apaga o que está sendo escrito")
    pg.press("#f-q", "Enter")
    pg.wait_for_selector(".item:has-text('torre de papel 1')")
    ate("[...document.querySelectorAll('.item img')].every(i => i.naturalWidth)")
    tela("3-busca")
    pg.click("text=Próxima página")
    pg.wait_for_selector("text=Página anterior")
    pg.click(".item >> nth=1")
    pg.wait_for_selector("h1:text-is('Obra 1')")
    check(pg.locator(".f-caps a").count() == 2 and "trancado" in pg.inner_text(".f-caps"), "a obra, com os capítulos; o trancado não abre")
    tela("4-obra")
    pg.click(".f-caps a >> nth=0")
    pg.wait_for_selector("text=Página 1 de 2")
    ate("document.querySelector('.f-pagina').naturalWidth > 0")
    tela("5-pagina")
    pg.reload()
    ate("document.querySelector('.f-pagina')?.naturalWidth > 0")
    check(True, "a página abre, e continua aberta se a janela recarregar")
    pg.click("text=Voltar para a obra")
    pg.click("text=Voltar para a fonte")
    pg.fill("#f-q", "morre")
    pg.press("#f-q", "Enter")
    pg.wait_for_selector(".erro:has-text('parou no meio')")
    pg.fill("#f-q", "torre")
    pg.press("#f-q", "Enter")
    pg.wait_for_selector(".item:has-text('torre 1')")
    check(True, "o motor cai, a tela explica e a busca seguinte funciona")
    pg.click("text=Ajustes desta fonte")
    pg.fill("[data-tipo=senha]", "outro-segredo")
    pg.check("[data-tipo=sim]")
    tela("6-ajustes")
    pg.click(".f-ajustes >> text=Guardar")
    pg.wait_for_selector(".recado:has-text('Ajustes guardados')")
    pg.click("text=Ajustes desta fonte")
    pg.wait_for_selector("[data-tipo=senha][placeholder^=Guardada]")
    check(pg.is_checked("[data-tipo=sim]") and pg.input_value("[data-tipo=senha]") == "", "os ajustes ficam, e a senha não reaparece")
    for larg in (1320, 700, 380):
        pg.set_viewport_size({"width": larg, "height": 800})
        for r in ("fontes", "leitura"):
            pg.evaluate(f"location.hash = '#/{r}'")
            pg.wait_for_timeout(250)
            sobra = pg.evaluate("document.querySelector('main').scrollWidth - document.querySelector('main').clientWidth")
            check(sobra <= 0, f"{r} cabe em {larg} de largura")
    check(not erros and not fora, f"nenhum erro na página, e ela só fala com a Estante {erros[:3]}{fora[:3]}")
    nav.close()
fontes.motores.fechar()
fim()

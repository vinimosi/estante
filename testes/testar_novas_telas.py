"""As telas da Fase 6: sites do navegador, lista em arquivo, corrigir os dados, versão nova e motor que falta."""
import json

from apoio import RAIZ
from apoio_biblioteca import abertos, app, check, diz, erros, esperar, estreito, foto, pg, um, vai

est = app.estante
fotos = foto

print("Sites do navegador")
vai("#/fontes", "text=Sites que você lê no navegador")
pg.locator("text=Sites que você lê no navegador").scroll_into_view_if_needed()
fotos("20-sites")
check(pg.locator("[data-f-ja]").count() == 1, "procurar agora está ao lado do ritmo")
pg.click("[data-f-ja]")
diz("Procurando")

print("Ler no site")
from estante3.jogos import acervo as Ac
with est.banco.gravar() as c:
    Ac.guardar_ajuste(c, "estante3.sites", [{"chave": "comix", "nome": "Comix", "dominio": "comix.to"}, {"chave": "asura", "nome": "Asura Scans", "dominio": "asurascans.com"}])
    c.execute("DELETE FROM caps WHERE serie='s019' AND id NOT IN (SELECT cap FROM edicoes)")
    c.execute("DELETE FROM obra_fontes WHERE serie='s019' AND id NOT IN (SELECT obra_fonte FROM edicoes)")
    c.execute("INSERT INTO obra_fontes (serie, fonte, chave, origem, principal) VALUES ('s019', 'site:comix', 'ab12-obra', 'navegador', 1)")
    c.execute("UPDATE series SET lido=12, disponivel=22, publicacao=NULL WHERE id='s019'")
vai("#/serie/s019", "[data-o-abrir]")
check("Ler o capítulo 13" in pg.inner_text(".fazer >> nth=0") and "Abre a página da obra no Comix" in pg.inner_text("main"), "o botão principal é ler o próximo, e diz onde abre")
foto("26-no-site")
pg.click(".fazer .bt[data-o-abrir]")
check(esperar(lambda: pg.wait_for_timeout(40) or abertos) and abertos[-1] == "https://comix.ws/title/ab12-obra", "abre no navegador, no endereço novo do site, mesmo com o antigo guardado")
vai("#/fontes", "[data-f-pref]")
pg.select_option("[data-f-pref]", "asura")
check(esperar(lambda: pg.wait_for_timeout(40) or Ac.ajuste(est.banco.ler(), "estante3.site_preferido") == "asura"), "o site preferido se escolhe em Fontes")

print("Filtro por site")
pg.reload()
vai("#/leitura", "[data-bs=fonte]")
pg.select_option("[data-bs=fonte]", "Comix")
certas = um("SELECT count(DISTINCT o.serie) FROM obra_fontes o JOIN series s ON s.id=o.serie WHERE o.fonte='site:comix' AND NOT s.guardada AND s.tirada_em IS NULL AND NOT coalesce(s.escondido,0)")[0]
check(certas and f"{certas} de " in pg.inner_text(".cab-pag [role=status]"), "só as obras desse site")
foto("28-filtro")
pg.select_option("[data-bs=fonte]", "sem:")
sem = um("SELECT count(*) FROM series s WHERE NOT s.guardada AND s.tirada_em IS NULL AND NOT coalesce(s.escondido,0) AND s.id NOT IN (SELECT serie FROM obra_fontes)")[0]
check((f"{sem:,} de ".replace(",", ".") in pg.inner_text(".cab-pag [role=status]")) if sem else pg.locator("text=Nenhuma obra assim").count(), "e as que não têm fonte")
pg.click("[data-b='limpar:']")

print("Cópias de segurança")
vai("#/dados", "[data-guardar-copia]")
check("Nenhuma cópia ainda" in pg.inner_text("main"), "começa sem nenhuma")
guardar_de_verdade = est.copias.guardar
def sem_espaco(*a, **k):
    raise OSError(28, "No space left on device")
est.copias.guardar = sem_espaco
pg.click("[data-guardar-copia]")
diz("Veja se há espaço no disco")
check(pg.locator("[data-guardar-copia]").is_enabled(), "se a cópia falha, a tela avisa e deixa tentar de novo")
est.copias.guardar = guardar_de_verdade
pg.evaluate("import('/tela/js/base.js').then(m => { Promise.reject(new m.Falha('Um pedido esquecido falhou.')); })")
diz("Um pedido esquecido falhou")
erros[:] = [x for x in erros if "Um pedido esquecido falhou" not in x]  # este foi de propósito
pg.click("[data-guardar-copia]")
pg.wait_for_selector("[data-voltar-copia]")
diz("Cópia guardada")
with est.banco.gravar() as c:
    c.execute("UPDATE series SET nota='depois' WHERE id='s018'")
foto("27-copias")
pg.click("[data-voltar-copia]")
check("Confirmar: voltar a" in pg.inner_text("[data-voltar-copia]") and um("SELECT nota FROM series WHERE id='s018'")[0] == "depois", "voltar pede para confirmar")
pg.click("[data-voltar-copia]")
diz("voltaram a essa cópia")
pg.wait_for_selector("[data-voltar-copia] >> nth=1")
check(um("SELECT nota FROM series WHERE id='s018'")[0] != "depois" and "de antes de voltar" in pg.inner_text("main"), "volta, e mostra a cópia de antes")

print("Corrigir")
vai("#/serie/s020", "[data-o-corrigir]")
pg.click("[data-o-corrigir]")
check(esperar(lambda: pg.wait_for_timeout(40) or pg.evaluate("document.activeElement.name") == "nome"), "abre com o cursor no nome")
fotos("21-corrigir")
pg.fill(".o-corrige [name=nome]", "Nome <certo>")
pg.select_option(".o-corrige [name=publicacao]", "Completa")
pg.click(".o-corrige .bt")
check(esperar(lambda: pg.wait_for_timeout(40) or tuple(um("SELECT nome, publicacao FROM series WHERE id='s020'")) == ("Nome <certo>", "Completa")), "guarda o que foi escrito")
pg.wait_for_selector("h1:has-text('Nome <certo>')")
pg.click("#avisos button:has-text('Desfazer')")
check(esperar(lambda: pg.wait_for_timeout(40) or um("SELECT nome FROM series WHERE id='s020'")[0] != "Nome <certo>"), "e desfaz")

for i in range(12):  # um aviso do programa redesenha a tela bem na hora do clique
    vai("#/hoje", "h1")
    vai("#/serie/s020", "[data-o-corrigir]")
    if not pg.locator(".o-corrige").count():
        pg.evaluate("document.querySelector('[data-o-corrigir]').click()")
    est.avisos.mandar("abertos", lista=[])
    if not esperar(lambda: pg.wait_for_timeout(20) or pg.evaluate("document.activeElement.name") == "nome", 3):
        break
    pg.evaluate("document.querySelector('[data-o-corrigir]').click()")
    pg.wait_for_selector(".o-corrige", state="detached")
check(i == 11, "o cursor vai para o nome mesmo quando a tela se redesenha no meio")

print("Lista em arquivo")
vai("#/contas", "a[href='#/listas']")
pg.click("a[href='#/listas']")
pg.wait_for_selector("[data-l-escolher]")
arq = RAIZ / "lista.xml"
arq.write_text("<myanimelist><manga><manga_title>Uma &lt;b&gt;nova</manga_title><my_read_chapters>5</my_read_chapters><my_status>Reading</my_status></manga></myanimelist>", "utf-8")
with pg.expect_file_chooser() as f:
    pg.click("[data-l-escolher]")
f.value.set_files(str(arq))
pg.wait_for_selector("[data-l-por]")
check("1 obra nova entra: Uma <b>nova" in pg.inner_text("main") and um("SELECT count(*) FROM series WHERE nome LIKE 'Uma %nova'")[0] == 0, "mostra antes o que vai acontecer")
fotos("22-lista")
with pg.expect_download() as b:
    pg.click("a[href='/api/lista']")
check(b.value.suggested_filename.endswith(".xml"), "baixa a lista")
pg.click("[data-l-por='']")
check(esperar(lambda: pg.wait_for_timeout(40) or (um("SELECT lido FROM series WHERE nome='Uma <b>nova'") or [0])[0] == 5), "e só então guarda")

print("Versão nova")
at, s = est.atualizacao, {"versao": "3.0.0", "instalada": True, "nova": {"versao": "3.1.0", "notas": "", "bytes": 1}, "ultima": 1.7e9, "agora": None, "parte": 0, "erro": None, "motor": 44_000_000}
at.situacao, pedidos = lambda: dict(s), []
at.atualizar = lambda: pedidos.append("programa") or True
at.pegar_motor = lambda: pedidos.append("motor") or True
est.avisos.mandar("atualizacao")
vai("#/hoje", "[data-atualizar]")
fotos("23-versao")
pg.click("[data-atualizar]")
check(esperar(lambda: pg.wait_for_timeout(40) or pedidos == ["programa"]), "o aviso fica na página Hoje, e só troca com o clique")
s |= {"agora": "programa", "parte": 40}
est.avisos.mandar("atualizacao")
diz("40%")
s |= {"agora": None, "erro": "Não deu para baixar agora: teste."}
est.avisos.mandar("atualizacao")
pg.wait_for_selector("[role=alert]:has-text('teste')")
check(True, "mostra o andamento e o erro")
s["erro"] = None

print("A passagem da Estante 2")
def dados(**o):
    s.update(outra=o or None, pode_trazer=bool(o))
    est.avisos.mandar("atualizacao")
tirou = []
at.tirar_a_2 = lambda: tirou.append(1)
dados(tipo="2", nome="Estante", lugar="C:\\x", trouxe=True, usada_depois=False)
vai("#/dados", "[data-tirar-a-2]")
check("Tirar o programa da Estante 2" in pg.inner_text("main") and pg.locator("main button.bt[data-trazer]").count() == 0, "com os dados aqui, oferece tirar o programa da 2")
fotos("24-tirar-a-2")
pg.click("[data-tirar-a-2]")
check(esperar(lambda: pg.wait_for_timeout(40) or tirou == [1]) and "Responda na janela" in pg.inner_text("#avisos"), "e diz que o desinstalador abriu")
dados(tipo="2", nome="Estante", lugar="C:\\x", trouxe=True, usada_depois=True)
pg.wait_for_selector("main button.bt[data-trazer]:has-text('Trazer de novo')")
check("Tirar mesmo assim" in pg.inner_text("main"), "se a 2 foi usada depois, trazer de novo vem primeiro")
dados(tipo="3", nome="Estante", lugar="C:\\<b>x")
pg.wait_for_selector("text=Há duas Estantes 3 neste computador")
check("C:\\<b>x" in pg.inner_text("main") and pg.locator("[data-tirar-a-2]").count() == 0, "duas Estantes 3: diz onde está a outra e como tirar")
dados()
pg.wait_for_selector("text=Há duas Estantes 3 neste computador", state="detached")
check(pg.locator("main [data-trazer]").count() == 0, "sem a 2, a parte dela some")
est.fontes._abrir, est.fontes.caixa = est.fontes._sem_motor, None
vai("#/fontes", "[data-f-pegar-motor]")
check("44 MB" in pg.inner_text("[data-f-pegar-motor]") and "ele não muda" in pg.inner_text("main"), "sem o motor, oferece baixar e diz que o Java do computador não muda")
fotos("24-motor")
pg.click("[data-f-pegar-motor]")
check(esperar(lambda: pg.wait_for_timeout(40) or "motor" in pedidos), "e baixa com o clique")

print("Quem usa leitor de tela")
MUDOS = """() => [...document.querySelectorAll('main :is(button,a,input,select,textarea)')].filter(e => e.offsetParent && !(e.textContent.trim() || e.getAttribute('aria-label') || (e.labels && e.labels.length) || e.title || e.querySelector('[alt]:not([alt=""])'))).map(e => e.outerHTML.slice(0, 90))"""
for h, q in (("#/fontes", "text=Sites que você"), ("#/listas", "[data-l-escolher]"), ("#/serie/s020", "[data-o-corrigir]"), ("#/contas", ".c-conta"), ("#/leitura", "#b-q"), ("#/downloads", "main h1")):
    vai(h, q)
    check(not pg.evaluate(MUDOS), f"{h}: tudo o que se clica tem nome {pg.evaluate(MUDOS)}")
estreito(("#/fontes", "text=Sites que você", "fontes"), ("#/listas", "[data-l-escolher]", "listas"), ("#/serie/s020", "[data-o-corrigir]", "obra"), ("#/hoje", "[data-atualizar]", "hoje"))

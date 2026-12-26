"""Migração segura de obras de 'Sites que você lê no navegador' (site:<chave>) para extensões Mihon instaladas:
conversão direta offline, fallback remoto conservador, backup automático, preservação integral do progresso e UI."""
import json
import sqlite3
import threading
import time
import zipfile

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from apoio import RAIZ, check, esperar, fim, montar_antiga
import fonte_falsa as FF
from estante3.leitura import migrar as MG, motor as M, navegador as N, repositorios as R, servico as S
from estante3.nucleo import conversao
from estante3.servidor import criar

R.SO_INTERNET = False
S.pasta_motor = lambda: None

velha, nova = montar_antiga(), RAIZ / "nova"
conversao.trazer(velha, nova, lambda *a: None, lambda: None)

rep = FF.Repositorio()
COMIX_PKG = "eu.kanade.tachiyomi.extension.en.comix"
DEMON_PKG = "eu.kanade.tachiyomi.extension.en.mangademon"
ASURA_PKG = "eu.kanade.tachiyomi.extension.en.asurascans"
rep.pacotes = {
    "comix.jar": FF.pacote("comix", pacote=COMIX_PKG, site=""),
    "demon.jar": FF.pacote("demon", pacote=DEMON_PKG, site="https://demonicscans.org"),
    "asura.jar": FF.pacote("asura", pacote=ASURA_PKG, site="https://asurascans.com"),
}
COMIX_ID, DEMON_ID, ASURA_ID = (FF.fonte_id(x) for x in ("comix", "demon", "asura"))

real = S.Fontes
S.Fontes = lambda d, a: real(d, a, lambda escopo: FF.Falso(nova / "extensoes" / "troca" / escopo[-60:]), (.05, .1, .15))
app = criar(nova, velha)
S.Fontes = real
est = app.estante
F = est.fontes
F.rep.adicionar(rep.url, FF.CHAVE)
for pkg in (COMIX_PKG, DEMON_PKG, ASURA_PKG):
    F.rep.instalar(rep.url, pkg)
# Simula Comix instalado antes de carregar (sem endereco anotado ainda)
F.rep.e["extensoes"][COMIX_PKG]["fontes"][0]["endereco"] = None
F.rep._guardar()

# Cadastra os 3 sites do navegador e prepara obras representativas no banco
with est.banco.gravar() as c:
    for dom in ("comix.ws", "demonicscans.org", "asurascans.com"):
        if not any(s["dominio"] == dom for s in N.sites(c)):
            N.por_site(c, dom)

    def criar_obra(sid, nome, site_chave, slug, lido=12.0, pos_pag=7, nota=8.5, lista="Lendo", capa="c1.webp"):
        c.execute(
            "INSERT INTO series (id, ordem, nome, lista, nota, favorito, capa, lido, lido_em, disponivel, mu_id, aqui) "
            "VALUES (?, 1, ?, ?, ?, 1, ?, ?, 1700000000, 20, 12345, 1)",
            (sid, nome, lista, nota, capa, lido),
        )
        of_id = c.execute(
            "INSERT INTO obra_fontes (serie, fonte, chave, origem, principal, vista_em) VALUES (?,?,?,'trazido',1,1700000000)",
            (sid, "site:" + site_chave, slug),
        ).lastrowid
        cap1 = c.execute("INSERT INTO caps (serie, numero, rotulo, leitura, leitura_de, lido_em) VALUES (?,?,'Capítulo 12','lido','pessoa',1700000000)", (sid, lido)).lastrowid
        cap2 = c.execute("INSERT INTO caps (serie, numero, rotulo, leitura, leitura_de) VALUES (?,?,'Capítulo 13','andamento','pessoa')", (sid, lido + 1)).lastrowid
        ed1 = c.execute("INSERT INTO edicoes (cap, obra_fonte, chave, numero, ordem, memo, na_fonte, vista_em) VALUES (?,?,?,?,0,'{\"caminho\":\"/c/12\"}','disponivel',1700000000)", (cap1, of_id, "12", lido)).lastrowid
        ed2 = c.execute("INSERT INTO edicoes (cap, obra_fonte, chave, numero, ordem, memo, na_fonte, vista_em) VALUES (?,?,?,?,1,'{\"caminho\":\"/c/13\"}','disponivel',1700000000)", (cap2, of_id, "13", lido + 1)).lastrowid
        c.execute("INSERT INTO cap_posicoes (cap, edicao, pagina, parte, paginas, em) VALUES (?,?,?,0.45,20,1700000000)", (cap2, ed2, pos_pag))
        c.execute("INSERT INTO leituras (serie, capitulo, em, site, aqui) VALUES (?,?,1700000000,?,1)", (sid, lido, "site:" + site_chave))
        c.execute("INSERT INTO vinculos (serie, servico, codigo, em) VALUES (?,'mu',12345,1700000000)", (sid,))
        return of_id, cap1, cap2, ed1, ed2

    # Comix: 2 diretas + 1 já na extensão + 1 com slug inválido (sem hid) + 1 já na extensão com baixado na edição antiga
    criar_obra("m_c1", "Private Tutoring", "comix", "020jn-private-tutoring")
    criar_obra("m_c2", "Intern Diver", "comix", "0269n-intern-diver")
    criar_obra("m_c3", "Ja Na Extensao", "comix", "999aa-ja-na-extensao")
    c.execute("INSERT INTO obra_fontes (serie, fonte, chave, titulo, origem, principal) VALUES (?,?,?,'Ja Na Extensao','pessoa',0)", ("m_c3", COMIX_ID, "/999aa-ja-na-extensao"))
    criar_obra("m_c4", "Slug Estranho Comix", "comix", "semtraco")
    of_bx, cap_bx, _, ed_bx, _ = criar_obra("m_c5", "Com Baixado Antigo", "comix", "888bb-com-baixado")
    c.execute("INSERT INTO obra_fontes (serie, fonte, chave, titulo, origem, principal) VALUES (?,?,?,'Com Baixado Antigo','pessoa',0)", ("m_c5", COMIX_ID, "/888bb-com-baixado"))
    c.execute("INSERT INTO baixados (cap, edicao, situacao, ordem, codigo, prontas, pedido_em) VALUES (?,?,'completo',1,'bx1',10,1700000000)", (cap_bx, ed_bx))

    # Demonic: 1 limpa direta + 1 com encoding duplo (%2527) + 1 ambígua (2 resultados iguais) + 1 sem resultado
    criar_obra("m_d1", "Reaper of the Drifting Moon", "demonic", "Reaper-of-the-Drifting-Moon")
    criar_obra("m_d2", "The Swordmaster's Son", "demonic", "Swordmaster%2527s-Youngest-Son")
    criar_obra("m_d3", "Obra Ambigua", "demonic", "Obra%2520Ambigua")
    criar_obra("m_d4", "Obra Inexistente", "demonic", "Inexistente%2521")

    # Asura: 2 obras (precisam de fallback remoto para memo.slug com hash)
    criar_obra("m_a1", "Solo Leveling", "asura", "solo-leveling")
    criar_obra("m_a2", "The Genius Swordsman of Mount Hua", "asura", "mount-hua-sects-genius-phantom-swordsman")

print("Detecção de extensões compatíveis")
comp = MG.compativeis(est, est.banco.ler())
check([x["fonte"] for x in comp["comix"]] == [COMIX_ID], "detecta Comix pelo pacote mesmo sem endereco anotado")
check([x["fonte"] for x in comp["demonic"]] == [DEMON_ID], "detecta Manga Demon pelo domínio demonicscans.org")
check([x["fonte"] for x in comp["asura"]] == [ASURA_ID], "detecta Asura Scans pelo domínio asurascans.com")

print("Prévia somente leitura")
# Conta pedidos de rede (não pode chamar est.fontes.pedir na prévia nem nas diretas)
chamadas = []
pedir_real = F.pedir


def pedir_simulado(fonte, faz, dados=None, prazo=30, cancela=None):
    chamadas.append((fonte, faz, dados))
    if faz != "buscar":
        return pedir_real(fonte, faz, dados, prazo, cancela)
    q = (dados or {}).get("texto") or ""
    if fonte == DEMON_ID:
        if "Swordmaster" in q:
            return {"obras": [{"url": "/manga/Swordmaster%27s-Youngest-Son", "titulo": "The Swordmaster's Son", "memo": {}}], "mais": False}
        if "Ambigua" in q:
            return {"obras": [{"url": "/manga/a1", "titulo": "Obra Ambigua"}, {"url": "/manga/a2", "titulo": "Obra Ambigua"}], "mais": False}
        return {"obras": [], "mais": False}
    if fonte == ASURA_ID:
        if "Torre de Papel" in q:
            return {"obras": [{"url": "/series/torre-de-papel", "titulo": "Torre de Papel", "memo": {"slug": "torre-de-papel-deadbeef"}}], "mais": False}
        if "Solo Leveling" in q:
            return {"obras": [{"url": "/series/solo-leveling", "titulo": "Solo Leveling", "memo": {"slug": "solo-leveling-a1b2c3d4"}}], "mais": False}
        if "Mount Hua" in q:
            return {"obras": [{"url": "/series/mount-hua-sects-genius-phantom-swordsman", "titulo": "The Genius Swordsman of Mount Hua", "memo": {"slug": "mount-hua-sects-genius-phantom-swordsman-1234abcd"}}], "mais": False}
        return {"obras": [], "mais": False}
    if fonte == COMIX_ID:
        return {"obras": [], "mais": False}
    return {"obras": [], "mais": False}


F.pedir = pedir_simulado

prev_c = MG.previa(est, "comix", COMIX_ID)
# m_c1 e m_c2 diretas, m_c3 e m_c5 já na extensão, m_c4 busca (+ a série 's001' da estante antiga se existir no montar_antiga)
check(prev_c["diretas"] >= 2 and prev_c["ja_na_extensao"] == 2 and prev_c["busca"] >= 1, f"prévia Comix classifica corretamente: {prev_c}")
check(not chamadas, "prévia nunca faz requisições na rede")

prev_d = MG.previa(est, "demonic", DEMON_ID)
check(prev_d["diretas"] == 1 and prev_d["busca"] == 3 and prev_d["ja_na_extensao"] == 0, f"prévia Demonic separa slug limpo de %25: {prev_d}")

prev_a = MG.previa(est, "asura", ASURA_ID)
check(prev_a["diretas"] == 0 and prev_a["busca"] == 3 and prev_a["ja_na_extensao"] == 0, f"prévia Asura manda obras para fallback: {prev_a}")

print("Migração Comix (conversão direta sem busca + ja_na_extensao + backup)")
chamadas.clear()
r_c = MG.migrar(est, "comix", COMIX_ID, usar_busca=False, remover_antigo=True, pausa=0)
check(not chamadas, "Comix com usar_busca=False faz ZERO chamadas de rede")
check(r_c["backup"] and (nova / "copias" / r_c["backup"]).is_file(), f"backup automático criado antes de alterar o banco: {r_c['backup']}")
with zipfile.ZipFile(nova / "copias" / r_c["backup"]) as z:
    check(z.testzip() is None and "estante.db" in z.namelist(), "backup SQLite é íntegro")
check(r_c["migradas_diretas"] >= 2 and r_c["ja_estavam"] == 2 and len(r_c["pendentes"]) >= 1, f"totais Comix: {r_c}")

c = est.banco.ler()
# Verifica conversão direta de m_c1
of_c1 = c.execute("SELECT * FROM obra_fontes WHERE serie='m_c1'").fetchall()
check(len(of_c1) == 1 and of_c1[0]["fonte"] == COMIX_ID and of_c1[0]["chave"] == "/020jn-private-tutoring" and of_c1[0]["principal"] == 1, f"m_c1 migrada com URL '/hid-slug' e vínculo antigo removido: {[dict(x) for x in of_c1]}")
check(json.loads(of_c1[0]["dados"])["endereco"] == "https://comix.ws/title/020jn-private-tutoring", "endereço completo preservado em dados")
# Verifica preservação integral do progresso em m_c1
s_c1 = c.execute("SELECT * FROM series WHERE id='m_c1'").fetchone()
caps_c1 = c.execute("SELECT numero, leitura, leitura_de FROM caps WHERE serie='m_c1' ORDER BY numero").fetchall()
pos_c1 = c.execute("SELECT pagina, parte, paginas, edicao FROM cap_posicoes WHERE cap IN (SELECT id FROM caps WHERE serie='m_c1')").fetchone()
leit_c1 = c.execute("SELECT count(*) FROM leituras WHERE serie='m_c1'").fetchone()[0]
vinc_c1 = c.execute("SELECT codigo FROM vinculos WHERE serie='m_c1' AND servico='mu'").fetchone()
check(s_c1["lido"] == 12.0 and s_c1["lista"] == "Lendo" and s_c1["nota"] == 8.5 and s_c1["capa"] == "c1.webp", "metadados, status, nota e capa preservados")
check([(x["numero"], x["leitura"]) for x in caps_c1] == [(12.0, "lido"), (13.0, "andamento")], "capítulos lidos e em andamento preservados")
check(pos_c1 and pos_c1["pagina"] == 7 and abs(pos_c1["parte"] - 0.45) < 0.001 and pos_c1["edicao"] is None, "posição dentro do capítulo preservada intacta")
check(leit_c1 == 1 and vinc_c1 and vinc_c1["codigo"] == 12345, "histórico de leituras e vínculo MangaUpdates preservados")

# Verifica caso ja_na_extensao (m_c3): extensão promovida a principal=1 e vínculo site:comix redundante removido!
of_c3 = c.execute("SELECT * FROM obra_fontes WHERE serie='m_c3'").fetchall()
check(len(of_c3) == 1 and of_c3[0]["fonte"] == COMIX_ID and of_c3[0]["principal"] == 1, f"ja_na_extensao promove extensão e remove vínculo antigo redundante: {[dict(x) for x in of_c3]}")

# Verifica caso ja_na_extensao com baixado na edição antiga (m_c5): promove extensão mas NÃO quebra o download antigo!
of_c5 = {x["fonte"]: dict(x) for x in c.execute("SELECT * FROM obra_fontes WHERE serie='m_c5'")}
check(COMIX_ID in of_c5 and of_c5[COMIX_ID]["principal"] == 1 and "site:comix" in of_c5 and of_c5["site:comix"]["principal"] == 0, f"obra com baixado na edição antiga preserva vínculo antigo como não-principal: {of_c5}")

# Verifica pendente (m_c4): mantém vínculo site:comix intacto!
of_c4 = c.execute("SELECT * FROM obra_fontes WHERE serie='m_c4'").fetchall()
check(len(of_c4) == 1 and of_c4[0]["fonte"] == "site:comix", "obra pendente mantém vínculo antigo intacto")

print("Migração Demonic (híbrida: direta + fallback remoto + ambígua/inexistente)")
chamadas.clear()
r_d = MG.migrar(est, "demonic", DEMON_ID, usar_busca=True, remover_antigo=True, pausa=0)
check(r_d["migradas_diretas"] == 1 and r_d["migradas_busca"] == 1 and len(r_d["pendentes"]) == 2, f"Demonic híbrida: {r_d}")
check(len(chamadas) == 3, f"Demonic só buscou na rede as 3 obras com %25 (não a direta): {len(chamadas)}")
of_d1 = c.execute("SELECT fonte, chave FROM obra_fontes WHERE serie='m_d1'").fetchall()
of_d2 = c.execute("SELECT fonte, chave FROM obra_fontes WHERE serie='m_d2'").fetchall()
of_d3 = c.execute("SELECT fonte FROM obra_fontes WHERE serie='m_d3'").fetchall()
of_d4 = c.execute("SELECT fonte FROM obra_fontes WHERE serie='m_d4'").fetchall()
check([(x["fonte"], x["chave"]) for x in of_d1] == [(DEMON_ID, "/manga/Reaper-of-the-Drifting-Moon")], "Demonic direta convertida para /manga/<slug>")
check([(x["fonte"], x["chave"]) for x in of_d2] == [(DEMON_ID, "/manga/Swordmaster%27s-Youngest-Son")], "Demonic %2527 resolvida pelo fallback remoto")
check([x["fonte"] for x in of_d3] == ["site:demonic"] and [x["fonte"] for x in of_d4] == ["site:demonic"], "ambígua e inexistente mantêm site:demonic intacto")

print("Interrupção por verificação no fallback (WebView)")
def pedir_verifica(fonte, faz, dados=None, prazo=30, cancela=None):
    if faz == "buscar":
        raise M.Falha("verificacao", "https://asurascans.com/")
    return pedir_real(fonte, faz, dados, prazo, cancela)

F.pedir = pedir_verifica
r_av = MG.migrar(est, "asura", ASURA_ID, usar_busca=True, remover_antigo=True, pausa=0)
check(r_av["erro_fonte"] and r_av["erro_fonte"]["codigo"] == "verificacao" and len(r_av["pendentes"]) == 3, f"interrompe fallback em verificacao e sinaliza WebView: {r_av}")
check(c.execute("SELECT count(*) FROM obra_fontes WHERE serie IN ('m_a1','m_a2') AND fonte='site:asura'").fetchone()[0] == 2, "obras não migradas por verificacao mantêm vínculo antigo")

print("Migração Asura pela UI (Playwright em #/fontes)")
F.pedir = pedir_simulado
srv = make_server("127.0.0.1", 0, app, threaded=True)
srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
T, erros = f"http://127.0.0.1:{srv.server_port}/", []
with sync_playwright() as p:
    pg = p.chromium.launch().new_context(viewport={"width": 1320, "height": 860}, color_scheme="dark").new_page()
    pg.set_default_timeout(12000)
    pg.on("pageerror", lambda e: erros.append(str(e)))
    pg.goto(T + "#/fontes")
    pg.wait_for_selector("[data-f-migrar='asura']")
    pg.click("[data-f-migrar='asura']")
    pg.wait_for_selector("#f-migrar-previa")
    txt_previa = pg.inner_text("#f-migrar-previa")
    check("Migrar Asura Scans para Fonte asura" in txt_previa and "3" in txt_previa, "UI exibe prévia antes de alterar o banco")
    check(pg.is_checked("[data-f-migrar-op='remover_antigo']"), "checkbox remover vínculo antigo vem marcado por padrão")
    pg.click("[data-f-migrar-ir]")
    pg.wait_for_selector("#f-migrar-fim")
    txt_fim = pg.inner_text("#f-migrar-fim")
    check("Cópia de segurança criada" in txt_fim and "Todas as obras foram migradas sem pendências" in txt_fim, "UI exibe relatório final com backup e totais")
    check(pg.locator("[data-f-migrar='asura']").count() == 0, "após zerar obras do site do navegador, botão de migrar some")
    check(not erros, f"nenhum erro JS na tela: {erros[:2]}")

of_a1 = c.execute("SELECT fonte, chave, memo FROM obra_fontes WHERE serie='m_a1'").fetchall()
check(len(of_a1) == 1 and of_a1[0]["fonte"] == ASURA_ID and of_a1[0]["chave"] == "/series/solo-leveling" and json.loads(of_a1[0]["memo"]) == {"slug": "solo-leveling-a1b2c3d4"}, "Asura migrada com chave e memo.slug preservados")

F.fechar()
app.estante._fechar()
fim()

"""WebView visível (estilo Mihon): acionado manualmente pela pessoa, sem fechamento automático,
com salvamento ao fechar no 'X' ou ao clicar em 'Já confirmei' e reuso dos cookies + User-Agent nativo."""
import http.server
import json
import threading
import time

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from apoio import RAIZ, check, esperar, fim, montar_antiga
import fonte_falsa as FF
from estante3.leitura import confirmar as C, motor as M, repositorios as R, servico as S
from estante3.nucleo import conversao, lugares
from estante3.servidor import criar

R.SO_INTERNET = False
S.pasta_motor = lambda: None
velha, nova = montar_antiga(), RAIZ / "nova"
conversao.trazer(velha, nova, lambda *a: None, lambda: None)
rep = FF.Repositorio()
rep.pacotes = {"pede.jar": FF.pacote("pede", pede=True), "livre.jar": FF.pacote("livre")}
PEDE, LIVRE = (FF.fonte_id(x) for x in ("pede", "livre"))
UA_NATIVO = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36 Edg/130.0.0.0"


class Janela:
    """Navegador visível simulado: nunca fecha sozinho, só quando o teste simula 'X' ou 'Já confirmei'."""
    abertas, ordem = [], "espera"

    def __init__(self, url, pasta):
        if Janela.ordem == "nao abre":
            raise OSError("sem navegador")
        self.url, self.nome, self.fechou, self.levou, self.chamadas = url, UA_NATIVO, False, None, []
        Janela.abertas.append(self)

    def visitar(self, url, biscoitos, locais=None):
        self.url, self.levou = url, (biscoitos, locais)

    def guardado(self, host, com_locais=False):
        self.chamadas.append(bool(com_locais))
        if Janela.ordem == "fecha_vazio":
            raise OSError("fechada")
        if Janela.ordem == "fecha_com_sessao":
            self.olhadas = getattr(self, "olhadas", 0) + 1
            if self.olhadas > 1:
                raise OSError("fechada")
            return [{"nome": "cf_clearance", "valor": "sim", "dominio": ".site.exemplo", "caminho": "/", "ate": time.time() + 900, "seguro": True, "so_http": True, "mesmo": None}], ({"https://site.exemplo": {"k": "v"}} if com_locais else {})
        if Janela.ordem == "pronto":
            return [{"nome": "cf_clearance", "valor": "sim", "dominio": ".site.exemplo", "caminho": "/", "ate": time.time() + 900, "seguro": True, "so_http": True, "mesmo": None}], ({"https://site.exemplo": {"ok": "1"}} if com_locais else {})
        return [], {}

    def fechar(self):
        self.fechou = True


real = S.Fontes
S.Fontes = lambda d, a: real(d, a, lambda escopo: FF.Falso(nova / "extensoes" / "troca" / escopo[-60:]), (.05, .1, .15), Janela)
app = criar(nova, velha)
S.Fontes = real
F, avisos = app.estante.fontes, []
F.com_paginas = True
manda = app.estante.avisos.mandar
app.estante.avisos.mandar = lambda t, **k: (avisos.append((t, k)), manda(t, **k))
F.rep.adicionar(rep.url, FF.CHAVE)
for p in ("pede", "livre"):
    F.rep.instalar(rep.url, f"ext.de.{p}")


def falha(f, *a, **k):
    try:
        f(*a, **k)
    except M.Falha as e:
        return e
    except R.NaoDa as e:
        return e
    return None


def disse(situacao):
    return esperar(lambda: any(t == "confirmacao" and k["situacao"] == situacao for t, k in avisos))


print("WebView visível manual")
f = falha(F.pedir, PEDE, "populares", {"pagina": 1})
check(f and f.codigo == "verificacao" and f.fonte == PEDE and "WebView" in str(f), "a falha pede WebView e identifica a fonte")
check(not Janela.abertas, "nenhuma janela abre sozinha pela falha")
check(F.abrir_webview(PEDE) and disse("aberta") and esperar(lambda: Janela.abertas) and Janela.abertas[0].url == "https://site.exemplo/lista?populares", "a janela abre na página exata onde pediu verificação")
check(F.abrir_webview(PEDE) is False, "uma janela de cada vez")
Janela.ordem = "pronto"
time.sleep(1.0)
check(F.confirmar.atual is not None and not Janela.abertas[0].fechou, "mesmo com cf_clearance presente, a janela NÃO fecha sozinha no meio de redirecionamentos")
check(Janela.abertas[0].chamadas and not any(Janela.abertas[0].chamadas), "durante a espera não executa leitura invasiva de storage/Runtime na aba")
check(F.confirmar.concluir() and disse("confirmado") and Janela.abertas[0].fechou and F.confirmar.atual is None, "botão opcional 'Já confirmei' lê a sessão, salva e fecha a janela")
check(Janela.abertas[0].chamadas[-1] is True, "ao clicar em 'Já confirmei', lê também o armazenamento local")
check(len(F.pedir(PEDE, "populares", {"pagina": 1})["obras"]) == 3 and PEDE not in F.rep.e["falhas"], "a fonte reutiliza os cookies e o User-Agent e continua sem erro")
arq = b"".join(a.read_bytes() for a in (nova / "extensoes" / "sessoes").glob("*.acesso"))
check(arq and b"cf_clearance" not in arq and b"site.exemplo" not in arq, "a sessão inteira (inclusive cf_clearance e UA) fica protegida via DPAPI")
check("cf_clearance" not in (nova / "extensoes" / "estado.json").read_text("utf-8"), "e não vaza para estado.json")
F.motores.fechar()
check(F.pedir(PEDE, "populares", {"pagina": 1})["obras"], "reabre o motor e mantém a sessão válida")

print("Fechamento no 'X' e casos de borda")
F.esquecer_entrada("ext.de.pede")
check(falha(F.pedir, PEDE, "populares", {"pagina": 1}).codigo == "verificacao", "esquecer sessão limpa cookies e UA")
avisos.clear()
Janela.ordem = "fecha_vazio"
check(F.abrir_webview(PEDE) and disse("nada") and F.confirmar.atual is None, "fechar a janela sem cookies devolve 'nada' e permite tentar novamente")
avisos.clear()
Janela.ordem = "fecha_com_sessao"
check(F.abrir_webview(PEDE) and disse("confirmado") and F.confirmar.atual is None, "fechar no 'X' após concluir salva a sessão normalmente")
s = F.sessoes.de("ext.de.pede")
check([b["nome"] for b in s.lista()] == ["cf_clearance"] and s.agente_de("site.exemplo") == UA_NATIVO and not any(Janela.abertas[-1].chamadas), "ao fechar no 'X', salva cookies e User-Agent nativo sem ter rodado Runtime na aba")
check(len(F.pedir(PEDE, "populares", {"pagina": 1})["obras"]) == 3, "a requisição seguinte passa usando a sessão salva")
avisos.clear()
Janela.ordem = "nao abre"
check(F.abrir_webview(PEDE) and disse("nao_abriu"), "sem navegador, avisa que não abriu")
c = app.test_client()
check(c.post(f"/api/fontes/{PEDE}/webview", base_url="http://127.0.0.1:8766", json={}).status_code == 403, "só a interface da Estante abre o WebView")
check(c.post("/api/fontes/webview/concluir", base_url="http://127.0.0.1:8766", json={}).status_code == 403, "só a interface da Estante conclui o WebView")
check(isinstance(falha(F.abrir_webview, PEDE, "file:///c:/x"), R.NaoDa), "rejeita endereços fora de http/https")
check(isinstance(falha(F.abrir_webview, PEDE, "https://outro-dominio.exemplo/"), R.NaoDa), "rejeita endereços de outro domínio")

print("Fontes próprias (WeebCentral)")
weeb = F.propria("weebcentral")
sw = F.sessoes.de("propria:weebcentral")
sw.mudar(por=[{"nome": "cf_clearance", "valor": "v", "dominio": ".weebcentral.com", "caminho": "/", "ate": time.time() + 60, "seguro": True, "so_http": True, "mesmo": None}])
sw.agente("weebcentral.com", UA_NATIVO)
h = weeb.passe("https://weebcentral.com/x")
check(h["Cookie"] == "cf_clearance=v" and h["User-Agent"] == UA_NATIVO and weeb.passe("https://outro.com/x") == {} and weeb.passe("https://maweebcentral.com/") == {}, "cookies e UA da WeebCentral vão só para o domínio dela")
F.esquecer_entrada("weebcentral")


class Site(http.server.BaseHTTPRequestHandler):
    vistos = []

    def do_GET(self):
        Site.vistos.append((self.path, self.headers["User-Agent"], self.headers["Cookie"]))
        if self.path == "/sai":
            self.send_response(302)
            self.send_header("Location", f"http://localhost:{self.server.server_port}/chegou")
            return self.end_headers()
        b = b"<h1>dentro</h1><script>document.cookie='cf_clearance=sim;max-age=900;path=/';document.cookie='sessao=abc;path=/';localStorage.setItem('tok','xyz')</script>"
        self.send_response(200)
        self.send_header("Set-Cookie", "pass_http=segredo_http; Path=/; HttpOnly")
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass


site = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
site.daemon_threads = True
threading.Thread(target=site.serve_forever, daemon=True).start()
U = f"http://127.0.0.1:{site.server_port}"
R.buscar(U + "/sai", 1000, cabecalhos={"Cookie": "cf_clearance=sim"})
check(Site.vistos[-1][0] == "/chegou" and Site.vistos[-1][2] is None, "em redirecionamento para outro host, cookie não vaza")

print("WebView2 nativo (sem CDP / sem depuração remota)")
if C.EXECUTAVEL.exists():
    pasta = RAIZ / "janelas"
    j = C.Janela(U + "/x", pasta, ("--oculto",))
    proibidas = ("--remote-debugging-pipe", "--remote-debugging-port", "--renderer-process-limit", "--disable-quic", "--disable-features", "--force-webrtc-ip-handling-policy")
    check(not any(any(p in str(f) for p in proibidas) for f in j.flags), f"WebView2 nativo não passa nenhuma flag CDP nem de automação: {j.flags}")
    achou = []
    esperar(lambda: achou.extend(j.guardado("127.0.0.1")[0]) or any(x["nome"] == "cf_clearance" for x in achou), 20)
    cookies, locais = j.guardado("127.0.0.1", com_locais=True)
    nomes = {x["nome"]: x["valor"] for x in cookies}
    http_only = {x["nome"]: x.get("so_http") for x in cookies}
    check(nomes.get("cf_clearance") == "sim" and nomes.get("sessao") == "abc" and nomes.get("pass_http") == "segredo_http" and http_only.get("pass_http") is True and locais.get(U, {}).get("tok") == "xyz", f"captura cookies (inclusive HttpOnly) e localStorage reais: {nomes} {http_only} {locais}")
    check("Estante/" not in j.nome and "HeadlessChrome" not in j.nome and "Chrome/" in j.nome, f"usa User-Agent nativo do WebView2: {j.nome}")
    j.fechar()
    check(j.p.poll() is not None and not list(pasta.iterdir()), "ao fechar, encerra o processo e remove a pasta temporária")
else:
    print("  (sem JanelaWebView2.exe: pulado)")

print("Na tela (acionamento 100% manual + botão 'Já confirmei')")
Janela.ordem, Janela.abertas = "espera", []
F.esquecer_entrada("ext.de.pede")
srv = make_server("127.0.0.1", 0, app, threaded=True)
srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
T, erros = f"http://127.0.0.1:{srv.server_port}/", []
(RAIZ / "telas").mkdir(exist_ok=True)
with sync_playwright() as p:
    pg = p.chromium.launch().new_context(viewport={"width": 1320, "height": 860}, color_scheme="dark").new_page()
    pg.set_default_timeout(12000)
    pg.on("pageerror", lambda e: erros.append(str(e)))
    falha(F.pedir, PEDE, "populares", {"pagina": 1})
    pg.goto(T + "#/fontes")
    pg.wait_for_selector(f"[data-wv='{PEDE}']")
    pg.wait_for_timeout(300)
    check(not Janela.abertas, "olhar a lista de fontes não abre janela")
    pg.click(f"[data-wv='{PEDE}'] >> nth=0")
    pg.wait_for_selector("#avisos .recado:has-text('WebView aberto')")
    pg.wait_for_selector("#avisos button:has-text('Já confirmei')")
    check(esperar(lambda: len(Janela.abertas) == 1) and "site.exemplo" in pg.inner_text("#avisos"), "botão abre o WebView e mantém o botão 'Já confirmei'")
    Janela.ordem = "pronto"
    pg.click("#avisos button:has-text('Já confirmei')")
    pg.wait_for_selector("#avisos .recado:has-text('Sessão guardada')")
    check(esperar(lambda: pg.wait_for_timeout(50) or pg.locator(".erro [data-wv]").count() == 0), "concluir remove o erro da fonte")

    # Abrir a fonte com falha NÃO abre janela automaticamente
    F.esquecer_entrada("ext.de.pede")
    Janela.ordem = "espera"
    pg.click("a.lk:text-is('Fonte pede')")
    pg.wait_for_selector(".vazio [data-wv]")
    pg.wait_for_timeout(400)
    check(len(Janela.abertas) == 1, "abrir uma fonte com verificação NÃO dispara janela automática")
    pg.click(".vazio [data-wv]")
    pg.wait_for_selector("#avisos button:has-text('Já confirmei')")
    Janela.ordem = "pronto"
    pg.click("#avisos button:has-text('Já confirmei')")
    pg.wait_for_selector(".item")
    check(pg.locator(".item").count() == 3 and len(Janela.abertas) == 2, "após concluir manualmente, as obras carregam automaticamente")

    # Procura em várias fontes
    F.esquecer_entrada("ext.de.pede")
    Janela.ordem = "espera"
    pg.goto(T + "#/procurar/" + "%5B%22torre%22%5D")
    pg.wait_for_selector(f".p-fonte [data-wv='{PEDE}']")
    pg.wait_for_timeout(300)
    check(len(Janela.abertas) == 2 and pg.locator(".p-fonte:has-text('Fonte livre') .item").count() == 3, "na procura em várias fontes, exibe o botão sem abrir sozinho")
    pg.click(f".p-fonte [data-wv='{PEDE}']")
    pg.wait_for_selector("#avisos button:has-text('Já confirmei')")
    Janela.ordem = "pronto"
    pg.click("#avisos button:has-text('Já confirmei')")
    pg.wait_for_selector(".p-fonte:has-text('Fonte pede') .item")
    check(True, "após concluir, aquela fonte refaz a busca sozinha")

    print("Downloads")
    est = app.estante
    with est.banco.gravar() as c:
        s = c.execute("SELECT id FROM series LIMIT 1").fetchone()[0]
        c.execute("INSERT INTO obra_fontes (serie, fonte, chave, origem, principal) VALUES (?,?,'/obra/1','teste',0)", (s, PEDE))
        of = c.execute("SELECT max(id) FROM obra_fontes").fetchone()[0]
        cap = c.execute("INSERT INTO caps (serie, numero, rotulo) VALUES (?, 901, 'Capítulo 901')", (s,)).lastrowid
        ed = c.execute("INSERT INTO edicoes (cap, obra_fonte, chave, nome, numero, na_fonte) VALUES (?,?,'/cap/1','Capítulo 901',901,'disponivel')", (cap, of)).lastrowid
        c.execute("INSERT INTO baixados (cap, edicao, situacao, erro, ordem, codigo, prontas, pedido_em) VALUES (?,?,'erro',?,1,'ab12',0,1)", (cap, ed, str(M.Falha("verificacao"))))
    pg.goto(T + "#/downloads")
    pg.wait_for_selector(f".b-um [data-wv='{PEDE}']")
    est.downloads.confirmou([LIVRE])
    um = lambda: est.banco.ler().execute("SELECT situacao FROM baixados WHERE cap=?", (cap,)).fetchone()[0]
    check(um() == "erro", "concluir em outra fonte não altera este download")
    est.downloads.confirmou([PEDE])
    check(um() == "fila", "concluir na fonte retoma o download na fila")

    print("Leitor")
    F.esquecer_entrada("ext.de.pede")
    Janela.ordem, quantas = "espera", len(Janela.abertas)
    pg.goto(T + f"#/ler/{cap}")
    pg.wait_for_selector(".leitor [data-wv]")
    pg.wait_for_timeout(300)
    check(len(Janela.abertas) == quantas, "no leitor, erro de verificação mostra o botão sem abrir janela sozinha")
    pg.click(".leitor [data-wv]")
    pg.wait_for_selector("#avisos button:has-text('Já confirmei')")
    Janela.ordem = "pronto"
    pg.click("#avisos button:has-text('Já confirmei')")
    pg.wait_for_selector(".leitor .pg img")
    check(True, "após concluir no WebView, o capítulo abre automaticamente")
    check(not erros, f"nenhum erro na tela {erros[:2]}")
F.confirmar.fechar()
F.motores.fechar()
app.estante._fechar()
fim()

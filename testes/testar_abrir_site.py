"""WebView visível para login/sessão, ausência de recusas hardcoded por site e avisos na lista.
O navegador é o de verdade, sem janela na tela; o site e o motor são de mentira."""
import http.server
import json
import threading
import time
import zipfile

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from apoio import RAIZ, check, esperar, fim, montar_antiga
import fonte_falsa as FF
from estante3.leitura import confirmar as C, motor as M, repositorios as R, servico as S
from estante3.nucleo import conversao, lugares
from estante3.servidor import criar

R.SO_INTERNET = False
S.pasta_motor = lambda: None


class Site(http.server.BaseHTTPRequestHandler):
    vistos, lembrou = [], []

    def do_GET(self):
        if self.path.startswith("/lembra"):
            Site.lembrou.append(self.path.partition("?")[2])
            self.send_response(204)
            return self.end_headers()
        Site.vistos.append((self.path, self.headers["Cookie"]))
        b = b"<h1>conta</h1><script>fetch('/lembra?lembra='+localStorage.getItem('velha'));document.cookie='conta=segredo;max-age=900;path=/';document.cookie='solto=1';localStorage.setItem('ficha','abc');const q=indexedDB.open('App',2);q.onupgradeneeded=()=>q.result.createObjectStore('l');q.onsuccess=()=>{const o=q.result.transaction('l','readwrite').objectStore('l'),g=o.get('conta');g.onsuccess=()=>{fetch('/lembra?banco='+g.result);o.put('sim','conta')}}</script>"
        self.send_response(200)
        for k, v in (("Content-Type", "text/html"), ("Content-Length", str(len(b)))):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass


site = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
site.daemon_threads = True
threading.Thread(target=site.serve_forever, daemon=True).start()
U = f"http://127.0.0.1:{site.server_port}"
velha, nova = montar_antiga(), RAIZ / "nova"
conversao.trazer(velha, nova, lambda *a: None, lambda: None)
rep = FF.Repositorio()
rep.pacotes = {
    "entra.jar": FF.pacote("entra", jeito="entre", site=U, faltam=["navegador embutido", "desenho do Android"]),
    "grande.jar": FF.pacote("grande", site="https://accounts.google.com/entrar"),
    "livre.jar": FF.pacote("livre", site=U, faltam=["o leitor de vídeo do Android"]),
    "comix.jar": FF.pacote("comix", pacote="eu.kanade.tachiyomi.extension.en.comix", site=U),
}
passo = lambda **k: {"site": "site.exemplo", "caminho": "/obra/secreta", "titulo": "Obra secreta", **k}
MORRE = {
    "mudou": ["extensao", "NullPointerException", {"erro": "NullPointerException", "onde": "a.a", "endereco": "https://site.exemplo/obra/secreta", "passos": [passo(codigo=200)]}],
    "sumiu": ["http", "404", {"erro": "HttpException", "passos": [passo(codigo=404)]}],
    "fora": ["http", "502", {}],
    "http": ["http", "403", {}],
    "pais": ["extensao", "This service is only available in Japan.", {"erro": "IOException"}],
    "extensao": ["extensao", "Configure e-mail e senha", {"erro": "IOException"}],
    "abrir_site": ["extensao", "NullPointerException", {"erro": "NullPointerException", "passos": [passo(codigo=200, caminho="/login")]}],
}
rep.pacotes.update({f"m{i}.jar": FF.pacote(f"m{i}", morre=x) for i, x in enumerate(MORRE.values())})
ENTRA, LIVRE, COMIX = (FF.fonte_id(x) for x in ("entra", "livre", "comix"))
abertas = []


def janela(url, pasta):
    """A janela de verdade, só que sem aparecer. Quem fecha é o teste, no lugar da pessoa."""
    j = C.Janela(url, pasta, ("--headless=new",))
    abertas.append(j)
    return j


def motor(escopo):
    return FF.Falso(nova / "extensoes" / "troca" / escopo[-60:])


motor.paginas = True
real = S.Fontes
S.Fontes = lambda d, a: real(d, a, motor, (.05, .1, .15), janela)
app = criar(nova, velha)
S.Fontes = real
F, avisos = app.estante.fontes, []
manda = app.estante.avisos.mandar
app.estante.avisos.mandar = lambda t, **k: (avisos.append((t, k)), manda(t, **k))
F.rep.adicionar(rep.url, FF.CHAVE)
for p in ("entra", "livre", "grande"):
    F.rep.instalar(rep.url, f"ext.de.{p}")


def falha(f, *a, **k):
    try:
        f(*a, **k)
    except M.Falha as e:
        return e
    except R.NaoDa as e:
        return str(e)
    return None


def fechar_como_pessoa(j):
    import ctypes
    u32 = ctypes.WinDLL("user32")
    u32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
    u32.PostMessageW(j.hwnd, 0x0010, 0, 0)  # WM_CLOSE (botão 'X' da janela)


def disse(situacao):
    return esperar(lambda: any(t == "confirmacao" and k["situacao"] == situacao for t, k in avisos), 25)


print("Sem bloqueios hardcoded por nome de extensão")
check(not (S.Path(S.__file__).with_name("recusas.json")).exists(), "recusas.json não existe mais")
check(not any(x["impede"] for x in F.rep.disponiveis(rep.url)), "nenhuma extensão é barrada pelo nome no repositório")
F.rep.instalar(rep.url, "eu.kanade.tachiyomi.extension.en.comix")
check(len(F.pedir(COMIX, "populares", {"pagina": 1})["obras"]) == 3, "extensão antes bloqueada por nome funciona normalmente")

print("Cada falha com o seu motivo")
for i, quer in enumerate(MORRE):
    F.rep.instalar(rep.url, f"ext.de.m{i}")
    f = falha(F.pedir, FF.fonte_id(f"m{i}"), "populares", {"pagina": 1})
    check(f.codigo == quer and str(f), f"{quer}: {f}")
e = (nova / "extensoes" / "estado.json").read_text("utf-8")
check("secreta" not in e and '"onde"' in e, "no disco fica onde parou, e não qual era a obra")
check(not [x for x in M.FRASES.values() if not x.endswith(".")], "toda frase está inteira")

if not lugares.navegador():
    print("  (sem Edge nem Chrome: o resto foi pulado)")
    fim()
    raise SystemExit
print("Com o motor de antes, que não abre páginas")
F.com_paginas = False
check(falha(F.pedir, ENTRA, "populares", {"pagina": 1}).codigo == "extensao", "o pedido da extensão aparece como ela disse, sem mandar a pessoa a um botão que não resolve")
check("ainda não sabe" in falha(F.abrir_site, ENTRA) and not abertas, "e nenhuma janela abre para guardar uma entrada que ninguém usaria")
check(F.lista()["paginas"] is False, "a tela fica sabendo")
jars = RAIZ / "jars"
jars.mkdir()
check(not S.abre_paginas(jars), "sem o arquivo do motor, não abre páginas")
(jars / "motor.jar").write_bytes(b"estragado")
check(not S.abre_paginas(jars), "nem com ele estragado")
for classe, sabe in (("estante/Motor.class", False), ("estante/Pagina.class", True)):
    with zipfile.ZipFile(jars / "motor.jar", "w") as z:
        z.writestr(classe, b"x")
    check(S.abre_paginas(jars) is sabe, f"pelo que há no motor: {'abre' if sabe else 'não abre'}")
F.com_paginas = True

print("Entrar no site via WebView visível")
f = falha(F.pedir, ENTRA, "populares", {"pagina": 1})
check(f.codigo == "abrir_site" and f.fonte == ENTRA, "a extensão pede para abrir o site: a Estante entende")
check("local" in falha(F.abrir_site, "pc"), "fonte local do PC não usa WebView")
check("conta geral" in falha(F.abrir_site, FF.fonte_id("grande")) and not abertas, "nenhuma extensão recebe a entrada de uma conta geral, como a do Google")
check(not any(S.CONTAS.fullmatch(x) for x in ("asurascans.com", "manga.live", "netflixmanga.com", "comikey.com", "x-manga.com", "govmanga.net")) and all(S.CONTAS.fullmatch(x) for x in ("x.com", "www.amazon.com.br", "login.live.com", "sso.acesso.gov.br")), "e só dessas")
check(F.motores.escopo("ext.de.entra") == "comum" and F.abrir_site(ENTRA) and disse("aberta"), "a janela abre")
check(F.abrir_site(LIVRE) is False and F.confirmar.atual["fonte"] == ENTRA, "uma janela de cada vez")
check(esperar(lambda: Site.vistos and abertas, 25), "e vai para o site da extensão")
time.sleep(1.6)
fechar_como_pessoa(abertas[0])
check(disse("confirmado") and F.confirmar.atual is None, "a pessoa fechou no 'X': cookies e armazenamento ficaram guardados")
s = F.sessoes.de("ext.de.entra")
check({b["nome"]: b["valor"] for b in s.lista()} == {"conta": "segredo", "solto": "1"} and s.locais[U] == {"ficha": "abc"} and '"sim"' in s.locais[U + "#banco"]["App"], f"os cookies e o armazenamento daquele site {s.locais}")
check(F.motores.escopo("ext.de.entra") == "ext.de.entra" and not F.sessoes.tem("comum"), "só esta extensão alcança a entrada: ela passa a rodar sozinha")
arq = b"".join(a.read_bytes() for a in (nova / "extensoes" / "sessoes").glob("*"))
check(arq and b"segredo" not in arq and b"conta" not in arq and "segredo" not in (nova / "extensoes" / "estado.json").read_text("utf-8"), "no disco, só protegido via DPAPI")
check(not any("segredo" in str(k) for _, k in avisos), "e nada disso nos avisos para a tela")
check(not list((nova / "extensoes" / "janelas").iterdir()), "da janela, nada fica")
check([x["entrou"] for x in F.lista()["extensoes"] if x["pacote"] == "ext.de.entra"][0] > time.time() - 60, "a lista diz que há uma sessão")
avisos.clear()
Site.vistos.clear()
s.local(U, "velha", "antes")
f = falha(F.pedir, ENTRA, "populares", {"pagina": 1})
check(f.codigo == "venceu" and "WebView" in str(f), "a extensão pede a entrada outra vez: a Estante diz que ela venceu")
F._paginas_de[ENTRA] = U + "/capitulo/7"
F.abrir_site(ENTRA)
check(esperar(lambda: Site.vistos and Site.vistos[0][0] == "/capitulo/7", 25), "a janela vai para a página que pediu a entrada, e não para a primeira do site")
check(esperar(lambda: Site.vistos and "conta=segredo" in (Site.vistos[0][1] or ""), 25), "abrir de novo: a pessoa já está dentro")
check(esperar(lambda: "lembra=antes" in Site.lembrou, 25), f"também quando a entrada fica no armazenamento do site {Site.lembrou}")
check(esperar(lambda: "banco=sim" in Site.lembrou, 25) and Site.lembrou.count("banco=undefined") == 1, f"ou no banco do navegador {Site.lembrou}")
F.confirmar.fechar()
esperar(lambda: F.confirmar.atual is None, 25)
F.esquecer_entrada("ext.de.entra")
check(not F.sessoes.tem("ext.de.entra") and not any("segredo" in str(x) for x in F.sessoes.de("ext.de.entra").lista()) and not list((nova / "extensoes" / "sessoes").glob("*")), "Esquecer sessão apaga tudo")
avisos.clear()
abertas.clear()
Site.vistos.clear()
F.abrir_site(LIVRE)
check(esperar(lambda: Site.vistos and abertas, 25), "(outra janela)")
time.sleep(1.6)
F.tirar("ext.de.livre")
fechar_como_pessoa(abertas[0])
check(disse("nao_guardou") and not any(k.get("situacao") == "confirmado" for _, k in avisos) and F.confirmar.atual is None, "a extensão saiu com a janela aberta: a Estante não diz que guardou")
check(not F.sessoes.tem("ext.de.livre") and not F.sessoes.de("comum").lista(), "e nada ficou")
F.rep.instalar(rep.url, "ext.de.livre")
e = F.rep.e["extensoes"]["ext.de.livre"]["fontes"][0]
del e["endereco"]  # como a Estante 3.0.1 guardava
F.motores.soltar("ext.de.livre")
F.pedir(LIVRE, "populares", {"pagina": 1})
check(e.get("endereco") == U, "o site de uma extensão instalada por uma versão de antes é anotado no primeiro uso")
F.sessoes.de("comum").mudar(por=[{"nome": "lembra", "valor": "1", "dominio": "127.0.0.1", "caminho": "/", "ate": time.time() + 900, "seguro": False, "so_http": False, "mesmo": None}])
F.tirar("ext.de.livre")
check(F.sessoes.de("comum").lista(), "ela sai, mas outra extensão usa o mesmo site: o que ele guardou fica")
F.rep.instalar(rep.url, "ext.de.livre")
F.rep.e["extensoes"]["ext.de.entra"]["fontes"][0]["endereco"] = "https://outro.exemplo"
F.rep.e["extensoes"]["eu.kanade.tachiyomi.extension.en.comix"]["fontes"][0]["endereco"] = "https://outro2.exemplo"
F.tirar("ext.de.livre")
check(not F.sessoes.de("comum").lista(), "sem outra, sai junto com ela")
F.rep.instalar(rep.url, "ext.de.livre")
c = app.test_client()
check(all(c.post(f"/api/fontes/{x}", base_url="http://127.0.0.1:8766", json={}).status_code == 403 for x in (f"{ENTRA}/abrir", f"{ENTRA}/webview", "extensao/esquecer")), "só a tela da Estante pede isso")

print("Na tela")
F.rep.entrou("ext.de.entra", True, True)
falha(F.pedir, ENTRA, "populares", {"pagina": 1})
srv = make_server("127.0.0.1", 0, app, threaded=True)
srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
T, erros = f"http://127.0.0.1:{srv.server_port}/", []
(RAIZ / "telas").mkdir(exist_ok=True)
with sync_playwright() as p:
    pg = p.chromium.launch().new_context(viewport={"width": 1320, "height": 860}, color_scheme="light").new_page()
    pg.set_default_timeout(12000)
    pg.on("pageerror", lambda e: erros.append(str(e)))
    pg.goto(T + "#/fontes")
    pg.wait_for_selector("[data-f-sair]")
    linha = lambda n: pg.inner_text(f"li.fonte:has(b:text-is('Fonte {n}'))")
    check("que a Estante não tem" not in linha("entra") and "Edge ou do Chrome" not in linha("entra"), "desenho do Android e navegador embutido não mostram aviso de bloqueio")
    check("Usa o leitor de vídeo do Android, que a Estante não tem" in linha("livre"), "o que falta de verdade continua avisado")
    check("Abrir no WebView" in linha("comix"), "extensão antes recusada tem o botão Abrir no WebView normalmente")
    check("Usa a sessão guardada do WebView" in linha("entra") and pg.locator(f"[data-wv='{ENTRA}']").count() == 2 and pg.locator("button:text-is('Entrar de novo no WebView')").count() == 1, "a sessão venceu: oferece entrar de novo e abrir no WebView")
    pg.click("li.fonte:has(b:text-is('Fonte entra')) summary")
    check("ao abrir a lista" in linha("entra"), "quem quiser vê em que etapa parou")
    n = len(abertas)
    pg.click(f"[data-wv='{ENTRA}'] >> nth=0")
    pg.wait_for_selector("#avisos button:has-text('Já confirmei')")
    check(esperar(lambda: len(abertas) == n + 1, 25), "o botão abre o WebView e mostra 'Já confirmei'")
    F.confirmar.fechar()
    esperar(lambda: F.confirmar.atual is None, 25)
    pg.click("[data-f-sair]")
    pg.wait_for_selector("#avisos .recado:has-text('Sessão esquecida')")
    check(esperar(lambda: pg.wait_for_timeout(50) or pg.locator("[data-f-sair]").count() == 0), "Esquecer sessão, pela tela")
    F.com_paginas = False
    pg.reload()
    pg.wait_for_selector("li.fonte:has(b:text-is('Fonte entra'))")
    check("Usa navegador embutido e desenho do Android, que a Estante não tem: pode não funcionar." in linha("entra") and not pg.locator("li.fonte:has(b:text-is('Fonte entra')) >> text=Abrir no WebView").count(), "com o motor de antes, o aviso continua o de antes, sem o botão")
    F.com_paginas = True
    check(not erros, f"nenhum erro na tela {erros[:2]}")
F.fechar()
app.estante._fechar()
fim()

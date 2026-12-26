"""As páginas invisíveis das extensões: o navegador de verdade (invisível), com sites de mentira neste computador."""
import base64
import http.server
import json
import threading
import time

import apoio
from apoio import RAIZ, check, esperar, fim
from estante3.leitura.pagina import ponte as P, porteiro as PO, sessoes as SE
from estante3.leitura.pagina.edge import Edge
from estante3.nucleo import lugares

VIU = []


class Site(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        host, cam = self.headers["Host"].partition(":")[0], self.path
        VIU.append((host, cam, dict(self.headers)))
        cab, tipo, codigo, corpo = [], "text/html; charset=utf-8", 200, "<title>oi</title><p id=a>olá</p>"
        if cam == "/entrar":
            cab = [("Set-Cookie", "conta=abc; Path=/; HttpOnly; Max-Age=9999"), ("Set-Cookie", "solto=1; Path=/")]
        elif cam == "/vai":
            codigo, cab = 302, [("Location", f"http://outro.exemplo:{PORTA}/chegou")]
        elif cam == "/dentro":
            codigo, cab = 302, [("Location", f"http://127.0.0.1:{PORTA}/segredo")]
        elif cam == "/tudo":
            corpo = f"<title>t</title><script src=/a.js></script><img src=/i.png><iframe src='http://quadro.exemplo:{PORTA}/q'></iframe>"
        elif cam == "/a.js":
            tipo, corpo = "text/javascript", "window.veio='do site'"
        elif cam == "/q":
            corpo = "<script>try{window.cano.postMessage('do quadro')}catch(e){}</script>"
        elif cam == "/nao":
            codigo = 404
        elif cam == "/desafio":
            codigo, cab = 403, [("cf-mitigated", "challenge")]
        elif cam == "/aws":
            codigo, cab = 202, [("x-amzn-waf-action", "challenge")]
        elif cam == "/widget":
            corpo = "<title>w</title><script>window.falhou=0</script><script src='https://challenges.cloudflare.com/turnstile/v0/api.js' onerror='window.falhou=1'></script>"
        elif cam == "/csp":
            cab = [("Content-Security-Policy", "script-src 'self'")]
        b = corpo.encode()
        self.send_response(codigo)
        for c in [("Content-Type", tipo), ("Content-Length", str(len(b))), *cab]:
            self.send_header(*c)
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
PORTA = srv.server_port
threading.Thread(target=srv.serve_forever, daemon=True).start()
S, O, Q = (f"http://{x}.exemplo:{PORTA}" for x in ("site", "outro", "quadro"))
NOMES = lambda host, porta: ["127.0.0.1"] if host.endswith(".exemplo") else PO.resolver(host, porta)  # só os nomes de mentira chegam ao site de mentira
if not lugares.navegador():
    print("Sem Edge nem Chrome neste computador: nada para testar aqui.")
    fim()
    raise SystemExit

print("Porteiro")
for ip in ("127.0.0.1", "::1", "10.0.0.1", "192.168.1.1", "172.16.0.9", "169.254.1.1", "100.64.0.1", "0.0.0.0", "fe80::1%4", "fc00::1", "::ffff:127.0.0.1", "::ffff:192.168.0.1", "64:ff9b::7f00:1", "2002:7f00:1::", "224.0.0.1", "255.255.255.255"):
    check(not PO.da_internet(ip), f"recusa {ip}")
check(PO.da_internet("1.1.1.1") and PO.da_internet("2606:4700:4700::1111"), "aceita endereço da internet")
real, PO.socket.getaddrinfo = PO.socket.getaddrinfo, lambda *a, **k: [(0, 0, 0, "", ("1.1.1.1", 80)), (0, 0, 0, "", ("127.0.0.1", 80))]
check(PO.resolver("x.exemplo", 80) == [], "um nome com um endereço de fora e outro de dentro é recusado inteiro")
PO.socket.getaddrinfo = real

troca = RAIZ / "troca"
troca.mkdir()
abertos = []


def abrir(pasta):
    e = Edge(pasta, NOMES)
    abertos.append(e)
    return e


def deixar(b):
    nome = f"g{time.time_ns()}"
    (troca / nome).write_bytes(b)
    return nome


sessoes = SE.Sessoes(RAIZ / "sessoes", lambda n: n == "cf_clearance")
todas = P.Paginas(RAIZ / "paginas", sessoes, abrir)


class Motor:
    """No lugar do motor: guarda o que chegou de cada página."""

    def __init__(self, grupo):
        self.veio, self.biscoitos = [], []
        self.lado = todas.lado(grupo, self._veio, deixar, lambda n: (troca / n).read_bytes())

    def _veio(self, m):
        (self.biscoitos if "biscoitos" in m else self.veio).append(m)
        if m.get("chegou") == "pedido":
            self.lado.chegou({"pagina": m["pagina"], "faz": "responder", "n": m["n"], **self.resposta(m)})

    resposta = staticmethod(lambda m: {"segue": True})

    def __call__(self, n, faz, **k):
        self.lado.chegou({"pagina": n, "faz": faz, **k})

    def de(self, n, chegou, **k):
        return [m for m in self.veio if m.get("pagina") == n and m["chegou"] == chegou and all(m.get(a) == b for a, b in k.items())]

    def espera(self, n, chegou, seg=8, **k):
        if not esperar(lambda: self.de(n, chegou, **k), seg):
            print("   chegou só:", [{a: str(b)[:90] for a, b in m.items()} for m in self.veio if m.get("pagina") == n][-12:])
            return None
        return self.de(n, chegou, **k)[-1]

    vez = 0


ULTIMO = []


def executar(m, n, js, **k):
    v = _executar(m, n, js, **k)
    ULTIMO[:] = [js[:60], str(v)[:300]]
    return v


def _executar(m, n, js, **k):
    m.vez += 1
    i = m.vez
    m.lado.chegou({"pagina": n, "faz": "executar", "n": i, "js": js, **k})
    esperar(lambda: [x for x in m.veio if x.get("pagina") == n and x["chegou"] == "valor" and x["n"] == i], 15)
    v = next(x for x in m.veio if x.get("pagina") == n and x["chegou"] == "valor" and x["n"] == i)
    return json.loads(v["json"]) if "json" in v else json.loads((troca / v["arquivo"]).read_bytes())


_check = check


def check(c, msg):
    if not c:
        print("   último valor:", ULTIMO)
    _check(c, msg)


print("Abrir, executar, cookies")
m = Motor("comum")
t = time.time()
m(1, "abrir")
m(1, "carregar", url=S + "/entrar")
f = m.espera(1, "terminou")
check(f and f["url"] == S + "/entrar" and f["titulo"] == "oi", f"a página abre e diz o título ({time.time() - t:.1f} s com o navegador fechado)")
check([x["chegou"] for x in m.veio][:2] == ["comecou", "terminou"], "primeiro o começo, depois o fim")
check(executar(m, 1, "document.getElementById('a').textContent") == "olá", "JavaScript devolve texto")
check(executar(m, 1, "({a:[1,2,{b:null}]})") == {"a": [1, 2, {"b": None}]} and executar(m, 1, "undefined") is None and executar(m, 1, "naoexiste()") is None, "devolve objetos; sem valor ou com erro, nulo")
check(executar(m, 1, "Promise.resolve(5)") == {}, "promessa não é esperada, como no Android")
check(len(executar(m, 1, "'á'.repeat(900000)")) == 900000 and executar(m, 1, "'á'.repeat(3)") == "ááá", "um valor grande vai pela pasta de troca, inteiro")
nomes = {b["nome"]: b for x in m.biscoitos for b in x["biscoitos"]["por"]}
check(nomes["conta"]["so_http"] and nomes["conta"]["valor"] == "abc" and nomes["solto"]["ate"] is None, "os cookies que o site deu voltam para a extensão, inclusive os escondidos da página")
check(m.veio.index(m.de(1, "terminou")[0]) >= 0 and m.biscoitos, "e chegam antes do aviso de fim")
m.lado.chegou({"biscoitos": {"por": [{"nome": "da_ext", "valor": "9", "dominio": "site.exemplo", "caminho": "/"}], "tirar": [["solto", "site.exemplo", "/"]]}})
m(1, "carregar", url=S + "/de-novo")
esperar(lambda: m.de(1, "terminou", url=S + "/de-novo"))
c = next(h["Cookie"] for x, p, h in VIU if p == "/de-novo")
check("conta=abc" in c and "da_ext=9" in c and "solto" not in c, "o que a extensão muda vale no próximo pedido da página")
check(next(h["User-Agent"] for x, p, h in VIU if p == "/entrar").endswith("Estante/3"), "sem escolha da extensão, a página diz que é a Estante")
m(1, "ajustar", nome="Meu Nome/1")
m(1, "carregar", url=S + "/nome", cabecalhos={"Referer": S + "/antes", "X-Um": "2"})
m.espera(1, "terminou", url=S + "/nome")
h = next(h for x, p, h in VIU if p == "/nome")
check(h["User-Agent"] == "Meu Nome/1" and h["X-Um"] == "2" and h["Referer"] == S + "/antes" and "conta=abc" in h["Cookie"], "a extensão escolhe o nome, o Referer e outros cabeçalhos, sem perder os cookies")
check("sec-ch-ua" not in {k.lower() for k in h} or "Meu" not in h.get("sec-ch-ua", ""), "e a Estante não inventa os outros dados de um navegador")

print("Pedidos da página, scripts e recados")
m.resposta = lambda x: {"codigo": 200, "tipo": "text/javascript", "b": base64.b64encode(b"window.veio='da extensao'").decode()} if x["url"].endswith("/a.js") else {"segue": True}
m(2, "abrir", intercepta=True, scripts=[{"n": 1, "js": "window.cedo=document.readyState+String(!!document.body);function minha(){return 7}", "origens": [S]}, {"n": 2, "js": "window.escondido=1", "mundo": "outro"}, {"n": 3, "js": "window.tarde=document.title", "fim": True}],
  pontes=[{"nome": "cano", "origens": [S, Q]}, {"nome": "so_la", "origens": ["*"], "mundo": "outro"}])
m(2, "carregar", url=S + "/tudo")
check(m.espera(2, "terminou"), "a página com script, imagem e quadro termina")
tipos = {x["url"].rpartition("/")[2]: x for x in m.de(2, "pedido")}
check(tipos["tudo"]["principal"] and not tipos["tudo"]["da_pagina"] and tipos["a.js"]["tipo"] == "Script" and tipos["i.png"]["tipo"] == "Image" and not tipos["q"]["principal"], "a extensão vê cada pedido e o que ele é")
check(executar(m, 2, "veio") == "da extensao" and not any(p == "/a.js" for _, p, _ in VIU), "a resposta dela entra no lugar da do site, que não é procurado")
check(executar(m, 2, "[cedo, minha(), tarde, typeof escondido, typeof so_la]") == ["loadingfalse", 7, "t", "undefined", "undefined"], "script no começo, no fim e num mundo à parte, que a página não vê")
q = m.espera(2, "recado", nome="cano")
check(q and q["dados"] == "do quadro" and q["origem"] == Q and not q["principal"], "o recado de um quadro de outro site chega, com a origem certa")
executar(m, 2, "cano.onmessage=e=>{window.resposta=e.data};cano.postMessage('oi, extensão');1")
r = m.espera(2, "recado", dados="oi, extensão")
m(2, "recado", nome="cano", quadro=r["quadro"], dados="oi, página")
check(r["principal"] and r["origem"] == S and esperar(lambda: executar(m, 2, "window.resposta||''") == "oi, página"), "a conversa vai e volta")
check(executar(m, 2, "location.href", quadro=q["quadro"]) == Q + "/q", "a extensão executa dentro do quadro que mandou o recado")
m.lado.chegou({"pagina": 2, "faz": "tirar", "n": 1})
m(2, "carregar", url=O + "/tudo")
m.espera(2, "terminou", url=O + "/tudo")
check(executar(m, 2, "[typeof cano, typeof minha]") == ["undefined", "undefined"], "fora do lugar permitido, nem o objeto nem o script aparecem")
m(3, "abrir", scripts=[{"n": 1, "js": "window.passou=1", "origens": [S]}])
m(1, "fechar")
m(3, "carregar", url=S + "/csp")
m.espera(3, "terminou")
check(executar(m, 3, "passou") == 1, "a política de segurança da página não impede o script da extensão")

print("HTML pronto, redirecionamento e erros")
antes = len(VIU)
m(3, "carregar", url=S + "/obra?x=1#fim", html="<title>meu</title><b>já veio</b><script>window.o=location.href</script>")
check(m.espera(3, "terminou", titulo="meu") and executar(m, 3, "[o, document.cookie.includes('da_ext'), document.querySelector('b').textContent]") == [S + "/obra?x=1#fim", True, "já veio"], "um HTML pronto abre com o endereço e os cookies do site")
time.sleep(.3)
check(len([v for v in VIU[antes:] if v[1] != "/favicon.ico"]) == 0, "sem pedir nada ao site")
m(3, "carregar", html="<title>solta</title>")
check(m.espera(3, "terminou", titulo="solta") and executar(m, 3, "origin") == "null", "sem endereço, a página não é de lugar nenhum")
m(3, "carregar", url=S + "/vai")
check(m.espera(3, "terminou", url=O + "/chegou"), "segue o redirecionamento e conta onde chegou")
m(3, "carregar", url=S + "/nao")
check(m.espera(3, "http", codigo=404)["principal"] and m.espera(3, "terminou", url=S + "/nao"), "um erro do site é contado, e a página dele abre")
m(3, "carregar", url="http://nada.invalido/")
e = m.espera(3, "erro", principal=True)
check(e and e["codigo"] < 0 and m.espera(3, "terminou", url="http://nada.invalido/"), "site que não abre: o erro e depois o fim")
m(3, "carregar", url="file:///C:/Windows/win.ini")
check(m.espera(3, "erro", url="file:///C:/Windows/win.ini"), "arquivos do computador não abrem")

print("Rede da casa e verificação")
quando = len(VIU)
m(3, "carregar", url=f"http://127.0.0.1:{PORTA}/direto")
m.espera(3, "terminou", url=f"http://127.0.0.1:{PORTA}/direto", seg=8)
m(3, "carregar", url=S + "/dentro")
esperar(lambda: len(m.de(3, "erro", principal=True)) >= 4, 5)
m(3, "carregar", url=S + "/calma")
m.espera(3, "terminou", url=S + "/calma")
r = executar(m, 3, f"window.r=[];for(const u of ['http://127.0.0.1:{PORTA}/x','http://localhost:{PORTA}/x','http://[::1]:{PORTA}/x','http://127.1:{PORTA}/x'])fetch(u,{{mode:'no-cors'}}).then(()=>r.push('passou'),()=>r.push('não'));const w=new WebSocket('ws://127.0.0.1:{PORTA}/w');w.onopen=()=>r.push('passou');w.onerror=()=>r.push('não');1")
check(esperar(lambda: len(executar(m, 3, "r")) == 5) and set(executar(m, 3, "r")) == {"não"}, "uma página não alcança este computador, nem por outro nome, nem por WebSocket")
check(not [v for v in VIU[quando:] if v[0] in ("127.0.0.1", "localhost", "[::1]", "127.1") or v[1] in ("/segredo", "/direto")], "nem por endereço direto ou redirecionamento")
m(3, "carregar", url=S + "/widget")
check(m.espera(3, "verificacao")["url"] == S + "/widget" and not m.de(3, "verificacao")[-1]["principal"] and esperar(lambda: executar(m, 3, "falhou") == 1), "uma verificação contra robôs não é carregada na página invisível, e a extensão fica sabendo")
check("challenges.cloudflare.com" not in apoio.PARA_FORA, "nem o endereço dela é procurado")
m(3, "carregar", url=S + "/desafio")
check(m.espera(3, "verificacao", principal=True)["url"] == S + "/desafio", "o site que pede a confirmação na entrada é reconhecido")
m(3, "carregar", url=S + "/aws")
check(esperar(lambda: m.de(3, "verificacao", url=S + "/aws")), "a verificação do AWS também: a página invisível não passa por ela sozinha")

print("Armazenamento, grupos e o que fica guardado")
m(3, "carregar", url=S + "/guarda")
m.espera(3, "terminou", url=S + "/guarda")
executar(m, 3, "localStorage.setItem('ficha','segredo-local');localStorage.setItem('vai','1');localStorage.removeItem('vai');document.cookie='cf_clearance=x;max-age=99';1")
s = sessoes.de("comum")
check(esperar(lambda: s.locais.get(S) == {"ficha": "segredo-local"}), "o armazenamento local é acompanhado")
BANCO = """(async()=>{const db=await new Promise((a,b)=>{const q=indexedDB.open('AppDatabase',3);q.onupgradeneeded=()=>{const d=q.result;d.createObjectStore('AppStore').put({auth:{ficha:'segredo-banco'}},0);d.createObjectStore('Outra',{keyPath:'id'}).createIndex('nome','nome');q.transaction.objectStore('Outra').put({id:'a',nome:'b'});d.createObjectStore('Presa').put(new Date(0),1)};q.onsuccess=()=>a(q.result);q.onerror=b});db.close();return 1})()"""
def depois(m, n, js):
    """Um script que demora: como no Android, a resposta dele não é a da promessa."""
    executar(m, n, f"window.veio=undefined;({js}).then(x=>window.veio=[x]);1")
    esperar(lambda: executar(m, n, "window.veio"))
    return executar(m, n, "window.veio")[0]


depois(m, 3, BANCO)
levou = json.loads(depois(m, 3, SE.LER))
check(levou[S] == {"ficha": "segredo-local"} and "segredo-banco" in levou[S + "#banco"]["AppDatabase"], "os bancos do navegador (IndexedDB) também se leem")
for k, v in levou[S + "#banco"].items():
    s.local(S + "#banco", k, v)
o = Motor("outra.extensao")
m(2, "fechar"), m(3, "fechar")
o(1, "abrir")
o(1, "carregar", url=S + "/x")
o.espera(1, "terminou")
check(executar(o, 1, "[document.cookie, localStorage.getItem('ficha')]") == ["", None], "outra extensão, com o espaço dela, não vê nem cookies nem armazenamento")
o(1, "fechar")
check(esperar(lambda: not m.lado.paginas and not o.lado.paginas), "as páginas fecham")
todas.fechar()
check(esperar(lambda: abertos[0].cano.p.poll() is not None) and not abertos[0].perfil.exists(), "fechar a Estante fecha o navegador e apaga a pasta dele")
b = b"".join(x.read_bytes() for x in (RAIZ / "sessoes").iterdir())
check(b and b"segredo-banco" not in b and b"segredo-local" not in b and b"site.exemplo" not in b, "o que fica no disco está protegido pelo Windows")
sessoes = SE.Sessoes(RAIZ / "sessoes", lambda n: n == "cf_clearance")
check({"conta", "da_ext"} <= {b["nome"] for b in sessoes.de("comum").lista()} and "cf_clearance" not in {b["nome"] for b in sessoes.de("comum").lista()}, "os cookies voltam depois de fechar; a confirmação do site não é guardada aqui")
todas = P.Paginas(RAIZ / "paginas", sessoes, abrir)
m = Motor("comum")
m(1, "abrir", scripts=[{"n": 1, "js": "window.li=localStorage.getItem('ficha')"}])
m(1, "carregar", url=S + "/volta", html="<title>v</title>")
m.espera(1, "terminou")
check(executar(m, 1, "[li, localStorage.length]") == ["segredo-local", 1], "e o armazenamento local volta antes dos scripts da página")
LIDO = "(async()=>{const p=q=>new Promise((a,b)=>{q.onsuccess=()=>a(q.result);q.onerror=b}),d=await p(indexedDB.open('AppDatabase')),t=d.transaction(['AppStore','Outra','Presa']);const r=[d.version,(await p(t.objectStore('AppStore').get(0))).auth.ficha,(await p(t.objectStore('Outra').index('nome').get('b'))).id,await p(t.objectStore('Presa').count())];d.close();return r})()"
check(depois(m, 1, LIDO) == [3, "segredo-banco", "a", 0], "os bancos voltam iguais, menos o que não cabe num texto")
executar(m, 1, "localStorage.removeItem('ficha');1")
m(1, "recarregar")
esperar(lambda: len(m.de(1, "terminou")) >= 2)
check(executar(m, 1, "localStorage.length") == 0, "o que o site apaga não volta sozinho")

print("Quedas e limites")
m(2, "abrir"), m(3, "abrir")
m(3, "carregar", url=S + "/espera")
time.sleep(1)
check(not m.de(3, "terminou"), "a terceira página espera a vez")
m(2, "fechar")
check(m.espera(3, "terminou"), "e abre quando uma fecha")
executar(m, 3, "window.open(location.href+'?janela');1")
time.sleep(.5)
check(len([x for x in abertos[-1].cano.pedir("Target.getTargets")["targetInfos"] if x["type"] == "page" and x["browserContextId"] == abertos[-1].espaco("comum")[0]]) == 2, "uma página invisível não abre outra janela")
m.lado.chegou({"pagina": 3, "faz": "executar", "n": 999, "js": "alert('oi');confirm('x')"})
check(esperar(lambda: [x for x in m.de(3, "valor") if x["n"] == 999], 8), "um aviso da página não trava nada")
abertos[-1].cano.p.kill()
check(m.espera(1, "caiu") and m.espera(3, "caiu"), "o navegador caiu: a extensão fica sabendo")
m(4, "abrir")
m(4, "carregar", url=S + "/depois")
check(m.espera(4, "terminou") and len(abertos) == 3, "e a próxima página liga outro")
lento = Motor("lento")
lento(1, "abrir")
lento(1, "carregar", url=S + "/lento")
lento.espera(1, "terminou")
lento.lado.chegou({"pagina": 1, "faz": "executar", "n": 1, "js": "for(;;);"})
time.sleep(.3)
lento(1, "fechar")
check(esperar(lambda: not lento.lado.paginas, 20), "uma página presa num laço sem fim fecha mesmo assim")
sessoes.de("lento").mudar([{"nome": "a", "valor": "1", "dominio": "x.exemplo"}])
todas.esquecer("lento")
sessoes.guardar()
check(len(list((RAIZ / "sessoes").iterdir())) <= 2 and not sessoes.tem("lento"), "tirar a extensão apaga a sessão dela")
m.lado.morreu()
todas.fechar()
check(not list((RAIZ / "paginas").iterdir()), "nada sobra na pasta")
apoio.PARA_FORA[:] = [x for x in apoio.PARA_FORA if x != "nada.invalido"]  # o endereço errado de propósito
srv.shutdown()
fim()

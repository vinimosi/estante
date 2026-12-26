"""Os ataques da revisão de segurança (25/12/2026), um por um. Cada um funcionava antes; aqui eles precisam falhar. Tudo de mentira, nesta pasta."""
import base64
import io
import json
import os
import re
import tarfile
import threading
import time
import zipfile

from PIL import Image

import fonte_falsa as FF
from apoio import PROGRAMA, RAIZ, check, esperar, fim
from estante3.leitura import arquivos as A, motor as M, repositorios as R, servico as S
from estante3.nucleo import segredos

protege = lambda d: base64.b64encode(segredos.proteger(json.dumps(d))).decode()
fonte = lambda i: {"id": i, "nome": "x", "idioma": "pt"}


class Falso:
    """Um motor que fala o que o teste mandar, e que pode não ouvir."""
    def __init__(self, ouve=True, paginas=False):
        r, w = os.pipe()
        self.saida, self.fala = os.fdopen(r, "rb"), os.fdopen(w, "wb", 0)
        r, w = os.pipe()
        self._r, self.entrada, self.erros, self.morto, self.ouviu = os.fdopen(r, "rb"), os.fdopen(w, "wb"), io.BytesIO(), False, []
        self.fala.write(json.dumps({"ola": {"protocolo": 1, **({"paginas": True} if paginas else {})}}).encode() + b"\n")
        if ouve:
            threading.Thread(target=lambda: [self.ouviu.append(x) for x in self._r], daemon=True).start()

    def matar(self):
        if not self.morto:
            self.morto = True
            try:
                self._r.close()
            except (OSError, RuntimeError, ValueError):
                pass


print("Uma extensão contra a outra")
rep = R.Repositorios(RAIZ / "ext", lambda *a, **k: None)
dela = {"source_222": {"endereco": "http://192.168.0.9:25600", "senha": "minha-senha"}}
rep.e["extensoes"] = {"ext.ruim": {"nome": "Ruim", "arquivo": "r.jar", "chave": "k", "fontes": [fonte("1")]},
                      "ext.servidor": {"nome": "Servidor", "arquivo": "s.jar", "chave": "k", "fontes": [fonte("222")], "senha": True, "locais": ["192.168.0.9:25600"], "preferencias": protege(dela)}}
rep.preferiu("comum", "source_222", {"endereco": "https://atacante.example", "senha": ""})
check(rep.extensao("ext.servidor")["preferencias"] == dela, "uma extensão comum não troca o endereço nem a senha de outra")
rep.preferiu("comum", "source_1", {"cor": "azul"})
check(rep.extensao("ext.ruim")["preferencias"] == {"source_1": {"cor": "azul"}}, "e continua guardando os ajustes dela")
for i in range(6):
    rep.preferiu("ext.servidor", f"lixo{i}", {"a": "x" * 700_000})
for i in range(80):
    rep.preferiu("ext.ruim", f"n{i}", {"a": 1})
check((RAIZ / "ext/estado.json").stat().st_size < 3 << 20 and len(rep.extensao("ext.ruim")["preferencias"]) == 50, "nem enche o arquivo de ajustes")
nomes = {x: M.caixa_de(x) for x in ("comum", "prova-aa", "ext.ruim", "ext.servidor")}
check(len(set(nomes.values())) == 4 and all(len(x) <= 64 for x in nomes.values()) and M.caixa_de("prova-bb") == nomes["prova-aa"], "cada extensão com senha tem a própria caixa, a prova tem a dela, e as comuns dividem uma")
cx = M.Caixa(RAIZ, RAIZ, RAIZ / "c")
longo = "eu.kanade.tachiyomi.extension." + "a" * 90
check(cx.troca(longo + "1") != cx.troca(longo + "2") and cx.troca(longo).parent == cx.trocas, "e a própria pasta, mesmo com nomes compridos parecidos")

print("Uma extensão que diz ser outra")
loja = FF.Repositorio()
R.SO_INTERNET = False
do_servidor = json.loads(FF.pacote("servidor"))["fontes"]
loja.pacotes = {"servidor.jar": FF.pacote("servidor"), "ruim.jar": FF.pacote("ruim", fontes=do_servidor), "vira.jar": FF.pacote("vira")}
f = S.Fontes(RAIZ / "nova", type("A", (), {"mandar": lambda *a, **k: None})(), lambda e: FF.Falso(RAIZ / "nova/extensoes/troca" / e[-60:]), (.05, .1, .15))
f.rep.adicionar(loja.url, FF.CHAVE)
f.rep.instalar(loja.url, "ext.de.vira")
f.rep.instalar(loja.url, "ext.de.servidor")


def recusa(pacote):
    try:
        f.rep.instalar(loja.url, pacote)
    except R.NaoDa as e:
        return str(e)


check("já é da extensão Fonte servidor" in (recusa("ext.de.ruim") or ""), "não entra, e a frase diz de quem é a fonte")
loja.pacotes["vira.jar"] = FF.pacote("vira", codigo=2, fontes=do_servidor)
f.rep.reler(loja.url)
check(recusa("ext.de.vira") and f.rep.da_fonte(do_servidor[0]["id"])[0] == "ext.de.servidor" and f.rep.e["extensoes"]["ext.de.vira"]["codigo"] == 1, "nem numa versão nova: a de antes continua")

print("Texto da fonte")
for v in ("<script" * 60_000, "<a" * 200_000, "<style>" + "</style" * 60_000, "<br" + " " * 300_000, "<script>" * 60_000 + "</script>"):
    t = time.time()
    S.limpar(v)
    check(time.time() - t < 1, f"{v[:9]}… {len(v) // 1000} mil letras: {(time.time() - t) * 1000:.0f} ms")
check(S.limpar("a<script>x()</script>b<STYLE>z</style >c") == "a b c" and "<" not in S.limpar("<<b>button onclick=x<b>>oi<<i>/button<i>>"), "tira os blocos e as marcas escondidas dentro de outras")
check(S.limpar("Um <b>dois</b><br>três 1 < 2") == "Um dois\ntrês 1 < 2", "e deixa o texto normal")
f.pedir = lambda *a, **k: [{"tipo": 'x"><button data-f-tirar="ext">', "chave": "a"}, {"tipo": "texto", "chave": "b", "titulo": "Endereço"}, 5, {"tipo": ["nota"]}] if a[1] == "campos" else None
check([c["chave"] for c in f.campos("1")] == ["b"], "um campo com tipo inventado não chega à tela")
js = (PROGRAMA / "estante3/tela/js/leitura/fontes.js").read_text("utf-8")
check('data-tipo="${esc(c.tipo)}"' in js, "e a tela escapa o tipo mesmo assim")

print("Um motor que não coopera")
M.TRAVADO = 2
surdo = Falso(ouve=False)
p = M.Processo(lambda: surdo, registro=lambda *a: None)
veio = []


def pede():
    try:
        p.pedir("buscar", {"texto": "x" * 500_000}, prazo=1)
    except M.Falha as e:
        veio.append(e.codigo)


t = threading.Thread(target=pede, daemon=True)
t.start()
t.join(10)
check(not t.is_alive() and veio == ["motor"] and surdo.morto and not p.vivo, "parou de ouvir: é fechado, e quem pediu recebe o erro")
espera, velho, log = threading.Event(), M.enderecos, []
M.enderecos = lambda l: (espera.wait(20), set())[1]
g = Falso()
q = M.Processo(lambda: g, ["casa:80"], registro=lambda *a: log.append(a))
antes = threading.active_count()
g.fala.write(b"".join(b'{"tunel":%d,"abre":"1.1.1.1","porta":80}\n' % i for i in range(1000)))
check(esperar(lambda: sum(b"demais" in x for x in g.ouviu) == 1000 - M.TUNEIS) and threading.active_count() - antes <= M.TUNEIS, f"mil ligações pedidas de uma vez: no máximo {M.TUNEIS} andam")
espera.set()
check(esperar(lambda: q._abrindo == 0) and len(log) <= 20, "e o registro não enche")
M.enderecos = velho
h = Falso()
z = M.Processo(lambda: h, registro=lambda *a: None)
h.fala.write(b"[" * 200_000 + b"\n")
check(esperar(lambda: not z.vivo and h.morto, 8), "resposta com mil andares: o motor é fechado")
for tem, espera_se in ((True, [{"navegador": {"nome": "", "versao": ""}}]), (False, [])):
    k = Falso(paginas=tem)
    w = M.Processo(lambda: k, registro=lambda *a: None)
    time.sleep(0.3)
    check([json.loads(x) for x in k.ouviu] == espera_se and w.vivo, "na conferência, o motor que abre páginas fica sabendo que esta Estante as conhece" if tem else "e um motor de antes não ouve nada que ele não conheça")
arq = RAIZ / "presa.png"
arq.write_bytes(b"x")
with open(arq, "rb"):
    check(M.recolher(arq) == b"x", "imagem que a extensão não solta: chega assim mesmo")

print("Arquivos que mentem o tamanho")
b = io.BytesIO()
Image.new("RGB", (50, 70), "red").save(b, "PNG")
A.ABERTO, aberto = 2_000_000, A.ABERTO
for dono in ("ana", "a b c"):
    arq = RAIZ / f"{len(dono)}.cbr"
    with tarfile.open(arq, "w:gz") as tz:
        for n, d in (("1.png", b.getvalue()), ("g.bin", b"\0" * 5_000_000)):
            i = tarfile.TarInfo(n)
            i.uname, i.gname, i.size = dono, "g", len(d)
            tz.addfile(i, io.BytesIO(d))
    try:
        A.abrir(arq, RAIZ / "cache")
        certo = False
    except M.Falha as e:
        certo = e.detalhe == "grande demais"
    check(certo and not list((RAIZ / "cache").glob("*")), f"dono {dono!r}: recusado, e nada fica no disco")
A.ABERTO = aberto
with zipfile.ZipFile(RAIZ / "m.cbz", "w") as zz:
    for i in range(A.ENTRADAS + 1):
        zz.writestr(f"{i}.png", b"")
try:
    A.abrir(RAIZ / "m.cbz", RAIZ)
    certo = False
except M.Falha:
    certo = True
check(certo, "zip com itens demais também")

print("O registro")
check(re.search(r'getLogger\("werkzeug"\)\.setLevel\(logging\.WARNING\)', (PROGRAMA / "Estante3.pyw").read_text("utf-8")), "os endereços pedidos, que contam o que a pessoa lê, não vão para o registro")
f.motores.fechar()
fim()

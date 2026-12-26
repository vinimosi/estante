"""Lojas, pastas, abrir, tempo, capas, juntar e trazer de novo, com lojas, sites e jogos de mentira. O programa que faz de jogo é de verdade."""
import io
import json
import os
import struct
import subprocess
import time
import types
import urllib.error
from pathlib import Path

from apoio import CHAVE, RAIZ, check, esperar, fim, foto, montar_antiga
from PIL import Image
from estante3.jogos import acervo as Ac
from estante3.jogos import atalhos, capas, lojas, servico, sessoes
from estante3.nucleo import banco as B
from estante3.servidor import criar

# ---------------------------------------------------------------- um PC de mentira
FONTE = r'''using System; using System.Diagnostics; using System.Threading;
class J { static void Main(string[] a) { if (a.Length > 1) Process.Start(new ProcessStartInfo(a[1], a[0]) { UseShellExecute = false }); else Thread.Sleep((int)(double.Parse(a.Length > 0 ? a[0] : "3", System.Globalization.CultureInfo.InvariantCulture) * 1000)); } }'''
(RAIZ / "j.cs").write_text(FONTE, "utf-8")
csc = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
subprocess.run([str(csc), "/nologo", "/target:winexe", f"/out:{RAIZ / 'j.exe'}", str(RAIZ / "j.cs")], check=True, capture_output=True)
JOGO = (RAIZ / "j.exe").read_bytes()
HD, STEAM = RAIZ / "hd", RAIZ / "steam"


def por(caminho, bruto=JOGO):
    p = HD / caminho
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(bruto)
    return str(p)


def png(cor, w=600, h=900):
    b = io.BytesIO()
    Image.new("RGB", (w, h), cor).save(b, "PNG")
    return b.getvalue()


# sites de mentira: qualquer outro endereço falha como sem internet
SITES, PEDIDOS = {}, []


def baixar(url, limite=0, **cab):
    PEDIDOS.append((url, cab))
    for k, v in SITES.items():
        if k in url:
            return v if isinstance(v, bytes) else json.dumps(v).encode()
    raise OSError("sem internet")


capas.baixar, capas.PAUSA = baixar, 0
INSTALADOS = {l: [] for l in lojas.ORDEM}
lojas.ler = lambda loja: {"encontrada": loja in ("steam", "epic", "gog"), "jogos": INSTALADOS[loja]}
lojas.steam_pasta = lambda: str(STEAM)
abriu = []
sessoes.abrir_link = abriu.append
servico.wand.pasta = lambda: ""
sessoes.PASSO, sessoes.GRAVAR, sessoes.MINIMO, sessoes.ESPERA, sessoes.ESPERA_LOJA, sessoes.FOLGA = .15, .6, 1.0, 2.5, 4, .7

velha, nova = montar_antiga(), RAIZ / "nova"
app = criar(nova, velha)
est, c = app.estante, app.test_client()
jg = est.jogos


def pede(caminho, metodo="GET", corpo=None, **k):
    r = c.open(caminho, method=metodo, base_url="http://127.0.0.1:8766", headers={"X-Estante": "1"}, **({"json": corpo} if corpo is not None else {}), **k)
    return r.status_code, r.get_json(silent=True) if r.is_json else r.data


um = lambda sql, *a: est.banco.ler().execute(sql, a).fetchone()
acha = lambda nome: um("SELECT * FROM jogos WHERE nome=? ORDER BY tirado_em IS NOT NULL", nome)
acervo = lambda: {j["nome"]: j for j in pede("/api/acervo")[1]["jogos"]}
pede("/api/trazer", "POST")
check(esperar(lambda: est.banco and not est.trazendo), "(dados de mentira no lugar)")
with est.banco.gravar() as cc:
    Ac.guardar_ajuste(cc, "pastas", [str(HD)])
capas_quietas = jg.capas.pedir
jg.capas.pedir = lambda itens: len(itens)

print("Pastas")
por("RPG/Ação/VilaPerdida-0.5-pc/Vila.exe")
por("RPG/Ação/VilaPerdida-0.5-pc/unins000.exe")
por("Aurora/versão 0.9/aurora.exe")
por("Solto/bin/x64/solto.exe")
antes = foto(HD)
jg.olhar()
check(foto(HD) == antes, "olhar as pastas não muda nada nelas")
a = acervo()
check({"VilaPerdida", "Aurora", "Solto"} <= set(a) and not any("unins" in x for x in a), "acha os jogos, inclusive em subpasta de versão e em bin")
check(acha("VilaPerdida")["colecao"] == "RPG/Ação" and a["VilaPerdida"]["colecoes"] == [], "a coleção vem das pastas, e só aparece com a opção ligada")
pede("/api/origens", "PUT", {"colecoes_pastas": True})
check(acervo()["VilaPerdida"]["colecoes"] == ["RPG/Ação"], "ligando a opção, ela aparece")
vila = acha("VilaPerdida")["id"]
pede(f"/api/jogo/{vila}", "PATCH", {"nota": "Falar com o ferreiro", "situacao": "jogando", "etiquetas": ["Curtos", "RPG / Ação "]})
n = um("SELECT count(*) FROM jogos")[0]
jg.olhar()
check(um("SELECT count(*) FROM jogos")[0] == n, "olhar de novo não repete nenhum jogo")
os.rename(HD / "RPG/Ação/VilaPerdida-0.5-pc", HD / "RPG/Ação/VilaPerdida-0.6-pc")
por("Aurora/versão 0.10/aurora.exe")
por("Aurora/versão 0.2/aurora.exe")
jg.olhar()
v = acha("VilaPerdida")
check(v["id"] == vila and "0.6" in v["exe"] and v["nota"] == "Falar com o ferreiro" and um("SELECT count(*) FROM jogos")[0] == n, "versão nova na pasta: o mesmo jogo, com as notas")
check("0.10" in acha("Aurora")["exe"], "entre 0.2, 0.9 e 0.10, abre a 0.10")

print("Continuação não é versão nova")
k = Ac.P.chave_pasta
iguais = [("College-0.02-pc", "College-0.01-pc"), ("Jogo v2", "Jogo v3"), ("Jogo beta 3", "Jogo beta 4"), ("Jogo_0_5", "Jogo_0_6"), ("Jogo Build 12", "Jogo Build 13"), ("Jogo 20240512", "Jogo 20240601"),
          ("Hades 2 v1.0", "Hades 2 v1.1"), ("Jogo [v5]", "Jogo [v6]"), ("Hades2", "Hades 2"), ("Jogo update 3", "Jogo update 4"), ("Jogo 5b", "Jogo 6a"), ("Saga-1.2-final", "Saga")]
outros = [("Portal", "Portal 2"), ("Dark Souls", "Dark Souls 3"), ("Fallout 3", "Fallout 4"), ("Left 4 Dead", "Left 4 Dead 2"), ("FIFA 23", "FIFA 24"), ("Hades-pc", "Hades-2-pc"), ("Worms", "Worms 3D")]
check([x for x in iguais if k(x[0]) != k(x[1])] == [] and [x for x in outros if k(x[0]) == k(x[1])] == [], "versões do mesmo jogo têm a mesma chave; continuações, não")
recados, mandar = [], est.avisos.mandar
est.avisos.mandar = lambda tipo, **d: (recados.append((tipo, d)), mandar(tipo, **d))[1]
por("Lira/Lira.exe")
jg.olhar()
lira = acha("Lira")["id"]
with est.banco.gravar() as cc:
    cc.execute("UPDATE jogos SET segundos=36000 WHERE id=?", (lira,))
por("Lira 2/Lira2.exe")
jg.olhar()
check(Path(acha("Lira")["exe"]).name == "Lira.exe" and acha("Lira")["segundos"] == 36000 and acha("Lira 2")["segundos"] in (0, None) and acha("Lira 2")["id"] != lira, "chegou a continuação: são dois jogos, e o primeiro fica com o tempo dele")
por("Duna v1/Duna.exe")
jg.olhar()
duna = acha("Duna")["id"]
with est.banco.gravar() as cc:
    cc.execute("INSERT INTO jogo_sessoes (jogo, inicio, segundos, aqui) VALUES (?,?,600,1)", (duna, time.time() - 5000))
    Ac.mudar(cc, duna, segundos=600, jogado_em=time.time() - 4400, versao="v1")
quando = acha("Duna")["jogado_em"]
por("Duna v2/Duna.exe")
recados.clear()
jg.olhar()
d = pede(f"/api/jogo/{duna}")[1]
rec = [x for t, x in recados if t == "recado"]
check("Duna v2" in d["fontes"][0]["onde"] and "Duna v1" in d["mudou_de_pasta"]["de"] and rec[-1].get("jogo") == duna, "versão nova: troca de pasta, avisa e deixa desfazer")
check([x["id"] for x in pede("/api/origens")[1]["trocas"]].count(duna) == 1, "a troca aparece em Lojas e pastas")
with est.banco.gravar() as cc:
    cc.execute("INSERT INTO jogo_sessoes (jogo, inicio, segundos, aqui) VALUES (?,?,300,1)", (duna, time.time() + 5))
    Ac.mudar(cc, duna, segundos=900, jogado_em=time.time() + 305)
s, r = pede(f"/api/jogo/{duna}/outro-jogo", "POST", {})
a1, a2 = um("SELECT * FROM jogos WHERE id=?", duna), um("SELECT * FROM jogos WHERE id=?", r["id"])
check(s == 200 and "Duna v1" in a1["exe"] and a1["segundos"] == 600 and a1["jogado_em"] == quando and a1["fora_desde"] is None and "Duna v2" in a2["exe"] and a2["segundos"] == 300, "era outro jogo: cada um volta com a sua pasta e o seu tempo")
jg.olhar()
jg.olhar()
check("Duna v1" in um("SELECT exe FROM jogos WHERE id=?", duna)[0] and um("SELECT count(*) FROM jogos WHERE nome LIKE 'Duna%'")[0] == 2, "e a próxima olhada não troca de novo")
check(pede(f"/api/jogo/{duna}/outro-jogo", "POST", {})[0] == 400, "sem troca para desfazer, ela diz")
por("Duna v3/Duna.exe")
jg.olhar()
check("Duna v3" in um("SELECT exe FROM jogos WHERE id=?", r["id"])[0] and um("SELECT count(*) FROM jogos WHERE nome LIKE 'Duna%'")[0] == 2, "uma versão ainda mais nova vai para o que está mais adiante")
with est.banco.gravar() as cc:
    ign = Ac.ajuste(cc, "ignorados", [])
    Ac.guardar_ajuste(cc, "ignorados", [*ign, "norte"])
por("Norte 2/Norte.exe")
jg.olhar()
check(acha("Norte 2") is None, "o que você mandou ignorar na Estante 2 continua ignorado")
est.avisos.mandar = mandar

print("Jogos com nome de programa de apoio")
exes = [("CrashBandicootNSaneTrilogy.exe", "Crash Bandicoot N. Sane Trilogy", 0), ("Dispatch.exe", "Dispatch", 0), ("PoliceReport.exe", "Police Report", 0), ("CrashBandicoot4.exe", "Crash Bandicoot 4 [GOG]", 0), ("Hades.exe", "Hades", 0),
        ("UnityCrashHandler64.exe", "Hades", 1), ("CrashReportClient.exe", "CrashReportClient", 1), ("HadesSetup.exe", "Hades Setup", 1), ("HadesPatch.exe", "Hades Patch", 1), ("Setup.exe", "Setup", 1), ("unins000.exe", "Crash Bandicoot", 1),
        ("CrashHandler.exe", "Crash Bandicoot", 1), ("patcher.exe", "Hades", 1), ("BugReport.exe", "Dispatch", 1), ("CrashBandicootSetup.exe", "Crash Bandicoot", 1)]
check([x for x in exes if Ac.P.pula_exe(x[0], x[1]) != bool(x[2])] == [], "o programa com o nome do jogo entra; instalador e aviso de erro, não")
pastas = [("Tools Up!", 0), ("Support Group Simulator", 0), ("Tools", 1), ("Bonus Content", 1), ("Extras", 1), ("_CommonRedist", 1), (".itch", 1)]
check([x for x in pastas if Ac.P.pula_pasta(x[0]) != bool(x[1])] == [], "pasta de apoio é pulada; jogo com essa palavra no nome, não")
por("Despacho/Dispatch/Dispatch.exe")
por("Despacho/Dispatch/UnityCrashHandler64.exe")
por("Crash Lunar/bin/x64/CrashLunar.exe")
por("Crash Lunar/bin/x64/CrashReportClient.exe")
por("Tools Up!/ToolsUp.exe")
jg.olhar()
check(all(acha(n) for n in ("Dispatch", "Crash Lunar", "Tools Up!")) and Path(acha("Crash Lunar")["exe"]).name == "CrashLunar.exe", "e eles são achados nas pastas, com o programa certo")

print("Fora do lugar")
os.rename(HD / "Solto", RAIZ / "guardado-fora")
jg.olhar()
solto = acha("Solto")
check(solto["fora_desde"] and "Solto" in acervo(), "arquivo que sumiu: o jogo fica, marcado")
s, r = pede(f"/api/jogo/{solto['id']}/abrir", "POST", {})
check(s == 400 and "não está mais no lugar" in r["erro"], "e Jogar explica")
servico.escolher = lambda tipo: str(RAIZ / "guardado-fora/bin/x64/solto.exe")
pede(f"/api/jogo/{solto['id']}/arquivo", "POST")
check(acha("Solto")["fora_desde"] is None and "guardado-fora" in acha("Solto")["exe"], "mostrar onde ele está conserta")
real, Ac.P.unidade_ausente = Ac.P.unidade_ausente, lambda p: True
os.rename(RAIZ / "guardado-fora", RAIZ / "hd-desligado")
jg.olhar()
check(acha("Solto")["fora_desde"] is None, "HD externo desligado não conta como fora do lugar")
os.rename(RAIZ / "hd-desligado", RAIZ / "guardado-fora")
Ac.P.unidade_ausente = real

print("Lojas")
por("Loja/Farol/farol.exe")
INSTALADOS["steam"] = [lojas.entrada("steam", "440", "Outro Jogo", str(HD / "Loja/Outro"), abrir="steam://rungameid/440"), lojas.entrada("steam", "77", "Farol", str(HD / "Loja/Farol"), abrir="steam://rungameid/77")]
INSTALADOS["gog"] = [lojas.entrada("gog", "7", "x", str(HD / "Loja/Outro"), exe="x")]
jg.olhar()
farol = acha("Farol")
check(farol["loja"] == "steam" and um("SELECT count(*) FROM jogos WHERE nome='Farol'")[0] == 1, "jogo da Steam entra, e a pasta dele não vira outro jogo")
with est.banco.gravar() as cc:
    Ac.mudar(cc, farol["id"], segundos=500)
INSTALADOS["steam"] = INSTALADOS["steam"][:1]
jg.olhar()
check("Farol" not in acervo() and acha("Farol")["guardado"] == 1 and acha("Farol")["segundos"] == 500, "desinstalado: sai das listas, com o tempo guardado")
INSTALADOS["steam"].append(lojas.entrada("steam", "77", "Farol", str(HD / "Loja/Farol"), abrir="steam://rungameid/77"))
jg.olhar()
check(acervo()["Farol"]["segundos"] == 500, "instalado de novo: volta com tudo")
lojas_ler, lojas.ler = lojas.ler, lambda loja: (_ for _ in ()).throw(OSError("trancado"))
jg.olhar()
check("Farol" in acervo() and "não conseguiu ler" in pede("/api/origens")[1]["lojas"][0]["erro"], "loja que não dá para ler: avisa, e nenhum jogo sai")
lojas.ler = lojas_ler
INSTALADOS["epic"] = [lojas.entrada("epic", "vp", "Vila Perdida", str(HD / "RPG/Ação/VilaPerdida-0.6-pc"), abrir="com.epicgames.launcher://apps/vp")]
jg.olhar()
v = Ac.pegar(est.banco.ler(), vila)
check(v["loja"] == "epic" and v["nota"] and v["outras"][0]["exe"].endswith("Vila.exe"), "jogo posto pela pasta que também é da loja: passa a abrir por ela, com tudo")
INSTALADOS["epic"] = []
jg.olhar()
check(Ac.pegar(est.banco.ler(), vila)["loja"] == "" and acha("VilaPerdida")["exe"].endswith("Vila.exe"), "saiu da loja: volta a abrir pelo arquivo")

print("Tirar e devolver")
pede(f"/api/jogo/{farol['id']}/tirar", "POST")
aurora = acha("Aurora")["id"]
pede(f"/api/jogo/{aurora}/tirar", "POST")
jg.olhar()
check(not {"Farol", "Aurora"} & set(acervo()) and um("SELECT count(*) FROM jogos WHERE nome IN ('Farol','Aurora')")[0] == 2, "tirados não voltam sozinhos nem são apagados")
check({x["nome"] for x in pede("/api/origens")[1]["tirados"]} >= {"Farol", "Aurora"}, "e aparecem na lista para devolver")
pede(f"/api/jogo/{farol['id']}/devolver", "POST")
pede(f"/api/jogo/{aurora}/devolver", "POST")
check(acervo()["Farol"]["segundos"] == 500, "devolver traz de volta com o tempo")

print("Editar")
check(all(pede(f"/api/jogo/{vila}", "PATCH", x)[0] == 400 for x in ({"nome": " "}, {"situacao": "voando"}, {"ano": 12}, {"exe": "C:\\x.exe"}, {"id": "z"}, {"segundos": 9}, {"favorito": "sim"})), "recusa valores errados e campos que a página não pode mudar (o arquivo só pela janela do Windows)")
check(pede("/api/jogo/nada", "PATCH", {"nota": "x"})[0] == 400 and pede(f"/api/jogo/{vila}/abrir", "POST", {"fonte": 7})[0] == 400, "jogo ou jeito de abrir que não existe: recusa com explicação")

print("Atalhos")
lnk = RAIZ / "atalho.lnk"
ps = f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{lnk}');$s.TargetPath='{HD / 'Aurora/versão 0.10/aurora.exe'}';$s.Arguments='9 --tela';$s.WorkingDirectory='{HD}';$s.Save()"
subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True, capture_output=True)
r = atalhos.ler_lnk(lnk)
check(r["exe"].lower() == str(HD / "Aurora/versão 0.10/aurora.exe").lower() and r["argumentos"] == "9 --tela" and r["pasta_trabalho"].lower() == str(HD).lower(), "lê para onde um atalho do Windows vai, com acento")
check(atalhos.ler_lnk(RAIZ / "j.exe") == {}, "e não se confunde com outro arquivo")
bruto = lnk.read_bytes()
for corte in range(0, len(bruto), 7):
    (RAIZ / "torto.lnk").write_bytes(bruto[:corte])
    atalhos.ler_lnk(RAIZ / "torto.lnk")
check(True, "atalho cortado em qualquer ponto não derruba nada")
(RAIZ / "s.url").write_text("[InternetShortcut]\nURL=steam://rungameid/99\n")
(RAIZ / "w.url").write_text("[InternetShortcut]\nURL=file:///C:/x.exe\n")
check(atalhos.alvo(RAIZ / "s.url") == {"abrir": "steam://rungameid/99"} and atalhos.alvo(RAIZ / "w.url") == {}, "atalho de internet só vale para endereço de loja")

print("Abrir e contar")
sess = lambda jid: [tuple(r) for r in est.banco.ler().execute("SELECT segundos, aberta FROM jogo_sessoes WHERE jogo=? AND aqui ORDER BY id", (jid,))]
abrir = lambda jid, **k: pede(f"/api/jogo/{jid}/abrir", "POST", k)
total = lambda jid: um("SELECT segundos FROM jogos WHERE id=?", jid)[0] or 0
fechou = lambda jid: esperar(lambda: jid not in jg.sessoes.ids(), 12)
with est.banco.gravar() as cc:
    Ac.mudar(cc, vila, argumentos="4")
t = time.time()
check(abrir(vila)[1] == {"ok": True, "conta": True} and abrir(vila)[0] == 409 - 9, "abre; pedir de novo com ele aberto é recusado")
check(esperar(lambda: sess(vila) and sess(vila)[0][1] == 1, 3.5), "com o jogo aberto, a sessão já está no banco")
check(total(vila) > 0 and vila in {x["id"] for x in pede("/api/estado")[1]["abertos"]}, "e o total do jogo também")
check(pede(f"/api/jogo/{vila}/tirar", "POST")[0] == 400 and pede("/api/trazer", "POST")[0] == 409, "com o jogo aberto, não dá para tirar nem para trazer os dados")
check(fechou(vila) and 3 <= sess(vila)[0][0] <= 5 and sess(vila)[0][1] is None and abs(total(vila) - sess(vila)[0][0]) < 1, f"ao fechar, a sessão termina com o tempo certo {sess(vila)}")

solto = acha("Solto")["id"]
with est.banco.gravar() as cc:
    Ac.mudar(cc, solto, argumentos=".1")
abrir(solto)
check(fechou(solto) and not sess(solto) and um("SELECT jogado_em FROM jogos WHERE id=?", solto)[0] > t, "abrir e fechar na hora: fica a data, sem sessão")
outro = por("Aurora/versão 0.10/jogo_de_verdade.exe")
with est.banco.gravar() as cc:
    Ac.mudar(cc, aurora, argumentos=f'2.5 "{outro}"')
abrir(aurora)
check(fechou(aurora) and len(sess(aurora)) == 1 and 1.5 <= sess(aurora)[0][0] <= 4, f"programa que abre outro e fecha: conta o que ficou aberto {sess(aurora)}")
farol = farol["id"]
abrir(farol)
check(abriu == ["steam://rungameid/77"] and jg.sessoes.lista()[0]["desde"] is None, "pela loja: pede para a Steam abrir, e ainda não conta")
time.sleep(1)
p = subprocess.Popen([str(HD / "Loja/Farol/farol.exe"), "2"])
check(fechou(farol) and 1 <= sess(farol)[0][0] <= 3, f"conta só de quando o jogo apareceu {sess(farol)}")
abrir(farol)
check(fechou(farol) and len(sess(farol)) == 1, "a loja abriu e o jogo não: nenhum tempo inventado")
with est.banco.gravar() as cc:
    cc.execute("INSERT INTO jogos (id, ordem, nome, exe, segundos, aqui) VALUES ('atalho', 99, 'Por atalho', ?, 0, 1)", (str(RAIZ / "w.url"),))
startfile, os.startfile = os.startfile, lambda *a: abriu.append(a[0])
abrir("atalho")
check(fechou("atalho") and not sess("atalho") and total("atalho") == 0, "atalho que não deu em jogo nenhum não conta tempo falso")
os.startfile = startfile
check(sessoes.pasta_so_do_jogo(str(Path.home() / "Desktop")) == "" and sessoes.pasta_so_do_jogo("D:\\") == "" and sessoes.pasta_so_do_jogo(str(HD), [str(HD)]) == "" and sessoes.pasta_so_do_jogo(str(HD / "Aurora")), "a área de trabalho, o disco inteiro e a pasta de todos os jogos não servem para reconhecer um jogo")

print("A Estante fecha com o jogo aberto")
with est.banco.gravar() as cc:
    Ac.mudar(cc, vila, argumentos="7")
base = total(vila)
abrir(vila)
esperar(lambda: len(sess(vila)) == 2, 4)
jg.sessoes.abertos.clear()  # o programa morreu de repente
marca = sess(vila)[1][0]
time.sleep(1)
nova_sessao = sessoes.Sessoes(lambda: est.banco)
nova_sessao.retomar()
check(vila in nova_sessao.ids(), "abre de novo com o jogo rodando: continua a mesma sessão")
check(esperar(lambda: not nova_sessao.ids(), 14) and len(sess(vila)) == 2 and 6 <= sess(vila)[1][0] <= 8.5 and sess(vila)[1][0] > marca, f"e conta também o tempo em que a Estante esteve fechada {sess(vila)}")
check(abs(total(vila) - base - sess(vila)[1][0]) < 1.1, "sem contar nada duas vezes")
with est.banco.gravar() as cc:
    cc.execute("INSERT INTO jogo_sessoes (jogo, inicio, segundos, aqui, aberta, ate, relogio, pasta) VALUES (?,?,?,1,1,?,?,?)", (aurora, time.time() - 900, 600, time.time() - 300, sessoes.relogio() - 300, str(HD / "Aurora/versão 0.10")))
p = subprocess.Popen([outro, "2"])  # o mesmo jogo, aberto depois que a Estante já estava fechada
nova_sessao.retomar()
check(not nova_sessao.ids() and sess(aurora)[-1] == (600, None), "se o jogo já tinha fechado, a sessão termina onde parou")
p.wait()
rel, vezes = sessoes.relogio, [0]
s = {"nome": "x", "pasta": str(HD / "nada"), "exe": "", "proc": None, "inicio": time.time(), "pedido": time.time(), "visto": True, "relogio": 1000.0, "base": 5.0, "gravado": 5.0, "linha": None, "sem": None, "espera": 9}
s2 = sessoes.Sessoes(lambda: est.banco)
s2.abertos[vila] = s
vivo, sessoes.do_jogo = sessoes.do_jogo, lambda *a: True
sessoes.relogio = lambda: 1003.0  # duas horas suspenso: o relógio de parede anda, este não
s2.passo()
check(s["base"] == 8, "computador suspenso não conta como tempo jogado")
gravar, est.banco.gravar = est.banco.gravar, lambda: (_ for _ in ()).throw(OSError("disco cheio"))
sessoes.do_jogo, sessoes.relogio = (lambda *a: False), (lambda: 1020.0)
s["base"], s["sem"] = 50.0, 1004.0
s2.passo()
check(vila in s2.ids(), "sem conseguir gravar, a sessão espera em vez de se perder")
est.banco.gravar = gravar
s2.passo()
check(not s2.ids() and sess(vila)[-1][0] == 45, "e entra quando dá")
sessoes.do_jogo, sessoes.relogio = vivo, rel

print("Capas")
jg.capas.pedir = capas_quietas
ver = lambda nome: acha(nome)
SITES.update({"storesearch/?term=Vila": {"items": [{"type": "app", "id": 5, "name": "Vila Perdida 2"}, {"type": "app", "id": 6, "name": "Vila Perdida"}]}, "appids=6&": {"6": {"data": {"name": "Vila Perdida", "short_description": "Uma <b>vila</b> &amp; um segredo.", "developers": ["Ateliê"], "release_date": {"date": "3 mar. 2021"}, "genres": [{"description": "RPG"}]}}},
              "apps/6/library_600x900_2x": png("red")})
check(jg.capas.completar(vila), "acha pelo nome na Steam")
v = ver("VilaPerdida")
check(v["descricao"] == "Uma vila & um segredo." and v["ano"] == 2021 and v["capa_de"] == "steam" and not any("apps/5/" in u for u, _ in PEDIDOS), "traz capa e dados do jogo de nome igual, não do parecido")
check(pede("/capas/" + v["capa"])[0] == 200 and um("SELECT largura FROM capas WHERE arquivo=?", v["capa"])[0] == 600, "e a capa aparece")
SITES.clear()
SITES.update({"storesearch": {"items": []}, "steamgriddb.com": {"data": []}})
por("Solto2/solto2.exe")
por("Solto2/game/gui/main_menu.png", png("blue", 1280, 720) + b"\0" * 9000)
jg.capas.pedir = lambda i: 0
jg.olhar()
jg.capas.pedir = capas_quietas
s2_ = acha("Solto2")
check(jg.capas.completar(s2_["id"]) and acha("Solto2")["capa_de"] == "jogo", "sem capa em loja nenhuma, usa a tela de título que vem com o jogo")
PEDIDOS.clear()
jg.capas.completar(aurora)
check(any("storesearch" in u for u, _ in PEDIDOS) and aurora not in {x[0] for x in jg.capas.faltando()}, "o que não achou não é procurado de novo a cada vez que a Estante abre")
SITES.clear()
falta = lambda j: j in {x[0] for x in jg.capas.faltando()}
adiante = lambda s: setattr(capas, "time", types.SimpleNamespace(time=lambda: time.time() + s, sleep=time.sleep))
jg.capas.completar(solto)
antes = falta(solto)
adiante(3700)
check(not antes and falta(solto), "sem internet ela tenta de novo dali a uma hora, e não a cada 5 minutos")
baixar_certo = capas.baixar


def recusa(codigo):
    def f(url, *a, **k):
        PEDIDOS.append((url, k))
        raise urllib.error.HTTPError(url, codigo, "não", {}, None)
    return f


capas.baixar = recusa(503)
jg.capas.completar(solto)
adiante(3700 * 2 + 60)
umas = falta(solto)
jg.capas.completar(solto)
adiante(3700 * 3 + 120)
depois_ = falta(solto)
adiante(3700 * 2 + 60 + 86500)
check(umas and not depois_ and falta(solto), "site com problema: a segunda espera é de um dia")
capas.baixar = recusa(404)
jg.capas.completar(solto)
adiante(20 * 86400)
check(not falta(solto) and solto in {x[0] for x in jg.capas.faltando(sempre=True)}, "'não existe' é uma resposta: não pergunta de novo tão cedo, a não ser que a pessoa mande")
capas.baixar, capas.time = baixar_certo, time
SITES.update({"steamgriddb.com/api/v2/search": {"data": [{"id": 3, "name": "Aurora"}]}, "steamgriddb.com/api/v2/grids": {"data": [{"url": "https://cdn/x.png", "thumb": "https://cdn/t.png"}]}, "https://cdn/x.png": png("green"), "https://cdn/t.png": png("green", 200, 300), "storesearch": {"items": [{"type": "app", "id": 6, "name": "Outra"}]}})
PEDIDOS.clear()
r = pede(f"/api/jogo/{vila}/capas")[1]
check([o["de"] for o in r["opcoes"]] == ["Steam: Outra", "SteamGridDB"], "trocar a capa: mostra as opções dos sites")
check(all(("Authorization" in cab) == ("steamgriddb.com" in u) for u, cab in PEDIDOS) and CHAVE not in json.dumps(r) and "https" not in json.dumps(r), "a chave só vai para o SteamGridDB, e a tela não recebe chave nem endereço")
velha_capa = ver("VilaPerdida")["capa"]
check(pede(f"/api/jogo/{vila}/capas/1")[0] == 200 and pede(f"/api/jogo/{vila}/capas/0")[0] == 404 and pede(f"/api/jogo/{vila}/capas/9")[0] == 400, "a opção que não abre é dita que não existe")
pede(f"/api/jogo/{vila}/capa", "POST", {"n": 1})
check(ver("VilaPerdida")["capa"] != velha_capa and ver("VilaPerdida")["capa_de"] == "voce", "escolher troca")
r = pede(f"/api/jogo/{vila}/capas")[1]
check(r["opcoes"][0]["de"] == "Já foi a capa" and (nova / "capas" / velha_capa).exists(), "e a de antes continua entre as opções")
manda = lambda b: pede(f"/api/jogo/{vila}/capa", "POST", data=b, content_type="application/octet-stream")[0]
check(manda(b"<svg xmlns='http://www.w3.org/2000/svg'/>") == 400 and manda(b"\x89PNG\r\n\x1a\nquebrada") == 400 and manda(png("pink", 300, 450)) == 200, "imagem sua entra; SVG e arquivo estragado, não")

print("Juntar e separar")
INSTALADOS["gog"].append(lojas.entrada("gog", "88", "Aurora", str(HD / "Loja/AuroraGog"), exe=por("Loja/AuroraGog/aurora.exe")))
jg.capas.pedir = lambda i: 0
jg.olhar()
rep = pede("/api/origens")[1]["repetidos"]
check(len(rep) == 1 and {x["nome"] for x in rep[0]} == {"Aurora"}, "percebe o mesmo jogo vindo de dois lugares")
ids = [x["id"] for x in rep[0]]
gog = next(i for i in ids if i != aurora)
soma = total(aurora) + total(gog)
pede("/api/jogos/juntar", "POST", {"ids": ids, "principal": aurora})
check(total(aurora) == soma and len(pede(f"/api/jogo/{aurora}")[1]["fontes"]) == 2 and list(acervo()).count("Aurora") == 1, "juntos: um jogo só, com o tempo somado e os dois jeitos de abrir")
jg.olhar()
check(um("SELECT count(*) FROM jogos WHERE nome='Aurora' AND tirado_em IS NULL")[0] == 1, "a loja não traz o juntado de volta")
sep = pede(f"/api/jogo/{aurora}/separar", "POST", {"n": 0})[1]["id"]
check(um("SELECT loja FROM jogos WHERE id=?", sep)[0] == "gog" and not pede("/api/origens")[1]["repetidos"], "separar desfaz, e ela não sugere juntar de novo")

with est.banco.gravar() as cc:
    a_, b_ = (Ac.novo(cc, n, {"exe": str(HD / f"juntar/{n}/{n}.exe"), "pasta_jogo": str(HD / f"juntar/{n}")})["id"] for n in ("Primeiro", "Segundo"))
    Ac.mudar(cc, a_, segundos=100, jogado_em=5000, nota="nota do primeiro", estudio="Um")
    Ac.mudar(cc, b_, segundos=250, jogado_em=9000, nota="nota do segundo", descricao="Só o segundo tem", favorito=1, situacao="zerei")
    Ac.etiquetas(cc, a_, "etiqueta", ["Comuns"])
    Ac.etiquetas(cc, b_, "etiqueta", ["Comuns", "Do segundo"])
    cc.executemany("INSERT INTO jogo_sessoes (jogo, inicio, segundos, aqui) VALUES (?,?,?,1)", [(a_, 4900, 100), (b_, 8000, 50), (b_, 8800, 200)])
tudo_de = lambda i: (dict(um("SELECT * FROM jogos WHERE id=?", i)), sess(i), Ac.ler_etiquetas(est.banco.ler(), i, "etiqueta"), Ac.pegar(est.banco.ler(), i)["outras"])
eram = tudo_de(a_), tudo_de(b_)
r = pede("/api/jogos/juntar", "POST", {"ids": [a_, b_], "principal": a_})[1]
somou = total(a_) == 350 and len(sess(a_)) == 3
check(somou and r["juntou"] == [b_] and pede("/api/jogos/desfazer-juntar", "POST", {"ids": r["juntou"]})[0] == 200 and (tudo_de(a_), tudo_de(b_)) == eram, "Desfazer logo depois de juntar: os dois ficam exatamente como eram")
check(pede("/api/jogos/desfazer-juntar", "POST", {"ids": [b_]})[0] == 400, "e desfazer duas vezes é recusado")
pede("/api/jogos/juntar", "POST", {"ids": [a_, b_], "principal": a_})
with est.banco.gravar() as cc:
    cc.execute("INSERT INTO jogo_sessoes (jogo, inicio, segundos, aqui) VALUES (?, 20000, 30, 1)", (a_,))
    cc.execute("UPDATE jogos SET segundos = segundos + 30, jogado_em = 20030 WHERE id=?", (a_,))
pede(f"/api/jogo/{a_}", "PATCH", {"nota": "nota do primeiro\n\nnota do segundo\n\nescrevi depois", "situacao": "jogando"})
r = pede(f"/api/jogo/{a_}/separar", "POST", {"n": 0})[1]
a, b = tudo_de(a_), tudo_de(b_)
check(r["id"] == b_ and r["voltou"] and b == eram[1], "separar pela página, dias depois: o outro volta com o nome, o tempo, as notas e as coleções dele")
check(a[0]["segundos"] == 130 and a[0]["jogado_em"] == 20030 and len(a[1]) == 2 and a[0]["nota"] == "nota do primeiro\n\nescrevi depois" and a[0]["situacao"] == "jogando" and not a[0]["descricao"] and a[2] == ["Comuns"],
      "e o que você jogou e mudou depois de juntar fica com o que estava na estante")
pede("/api/jogos/juntar", "POST", {"ids": [a_, b_], "principal": a_})
pede(f"/api/jogo/{a_}/principal", "POST", {"n": 0})
r = pede(f"/api/jogo/{a_}/separar", "POST", {"n": 0})[1]
check(r["voltou"] and tudo_de(b_)[0]["exe"] == eram[1][0]["exe"] and tudo_de(a_)[0]["exe"] == eram[0][0]["exe"] and total(a_) == 130, "vale também se o jogo passou a abrir pelo arquivo do outro")
pede("/api/jogos/juntar", "POST", {"ids": [a_, b_], "principal": a_})
pede(f"/api/jogo/{a_}/zerar", "POST")
zerado = pede(f"/api/jogo/{a_}/separar", "POST", {"n": 0})
pede(f"/api/jogo/{a_}/zerar", "POST", {"voltar": True})
check(zerado[0] == 400 and total(a_) == 380 and pede(f"/api/jogo/{a_}/separar", "POST", {"n": 0})[1]["voltou"] and (total(a_), total(b_)) == (130, 250), "tempo zerado depois de juntar: ela diz o que fazer, e nenhum tempo se perde")
with est.banco.gravar() as cc:
    for i in (a_, b_):
        Ac.mudar(cc, i, tirado_em=1)

print("Trazer os dados de novo")
antes_, tv, ts_ = {k: total(k) for k in (vila, aurora, farol)}, pede(f"/api/jogo/{vila}")[1], len(sess(vila))
pede("/api/jogo/j001", "PATCH", {"nota": "mudei na nova", "situacao": "zerei"})
with est.banco.gravar() as cc:
    cc.execute("INSERT INTO jogo_sessoes (jogo, inicio, segundos, aqui) VALUES ('j001', 1790009999, 100, 1)")
    cc.execute("UPDATE jogos SET segundos = segundos + 100 WHERE id='j001'")
lib = json.loads((velha / "library.json").read_text("utf-8"))
lib["games"][0].update(playtime=6400, situacao="jogando", version="0.7")
lib["games"][0]["sessoes"].append([1790005000, 1000])
(velha / "library.json").write_text(json.dumps(lib), "utf-8")
f0 = foto(velha)
pede("/api/trazer", "POST")
esperar(lambda: not est.trazendo)
rel = pede("/api/estado")[1]["conferencia"]
check(rel["certo"] and foto(velha) == f0, f"a conferência bate de novo, e a Estante 2 não muda {rel['diferencas']}")
j = um("SELECT * FROM jogos WHERE id='j001'")
check(j["segundos"] == 6500 and um("SELECT count(*) FROM jogo_sessoes WHERE jogo='j001'")[0] == 4, "o tempo dos dois lugares se soma, sem repetir")
check(j["nota"] == "mudei na nova" and j["situacao"] == "zerei" and j["versao"] == "0.7", "o que você mudou aqui fica; o resto vem atualizado de lá")
check({k: total(k) for k in antes_} == antes_ and len(sess(vila)) == ts_, "os jogos que nasceram aqui continuam, com o tempo")
v2 = pede(f"/api/jogo/{vila}")[1]
check({k: v2[k] for k in ("nota", "capa", "situacao", "etiquetas", "largura")} == {k: tv[k] for k in ("nota", "capa", "situacao", "etiquetas", "largura")} and Ac.ajuste(est.banco.ler(), "pastas", []) == [str(HD)], "com notas, capa e coleções, e as pastas acompanhadas também")
pede("/api/trazer", "POST")
esperar(lambda: not est.trazendo)
jg.olhar()
check("Duna v1" in um("SELECT exe FROM jogos WHERE id=?", duna)[0] and total(duna) == 600 and um("SELECT count(*) FROM jogos WHERE nome LIKE 'Duna%'")[0] == 2, "os que você separou continuam separados")
check(um("SELECT segundos FROM jogos WHERE id='j001'")[0] == 6500 and {k: total(k) for k in antes_} == antes_, "trazer uma terceira vez não soma nada duas vezes")
fim()

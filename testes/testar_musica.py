"""O que é música e o que não é, posição, histórico, letra por gravação, disco e artista, trazer de novo e a sala no navegador.
Painel do Windows, LRCLIB, MusicBrainz e Genius de mentira."""
import io
import json
import re
import threading
import time
import urllib.error
import urllib.parse

from PIL import Image

from apoio import RAIZ, check, esperar, fim, montar_antiga
from estante3.musica import discos, letras, painel, rede, servico
from estante3.musica import nomes as N
from estante3.musica import ouvinte as O
from estante3.servidor import criar

SPOT, EDGE = "SpotifyAB.SpotifyMusic_x!Spotify", "MSEdge"


def png(cor=(200, 60, 40), w=300, h=300):
    b = io.BytesIO()
    Image.new("RGB", (w, h), cor).save(b, "PNG")
    return b.getvalue()


def sessao(app, titulo, artista, dur=200.0, pos=0.0, status="tocando", album="", quando=None, atual=False, tipo=""):
    return {"app": app, "titulo": titulo, "artista": artista, "album": album, "atual": atual, "tipo": tipo, "status": status, "posicao": pos, "duracao": dur,
            "atualizado": time.time() if quando is None else quando, "ritmo": 1.0, "botoes": {"tocar": status != "tocando", "pausar": status == "tocando", "anterior": True, "proximo": True, "posicao": True}}


print("Nomes")
for antes, depois in [("Rick Astley - Never Gonna Give You Up (Official Video) (4K Remaster)", "Rick Astley - Never Gonna Give You Up"),
                      ("Bohemian Rhapsody (Live At Wembley Stadium / July 1986)", "Bohemian Rhapsody (Live At Wembley Stadium / July 1986)"),
                      ("MC Fulano - Música (Videoclipe Oficial) | Canal", "MC Fulano - Música"), ("Here Comes The Sun - Remastered 2009", "Here Comes The Sun"),
                      ("Música Boa (Ao Vivo) (Official Video)", "Música Boa (Ao Vivo)"), ("Artista - Música (Letra/Legendado) #rock #2024", "Artista - Música")]:
    check(N.limpar_titulo(antes) == depois, f"{antes!r} vira {depois!r}")
check(N.normal("夜に駆ける") != "" and N.normal("夜に駆ける") != N.normal("群青") and N.normal("Ação & Reação") == "acao and reacao" and N.normal("が") != N.normal("か"), "nomes em japonês não viram um texto vazio")
check(N.mostrar("Artista X - Nome (Official Video)", "ArtistaXVEVO", True) == ("Nome", "Artista X") and N.mostrar("Nome - Artista X", "Artista X", True) == ("Nome", "Artista X")
      and N.mostrar("Nome - Ao Vivo", "Artista X", True) == ("Nome - Ao Vivo", "Artista X") and N.mostrar("A - B", "C", False) == ("A - B", "C"), "música e artista no lugar certo, mesmo com o título ao contrário")
check(N.versao("Nome (Ao Vivo)") == {"ao vivo"} and N.versao("Nome - Acoustic Version") == {"acústica"} and not N.versao("Live and Let Die Again") and not N.parecido("Ana", "Banana"), "a versão é reconhecida, e pedaço de palavra não conta como nome igual")

print("Música, propaganda ou vídeo")
q = lambda *a, maior=0, canais={}, conf=None, **k: O.que_e(sessao(*a, **k), maior, canais, lambda s: conf)
check(q(EDGE, "Nome", "Banda - Topic") == q(EDGE, "Banda - Nome (Official Video)", "BandaVEVO") == q(EDGE, "Nome", "Banda", album="Disco") == q(EDGE, "Banda - Nome", "Banda") == q(SPOT, "Nome", "Banda", album="D") == "musica",
      "canal de artista, clipe, YouTube Music e Spotify são música")
check(q(EDGE, "Como fazer pão em casa", "Cozinha", 900) == q(EDGE, "Review do teclado novo", "Canal", 400) == q(EDGE, "Podcast da Semana - Episódio 12", "Podcast da Semana", 800) == q(EDGE, "Aula - Funções", "Prof", 600)
      == q(EDGE, "Música para dormir", "Canal", 7200) == q(EDGE, "Ao vivo agora", "Canal", 0) == q("vlc.exe", "Filme", "", tipo="video") == q("vlc.exe", "Filme", "", 6000) == "video", "tutorial, review, podcast, transmissão e filme são vídeo")
check(q(EDGE, "Fulano - Alguma Coisa", "Outro Canal") == "duvida" and q(EDGE, "Fulano - Alguma Coisa", "Outro Canal", conf=True) == "musica" and q(EDGE, "Fulano - Alguma Coisa", "Outro Canal", conf=False) == "video", "sem sinal claro fica em dúvida, e a letra decide")
check(q(SPOT, "Spotify", "") == q(SPOT, "Assine já", "Marca", 30) == q(EDGE, "Compre", "Loja", 15) == q(EDGE, "Banda - Nome", "Banda", 30, maior=200) == q(EDGE, "Banda - Nome", "Banda", 80, maior=200) == "anuncio", "propagandas")
check(q(EDGE, "Banda - Nome", "Banda", 140, maior=400) == "musica", "uma música nunca fica presa como propaganda, mesmo depois de uma propaganda comprida com o nome dela")
check(q(EDGE, "Qualquer Coisa", "Casa da Ana", canais={"casa da ana": True}) == "musica" and q(EDGE, "Banda - Nome", "Banda", canais={"banda": False}) == "video", "o que a pessoa disse vale mais que a regra")
check(q(SPOT, "Conversa de domingo", "O Programa", 3600, album="O Programa") == "duvida" and q(SPOT, "Conversa de domingo", "O Programa", 3600, album="O Programa", conf=False) == q(SPOT, "Podcast 12: conversa", "O Programa", 3600, album="X") == "video"
      and q(SPOT, "Suíte Inteira", "Banda", 1500, album="Disco", conf=True) == "musica" == q(SPOT, "Longa", "Banda", 1100, album="Disco"), "podcast no Spotify não conta como música; faixa comprida conta quando a letra confirma")
ZEN, OUTRO = "zen.exe", "navegador-novo.exe"
check(q(ZEN, "Meu vídeo de família", "Fulana") == q(OUTRO, "Meu vídeo de família", "Fulana") == q(EDGE, "Meu vídeo de família", "Fulana") == "video" and O.programa(ZEN) == "Zen" and not O.navegador("zenmusic.exe") and not O.navegador("search.exe"), "vídeo comum é vídeo também no Zen e num navegador que a Estante não conhece")
check(q(OUTRO, "Nome", "Banda", album="Disco") == "musica" == q(OUTRO, "Nome", "Banda", canais={"programa:navegador-novo": True}) and q(EDGE, "Nome", "Canal", canais={"programa:edge": True}) == "video", "um programa de música desconhecido conta pelo disco, ou se a pessoa disser")
check(q(EDGE, "Vinheta", "Banda", 25, album="Disco") == "musica" and q(EDGE, "Vinheta", "Banda - Topic", 25) == "duvida" and q(EDGE, "Vinheta", "Banda - Topic", 25, conf=True) == "musica" and q(EDGE, "Nome", "BandaVEVO", 15, conf=False) == q(EDGE, "Nome", "Banda", 15, maior=200, album="Disco") == "anuncio",
      "faixa curta de um disco é música, e a propaganda com o nome do canal continua propaganda")
check(q(EDGE, "Banda - Nome (Full Album)", "Canal", 2700) == q(EDGE, "DJ Fulana, set 2024", "Festa", 5400) == q(EDGE, "Summer Mix", "Canal", 3600) == "musica" and q(EDGE, "Conversa comprida", "Canal", 3600) == q(EDGE, "Podcast mix de assuntos", "Canal", 3600) == "video", "disco inteiro, set e mixagem contam; vídeo comprido, não")
check(q(EDGE, "Lofi beats to study, rádio 24/7", "Canal", 0) == "radio" and q(EDGE, "Notícias ao vivo na rádio news", "Canal", 0) == q(EDGE, "Conversa ao vivo", "Canal", 0) == "video", "rádio ao vivo é reconhecida; notícia ao vivo, não")

print("Posição e escolha")
T0 = 1_800_000_000.0
o = O.Ouvinte()
passo = lambda t, *s: o.passo(list(s), T0 + t)
f = passo(0, sessao(SPOT, "A", "B", 200, 20, album="D", quando=T0 - 10))[0]
check(f["posicao"] == 30, "conta o tempo desde o último aviso do programa")
f = passo(5, sessao(SPOT, "A", "B", 200, 20, "pausado", "D", T0 - 10))[0]
g = passo(60, sessao(SPOT, "A", "B", 200, 20, "pausado", "D", T0 - 10))[0]
h = passo(62, sessao(SPOT, "A", "B", 200, 20, "tocando", "D", T0 - 10))[0]
i = passo(64, sessao(SPOT, "A", "B", 200, 20, "tocando", "D", T0 - 10))[0]
check(f["posicao"] == g["posicao"] == h["posicao"] == 35 and i["posicao"] == 37, "pausar e voltar sem o programa avisar a posição não faz a letra pular")
f = passo(66, sessao(SPOT, "Outra", "B", 200, 20, "tocando", "D", T0 - 10))[0]
check(f["posicao"] == 0 and not f["firme"], "o nome trocou antes da posição: começa do zero, e espera firmar antes de procurar")
f = passo(80, sessao(SPOT, "Outra", "B", 200, 150, "tocando", "D", T0 - 500))[0]
check(f["posicao"] == 200, "nunca passa do fim")
f = passo(81, sessao(EDGE, "Tutorial de crochê", "Canal", 600, atual=True), sessao(SPOT, "Outra", "B", 200, 1, album="D"))[0]
check(f["fonte"] == "Spotify" and len(f["fontes"]) == 2, "um vídeo não toma o lugar da música que está tocando")
o.preferida = EDGE
check(passo(82, sessao(EDGE, "Tutorial de crochê", "Canal", 600), sessao(SPOT, "Outra", "B", 200, 1, album="D"))[0]["fonte"] == "Edge" and passo(83, sessao(SPOT, "Outra", "B", 200, 1, album="D"))[0]["fonte"] == "Spotify" and not o.preferida,
      "a fonte que a pessoa escolheu vale até ela fechar")
check(passo(84, sessao(EDGE, "Tutorial de crochê", "Canal", 600, status="pausado"))[0] is None, "vídeo pausado não aparece")

# ---------------------------------------------------------------- serviços de mentira
SINC = "\n".join(f"[00:{i * 5:02d}.00] Verso de teste número {i}" for i in range(12))
TXT = "\n".join(f"Verso de teste número {i}" for i in range(12))
reg = lambda i, nome, artista, dur, sinc=SINC, **k: {"id": i, "trackName": nome, "artistName": artista, "albumName": "Disco", "duration": dur, "plainLyrics": TXT, "syncedLyrics": sinc, "instrumental": False, **k}
LRC = [reg(1, "Maré", "Aurora Sul", 200), reg(2, "Maré (Ao Vivo)", "Aurora Sul", 260), reg(3, "Só Texto", "Aurora Sul", 180, None), reg(4, "Sem Voz", "Aurora Sul", 150, None, plainLyrics=None, instrumental=True),
       reg(5, "Alguma Coisa", "Fulano", 201), reg(6, "Relva", "Inês", 300), reg(7, "夜の歌", "歌手", 210), reg(8, "Teste", "Aurora Sul", 100, None, plainLyrics="probe")]
MBID = "0a1b2c3d-1111-2222-3333-444455556666"
GRUPO = "9a1b2c3d-1111-2222-3333-444455556666"
rel = lambda t, d, prim, sec=(), st="Official": {"title": t, "date": d, "status": st, "release-group": {"id": GRUPO, "primary-type": prim, "secondary-types": list(sec)}}
GRAV = [{"title": "Maré", "length": 200500, "artist-credit": [{"name": "Aurora Sul", "artist": {"id": MBID}}],
         "releases": [rel("As Melhores", "2015-01-01", "Album", ["Compilation"]), {**rel("Sucessos de 2018", "2018", "Album"), "artist-credit": [{"name": "Various Artists"}]}, rel("Maré", "2019-02-01", "Single"), rel("Cartas ao Litoral", "2022", "Album")]},
        {"title": "Maré", "length": 200000, "artist-credit": [{"name": "Outra Pessoa", "artist": {"id": "x"}}], "releases": [rel("Errado", "1990", "Album")]}]
ART = {"name": "Aurora Sul", "type": "Group", "country": "BR", "begin-area": {"name": "Recife"}, "life-span": {"begin": "2012-03"},
       "relations": [{"type": "official homepage", "url": {"resource": "https://aurora.example/"}}, {"type": "bandcamp", "url": {"resource": "javascript:alert(1)"}}]}
PEDIDOS, ERRO = [], [None]


def baixar(url):
    u = urllib.parse.urlparse(url)
    p = dict(urllib.parse.parse_qsl(u.query))
    PEDIDOS.append((u.netloc + u.path, p))
    if ERRO[0]:
        raise ERRO[0]
    nao = urllib.error.HTTPError(url, 404, "não", {}, None)
    if u.path == "/api/get":
        r = next((r for r in LRC if r["trackName"] == p["track_name"] and r["artistName"] == p["artist_name"] and ("duration" not in p or abs(r["duration"] - int(p["duration"])) <= 2)), None)
        if not r:
            raise nao
    elif u.path == "/api/search":
        t = N.normal(p.get("track_name") or p.get("q"))
        r = [r for r in LRC if set(N.normal(N._PARENTESES.sub("", r["trackName"])).split()) <= set(t.split())]
    elif u.path == "/ws/2/recording":
        r = {"recordings": GRAV if "Maré" in p["query"] else [{**GRAV[0], "title": "Só em Coletânea", "releases": [rel("As Melhores", "2015", "Album", ["Compilation"])]}] if "Coletânea" in p["query"] and "status:" not in p["query"] else []}
    elif u.path.startswith("/ws/2/release-group/"):
        r = {"first-release-date": "2019-05-02"}
    elif u.path.startswith("/ws/2/artist/"):
        r = ART
    else:
        raise nao
    return json.dumps(r).encode()


rede.baixar, rede.DE_NOVO, letras.LRCLIB.pausa, discos.MB.pausa = baixar, (0, 0), 0, 0
PAINEL, COMANDOS, PAGINAS, ACEITA = [], [], [], [True]


def ler(quer=lambda s: False):
    out = [dict(s) for s in PAINEL]
    for s in out:
        if quer(s):
            s["capa"] = png()
    return out


painel.motivo = lambda: ""
painel.ler = ler
painel.comando = lambda app, acao, seg=0: (COMANDOS.append((app, acao, seg)), ACEITA[0])[1]
servico.abrir_pagina = PAGINAS.append

velha, nova = montar_antiga(), RAIZ / "nova"
app = criar(nova, velha)
est, c, mu = app.estante, app.test_client(), app.estante.musica


def pede(caminho, metodo="GET", corpo=None):
    r = c.open(caminho, method=metodo, base_url="http://127.0.0.1:8766", headers={"X-Estante": "1"}, **({"json": corpo} if corpo is not None else {}))
    return r.status_code, r.get_json(silent=True) if r.is_json else r.data


um = lambda sql, *a: est.banco.ler().execute(sql, a).fetchone()
check(pede("/api/musica")[0] == 409, "sem dados ainda, a música explica em vez de quebrar")
pede("/api/trazer", "POST")
esperar(lambda: est.relatorio and not est.trazendo, 20)
VELHAS = um("SELECT count(*) FROM tocadas")[0]


def toca(*s, ate=0.0, passo=5.0, desde=None):
    """Põe no painel e deixa o tempo correr, sem esperar de verdade."""
    global RELOGIO
    RELOGIO = desde or RELOGIO
    fim_ = RELOGIO + ate
    while True:
        for x in s:
            x["atualizado"] = RELOGIO if x.get("anda", True) else x["atualizado"]
        PAINEL[:] = s
        mu.olhar(RELOGIO)
        if RELOGIO >= fim_:
            return
        for x in s:
            if x["status"] == "tocando":
                x["posicao"] = min(x["duracao"] or 1e9, x["posicao"] + passo)
        RELOGIO += passo


def achar():
    """Faz a procura pedida, como a linha de trabalho faria."""
    for q in ("letra", "disco"):
        if q in mu._querem:
            mu.buscar(mu._querem.pop(q))


RELOGIO = time.time() - 3 * 3600
print("Histórico")
mare = lambda **k: sessao(SPOT, "Maré", "Aurora Sul", 200, album="Cartas ao Litoral", **k)
novas = lambda: um("SELECT count(*) FROM tocadas")[0] - VELHAS
toca(mare(), ate=20)
check(novas() == 0, "menos de 30 segundos não entra")
toca(mare(pos=20), ate=70)
r = um("SELECT * FROM tocadas ORDER BY id DESC")
check(novas() == 1 and r["titulo"] == "Maré" and r["fonte"] == "Spotify" and r["album"] == "Cartas ao Litoral" and r["ouvida"] >= 60 and r["aqui"] == 1, "depois entra, com o disco e quanto tocou")
toca(mare(pos=90, status="pausado"), ate=300)
toca(mare(pos=90), ate=60)
r = um("SELECT * FROM tocadas ORDER BY id DESC")
check(novas() == 1 and 145 <= r["ouvida"] <= 155, f"pausada e retomada é a mesma vez, e a pausa não conta ({r['ouvida']})")
toca(mare(pos=150), ate=50)
toca(mare(pos=0), ate=60)
check(novas() == 2, "no repetir, cada volta conta")
toca(sessao(EDGE, "Compre agora", "Loja", 20), ate=20)
toca(sessao(EDGE, "Maratona de tutoriais", "Canal", 700), ate=300)
toca(sessao(EDGE, "Outro - Assunto Qualquer", "Canal Dois", 300), ate=100)
check(novas() == 2, "propaganda, vídeo comum e o que ainda está em dúvida não entram")
toca(sessao(EDGE, "Aurora Sul - Clipe (Official Video)", "Aurora Sul", 30), ate=30)
toca(sessao(EDGE, "Aurora Sul - Clipe (Official Video)", "Aurora Sul", 220), ate=60)
r = um("SELECT * FROM tocadas ORDER BY id DESC")
check(novas() == 3 and r["duracao"] == 220 and r["ouvida"] <= 65, "a propaganda antes do clipe não conta como tempo da música")
toca(sessao(EDGE, "Aurora Sul - Clipe (Official Video)", "Aurora Sul", 220, 60), ate=20)
mu.guardar()
antes = um("SELECT ouvida FROM tocadas ORDER BY id DESC")[0]
mu.ouvinte = O.Ouvinte()
toca(sessao(EDGE, "Aurora Sul - Clipe (Official Video)", "Aurora Sul", 220, 85), ate=40)
mu.guardar()
check(novas() == 3 and um("SELECT ouvida FROM tocadas ORDER BY id DESC")[0] >= antes + 35, "fechar e abrir a Estante no meio da música não perde nem repete")
k = novas()
toca(sessao(EDGE, "Vinheta", "Banda", 25, album="Disco"), ate=24, passo=4)
toca(sessao(EDGE, "Outra Vinheta", "Banda", 25, album="Disco"), ate=8, passo=4)
toca(sessao(EDGE, "Rádio Teste 24/7", "Canal", 0), ate=300)
check(novas() == k + 1 and pede("/api/musica")[1]["faixa"]["tipo"] == "radio", "faixa curta entra quando toca quase inteira; a rádio aparece e não entra")
with est.banco.gravar() as g:
    g.execute("DELETE FROM tocadas WHERE titulo='Vinheta'")
RELOGIO += 8 * 3600
toca(sessao(EDGE, "Aurora Sul - Clipe (Official Video)", "Aurora Sul", 220, 130), ate=0)
check(um("SELECT ouvida FROM tocadas ORDER BY id DESC")[0] < 220, "o computador dormindo não conta como música")
h = pede("/api/musica/historico")[1]
check(h["tocou"][0]["titulo"] == "Clipe" and h["total"] == VELHAS + 3 and h["semana"]["artistas"][0][0] == "Aurora Sul", "o histórico mostra os nomes limpos e o resumo da semana")
i = h["tocou"][0]["id"]
pede(f"/api/musica/historico/{i}/tirar", "POST")
check(pede("/api/musica/historico")[1]["total"] == VELHAS + 2 and um("SELECT count(*) FROM tocadas WHERE id=?", i)[0] == 1 and sum(m["ouviu"] for m in pede("/api/arquivo")[1]["meses"]) == VELHAS + 2, "tirar do histórico esconde, sem apagar")
pede(f"/api/musica/historico/{i}/devolver", "POST")
check(pede("/api/musica/historico")[1]["total"] == VELHAS + 3 and pede("/api/musica/historico/9999/tirar", "POST")[0] == 400, "e dá para devolver")

print("Letra por gravação")
RELOGIO = time.time()


def ouvir(*s):
    toca(*s, ate=4, passo=2, desde=time.time() - 4)
    achar()
    mu.olhar(time.time())
    achar()  # o que a dúvida virou
    return pede("/api/musica")[1]


t = ouvir(mare(pos=10))
check(t["letra"]["estado"] == "achou" and t["letra"]["linhas"][2] == [10.0, "Verso de teste número 2"] and t["letra"]["id"] == 1, "a letra com o tempo de cada verso")
check(t["disco"]["disco"] == "Cartas ao Litoral" and t["disco"]["ano"] == 2019 and t["disco"]["tipo"] == "álbum", "o disco certo: nem a coletânea, nem o single, e com o ano do primeiro lançamento")
d = discos.procurar("Só em Coletânea", "Aurora Sul", "", 0, False)
check(d["disco"] == "" and d["artista_id"] == MBID and discos.procurar("Maré", "Aurora Sul", "Disco Desconhecido", 200, False)["disco"] == "", "sem certeza do disco, a Estante não diz nenhum")
check(t["artista"]["lugar"] == "Recife" and t["artista"]["pais"] == "BR" and t["artista"]["de"] == 2012 and set(t["artista"]["links"]) == {"Página oficial", "MusicBrainz"}, "quem canta, só com endereços https")
check(t["vezes"]["artista"] == 3 and t["vezes"]["musica"] == 2, "quantas vezes você já ouviu")
check(t["faixa"]["capa"]["largura"] == 300 and pede(t["faixa"]["capa"]["src"])[1] == png(), "a capa vem do próprio programa, com a cor dela")
k = len(PEDIDOS)
ouvir(mare(pos=30))
check(len(PEDIDOS) == k, "da segunda vez, nada é pedido à internet")
t = ouvir(sessao(SPOT, "Maré (Ao Vivo)", "Aurora Sul", 260, 5, album="Ao Vivo"))
check(t["letra"]["id"] == 2 and t["letra"]["linhas"], "a gravação ao vivo tem a letra dela")
t = ouvir(sessao(SPOT, "Maré", "Aurora Sul", 260.4, 5, album="Outro"))
check(t["letra"]["id"] == 2 and um("SELECT count(*) FROM faixas WHERE nome='aurora sul|mare'")[0] == 2, "mesmo nome com outra duração é outra gravação, com outra letra")
t = ouvir(sessao(SPOT, "Relva", "Inês", 200, 5, album="Relva"))
check(t["letra"]["estado"] == "achou" and t["letra"]["linhas"] is None and t["letra"]["outra_gravacao"], "letra só de outra duração aparece inteira, sem fingir que acompanha")
ch = {"chave": t["faixa"]["chave"]}
op = pede(f"/api/musica/letra/opcoes?chave={ch['chave']}&busca=Relva")[1]
check([x["id"] for x in op] == [6] and pede("/api/musica/letra", "POST", {**ch, "id": 6})[0] == 200 and pede("/api/musica")[1]["letra"]["linhas"], "se a pessoa escolhe essa letra, ela acompanha")
pede("/api/musica/atraso", "POST", {**ch, "atraso": -1.5})
check(pede("/api/musica")[1]["atraso"] == -1.5 and pede("/api/musica/atraso", "POST", {**ch, "atraso": 500})[0] == 400, "o acerto do tempo fica guardado para esta gravação")
check(ouvir(sessao(SPOT, "Só Texto", "Aurora Sul", 180, album="D"))["letra"]["linhas"] is None and ouvir(sessao(SPOT, "Sem Voz", "Aurora Sul", 150, album="D"))["letra"]["estado"] == "instrumental", "sem o tempo dos versos e instrumental são ditos como são")
check(ouvir(sessao(SPOT, "Teste", "Aurora Sul", 100, album="D"))["letra"]["estado"] == "nao_achou", "letra de uma linha só não conta")
a, b = ouvir(sessao(SPOT, "夜の歌", "歌手", 210, album="夜")), ouvir(sessao(SPOT, "朝の歌", "歌手", 210, album="朝"))
check(a["letra"].get("id") == 7 and b["letra"]["estado"] == "nao_achou", "duas músicas em japonês não dividem a mesma letra")
check(letras.ler_lrc("[offset:500]\n[00:10.00][00:20.00] oi\n[00:05.0]<00:05.10>antes")[:2] == [[4.5, "antes"], [9.5, "oi"]], "o formato das letras: ajuste geral, verso repetido e marcas por palavra")
t = ouvir(sessao(EDGE, "Fulano - Alguma Coisa", "Canal Qualquer", 200))
check(t["faixa"]["tipo"] == "musica" and t["letra"]["id"] == 5, "a dúvida virou música porque a letra confirmou, com a mesma duração")
check(ouvir(sessao(EDGE, "Fulano - Alguma Coisa", "Canal Qualquer", 500))["faixa"]["tipo"] == "video", "e com outra duração não confirma")
k = len(PEDIDOS)
t = ouvir(sessao(EDGE, "Meu vídeo de família", "Fulana", 300))
check(t["faixa"]["tipo"] == "video" and "letra" not in t and len(PEDIDOS) == k, "o nome de um vídeo comum nunca sai do computador")
v = {"chave": t["faixa"]["chave"]}
pede("/api/musica/e-musica", "POST", {**v, "sim": True})
check(pede("/api/musica")[1]["faixa"]["tipo"] == "musica" and pede("/api/musica/e-musica", "POST", {**v, "sim": None})[0] == 200 and pede("/api/musica")[1]["faixa"]["tipo"] == "video", "Isto é música vale para o canal, e dá para desfazer")
mu._querem.clear()
k = len(PEDIDOS)
t = ouvir(sessao(EDGE, "Aurora Sul - Disco Inteiro (Full Album)", "Aurora Sul", 2700))
check(t["faixa"]["tipo"] == "musica" and t["letra"]["estado"] == "comprida" and len(PEDIDOS) == k, f"um disco inteiro não manda o nome para a internet {t['faixa']['tipo'], t.get('letra'), PEDIDOS[k:]}")
t = ouvir(sessao("tocador-novo.exe", "Nome Solto", "Alguém", 200))
v = {"chave": t["faixa"]["chave"], "programa": True}
era = t["faixa"]["tipo"], t["faixa"]["programa"]
pede("/api/musica/e-musica", "POST", {**v, "sim": True})
check(era == ("video", False) and pede("/api/musica")[1]["faixa"]["tipo"] == "musica" and ouvir(sessao("tocador-novo.exe", "Outro Nome", "Outra Pessoa", 200))["faixa"]["tipo"] == "musica", "dizer que um programa é de música vale para tudo o que ele tocar")
check(pede("/api/musica/atraso", "POST", {"chave": "outra", "atraso": 1})[0] == 400, "um pedido sobre uma música que já passou não mexe na atual")

print("Internet com problema")
ERRO[0] = OSError("sem internet")
t = ouvir(sessao(SPOT, "Nova Um", "Alguém", 190, album="D"))
check(t["letra"]["estado"] == "erro" and not um("SELECT letra FROM faixas WHERE titulo='Nova Um'"), "sem internet: avisa, e não guarda que não existe")
with est.banco.gravar() as g:
    g.execute("INSERT INTO letras VALUES ('zz', ?)", (json.dumps({"estado": "achou", "titulo": "Nova Dois", "artista": "Alguém", "texto": "um\ndois", "linhas": [[1, "um"]]}),))
t = ouvir(sessao(SPOT, "Nova Dois", "Alguém", 190, album="D"))
check(t["letra"]["guardada"] and t["letra"]["linhas"] is None, "a letra que já existia na Estante 2 aparece enquanto isso, sem tempo")
ERRO[0] = urllib.error.HTTPError("x", 429, "calma", {"Retry-After": "120"}, None)
ouvir(sessao(SPOT, "Nova Tres", "Alguém", 190, album="D"))
ERRO[0], k = None, len(PEDIDOS)
ouvir(sessao(SPOT, "Nova Quatro", "Alguém", 190, album="D"))
check(len(PEDIDOS) == k and letras.LRCLIB.livre_em > time.time() + 60, "quando o serviço pede para esperar, a Estante espera")
letras.LRCLIB.livre_em = discos.MB.livre_em = 0
vezes = []


def cheio(url, de=baixar):
    vezes.append(url)
    if len(vezes) < 3:
        raise urllib.error.HTTPError(url, 503, "cheio", {"Retry-After": "0"}, None)
    return de(url)


rede.baixar = cheio
check(discos.procurar("Maré", "Aurora Sul", "", 200, False)["disco"] == "Cartas ao Litoral" and len(vezes) == 4, "serviço cheio: insiste poucas vezes")
rede.baixar = lambda url: baixar(url) if "/artist/" not in url else (_ for _ in ()).throw(OSError("caiu"))
with est.banco.gravar() as g:
    g.execute("DELETE FROM artistas")
    g.execute("UPDATE faixas SET disco=NULL")
t = ouvir(mare(pos=10))
caiu = t["disco"]["ano"] == 2019 and t["artista"] is None
rede.baixar = baixar
mu.falhas.clear()
check(caiu and ouvir(mare(pos=20))["artista"]["nome"] == "Aurora Sul", "se só o artista não chega, o disco fica e o artista é pedido depois")
k = len(PEDIDOS)
pede("/api/musica/ajustes", "PUT", {"internet": False})
t = ouvir(sessao(SPOT, "Nova Cinco", "Alguém", 190, album="D"))
check(len(PEDIDOS) == k and t["letra"]["estado"] == "sem_internet", "com a procura desligada, nada sai")
pede("/api/musica/ajustes", "PUT", {"internet": True, "ligado": False})
painel.ler = lambda q: check(False, "desligado não pode ler o painel")
mu.olhar()
check(pede("/api/musica")[1]["faixa"] is None, "desligado, o painel nem é lido")
painel.ler = ler
pede("/api/musica/ajustes", "PUT", {"ligado": True})
check(pede("/api/musica/ajustes", "PUT", {"genius_key": "x"})[0] == 400 and rede.AGENTE.startswith("Estante/") and rede.CONTATO in rede.AGENTE, "só as opções que existem, e os pedidos dizem quem pergunta")

print("Botões e páginas")
t = ouvir(mare(pos=10))
ch = {"chave": t["faixa"]["chave"]}
check(pede("/api/musica/controle", "POST", {"acao": "posicao", "segundos": 42})[0] == 200 and COMANDOS[-1] == (SPOT, "posicao", 42), "pular para um verso vai para o programa certo")
ACEITA[0] = False
check("não aceitou" in pede("/api/musica/controle", "POST", {"acao": "proximo"})[1]["erro"] and pede("/api/musica/controle", "POST", {"acao": "apagar"})[0] == 400, "botão recusado é avisado")
ACEITA[0] = True
pede("/api/musica/genius", "POST", ch)
check(PAGINAS[-1] == "https://genius.com/search?q=Mar%C3%A9+Aurora+Sul", "o Genius abre no navegador, e a Estante não lê a letra de lá")
servico.no_genius = lambda chave, nome, artista: "https://genius.com/Aurora-sul-mare-lyrics" if chave else ""
pede("/api/musica/genius", "POST", ch)
tem = um("SELECT count(*) FROM segredos WHERE chave='tocando.genius_key'")[0]
check(PAGINAS[-1] == ("https://genius.com/Aurora-sul-mare-lyrics" if tem else "https://genius.com/search?q=Mar%C3%A9+Aurora+Sul"), "com a chave de quem tiver, abre a página certa")
pede("/api/musica/pagina", "POST", {"nome": "Página oficial"})
check(PAGINAS[-1] == "https://aurora.example/" and pede("/api/musica/pagina", "POST", {"nome": "https://outro.example"})[0] == 400, "páginas de quem canta: só as que estão guardadas")

print("Trazer os dados de novo")
mu.guardar()
total, faixas = um("SELECT count(*) FROM tocadas")[0], um("SELECT count(*) FROM faixas")[0]
x = um("SELECT * FROM tocadas WHERE aqui ORDER BY id LIMIT 1")
pede(f"/api/musica/historico/{x['id']}/tirar", "POST")
m = json.loads((velha / "musicas.json").read_text("utf-8"))
m.append({"t": int(x["em"]) + 3, "k": x["chave"], "titulo": x["titulo"], "artista": x["artista"], "fonte": "Spotify", "dur": 200})  # as duas Estantes abertas juntas
(velha / "musicas.json").write_text(json.dumps(m), "utf-8")
est.relatorio = None
pede("/api/trazer", "POST")
esperar(lambda: est.relatorio and not est.trazendo, 20)
check(est.relatorio["certo"] and um("SELECT count(*) FROM tocadas")[0] == total and um("SELECT count(*) FROM tocadas WHERE tirada")[0] == 1, "o que tocou na Estante 3 fica, sem repetir o que as duas anotaram, e o que você tirou continua fora")
check(um("SELECT count(*) FROM faixas")[0] == faixas and um("SELECT atraso FROM faixas WHERE titulo='Relva'")[0] == -1.5 and um("SELECT count(*) FROM artistas")[0] == 1, "letras, acertos de tempo, discos e artistas também")
toca(mare(pos=100), ate=40, desde=time.time() - 40)
check(um("SELECT count(*) FROM tocadas")[0] <= total + 1, "a música que tocava durante a troca segue contando")

print("A sala, no navegador")
from playwright.sync_api import sync_playwright  # noqa: E402
from werkzeug.serving import make_server  # noqa: E402
srv = make_server("127.0.0.1", 0, app, threaded=True)
srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
FOTOS = RAIZ.parent / "telas"
FOTOS.mkdir(exist_ok=True)
with sync_playwright() as p:
    nav = p.chromium.launch()
    ctx = nav.new_context(viewport={"width": 1320, "height": 860}, color_scheme="light")
    pg = ctx.new_page()
    erros = []
    pg.on("pageerror", lambda e: erros.append(str(e)))
    pg.on("console", lambda m: m.type == "error" and "400" not in m.text and erros.append(m.text))
    foto = lambda n: pg.screenshot(path=str(FOTOS / f"m-{n}.png"))

    def ate(js, porque):
        for _ in range(150):
            if pg.evaluate(js):
                return check(True, porque)
            pg.wait_for_timeout(40)
        foto("falhou")
        check(False, porque)

    ouvir(mare(pos=21))
    pg.goto(f"http://127.0.0.1:{srv.server_port}/")
    ate("document.querySelector('.pe-pag .v')?.textContent.startsWith('Verso de teste número')", "em qualquer tela, o rodapé mostra a música e o verso de agora")
    pg.wait_for_timeout(300)
    foto("1-rodape")
    pg.click(".pe-pag .f")
    ate("document.querySelector('.letra .ja')?.textContent.startsWith('Verso de teste número')", "a sala abre com o verso de agora em destaque")
    check(not pg.is_visible(".pe-pag") and "Cartas ao Litoral, 2019" in pg.inner_text(".sala") and "Recife, Brasil" in pg.inner_text("aside") and "Aurora Sul" in pg.inner_text(".sala .quem"), "o disco, o ano e de onde é quem canta")
    ate("document.querySelector('.sala img').naturalWidth === 300", "a capa inteira")
    pg.wait_for_timeout(500)
    foto("2-sala-clara")
    pg.evaluate("document.querySelector('.programa').scrollIntoView()")
    foto("2-sobre")
    pg.evaluate("document.querySelector('main').scrollTop = 0")
    i = pg.evaluate("+document.querySelector('.letra .ja').dataset.verso")
    ate(f"+document.querySelector('.letra .ja').dataset.verso === {i + 1}", "a letra anda sozinha")
    pg.click("[data-verso='8']")
    ate("document.querySelector('.letra .ja').dataset.verso === '8'", "clicar num verso pula para ele")
    check(COMANDOS[-1][1] == "posicao" and 40 <= COMANDOS[-1][2] < 40.2, "e o programa recebe o ponto certo")
    pg.keyboard.press("ArrowDown")
    check(pg.evaluate("document.activeElement.dataset.verso") == "9" and pg.locator(".letra button[tabindex='0']").count() == 1, "as setas andam pelos versos, e o Tab passa pela letra uma vez só")
    pg.click("text=Letra mais tarde")
    pg.wait_for_selector("text=Letra 0,5 s mais tarde")
    check(pg.evaluate("document.activeElement.textContent") == "Letra mais tarde", "acertar o tempo mantém o foco no botão")
    pg.hover(".letra")
    pg.mouse.wheel(0, -900)
    pg.wait_for_selector("[data-volta]:visible")
    pg.click("[data-volta]")
    pg.wait_for_selector("[data-volta]", state="hidden")
    check(True, "rolar a letra solta ela, e um botão volta para a linha atual")
    pg.click(".sala [data-ctl=meio]")
    check(esperar(lambda: COMANDOS[-1][1] == "pausar", 5), "o botão do meio pausa")
    pg.evaluate("window.sala = document.querySelector('.sala')")
    ouvir(mare(pos=60, status="pausado"))
    ate("document.querySelector('.sala [data-ctl=meio]').getAttribute('aria-label') === 'Tocar'", "o botão vira Tocar")
    check(pg.evaluate("window.sala.isConnected"), "e pausar não refaz a tela")
    pg.evaluate("location.hash = '#/ajustes'")
    pg.wait_for_selector("#tema")
    pg.select_option("#tema", "escuro")
    pg.evaluate("location.hash = '#/musica'")
    pg.wait_for_selector(".sala h1")
    pg.wait_for_timeout(300)
    foto("3-sala-escura")
    ouvir(sessao(SPOT, "Relva", "Inês", 200, 5, album="Relva"))
    ate("document.querySelector('.sala h1')?.textContent === 'Relva'", "trocou a música, trocou a sala")
    pg.click("text=Escolher outra letra")
    pg.wait_for_selector("#folha [data-usar-letra]")
    foto("4-outra-letra")
    pg.click("#folha [data-usar-letra]")
    pg.wait_for_selector("#folha", state="hidden")
    ouvir(sessao(SPOT, "<b>Sem</b> Letra", "Alguém & Cia", 170, 5, album="D"))
    pg.wait_for_selector("text=Esta música não tem letra aqui")
    check(pg.inner_text(".sala h1") == "<b>Sem</b> Letra", "sem letra: diz o porquê, e o nome com sinais aparece como texto")
    foto("5-sem-letra")
    ouvir(sessao(SPOT, "Anúncio", "Marca", 20))
    pg.wait_for_selector(".sala h1:text-is('Propaganda')")
    ouvir(sessao(EDGE, "Meu vídeo de família", "Fulana", 300))
    pg.wait_for_selector("text=Vídeos comuns não entram no histórico")
    pg.click("text=Isto é música")
    pg.wait_for_selector(".sala h1:text-is('Meu vídeo de família')")
    pg.click(".recado >> text=Desfazer")
    pg.wait_for_selector("text=Vídeos comuns não entram no histórico")
    check(True, "propaganda e vídeo aparecem como são, com o Isto é música e o desfazer")
    foto("6-video")
    pg.set_viewport_size({"width": 1320, "height": 420})
    pg.route("**/api/musica/historico", lambda rota: (pg.wait_for_timeout(300), rota.continue_()))
    est.avisos.mandar("tocou")  # a tela começa a se atualizar, e a pessoa rola enquanto isso
    with pg.expect_response("**/api/musica/historico"):
        pg.wait_for_timeout(150)
        pg.evaluate("document.querySelector('main').scrollTop = 180")
    pg.wait_for_timeout(300)
    check(pg.evaluate("document.querySelector('main').scrollTop") == 180, "a tela se atualiza sem desfazer a rolagem de quem está lendo")
    pg.unroute("**/api/musica/historico")
    pg.set_viewport_size({"width": 1320, "height": 860})
    q = pg.locator(".toca").count()
    pg.locator("[data-tirar-toca]").first.click()
    try:
        pg.wait_for_selector(".recado:has-text('Tirada')", timeout=9000)
    except Exception:
        print("na tela:", pg.inner_text("main")[:300], "| recado:", pg.inner_text("#avisos"), "| foco:", pg.evaluate("document.activeElement.outerHTML.slice(0, 150)"), "| erros:", erros)
        raise
    ate(f"document.querySelectorAll('.toca').length === {q - 1}", "tirar uma música do histórico")
    pg.click(".recado >> text=Desfazer")
    ate(f"document.querySelectorAll('.toca').length === {q}", "e desfazer")
    PAINEL[:] = []
    mu.olhar(time.time())
    pg.wait_for_selector("text=Nada tocando agora")
    ouvir(mare(pos=21))
    pg.wait_for_selector(".sala")
    for w in (1000, 700, 420):
        pg.set_viewport_size({"width": w, "height": 820})
        pg.wait_for_timeout(200)
        foto(f"7-largura-{w}")
        check(pg.evaluate("document.documentElement.scrollWidth <= innerWidth && document.querySelector('main').scrollWidth <= document.querySelector('main').clientWidth"), f"cabe em {w} pontos de largura")
    pg.click("[data-mu-liga=ligado]")
    pg.wait_for_selector("text=A Estante não está acompanhando")
    check(True, "dá para desligar tudo na própria página")
    check(not erros, f"nenhum erro na página {erros[:3]}")
    nav.close()
fim()

"""Um motor de mentira, que fala como o de verdade, e um repositório de mentira neste computador. Os "pacotes" são arquivos JSON."""
import base64
import hashlib
import http.server
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

CHAVE, OUTRA = "ab" * 32, "cd" * 32


def pacote(nome="um", codigo=1, chave=CHAVE, **k):
    return json.dumps({"pacote": f"ext.de.{nome}", "versao": f"1.6.{codigo}", "codigo": codigo, "nome": f"Fonte {nome}", "lib": "1.6", "adulto": False, "chaves": [chave], "permissoes": [], "faltam": [],
                       "fontes": [{"id": str(int(hashlib.sha256(nome.encode()).hexdigest()[:15], 16)), "nome": f"Fonte {nome}", "idioma": "pt-BR", "recentes": True, "campos": True, "endereco": k.get("site") or "https://site.exemplo"}], **k}).encode()


def fonte_id(nome):
    return json.loads(pacote(nome))["fontes"][0]["id"]


class Repositorio:
    def __init__(self, chave=CHAVE):
        self.chave, self.pacotes, self.pedidos, self.troca = chave, {}, [], {}
        eu = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                eu.pedidos.append(self.path)
                if self.path == "/volta":
                    self.send_response(302)
                    self.send_header("Location", "/volta")
                    return self.end_headers()
                b = eu.troca.get(self.path) or (eu.indice() if self.path == "/index.json" else eu.pacotes.get(self.path[1:]))
                self.send_response(200 if b else 404)
                self.end_headers()
                self.wfile.write(b or b"")

            def log_message(self, *a):
                pass
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_port}/index.json"

    def indice(self):
        exts = []
        for a, b in self.pacotes.items():
            p = json.loads(b)
            exts.append({"name": p["nome"], "packageName": p.get("diz", p["pacote"]), "resources": {"jarUrl": a}, "extensionLib": p["lib"], "versionCode": p["codigo"], "versionName": p["versao"],
                         "contentWarning": p.get("aviso", 1), "sources": [{"id": f["id"], "name": f["nome"], "language": f["idioma"]} for f in p["fontes"]]})
        return json.dumps({"name": "Repositório <b>de teste</b>", "signingKey": self.chave, "extensionList": {"extensions": exts}}).encode()


class Falso:
    """O processo, com o mesmo formato do Preso."""

    def __init__(self, troca):
        Path(troca).mkdir(parents=True, exist_ok=True)
        self.p = subprocess.Popen([sys.executable, __file__, str(troca)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.entrada, self.saida, self.erros, self.pid = self.p.stdin, self.p.stdout, self.p.stderr, self.p.pid

    def matar(self):
        self.p.kill()


# -------------------------------------------------------------------- o motor
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAHgAAACqCAIAAADp8ByhAAABi0lEQVR4nO3SQQ0AIAADMUANShCBfyGo4F6tgSWXzX3P4L8VbCB0x6MjQkeEjggdEToidEToiNARoSNCR4SOCB0ROiJ0ROiI0BGhI0JHhI4IHRE6InRE6IjQEaEjQkeEjggdEToidEToiNARoSNCR4SOCB0ROiJ0ROiI0BGhI0JHhI4IHRE6InRE6IjQEaEjQkeEjggdEToidEToiNARoSNCR4SOCB0ROiJ0ROiI0BGhI0JHhI4IHRE6InRE6IjQEaEjQkeEjggdEToidEToiNARoSNCR4SOCB0ROiJ0ROiI0BGhI0JHhI4IHRE6InRE6IjQEaEjQkeEjggdEToidEToiNARoSNCR4SOCB0ROiJ0ROiI0BGhI0JHhI4IHRE6InRE6IjQEaEjQkeEjggdEToidEToiNARoSNCR4SOCB0ROiJ0ROiI0BGhI0JHhI4IHRE6InRE6IjQEaEjQkeEjggdEToidEToiNARoSNCR4SOCB0ROiJ0ROiI0BGhI0JHhI4IHRE6InRE6NF4fTUCHDziz28AAAAASUVORK5CYII=")


def motor(troca):
    trava, vivos, tuneis, prefs, cancelados, passes = threading.Lock(), {}, {}, {}, set(), {}

    def manda(m):
        with trava:
            sys.stdout.write((m if isinstance(m, str) else json.dumps(m)) + "\n")
            sys.stdout.flush()

    def falha(i, c, d=""):
        manda({"id": i, "falha": {"codigo": c, "detalhe": d}})

    def fazer(i, faz, d, prazo=30):
        if faz in ("verificar", "carregar"):
            p = json.loads(Path(d["arquivo"]).read_bytes())
            if faz == "verificar":
                return manda({"id": i, "fim": {k: v for k, v in p.items() if k != "fontes"}})
            if d["chave"] not in p["chaves"]:
                return falha(i, "recusado", "assinatura")
            if p.get("quebra"):
                return falha(i, "incompativel", "falta uma classe")
            for f in p["fontes"]:
                vivos[f["id"]] = p
                prefs.setdefault("source_" + f["id"], {}).update((d.get("preferencias") or {}).get("source_" + f["id"], {}))
            return manda({"id": i, "fim": p["fontes"]})
        if faz == "descarregar":
            for k in [k for k, p in vivos.items() if p["pacote"] == d["pacote"]]:
                del vivos[k]
            return manda({"id": i, "fim": True})
        if faz == "confirmado":
            passes[d["pacote"]] = d
            return manda({"id": i, "fim": True})
        f = d.get("fonte")
        if faz == "endereco" and f in vivos:
            return manda({"id": i, "fim": vivos[f].get("site") or "https://site.exemplo"})
        if vivos.get(f, {}).get("morre"):  # [código, detalhe, prova], do jeito que o motor manda
            c, det, pr = vivos[f]["morre"]
            return manda({"id": i, "falha": {"codigo": c, "detalhe": det, "prova": pr}})
        if vivos.get(f, {}).get("jeito") == "entre":  # como as extensões pedem para a pessoa ir ao site
            return falha(i, "extensao", "Log in via WebView to read.")
        if f in vivos and vivos[f].get("pede") and faz in ("buscar", "populares", "obra", "paginas", "imagem"):  # o site pede verificação no navegador
            tem = passes.get(vivos[f]["pacote"]) or {"passes": []}
            if vivos[f]["pede"] == "sempre" or not any(x["valor"] == "sim" for x in tem["passes"]) or not tem.get("nome"):
                return falha(i, "verificacao", "https://site.exemplo/lista?" + faz)
        if f not in vivos:
            return falha(i, "desligada")
        minhas = prefs["source_" + f]
        if faz in ("buscar", "populares"):
            t, jeito = d.get("texto") or "", vivos[f].get("jeito")
            if jeito == "erro":
                return falha(i, "http")
            if jeito in ("lenta", "muda"):
                ate = time.time() + (.8 if jeito == "lenta" else prazo)
                while time.time() < ate:
                    if i in cancelados:
                        return falha(i, "cancelado")
                    time.sleep(.02)
                if jeito == "muda":
                    return falha(i, "prazo")
            if t == "nada" or jeito == "outro nome" and t != "Paper Tower":
                return manda({"id": i, "fim": {"obras": [], "mais": False}})
            if t == "morre":
                os._exit(3)
            if t == "trava":
                return
            if t == "lixo":
                return manda("isto não é uma resposta")
            if t == "enorme":
                return manda("x" * (9 << 20))
            if t == "verifica":
                return falha(i, "verificacao", "site.exemplo")
            if t == "falta":
                return falha(i, "extensao", "Preencha o <b>endereço</b>")
            if t == "lento":
                ate = time.time() + 15
                while time.time() < ate and i not in cancelados:
                    time.sleep(.02)
                return falha(i, "cancelado")
            if t.startswith("tunel "):
                ip, porta = t[6:].rsplit(":", 1)
                tuneis[i] = {"tem": threading.Event(), "b": b""}
                manda({"tunel": i, "abre": ip, "porta": int(porta)})
                tuneis[i]["tem"].wait(5)
                if "erro" in tuneis[i]:
                    return falha(i, "rede", tuneis[i]["erro"])
                manda({"tunel": i, "b": base64.b64encode(b"GET /index.json HTTP/1.0\r\n\r\n").decode()})
                while "fim" not in tuneis[i]:
                    time.sleep(.01)
                t = "veio " + str(len(tuneis[i]["b"]))
            obras = [{"url": f"/obra/{n}", "titulo": f"{t or 'Mais lida'} {n} <img src=x onerror=alert(1)>", "capa": "https://capa/x.png", "memo": {"n": n}} for n in range(3)]
            obras[0]["titulo"] += f" processo {os.getpid()}"
            return manda({"id": i, "fim": {"obras": obras, "mais": d.get("pagina", 1) < 2}})
        if faz == "obra":
            o = d["obra"]
            memo = o.get("memo") or {}
            quais = {"mais": (5, 4, 3, 2, 1), "vazia": (), "menos": (5, 4, 3)}.get(memo.get("modo"), (3, 2, 1))
            if memo.get("modo") == "caiu":
                return falha(i, "rede")
            caps = [{"url": f"/cap/{n}", "nome": f"Capítulo {n}", "numero": str(n), "data": "ruim" if memo.get("ruim") else 1780000000000, "trancado": n == 3, "memo": {}} for n in quais]
            return manda({"id": i, "fim": {"obra": {**o, "titulo": f"Obra {o['memo']['n']}", "descricao": "Um texto<br>com <script>mal()</script> marcas.", "autor": "Alguém", "generos": ["Ação"]}, "endereco": "https://site/obra", "capitulos": caps}})
        if faz == "paginas":
            return manda({"id": i, "fim": [{"url": "/p/1", "imagem": None}, {"url": "/p/2", "imagem": None}]})
        if faz == "imagem":
            a = Path(troca, d["nome"])
            if d["url"] == "html":
                a.write_text("<html><script>1</script>")
            elif d["url"].startswith("atalho "):
                os.link(d["url"][7:], a)
            else:
                a.write_bytes(PNG)
            return manda({"id": i, "fim": {"arquivo": d["nome"], "bytes": 1, "tipo": "image/svg+xml"}})
        if faz == "campos":
            return manda({"id": i, "fim": [{"chave": "endereco", "titulo": "Endereço", "tipo": "texto", "valor": minhas.get("endereco")}, {"chave": "senha", "titulo": "Senha", "tipo": "senha", "preenchido": bool(minhas.get("senha"))},
                                           {"chave": "dados", "titulo": "Menos dados", "tipo": "sim", "valor": minhas.get("dados", False)}]})
        if faz == "preencher":
            minhas[d["chave"]] = d["valor"]
            manda({"preferencias": "source_" + f, "valores": minhas})
            return manda({"id": i, "fim": True})
        falha(i, "extensao", faz)

    manda({"ola": {"protocolo": 1, "motor": "falso", "libs": ["1.6"]}})
    print("motor de mentira ligado", file=sys.stderr, flush=True)
    for linha in sys.stdin:
        m = json.loads(linha)
        if "cancela" in m:
            cancelados.add(m["cancela"])
        elif "tunel" in m:
            t = tuneis[m["tunel"]]
            t["b"] += base64.b64decode(m.get("b", ""))
            t.update({k: m[k] for k in ("erro", "fim") if k in m})
            t["tem"].set()
        else:
            threading.Thread(target=fazer, args=(m["id"], m["faz"], m["dados"], m.get("prazo_ms", 30000) / 1000), daemon=True).start()


if __name__ == "__main__":
    motor(sys.argv[1])

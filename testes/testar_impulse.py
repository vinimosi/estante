"""Impulse nativo na Estante 3: download verificado por SHA-256, atualização automática (inclusive adiada
quando o Impulse está aberto), comando --launch / --game, catálogo de trainers e rotas/UI."""
import hashlib
import http.server
import io
import json
import threading
import zipfile
from pathlib import Path

from apoio import RAIZ, check, fim, montar_antiga
from estante3.jogos import impulse
from estante3.nucleo import conversao
from estante3.servidor import criar


def fazer_zip(conteudo):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("Impulse.exe", conteudo)
    return buf.getvalue()


ZIP_15 = fazer_zip(b"MZ-IMPULSE-0.15.0")
ZIP_16 = fazer_zip(b"MZ-IMPULSE-0.16.0")
ZIP_17 = fazer_zip(b"MZ-IMPULSE-0.17.0")
SHA_15 = hashlib.sha256(ZIP_15).hexdigest()
SHA_16 = hashlib.sha256(ZIP_16).hexdigest()

estado_srv = {"versao": "v0.15.0", "zip": ZIP_15, "sha": SHA_15, "api_403": False}


class Servidor(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/release":
            if estado_srv["api_403"]:
                self.send_response(403)
                return self.end_headers()
            corpo = json.dumps({
                "tag_name": estado_srv["versao"],
                "assets": [{
                    "name": "Impulse.zip",
                    "browser_download_url": f"http://127.0.0.1:{self.server.server_port}/Impulse.zip",
                    "digest": f"sha256:{estado_srv['sha']}",
                }],
            }).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)
        elif self.path == "/releases/latest":
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{self.server.server_port}/releases/tag/{estado_srv['versao']}")
            self.end_headers()
        elif self.path.startswith("/releases/tag/"):
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")
        elif self.path in ("/Impulse.zip", f"/releases/download/{estado_srv['versao']}/Impulse.zip"):
            b = estado_srv["zip"]
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
        elif self.path == "/catalog.json":
            cat = json.dumps({
                "titles": {"t1": {"name": "Portal 2"}},
                "games": {"g1": {"id": "g1", "titleId": "t1", "platformId": "steam", "correlationIds": ["steam:620"], "trainer": {"cheatCount": 12}}},
            }).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(cat)))
            self.end_headers()
            self.wfile.write(cat)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Servidor)
srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_port}"

velha, nova = montar_antiga(), RAIZ / "nova"
conversao.trazer(velha, nova, lambda *a: None, lambda: None)
app = criar(nova, velha)
impulse.RELEASES_URL = BASE + "/release"
impulse.RELEASES_WEB = BASE + "/releases/latest"
impulse.CATALOGO_URL = BASE + "/catalog.json"

print("Download verificado e atualização automática do Impulse")
check(not impulse.pasta() and not impulse.exe(), "começa sem Impulse instalado")

# SHA-256 inválido é recusado
estado_srv["sha"] = "0" * 64
r_ruim = impulse.garantir(forcar=True)
check(not r_ruim["ok"] and not impulse.exe(), "recusa download quando SHA-256 não confere")

# Download válido v0.15.0
estado_srv["sha"] = SHA_15
r1 = impulse.garantir(forcar=True)
check(r1["ok"] and r1["atualizou"] and r1["versao"] == "0.15.0", f"baixa e instala Impulse 0.15.0: {r1}")
check(Path(impulse.exe()).read_bytes() == b"MZ-IMPULSE-0.15.0" and impulse.versao() == "0.15.0", "extrai somente Impulse.exe e grava versão")

# Sem versão nova, não baixa de novo
r_igual = impulse.garantir(forcar=True)
check(r_igual["ok"] and not r_igual["atualizou"] and r_igual["versao"] == "0.15.0", "na mesma versão não reinstala")

# Nova versão v0.16.0 com Impulse rodando: adia a troca até fechar
estado_srv.update(versao="v0.16.0", zip=ZIP_16, sha=SHA_16)
rodando_real = impulse._rodando
impulse._rodando = lambda caminho=None: True
r_adiado = impulse.garantir(forcar=True)
check(r_adiado["ok"] and r_adiado["adiado"] and not r_adiado["atualizou"], f"com Impulse aberto, baixa e adia a troca: {r_adiado}")
check(Path(impulse.exe()).read_bytes() == b"MZ-IMPULSE-0.15.0" and (Path(impulse.pasta()) / "Impulse.exe.new").is_file(), "mantém executável em uso e deixa .new pronto")

# Quando o Impulse fecha, aplica automaticamente na próxima checagem
impulse._rodando = lambda caminho=None: False
r_trocou = impulse.garantir(forcar=False)
check(r_trocou["ok"] and impulse.versao() == "0.16.0" and Path(impulse.exe()).read_bytes() == b"MZ-IMPULSE-0.16.0", "ao fechar o Impulse, aplica a versão nova automaticamente")
impulse._rodando = rodando_real

# Fallback quando API do GitHub responde 403 (rate limit): usa /releases/latest
estado_srv.update(versao="v0.17.0", zip=ZIP_17, api_403=True)
r_fb = impulse.garantir(forcar=True)
check(r_fb["ok"] and r_fb["atualizou"] and impulse.versao() == "0.17.0" and Path(impulse.exe()).read_bytes() == b"MZ-IMPULSE-0.17.0", f"com 403 na API, atualiza via /releases/latest: {r_fb}")
estado_srv["api_403"] = False

print("Comandos --launch e --game e catálogo de trainers")
check(impulse.baixar(forcar=True), "baixa catálogo público de trainers")
t = impulse.trainer({"loja": "steam", "loja_id": "620", "exe": "", "pasta_jogo": r"D:\Jogos\Portal 2", "outras_fontes": []})
check(t and t["cheats"] == 12, f"identifica jogo com trainer no catálogo: {t}")
cmd_loja = impulse.comando_jogo({"loja": "steam", "loja_id": "620", "pasta_jogo": "D:/Jogos/Portal 2/"})
check(cmd_loja == [impulse.exe(), "--launch", r"store:steam:620@d:\jogos\portal 2"], f"monta --launch para jogo de loja: {cmd_loja}")

jogo_exe = RAIZ / "jogo_teste.exe"
jogo_exe.write_bytes(b"MZ")
cmd_pasta = impulse.comando_jogo({"loja": "", "exe": str(jogo_exe), "args": "-windowed -skip"})
check(cmd_pasta == [impulse.exe(), "--game", str(jogo_exe), "-windowed", "-skip"], f"monta --game para jogo sem loja: {cmd_pasta}")

print("Rotas HTTP da Estante para Impulse")
abertos = []
impulse.abrir = lambda cmd: abertos.append(cmd)
c = app.test_client()
hdr = {"X-Estante": "1"}
orig = c.get("/api/origens", base_url="http://127.0.0.1:8766", headers=hdr).get_json()
check(orig["wand"]["instalado"] is True and orig["wand"]["versao"] == "0.17.0", f"/api/origens reporta versão do Impulse: {orig['wand']}")
check(c.post("/api/impulse/abrir", base_url="http://127.0.0.1:8766", headers=hdr).status_code == 200 and abertos[-1] == [impulse.exe()], "/api/impulse/abrir chama Impulse.exe")
check(c.post("/api/impulse/atualizar", base_url="http://127.0.0.1:8766", headers=hdr).get_json()["versao"] == "0.17.0", "/api/impulse/atualizar verifica versão")
check(c.post("/api/impulse/abrir", base_url="http://127.0.0.1:8766").status_code == 403, "rota exige cabeçalho da própria interface da Estante")

app.estante._fechar()
fim()

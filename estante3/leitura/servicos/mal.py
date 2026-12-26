"""A conta do MyAnimeList. A pessoa entra no site dele, no navegador, e ele devolve a permissão para a Estante: a senha nunca passa por aqui.
Referência: https://myanimelist.net/apiconfig/references/authorization e /api/v2 (consultadas em 25/12/2026). Só existe PKCE "plain", e o programa não tem segredo."""
import re
import secrets
import threading
import time
import urllib.parse

from . import ForaDoAr, Recusou, Servico, Vencido, numero

ENTRADA, API = "https://myanimelist.net/v1/oauth2/", "https://api.myanimelist.net/v2"
LISTAS = {"reading": "Lendo", "plan_to_read": "Quero ler", "completed": "Terminado", "dropped": "Larguei", "on_hold": "Pausado"}
NOMES = {v: k for k, v in LISTAS.items()}
CAMPOS = "status,score,num_volumes_read,num_chapters_read"
TIPOS = {"manga": "Mangá", "manhwa": "Manhwa", "manhua": "Manhua", "novel": "Novel", "light_novel": "Novel", "one_shot": "Mangá", "doujinshi": "Doujinshi"}
PUBLICA = {"finished": "Completa", "currently_publishing": "Em andamento", "on_hiatus": "Em hiato", "discontinued": "Cancelada"}
CAPAS = re.compile(r"https://(cdn|api-cdn)\.myanimelist\.net/[\w./-]+$")
PRAZO = 600  # segundos para a pessoa entrar no site


class MyAnimeList(Servico):
    chave, nome, coluna, PAUSA = "mal", "MyAnimeList", "mal_id", 1.0

    def __init__(self, cofre):
        super().__init__(cofre)
        self._renova = threading.Lock()
        self._pedidos = {}  # estado -> (verificador, cliente, volta, até quando)

    # ------------------------------------------------------------ entrar
    def endereco(self, cliente, volta):
        agora = time.time()
        self._pedidos = {k: v for k, v in self._pedidos.items() if v[3] > agora}
        estado, chave = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
        self._pedidos[estado] = (chave, cliente, volta, agora + PRAZO)
        return ENTRADA + "authorize?" + urllib.parse.urlencode({"response_type": "code", "client_id": cliente, "state": estado, "redirect_uri": volta, "code_challenge": chave, "code_challenge_method": "plain"})

    def voltou(self, estado, codigo):
        """Só vale para uma entrada que a pessoa começou aqui, uma vez, e por dez minutos."""
        p = self._pedidos.pop(estado, None)
        if not p or p[3] < time.time() or not codigo:
            raise Recusou("Essa entrada venceu ou não foi pedida pela Estante. Comece de novo por lá.")
        try:
            self._guardar(self._ficha({"grant_type": "authorization_code", "code": codigo, "redirect_uri": p[2], "code_verifier": p[0]}, p[1]), p[1])
        except (Vencido, Recusou):
            raise Recusou("O MyAnimeList não confirmou a entrada. Confira o código do aplicativo e tente de novo.") from None
        return str(self._api("GET", "/users/@me").get("name") or "")

    def _ficha(self, corpo, cliente):
        return self._pedir("POST", ENTRADA + "token", urllib.parse.urlencode({"client_id": cliente, **corpo}).encode(), {"Content-Type": "application/x-www-form-urlencoded"})

    def _guardar(self, r, cliente):
        if not all(isinstance(r.get(k), str) and r[k] for k in ("access_token", "refresh_token")):
            raise ForaDoAr("sem acesso na resposta")
        a = {"acesso": r["access_token"], "renova": r["refresh_token"], "ate": time.time() + (numero(r.get("expires_in")) or 3600), "cliente": cliente}
        self.cofre.guardar(self.chave, a)
        return a

    def _renovar(self, velho):
        with self._renova:
            a = self.cofre.ler(self.chave)
            if not a:
                raise Vencido()
            if a["acesso"] != velho["acesso"]:  # outro pedido renovou enquanto este esperava
                return a
            try:
                return self._guardar(self._ficha({"grant_type": "refresh_token", "refresh_token": a["renova"]}, a["cliente"]), a["cliente"])
            except Recusou:
                raise Vencido() from None

    def sair(self):
        self.cofre.apagar(self.chave)  # ele não tem um pedido de saída: a permissão é retirada no site

    # ------------------------------------------------------------ pedidos
    def _api(self, metodo, caminho, campos=None):
        a = self.cofre.ler(self.chave)
        if not a:
            raise Vencido()
        renovei = a["ate"] < time.time() + 300
        if renovei:
            a = self._renovar(a)
        ir = lambda a: self._pedir(metodo, caminho if caminho.startswith("https:") else API + caminho, urllib.parse.urlencode(campos).encode() if campos else None,
                                   {"Authorization": "Bearer " + a["acesso"], **({"Content-Type": "application/x-www-form-urlencoded"} if campos else {})})
        try:
            return ir(a)
        except Vencido:
            if renovei:
                raise
            return ir(self._renovar(a))

    @staticmethod
    def _item(st, titulo=""):
        return {"lista": LISTAS.get(st.get("status")), "cap": numero(st.get("num_chapters_read")), "volume": numero(st.get("num_volumes_read")), "nota": numero(st.get("score")) or None, "titulo": titulo}

    def lista(self, parar=lambda: False):
        tudo, u, vistas = {}, f"/users/@me/mangalist?limit=1000&nsfw=true&fields=list_status{{{CAMPOS}}}", set()
        while u and not parar():
            r = self._api("GET", u)
            if not isinstance(r.get("data"), list):
                raise ForaDoAr("lista estranha")
            for x in r["data"]:
                tudo[int(x["node"]["id"])] = self._item(x.get("list_status") or {}, str(x["node"].get("title") or ""))
            vistas.add(u)
            u = (r.get("paging") or {}).get("next")
            if u and (not u.startswith(API + "/") or u in vistas):  # o acesso só vai para o endereço dele
                raise ForaDoAr("lista estranha")
        return None if parar() else tudo

    def um(self, codigo):
        r = self._api("GET", f"/manga/{codigo}?fields=my_list_status{{{CAMPOS}}}")
        return self._item(r["my_list_status"], str(r.get("title") or "")) if r.get("my_list_status") else None

    def mandar(self, mudancas, parar=lambda: False):
        for codigo, novo, _ in mudancas:
            if parar():
                return
            d = {**({"status": NOMES[novo["lista"]]} if novo.get("lista") else {}), **({"num_chapters_read": novo["cap"]} if "cap" in novo else {}), **({"score": novo["nota"] or 0} if "nota" in novo else {})}
            try:
                self._api("PATCH", f"/manga/{codigo}/my_list_status", d)
                yield codigo, None
            except Recusou as e:
                yield codigo, str(e)

    def nota(self, x):
        return int(x + .5) or None if x else None  # ele só guarda notas inteiras

    # ------------------------------------------------------------ obras
    def procurar(self, texto):
        r = self._api("GET", "/manga?" + urllib.parse.urlencode({"q": texto[:64], "limit": 20, "nsfw": "true", "fields": "media_type,start_date"}))
        return [{"codigo": int(x["node"]["id"]), "titulo": str(x["node"].get("title") or ""), "tipo": TIPOS.get(x["node"].get("media_type")), "ano": _ano(x["node"])} for x in r.get("data") or []]

    def obra(self, est, codigo):
        r = self._api("GET", f"/manga/{codigo}?fields=title,main_picture,alternative_titles,start_date,synopsis,media_type,status,genres,num_chapters,authors{{first_name,last_name}}")
        alt = r.get("alternative_titles") or {}
        gente = [" ".join(filter(None, (a["node"].get("first_name"), a["node"].get("last_name")))) for a in r.get("authors") or [] if isinstance(a.get("node"), dict)]
        return {"mal_id": codigo, "titulo": str(r.get("title") or "").strip(), "outros_nomes": [str(x) for x in (*(alt.get("synonyms") or []), alt.get("en"), alt.get("ja")) if x][:40], "descricao": str(r.get("synopsis") or "").strip()[:20_000] or None,
                "generos": [str(g["name"]) for g in r.get("genres") or [] if g.get("name")], "autor": ", ".join(gente) or None, "situacao": PUBLICA.get(r.get("status")), "tipo": TIPOS.get(r.get("media_type")), "ano": _ano(r),
                "ultimo": numero(r.get("num_chapters")) or None, "capa": (r.get("main_picture") or {}).get("large") or (r.get("main_picture") or {}).get("medium")}

    def capa(self, est, o):
        from .. import servicos
        return servicos.baixar("GET", o["capa"]) if o["capa"] and CAPAS.match(o["capa"]) else None


def _ano(r):
    a = str(r.get("start_date") or "")[:4]
    return int(a) if a.isdigit() else None

"""O MangaUpdates e o MyAnimeList de mentira: respondem no formato das documentações, e sabem cair, recusar e vencer o acesso."""
import io
import json
import re
import urllib.error
import urllib.parse
from email.message import Message

from estante3.leitura import servicos
from estante3.leitura.servicos import mangaupdates as M

IDS = {v: k for k, v in M.LISTAS.items()}


class Falsos:
    def __init__(self):
        self.mu, self.mal, self.pedidos, self.cai = {}, {}, [], None  # {codigo: {lista, cap, nota, volume, titulo}}
        self.recusa, self.validos, self.renova, self.renovacoes, self.pagina = set(), {"mu-1", "mal-1"}, "ren-1", 0, 1000
        self.obras, self.antes_de_mandar, self.perde_resposta = {}, None, False
        servicos.baixar = self

    def __call__(self, metodo, url, corpo=None, cabecalhos=None, prazo=30):
        self.pedidos.append((metodo, url, corpo, dict(cabecalhos or {})))
        if self.cai == "rede":
            raise urllib.error.URLError("sem internet")
        if self.cai:
            self.erro(url, self.cai, {}, {"Retry-After": "40"} if self.cai == 429 else {})
        r = (self._mu if url.startswith(M.API) else self._mal)(metodo, url, corpo, cabecalhos or {})
        return json.dumps(r).encode() if not isinstance(r, bytes) else r

    @staticmethod
    def erro(url, codigo, corpo=None, cab=None):
        h = Message()
        for k, v in (cab or {}).items():
            h[k] = v
        raise urllib.error.HTTPError(url, codigo, "", h, io.BytesIO(json.dumps(corpo or {}).encode()))

    def _entrou(self, url, cab):
        if cab.get("Authorization", "").removeprefix("Bearer ") not in self.validos:
            self.erro(url, 401, {"error": "invalid_token"})

    def _mudou(self):
        if self.antes_de_mandar:
            f, self.antes_de_mandar = self.antes_de_mandar, None
            f()

    def _mu(self, metodo, url, corpo, cab):
        c, d = url[len(M.API):], json.loads(corpo) if corpo else None
        if c == "/account/login":
            if d["password"] != "Senha-Boa-77":
                self.erro(url, 401, {"status": "exception", "reason": "bad"})
            return {"status": "success", "context": {"session_token": "mu-1", "uid": 1}}
        self._entrou(url, cab)
        rec = lambda i: {"series": {"id": i, "title": self.mu[i]["titulo"]}, "list_id": IDS[self.mu[i]["lista"]], "status": {"volume": self.mu[i].get("volume") or None, "chapter": self.mu[i]["cap"]}}
        if m := re.fullmatch(r"/lists/(\d)/search", c):
            l = [i for i in self.mu if IDS[self.mu[i]["lista"]] == int(m[1])]
            p = d["perpage"]
            return {"total_hits": len(l), "page": d["page"], "per_page": p, "results": [{"record": rec(i), "metadata": {"series": {"series_id": i}, "user_rating": self.mu[i].get("nota")}} for i in l[(d["page"] - 1) * p:d["page"] * p]]}
        if m := re.fullmatch(r"/lists/series/(\d+)", c):
            return rec(int(m[1])) if int(m[1]) in self.mu else self.erro(url, 404)
        if m := re.fullmatch(r"/series/(\d+)/rating", c):
            i = int(m[1])
            if metodo == "GET":
                return {"rating": self.mu[i]["nota"]} if self.mu.get(i, {}).get("nota") else self.erro(url, 404)
            self.mu[i]["nota"] = d["rating"] if metodo == "PUT" else None
            return {"status": "success", "reason": ""}
        if c in ("/lists/series", "/lists/series/update"):
            self._mudou()
            ruins = [x for x in d if x["series"]["id"] in self.recusa or (c == "/lists/series") == (x["series"]["id"] in self.mu)]
            if ruins:
                self.erro(url, 400, {"status": "exception", "reason": "Essa série não existe mais."})
            for x in d:
                self.mu.setdefault(x["series"]["id"], {"titulo": "?", "nota": None}).update(lista=M.LISTAS[x["list_id"]], cap=x["status"]["chapter"], volume=x["status"].get("volume", 0))
            if self.perde_resposta:
                self.perde_resposta = False
                raise urllib.error.URLError("caiu depois de gravar")
            return {"status": "success", "reason": ""}
        if c == "/account/logout":
            return {"status": "success"}
        self.erro(url, 404)

    def _mal(self, metodo, url, corpo, cab):
        from estante3.leitura.servicos import mal as A
        d = dict(urllib.parse.parse_qsl((corpo or b"").decode()))
        if url == A.ENTRADA + "token":
            if d["grant_type"] == "authorization_code" and d["code"] != "codigo-bom" or d["grant_type"] == "refresh_token" and d["refresh_token"] != self.renova:
                self.erro(url, 400, {"error": "invalid_grant"})
            if d["grant_type"] == "refresh_token":
                self.renovacoes += 1
                self.validos = {"mu-1", f"mal-r{self.renovacoes}"}
                return {"token_type": "Bearer", "expires_in": 2415600, "access_token": f"mal-r{self.renovacoes}", "refresh_token": self.renova}
            return {"token_type": "Bearer", "expires_in": 2415600, "access_token": "mal-1", "refresh_token": self.renova}
        self._entrou(url, cab)
        c = urllib.parse.urlsplit(url)
        q, p = dict(urllib.parse.parse_qsl(c.query)), c.path.removeprefix("/v2")
        st = lambda i: {"status": A.NOMES[self.mal[i]["lista"]], "score": self.mal[i].get("nota") or 0, "num_volumes_read": self.mal[i].get("volume") or 0, "num_chapters_read": self.mal[i]["cap"]}
        if p == "/users/@me":
            return {"id": 1, "name": "leitora"}
        if p == "/users/@me/mangalist":
            de, l = int(q.get("offset", 0)), list(self.mal)
            mais = {"next": f"{A.API}/users/@me/mangalist?limit=1000&offset={de + self.pagina}"} if de + self.pagina < len(l) else {}
            return {"data": [{"node": {"id": i, "title": self.mal[i]["titulo"]}, "list_status": st(i)} for i in l[de:de + self.pagina]], "paging": mais}
        if m := re.fullmatch(r"/manga/(\d+)/my_list_status", p):
            self._mudou()
            i = int(m[1])
            if i in self.recusa:
                self.erro(url, 404, {"error": "not_found"})
            x = self.mal.setdefault(i, {"titulo": "?", "cap": 0, "lista": "Lendo"})
            x.update({**({"lista": A.LISTAS[d["status"]]} if "status" in d else {}), **({"cap": int(d["num_chapters_read"])} if "num_chapters_read" in d else {}), **({"nota": int(d["score"]) or None} if "score" in d else {})})
            return st(i)
        if m := re.fullmatch(r"/manga/(\d+)", p):
            i = int(m[1])
            if q["fields"].startswith("my_list_status"):
                return {"id": i, "title": "?", **({"my_list_status": st(i)} if i in self.mal else {})}
            return self.obras[i] if i in self.obras else self.erro(url, 404)
        if p == "/manga":
            return {"data": [{"node": {"id": 77, "title": q["q"].title(), "media_type": "manhwa", "start_date": "2020-01"}}], "paging": {}}
        self.erro(url, 404)

"""A conta do MangaUpdates. A senha só passa por aqui para entrar; o que fica é o acesso que ele devolve, protegido pelo Windows."""
import json
import time

from . import ForaDoAr, Recusou, Servico, Vencido, numero

API = "https://api.mangaupdates.com/v1"
LISTAS = {0: "Lendo", 1: "Quero ler", 2: "Terminado", 3: "Larguei", 4: "Pausado"}  # as cinco listas que toda conta tem
NUMEROS = {v: k for k, v in LISTAS.items()}
POR_PAGINA, LOTE, ESPERA = 100, 100, 6  # ele pede 5 segundos entre uma mudança e outra


class MangaUpdates(Servico):
    chave, nome, coluna, PAUSA = "mu", "MangaUpdates", "mu_id", 1.5

    def _api(self, metodo, caminho, corpo=None):
        a = self.cofre.ler(self.chave)
        if not a:
            raise Vencido()
        return self._json(metodo, caminho, corpo, {"Authorization": "Bearer " + a["acesso"]})

    def _json(self, metodo, caminho, corpo=None, cabecalhos=None):
        return self._pedir(metodo, API + caminho, json.dumps(corpo).encode() if corpo is not None else None, {**(cabecalhos or {}), **({"Content-Type": "application/json"} if corpo is not None else {})})

    def entrar(self, usuario, senha):
        try:
            r = self._json("PUT", "/account/login", {"username": usuario, "password": senha})
        except (Vencido, Recusou):
            raise Recusou("O MangaUpdates não aceitou esse usuário e senha.") from None
        acesso = ((r if isinstance(r, dict) else {}).get("context") or {}).get("session_token")
        if not isinstance(acesso, str) or not acesso:
            raise ForaDoAr("sem acesso na resposta")
        self.cofre.guardar(self.chave, {"acesso": acesso})
        return usuario

    def sair(self):
        try:
            self._api("POST", "/account/logout")
        finally:
            self.cofre.apagar(self.chave)

    @staticmethod
    def _item(rec, meta=None):
        st = rec.get("status") or {}
        return {"lista": LISTAS.get(rec.get("list_id")), "cap": numero(st.get("chapter")), "volume": numero(st.get("volume")), "nota": (meta or {}).get("user_rating") or None,
                "titulo": (rec.get("series") or {}).get("title") or ((meta or {}).get("series") or {}).get("title") or ""}

    def lista(self, parar=lambda: False):
        tudo = {}
        for n in LISTAS:
            p = 1
            while not parar():
                r = self._api("POST", f"/lists/{n}/search", {"page": p, "perpage": POR_PAGINA})
                res = r.get("results")
                if not isinstance(res, list):
                    raise ForaDoAr("lista estranha")  # nunca vira "você tirou tudo de lá"
                for x in res:
                    rec, meta = x.get("record") or {}, x.get("metadata") or {}
                    i = (rec.get("series") or {}).get("id")
                    if i:
                        tudo[int(i)] = self._item({**rec, "list_id": n}, meta)
                if len(res) < POR_PAGINA or p * POR_PAGINA >= numero(r.get("total_hits")):
                    break
                p += 1
        return None if parar() else tudo

    def um(self, codigo):
        try:
            rec = self._api("GET", f"/lists/series/{codigo}")
        except Recusou as e:
            if e.codigo == 404:
                return None
            raise
        if rec.get("list_id") not in LISTAS:  # uma lista que a pessoa criou lá: a Estante só conhece as cinco de sempre
            return None
        try:
            nota = numero(self._api("GET", f"/series/{codigo}/rating").get("rating")) or None
        except Recusou as e:
            if e.codigo != 404:
                raise
            nota = None
        return {**self._item(rec), "nota": nota}

    def mandar(self, mudancas, parar=lambda: False):
        """[(codigo, o que mudou, o que está lá ou None)]. Vai devolvendo (codigo, motivo da recusa ou None): o que já foi não se perde se o resto falhar."""
        # vai a linha inteira: o que não mudou segue como está lá, para nada ser zerado
        por = lambda m: {"series": {"id": m[0]}, "list_id": NUMEROS[m[1].get("lista") or m[2]["lista"]], "status": {"chapter": m[1].get("cap", (m[2] or {}).get("cap", 0)), **({"volume": m[2]["volume"]} if m[2] and m[2]["volume"] else {})}}
        novas, velhas, sem_nota = [m for m in mudancas if not m[2]], [m for m in mudancas if m[2] and ("cap" in m[1] or m[1].get("lista"))], {m[0] for m in mudancas if "nota" not in m[1]}
        recusadas = {}
        for caminho, l in (("/lists/series/update", velhas), ("/lists/series", novas)):
            for i in range(0, len(l), LOTE):
                if parar():
                    return
                for m, motivo in self._lote(caminho, l[i:i + LOTE], por):
                    if motivo is not None:
                        recusadas[m[0]] = motivo
                    if motivo is not None or m[0] in sem_nota:
                        yield m[0], motivo
        for codigo, novo, _ in mudancas:
            if "nota" not in novo or codigo in recusadas:
                continue
            if parar():
                return
            try:
                self._api("PUT", f"/series/{codigo}/rating", {"rating": novo["nota"]}) if novo["nota"] else self._api("DELETE", f"/series/{codigo}/rating")
                yield codigo, None
            except Recusou as e:
                yield codigo, str(e)

    def _lote(self, caminho, l, por):
        """Se ele recusa o lote (uma obra que ele juntou com outra), divide ao meio até achar quais são."""
        for _ in range(4):
            try:
                self._api("POST", caminho, [por(m) for m in l])
                return [(m, None) for m in l]
            except Recusou as e:
                if e.codigo == 412:
                    time.sleep(ESPERA)
                    continue
                if len(l) == 1:
                    return [(l[0], str(e))]
            time.sleep(ESPERA)
            a = self._lote(caminho, l[:len(l) // 2], por)
            time.sleep(ESPERA)
            return a + self._lote(caminho, l[len(l) // 2:], por)
        raise ForaDoAr("pediu para esperar várias vezes", 600)

    def obra(self, est, codigo):
        return est.catalogo.obra(codigo)

    def capa(self, est, o):
        return est.catalogo.capa(o["capa"])[0] if o["capa"] else None

"""As fontes de leitura: junta o motor, os repositórios e as rotas da tela."""
import json
import os
import re
import shutil
import secrets
import threading
import time
import urllib.parse
import zipfile
from pathlib import Path

from flask import Blueprint, Response, jsonify, request

from ..nucleo import lugares
from . import repositorios as R
from .confirmar import Confirmar, Janela
from .pagina import ponte
from .pagina.sessoes import Sessoes, do_site
from .motor import Caixa, Falha, Motores, Processo, motivo, nome_de_troca, recolher, tipo_da_imagem
from .proprias import Navegador


def pasta_motor():
    """Onde estão o Java próprio e o motor: ao lado do programa instalado (motor/) ou na pasta do código (Motor/). O Java instalado no computador nunca é usado."""
    base = Path(os.environ.get("ESTANTE3_MOTOR") or Path(__file__).resolve().parents[3] / "Motor")
    for java, jars in ((base / "java", base / "motor"), (base / "ferramentas/java", base / "dist/motor")):
        if (java / "bin/java.exe").exists() and (jars / "motor.jar").exists():
            return java, jars
    return None


def abre_paginas(jars):
    """O motor que está neste computador sabe abrir páginas e usar a entrada de um site? O de antes não sabe, e o que depende disso não é oferecido."""
    try:
        with zipfile.ZipFile(Path(jars) / "motor.jar") as z:
            return "estante/Pagina.class" in z.namelist()
    except (OSError, zipfile.BadZipFile):
        return False


CAMPOS = ("texto", "senha", "sim", "escolha", "varias", "nota")


def _texto(v, n):
    return v[:n] if isinstance(v, str) else None


def _sem_blocos(v):
    """Tira <script> e <style> com o que têm dentro, numa passada só: o tempo cresce com o texto, e não com o quadrado dele."""
    r, i, sem_fim = [], 0, set()
    for m in re.finditer(r"<(script|style)\b", v, re.I):
        t = m[1].lower()
        if m.start() < i or t in sem_fim:
            continue
        f = re.compile(rf"</{t}\s{{0,9}}>", re.I).search(v, m.end())
        if not f:
            sem_fim.add(t)
            continue
        r += [v[i:m.start()], " "]
        i = f.end()
    return "".join([*r, v[i:]])


def limpar(v, fundo=0):
    """O que vem da fonte vira só texto, número e lista, com limites. A tela ainda escapa tudo."""
    if isinstance(v, str):
        v = re.sub(r"<br\s{0,9}/?>|</p>", "\n", _sem_blocos(v[:100_000]), flags=re.I)
        for _ in range(4):  # tirar uma marca pode juntar os pedaços de outra
            antes, v = v, re.sub(r"</?[a-zA-Z][^<>]{0,500}>", "", v)
            if v == antes:
                break
        return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", v)[:20_000].strip()
    if isinstance(v, bool) or v is None or isinstance(v, (int, float)):
        return v
    if fundo > 4:
        return None
    if isinstance(v, list):
        return [limpar(x, fundo + 1) for x in v[:20_000]]
    return {str(k)[:60]: (x if k in ("memo", "url", "imagem", "capa", "endereco") else limpar(x, fundo + 1)) for k, x in list(v.items())[:60]} if isinstance(v, dict) else None


# contas que abrem muito mais do que um site de leitura: a entrada delas nunca fica com uma extensão
CONTAS = re.compile(r"(?:.*\.)?(?:google|youtube|gmail|facebook|instagram|microsoft|microsoftonline|live|outlook|apple|icloud|amazon|github|gitlab|discord|twitter|x|paypal|steampowered|steamcommunity|epicgames|reddit|whatsapp|telegram|yahoo|dropbox|netflix|gov)(?:\.[a-z]{2,3}){1,2}", re.I)

ENTRAR = re.compile(r"web ?view|\blog(?:ged)?[ -]?in\b|\bsign(?:ed)?[ -]?in\b|session (?:has )?expired|fa[çc]a (?:o )?login|inici[ae]r? sesi[óo]n|connectez-vous|ログイン|로그인|登[录錄入]|войдите|авториз|đăng nhập|giriş yap|تسجيل الدخول", re.I)
PROTEGIDO = re.compile(r"protect|cloudflare|captcha|challenge|verif|waiting for webview", re.I)  # o site quer ver uma pessoa, e não uma conta
PORTA = re.compile(r"/(?:[a-z-]{2,8}/)?(?:auth/|account/|user/)?(?:log-?in|sign-?in|entrar|connexion|iniciar-sesion)(?:[/.].*)?", re.I)


def pede_entrada(f):
    """A extensão parou porque falta entrar no site? Pelo que ela disse, pela resposta 401 ou porque o site a levou para a página de entrar."""
    if f.codigo == "http":
        return f.detalhe == "401"
    if f.codigo != "extensao":
        return False
    ultimo = next((p for p in reversed(f.prova.get("passos") or []) if "caminho" in p), {})
    return bool(ENTRAR.search(f.detalhe) or PORTA.fullmatch(str(ultimo.get("caminho", ""))))


class Fontes:
    def __init__(self, dados, avisos, abrir=None, esperas=None, janela=None):
        """abrir(escopo): nos testes, um motor de mentira (com paginas = True, um que abre páginas). Sem ele, o de verdade, preso."""
        self.pasta, self.avisos = Path(dados) / "extensoes", avisos
        self.rep = R.Repositorios(self.pasta, self._provar)
        self._paginas_de = {}  # a página em que cada fonte pediu verificação ou entrada: {fonte: endereço}
        if abrir:
            self.caixa, self._abrir, self.com_paginas = None, abrir, getattr(abrir, "paginas", False)
        else:
            self.achar_motor()
        self.sessoes = Sessoes(self.pasta / "sessoes")
        self.confirmar = Confirmar(self.pasta, avisos, janela, dados=self._dados_confirmacao)
        self.confirmar.depois, self.confirmar.nao_deu, self.confirmou = self._confirmou, self.rep.tentou, lambda fontes: None
        self.paginas = ponte.Paginas(self.pasta / "navegador", self.sessoes)
        self.motores = Motores(lambda escopo: self._abrir(escopo), self.rep.extensao, self.rep.preferiu, lambda s: avisos.mandar("motor", situacao=s), confirmacao=self.confirmar.dados, troca=self.troca, lado=self._lado, carregou=self.rep.enderecos, **({"esperas": esperas} if esperas else {}))
        self._buscas, self.proprias, self._sites = {}, {}, lambda: []
        self.vez = 0  # muda quando uma extensão ou um ajuste muda: o que foi achado antes não vale mais

    def achar_motor(self):
        m = pasta_motor()
        self.caixa = Caixa(*m, self.pasta) if m else None
        self._abrir = self.caixa.abrir if m else self._sem_motor
        self.com_paginas = bool(m) and abre_paginas(m[1])

    def _sem_motor(self, escopo):
        raise Falha("ausente")

    def troca(self, escopo):
        return self.caixa.troca(escopo) if self.caixa else self.pasta / "troca" / escopo[-60:]

    def _lado(self, escopo):
        """O que liga um motor às páginas dele. O navegador só abre quando uma extensão pede a primeira página."""
        def novo(falar, deixar, recolher):
            return self.paginas.lado(escopo, falar, deixar, recolher)
        novo.navegador = Janela.quem
        return novo

    def _provar(self, arquivo, chave):
        """Motor novo, só para isto: a conferência acontece antes de qualquer linha da extensão rodar."""
        escopo = "prova-" + secrets.token_hex(4)
        p = Processo(lambda: self._abrir(escopo), troca=self.troca(escopo))
        try:
            d = p.pedir("verificar", {"arquivo": str(arquivo)}, 30)
            if chave not in (d.get("chaves") or []):
                raise Falha("recusado", "a assinatura não é a do repositório")
            fs = p.pedir("carregar", {"arquivo": str(arquivo), "chave": chave}, 30)
            fontes = [{"id": str(int(f["id"])), "nome": limpar(f["nome"])[:120], "idioma": str(f.get("idioma") or "")[:20], "recentes": bool(f.get("recentes")), "campos": bool(f.get("campos")), "endereco": str(f.get("endereco") or "")[:300]} for f in fs]
            if not fontes:
                raise Falha("recusado", "a extensão não tem nenhuma fonte")
            return d, fontes
        except (KeyError, TypeError, ValueError, AttributeError) as e:
            raise Falha("extensao", f"resposta estranha: {type(e).__name__}") from None
        finally:
            p.matar()
            shutil.rmtree(self.troca(escopo), ignore_errors=True)

    # ---------------------------------------------------------------- as fontes da própria Estante
    def juntar(self, proprias, sites):
        """sites: função com os sites que a pessoa lê no navegador."""
        self.proprias, self._sites = {p.id: p for p in proprias}, sites
        for p in proprias:
            p.passe = lambda url, i=p.id: self.sessoes.de("propria:" + i).cabecalhos(url)

    def propria(self, fonte):
        if fonte.startswith("site:"):
            return Navegador(next((s for s in self._sites() if "site:" + str(s.get("chave")) == fonte), {"chave": fonte[5:]}))
        return self.proprias.get(fonte)

    def nome(self, fonte):
        p = self.propria(fonte)
        try:
            return p.nome if p else self.rep.da_fonte(fonte)[1]["nome"]
        except Falha:
            return "Fonte que não está instalada"

    def idioma(self, fonte):
        p = self.propria(fonte)
        return p.idioma if p else self.rep.da_fonte(fonte)[1]["idioma"]

    def sabe(self, fonte):
        p = self.propria(fonte)
        if p:
            return p.sabe
        try:
            self.rep.da_fonte(fonte)
            return frozenset(("buscar", "obra", "paginas", "imagem"))
        except Falha:
            return frozenset()

    def para_procurar(self):
        return [f for f in self.proprias if "buscar" in self.proprias[f].sabe and (f != "pc" or self.proprias[f].pastas())] + [f["id"] for e in list(self.rep.e["extensoes"].values()) for f in e["fontes"]]

    def _dono(self, fonte):
        """De quem é a confirmação: a extensão, ou a própria fonte quando ela é da Estante."""
        return fonte if self.propria(fonte) else self.rep.da_fonte(fonte)[0]

    def _dados_confirmacao(self, dono):
        """Cookies e User-Agent unificados da sessão (usado pelo protocolo 'confirmado' do motor)."""
        if dono in self.proprias:
            escopo = "propria:" + dono
        else:
            try:
                escopo = self.motores.escopo(dono)
            except Falha:
                return None
        s = self.sessoes.de(escopo)
        biscoitos = s.lista()
        if not biscoitos and not s.agentes:
            return None
        passes = [{"nome": b["nome"], "valor": b["valor"], "dominio": b["dominio"], "caminho": b["caminho"], "ate": b["ate"] or time.time() + 86400} for b in biscoitos]
        return {"versao": s.versao, "nome": next(iter(s.agentes.values()), ""), "passes": passes, "hosts": list(s.agentes)}

    def _confirmou(self, dono):
        meus = [dono] if self.propria(dono) else [f["id"] for f in self.rep.e["extensoes"].get(dono, {}).get("fontes", [])]
        for f in meus:
            self.rep.falhou(f, "", None)
        self.vez += 1
        self.confirmou(meus)

    def _guarda(self, dono, host, conta=False, propria=False):
        """(cookies, armazenamento) já salvos para o site e callback que persiste a sessão após o WebView visível."""
        def receber(biscoitos, locais, ua, h):
            if propria:
                s = self.sessoes.de("propria:" + dono)
            else:
                if not self.rep.extensao(dono):
                    raise Falha("desligada")
                escopo_antes = self.motores.escopo(dono)
                self.rep.entrou(dono, True, conta)
                escopo = self.motores.escopo(dono)
                if escopo != escopo_antes:
                    self.motores.soltar(dono)
                s = self.sessoes.de(escopo)
            s.mudar(por=biscoitos)
            for lugar, valores in locais.items():
                s.local(lugar)  # o que o site tirou na janela também sai daqui
                for k, v in valores.items():
                    s.local(lugar, str(k), str(v))
            if ua and h:
                s.agente(h, ua)
            s.guardar()
            if not propria:
                self.motores.sincronizar(escopo, biscoitos, s.agentes)
        escopo = "propria:" + dono if propria else self.motores.escopo(dono)
        s = self.sessoes.de(escopo)
        return [b for b in s.lista() if do_site(b["dominio"], host)], {l: dict(v) for l, v in s.locais.items() if do_site(urllib.parse.urlsplit(l).hostname or "", host)}, receber

    def abrir_webview(self, fonte, url=""):
        """Abre a janela visível do WebView (estilo Mihon) acionada manualmente pela pessoa."""
        p = self.propria(fonte)
        if p:
            base = getattr(p, "BASE", "")
            if not base:
                raise R.NaoDa("Esta fonte é local e não usa WebView.")
            dono, propria = fonte, True
        else:
            dono, _ = self.rep.da_fonte(fonte)
            propria = False
            if not self.com_paginas and not self.confirmar.onde(fonte):
                raise R.NaoDa("O motor das extensões que está neste computador ainda não sabe usar o WebView.")
            try:
                base = self.pedir(fonte, "endereco")
            except Falha:
                base = ""
        falha = self.rep.e["falhas"].get(fonte) or {}
        detalhe = falha.get("detalhe") or ""
        if falha.get("codigo") == "verificacao" and re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", detalhe):
            detalhe = f"https://{detalhe}/"
        alvo_erro = self.confirmar.onde(fonte) or self._paginas_de.get(fonte, "") or (detalhe if re.match(r"https?://[^/\s]+", detalhe) else "")
        url = str(url or "").strip()
        if url:
            if not re.match(r"https?://[^/\s]+", url):
                raise R.NaoDa("Endereço inválido para o WebView.")
            ref = base or alvo_erro
            if ref and not do_site(urllib.parse.urlsplit(url).hostname or "", urllib.parse.urlsplit(ref).hostname or ""):
                raise R.NaoDa("Esse endereço não pertence a esta fonte.")
        elif alvo_erro and (not base or do_site(urllib.parse.urlsplit(alvo_erro).hostname or "", urllib.parse.urlsplit(base).hostname or "")):
            url = alvo_erro
        elif isinstance(base, str) and re.match(r"https?://[^/\s]+", base):
            url = base
        else:
            raise Falha("sem_endereco")
        host = urllib.parse.urlsplit(url).hostname or ""
        if not host or CONTAS.fullmatch(host):
            raise R.NaoDa(f"Esta fonte aponta para {host}, uma conta geral que a Estante não guarda para extensões.")
        protegido = falha.get("codigo") == "verificacao" or bool(PROTEGIDO.search(detalhe))
        return self.confirmar.comecar(fonte, dono, self.nome(fonte), url, guarda=self._guarda(dono, host, conta=not protegido, propria=propria))

    def confirmar_no_site(self, fonte, url=""):
        return self.abrir_webview(fonte, url)

    def abrir_site(self, fonte, url=""):
        return self.abrir_webview(fonte, url)

    def esquecer_entrada(self, pacote):
        if pacote in self.proprias:
            self.sessoes.esquecer("propria:" + pacote)
            self.vez += 1
            return
        if not self.rep.extensao(pacote):
            raise R.NaoDa("Essa extensão não está instalada.")
        self.motores.soltar(pacote)
        self.paginas.esquecer(pacote)
        self.rep.entrou(pacote, False)
        self.vez += 1

    def tirar(self, pacote):
        e = self.rep.e["extensoes"].get(pacote) or {}
        hosts = {urllib.parse.urlsplit(f.get("endereco") or "").hostname for f in e.get("fontes", [])} - {None}
        self.motores.soltar(pacote)
        self.rep.tirar(pacote)
        self.paginas.esquecer(pacote)
        outras = {urllib.parse.urlsplit(f.get("endereco") or "").hostname for x in self.rep.e["extensoes"].values() for f in x["fontes"]}
        self.sessoes.esquecer_sites(hosts - outras)
        if self.caixa:
            self.caixa.esquecer(pacote)
        self.vez += 1

    def fechar(self):
        """A Estante está saindo: fecha a janela do site, os motores e o navegador das páginas. Um que falhe não impede os outros."""
        for quem in (self.confirmar, self.motores, self.paginas):
            try:
                quem.fechar()
            except Exception as e:
                print(f"[fontes] fechar: {type(e).__name__}")

    def pedir(self, fonte, faz, dados=None, prazo=30, cancela=None):
        dono = self._dono(fonte)
        try:
            return self._pedir(fonte, faz, dados, prazo, cancela)
        except Falha as f:
            raise self._quem(f, fonte, dono) from None

    def _quem(self, f, fonte, dono):
        if f.codigo == "verificacao":
            f, f.prova = self.confirmar.pediu(fonte, dono, f.detalhe), f.prova
        f.fonte = fonte
        return f

    def _pedir(self, fonte, faz, dados, prazo, cancela):
        p = self.propria(fonte)
        if p:
            try:
                return p.pedir(faz, dados, prazo, cancela)
            except (KeyError, TypeError, AttributeError, ValueError) as e:
                raise Falha("site", f"{type(e).__name__}: {e}") from None
        pacote, _ = self.rep.da_fonte(fonte)
        try:
            r = self.motores.pedir(pacote, faz, {"fonte": fonte, **(dados or {})}, prazo, cancela)
        except Falha as f:
            if self.com_paginas and pede_entrada(f):  # um motor de antes não saberia usar a entrada
                conta = (self.rep.e["extensoes"].get(pacote) or {}).get("conta") and not PROTEGIDO.search(f.detalhe)
                f = Falha("venceu" if conta else "abrir_site", f.detalhe, prova=f.prova)
                self._paginas_de[fonte] = f.prova.get("endereco") or ""
            else:
                f = Falha(motivo(f.codigo, f.detalhe, f.prova), f.detalhe, prova=f.prova)
                if f.codigo == "http" and f.prova.get("endereco"):
                    self._paginas_de[fonte] = f.prova.get("endereco") or ""
            self.rep.falhou(fonte, faz, f)
            raise f from None
        self.rep.falhou(fonte, faz, None)
        return r

    def grupo(self, fonte):
        """Fontes da mesma extensão costumam ser o mesmo site: nos downloads, contam como uma só."""
        try:
            return fonte if self.propria(fonte) else self.rep.da_fonte(fonte)[0]
        except Falha:
            return fonte

    def imagem(self, fonte, url, imagem, prazo=60, cancela=None):
        p = self.propria(fonte)
        if p:
            if "imagem" not in p.sabe:
                raise Falha("incompativel")
            try:
                b = p.imagem(url, imagem, prazo)
            except Falha as f:
                raise self._quem(f, fonte, fonte) from None
        else:
            nome, (pacote, _) = nome_de_troca(), self.rep.da_fonte(fonte)
            self.pedir(fonte, "imagem", {"url": url, "imagem": imagem, "nome": nome}, prazo, cancela)
            b = recolher(self.troca(self.motores.escopo(pacote)) / nome)
        t = tipo_da_imagem(b)
        if not t:
            raise Falha("extensao", "o que veio não é uma imagem")
        return b, t

    def campos(self, fonte):
        """Só os tipos de campo que a tela conhece."""
        l = limpar(self.pedir(fonte, "campos"))
        return [c for c in (l if isinstance(l, list) else []) if isinstance(c, dict) and c.get("tipo") in CAMPOS][:200]

    def preencher(self, fonte, chave, valor):
        """A pessoa preencheu um campo. É só daqui que sai um endereço local permitido."""
        pacote, _ = self.rep.da_fonte(fonte)
        self.vez += 1
        campo = next((c for c in self.campos(fonte) if c.get("chave") == chave), None)
        if not campo:
            raise R.NaoDa("Esse ajuste não existe.")
        if self.rep.marcar(pacote, senha=campo["tipo"] == "senha" and bool(valor), local=R.endereco_local(valor) if campo["tipo"] == "texto" else None):
            self.motores.soltar(pacote)
        if not self.pedir(fonte, "preencher", {"chave": chave, "valor": valor}):
            raise R.NaoDa("A extensão não aceitou esse valor.")

    def lista(self):
        with self.rep._trava:
            e = self.rep.e
            novas = {}
            for u in e["repositorios"]:
                try:
                    novas.update({x["pacote"]: x["versao"] for x in self.rep.disponiveis(u) if x["pacote"] in e["extensoes"] and x["codigo"] > e["extensoes"][x["pacote"]]["codigo"] and not x["impede"]})
                except R.NaoDa:
                    pass
            return {"navegador": bool(lugares.navegador()), "paginas": self.com_paginas, "webview": self.confirmar.atual, "motor": "ausente" if not self.caixa and self._abrir == self._sem_motor else self.motores.situacao(),
                    "proprias": [{"id": p.id, "nome": p.nome, "idioma": p.idioma, "webview": bool(getattr(p, "BASE", "")), **({"pastas": [{"caminho": x, "existe": os.path.isdir(x)} for x in p.pastas()]} if p.id == "pc" else {})} for p in self.proprias.values()],
                    "repositorios": [{"endereco": u, **r} for u, r in e["repositorios"].items()],
                    "extensoes": [{"pacote": p, "nova": novas.get(p), "falhas": {f["id"]: {**e["falhas"][f["id"]], **({"frase": str(Falha("verificacao"))} if e["falhas"][f["id"]]["codigo"] == "verificacao" else {})} for f in x["fontes"] if f["id"] in e["falhas"]}, "volta": (x.get("anterior") or {}).get("versao"),
                                   **{k: x.get(k) for k in ("nome", "versao", "conteudo", "faltam", "fontes", "locais", "repositorio", "entrou")}} for p, x in e["extensoes"].items()]}


def rotas(fontes):
    bp = Blueprint("leitura", __name__, url_prefix="/api/fontes")
    F = fontes

    @bp.errorhandler(R.NaoDa)
    def nao_da(e):
        return jsonify({"erro": str(e)}), 409

    @bp.errorhandler(Falha)
    def falha(e):
        disse = limpar(e.detalhe)[:200] if e.codigo == "extensao" else ""
        return jsonify({"erro": str(e) + (f" Ela explicou: “{disse}”" if disse else ""), "codigo": e.codigo, "fonte": e.fonte}), 502

    def corpo():
        b = request.get_json(silent=True)
        return b if isinstance(b, dict) else {}

    @bp.get("")
    def lista():
        return jsonify(F.lista())

    @bp.post("/repositorio/olhar")
    def olhar():
        o = F.rep.olhar(corpo().get("endereco"))
        o.pop("_d")
        return jsonify(o)

    @bp.post("/repositorio")
    def adicionar():
        F.rep.adicionar(corpo().get("endereco"), corpo().get("chave"))
        return jsonify({"ok": True})

    @bp.post("/repositorio/reler")
    def reler():
        F.rep.reler(corpo().get("endereco"))
        return jsonify({"ok": True})

    @bp.delete("/repositorio")
    def remover():
        F.rep.remover(corpo().get("endereco"))
        return jsonify({"ok": True})

    @bp.get("/disponiveis")
    def disponiveis():
        """Procura no que já foi lido do repositório: nome, idioma e fontes."""
        a, url, idioma = request.args, request.args.get("endereco", ""), request.args.get("idioma", "")
        t = a.get("texto", "").strip().lower()
        tem = F.rep.e["extensoes"]
        todas = F.rep.disponiveis(url)
        l = [x for x in todas if (a.get("adultas") == "1" or x["conteudo"] != "adulto") and (not t or t in x["nome"].lower() or any(t in f["nome"].lower() for f in x["fontes"]))
             and (not idioma or any(f["idioma"] == idioma for f in x["fontes"]))]
        return jsonify({"total": len(l), "idiomas": sorted({f["idioma"] for x in todas for f in x["fontes"]}),
                        "lista": [{**{k: x[k] for k in ("pacote", "nome", "versao", "conteudo", "impede")}, "idiomas": sorted({f["idioma"] for f in x["fontes"]})[:9], "instalada": (tem.get(x["pacote"]) or {}).get("versao")} for x in l[:60]]})

    @bp.post("/extensao")
    def instalar():
        F.rep.instalar(corpo().get("endereco"), corpo().get("pacote"))
        F.motores.soltar(corpo().get("pacote"))
        F.vez += 1
        return jsonify({"ok": True})

    @bp.post("/extensao/voltar")
    def voltar():
        F.rep.voltar(corpo().get("pacote"))
        F.vez += 1
        F.motores.soltar(corpo().get("pacote"))
        return jsonify({"ok": True})

    @bp.delete("/extensao")
    def tirar():
        F.tirar(corpo().get("pacote"))
        return jsonify({"ok": True})

    @bp.post("/motor/tentar")
    def tentar():
        F.motores.tentar_de_novo()
        return jsonify({"ok": True})

    @bp.post("/<fonte>/webview")
    def webview(fonte):
        """Abre a janela visível do WebView (estilo Mihon) acionada pela pessoa."""
        return jsonify({"abriu": F.abrir_webview(str(fonte), corpo().get("url") or ""), "atual": F.confirmar.atual})

    @bp.post("/webview/concluir")
    def webview_concluir():
        """Botão opcional 'Já confirmei' na Estante: lê a sessão atual e fecha a janela do WebView."""
        return jsonify({"concluiu": F.confirmar.concluir()})

    @bp.post("/<fonte>/confirmar")
    def confirmar(fonte):
        """Alias compatível para abrir o WebView visível."""
        return jsonify({"abriu": F.abrir_webview(str(fonte), corpo().get("url") or ""), "atual": F.confirmar.atual})

    @bp.post("/<fonte>/abrir")
    def abrir_site(fonte):
        """Alias compatível para abrir o WebView visível."""
        return jsonify({"abriu": F.abrir_webview(str(fonte), corpo().get("url") or ""), "atual": F.confirmar.atual})

    @bp.post("/extensao/esquecer")
    def esquecer():
        F.esquecer_entrada(corpo().get("pacote"))
        return jsonify({"ok": True})

    @bp.get("/<fonte>/campos")
    def campos(fonte):
        return jsonify(F.campos(str(fonte)))

    @bp.put("/<fonte>/campos")
    def preencher(fonte):
        F.preencher(str(fonte), corpo().get("chave"), corpo().get("valor"))
        return jsonify({"ok": True})

    @bp.post("/<fonte>/buscar")
    def buscar(fonte):
        """Uma busca nova na mesma fonte abandona a anterior."""
        b, f, eu = corpo(), str(fonte), threading.Event()
        antes, F._buscas[f] = F._buscas.get(f), eu
        if antes:
            antes.set()
        t = (_texto(b.get("texto"), 200) or "").strip()
        try:
            return jsonify(limpar(F.pedir(f, "buscar" if t else "populares", {"texto": t, "pagina": int(b.get("pagina") or 1)}, 20, eu)))
        finally:
            if F._buscas.get(f) is eu:
                del F._buscas[f]

    @bp.post("/<fonte>/obra")
    def obra(fonte):
        return jsonify(limpar(F.pedir(str(fonte), "obra", {"obra": corpo().get("obra")}, 90)))

    @bp.post("/<fonte>/paginas")
    def paginas(fonte):
        return jsonify(limpar(F.pedir(str(fonte), "paginas", {"capitulo": corpo().get("capitulo")}, 60)))

    @bp.get("/<fonte>/imagem")
    def imagem(fonte):
        b, t = F.imagem(str(fonte), request.args.get("url", ""), request.args.get("imagem") or None, 15 if request.args.get("capa") else 60)
        return Response(b, mimetype=t, headers={"Cache-Control": "private, max-age=3600", "Content-Security-Policy": "default-src 'none'"})

    return bp

"""A parte de jogos do servidor: junta lojas, pastas, sessões, capas e Wand, e olha tudo de tempos em tempos."""
import os
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from flask import Blueprint, Response, abort, jsonify, request

from . import acervo as Ac
from . import lojas, pagina, sessoes, wand
from . import pastas as P
from .capas import MAIOR, TIPOS, Capas
from .sessoes import Sessoes

A_CADA = 300  # segundos entre uma olhada e outra nas lojas e nas pastas
NOVIDADE = 30 * 86400  # por quanto tempo uma troca de pasta aparece em Lojas e pastas

# a janela de escolher do próprio Windows (o Python portátil não tem o tkinter)
ESCOLHER = r"""
Add-Type -AssemblyName System.Windows.Forms
$dono = New-Object System.Windows.Forms.Form -Property @{TopMost = $true; ShowInTaskbar = $false; WindowState = 'Minimized'}
$p = ''
if ($env:E_TIPO -eq 'pasta') {
  $d = New-Object System.Windows.Forms.FolderBrowserDialog -Property @{Description = $env:E_DIZ}
  if ($d.ShowDialog($dono) -eq 'OK') { $p = $d.SelectedPath }
} else {
  $d = New-Object System.Windows.Forms.OpenFileDialog -Property @{Title = 'Escolha o programa do jogo'; Filter = 'Jogos|*.exe;*.lnk;*.bat;*.cmd;*.url'; DereferenceLinks = $false}
  if ($d.ShowDialog($dono) -eq 'OK') { $p = $d.FileName }
}
[IO.File]::WriteAllText($env:E_SAIDA, $p, [Text.Encoding]::UTF8)
"""


def escolher(tipo, diz="Escolha a pasta com os seus jogos"):
    """O caminho que a pessoa escolheu na janela do Windows, ou "" se ela desistiu."""
    fd, saida = tempfile.mkstemp(suffix=".txt")
    os.close(fd)
    try:
        subprocess.run(["powershell", "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass", "-Command", ESCOLHER], timeout=600, creationflags=0x08000000,
                       env={**os.environ, "E_TIPO": tipo, "E_DIZ": diz, "E_SAIDA": saida}, capture_output=True)
        t = Path(saida).read_text("utf-8-sig").strip()
        return os.path.normpath(t) if t else ""
    except subprocess.TimeoutExpired:
        return ""
    finally:
        Path(saida).unlink(missing_ok=True)


class Jogos:
    def __init__(self, est):
        self.est = est
        banco = lambda: est.banco
        self.sessoes = Sessoes(banco, est.avisos.mandar, lambda: self.pastas())
        self.capas = Capas(banco, est.dados, est.avisos.mandar)
        self.paginas = pagina.Paginas(est)
        self.lojas, self.procurando = {}, False
        self._wand = None
        self._uma = threading.Lock()
        self._acordar = threading.Event()
        wand.iniciar({"DATA": est.dados, "get_cfg": lambda: {"wand": Ac.ajuste(est.banco.ler(), "wand", {}) if est.banco else {}}, "abrir_link": sessoes.abrir_link})

    def pastas(self):
        l = Ac.ajuste(self.est.banco.ler(), "pastas", []) if self.est.banco else []
        return [p for p in l if isinstance(p, str)]

    # -------------------------------------------------------- olhar tudo
    def olhar(self):
        """Uma passada: lojas, pastas, o que saiu do lugar, Wand e as capas que faltam."""
        b = self.est.banco
        if not b or not self._uma.acquire(blocking=False):
            return False
        self.procurando, mudou, completar, mudaram = True, False, [], []
        self.est.avisos.mandar("procurando", agora=True)
        frases = []
        try:
            ligadas = Ac.ajuste(b.ler(), "lojas", {})
            for loja in lojas.ORDEM:
                if not ligadas.get(loja, True):
                    self.lojas[loja] = {"ligada": False}
                    continue
                try:
                    r = lojas.ler(loja)
                except Exception as e:
                    print(f"[lojas] {loja}: {type(e).__name__} {e}")
                    self.lojas[loja] = {"ligada": True, "encontrada": True, "instalados": 0, "erro": "A Estante não conseguiu ler os dados dessa loja agora."}
                    continue
                self.lojas[loja] = {"ligada": True, "encontrada": r["encontrada"], "instalados": len(r["jogos"])}
                if r["encontrada"]:
                    f = Ac.aplicar_loja(b, loja, r["jogos"], self.sessoes.ids())
                    completar += f["completar"]
                    mudou = mudou or any(f.values())
                    frases += [(f["novos"], "chegou", "chegaram"), (f["voltaram"], "voltou", "voltaram"), (f["sairam"], "foi desinstalado", "foram desinstalados")]
            f = Ac.aplicar_pastas(b, self.pastas(), self.sessoes.ids())
            completar += f["completar"]
            frases.append((f["novos"], "chegou", "chegaram"))
            mudaram = list(zip(f["mudaram"], f["religados"]))
            fora = Ac.conferir_lugar(b, self.sessoes.ids())
            frases.append((fora, "não está mais no lugar", "não estão mais no lugar"))
            mudou = mudou or any(f.values()) or bool(fora)
        except Exception as e:
            print("[jogos]", type(e).__name__, e)
        finally:
            self.procurando = False
            self._uma.release()
        for nomes, um, varios in frases:
            if nomes:
                self.est.avisos.mandar("recado", texto=f"{nomes[0]} {um}." if len(nomes) == 1 else f"{len(nomes)} jogos {varios}: {', '.join(nomes[:3])}{'…' if len(nomes) > 3 else '.'}")
        if mudaram:  # por último, para nenhum recado cobrir este: ele dá para desfazer
            um = len(mudaram) == 1
            self.est.avisos.mandar("recado", texto=f"{mudaram[0][1]} passou para uma pasta com versão nova." if um else f"{len(mudaram)} jogos passaram para pastas com versão nova.",
                                   jogo=mudaram[0][0] if um else None, ver=None if um else "origens")
        self.est.avisos.mandar("procurando", agora=False)
        if mudou:
            self.est.avisos.mandar("mudou")
        self.capas.pedir(completar + self.capas.faltando())
        if not (self._wand and self._wand.is_alive()):
            js = [{"loja": j["loja"], "loja_id": j["loja_id"], "exe": j["exe"], "pasta_jogo": j["pasta"], "outras_fontes": j["outras"]} for j in Ac.todos(b.ler(), Ac.NA_ESTANTE)]
            self._wand = threading.Thread(target=self._olhar_wand, args=(js,), daemon=True)  # olhar as pastas num HD parado leva um minuto: não segura a próxima procura
            self._wand.start()
        return True

    def _olhar_wand(self, js):
        try:
            wand.vigiar_passo(js)
        except Exception as e:
            print("[wand]", type(e).__name__, e)

    def ligar(self, olhar=True):
        """Chamado pelo programa (os testes chamam cada parte por conta própria)."""
        self.sessoes.retomar()
        if not olhar:
            return

        def anda():
            while True:
                try:
                    if self.est.banco and not self.est.trazendo:
                        self.olhar()
                        self.est.banco.soltar()
                except Exception as e:
                    print("[jogos]", type(e).__name__, e)
                self._acordar.wait(A_CADA)
                self._acordar.clear()
        threading.Thread(target=anda, daemon=True).start()

    def agora(self):
        self._acordar.set()

    def fora(self, f):
        """Para a página do jogo: o arquivo desta fonte está no lugar?"""
        return Ac.fonte_fora(f)


def rotas(est, banco):
    """banco(): a conexão deste pedido, ou uma resposta explicando por que não há dados."""
    bp, jg = Blueprint("jogos", __name__), est.jogos

    @bp.errorhandler(Ac.NaoDa)
    def nao_da(e):
        return jsonify({"erro": str(e)}), 400

    def corpo():
        b = request.get_json(silent=True)
        return b if isinstance(b, dict) else {}

    def inteiro(v):
        if not isinstance(v, int) or isinstance(v, bool):
            raise Ac.NaoDa("A Estante não entendeu esse pedido.")
        return v

    def pronto(**k):
        est.avisos.mandar("mudou")
        return jsonify({"ok": True, **k})

    @bp.post("/api/jogo/<jid>/abrir")
    def abrir(jid):
        banco()
        b = corpo()
        return jsonify({"ok": True, **jg.sessoes.abrir(jid, inteiro(b.get("fonte", 0)), True if b.get("wand") else False if b.get("wand") is False else None)})

    @bp.patch("/api/jogo/<jid>")
    def editar(jid):
        banco()
        Ac.editar(est.banco, jid, corpo())
        return pronto()

    @bp.put("/api/jogos")
    def varios():
        l = corpo().get("jogos")
        if not isinstance(l, list) or not l or not all(isinstance(o, dict) for o in l):
            raise Ac.NaoDa("Escolha os jogos antes.")
        banco()
        antes = Ac.varios(est.banco, l)
        return pronto(antes=antes)

    @bp.post("/api/jogos/colecao")
    def colecao():
        """{"de": "RPG", "para": "Jogos de RPG"}. Sem "para", a coleção acaba e os jogos ficam."""
        banco()
        b = corpo()
        if not isinstance(b.get("de"), str) or not isinstance(b.get("para", ""), str):
            raise Ac.NaoDa("Escreva o nome da coleção.")
        return pronto(antes=Ac.renomear_colecao(est.banco, b["de"], b.get("para", "")))

    @bp.post("/api/jogo/<jid>/zerar")
    def zerar(jid):
        banco()
        if jid in jg.sessoes.ids():
            raise Ac.NaoDa("Feche o jogo antes de zerar o tempo.")
        Ac.zerar(est.banco, jid, corpo().get("voltar") is True)
        return pronto()

    @bp.post("/api/jogo/<jid>/nao-e-este")
    def nao_e_este(jid):
        banco()
        Ac.nao_e_este(est.banco, jid)
        jg.capas.pedir([(jid, None)])
        return pronto()

    @bp.post("/api/jogo/<jid>/outro-jogo")
    def outro_jogo(jid):
        """A pasta nova era de outro jogo, e não uma versão deste."""
        banco()
        if jid in jg.sessoes.ids():
            raise Ac.NaoDa("Feche o jogo antes de separar.")
        n = Ac.era_outro_jogo(est.banco, jid)
        jg.capas.pedir([(n, None)])
        return pronto(id=n)

    # ------------------------------------------------------------ a página do jogo
    @bp.post("/api/jogo/<jid>/pagina")
    def pagina(jid):
        banco()
        return jsonify(jg.paginas.olhar(jid, corpo().get("url") if isinstance(corpo().get("url"), str) else ""))

    @bp.get("/api/jogo/<jid>/pagina/<int:n>")
    def imagem_da_pagina(jid, n):
        banco()
        return foto(jg.paginas.imagem(jid, n))

    @bp.post("/api/jogo/<jid>/pagina/usar")
    def usar_pagina(jid):
        banco()
        b = corpo()
        jg.paginas.usar(jid, b.get("nome") is True, b.get("dados") is True, inteiro(b["imagem"]) if b.get("imagem") is not None else None)
        return pronto()

    @bp.post("/api/jogo/<jid>/pagina/abrir")
    def abrir_pagina(jid):
        p = Ac.pegar(banco(), jid)["pagina"] or ""
        if not p.startswith(("https://", "http://")):
            raise Ac.NaoDa("Este jogo não tem uma página guardada.")
        sessoes.abrir_link(p)
        return jsonify({"ok": True})

    @bp.post("/api/jogo/<jid>/versao")
    def versao(jid):
        """Vê a página de novo ou, com {"tenho": true}, anota que a pessoa já tem a versão nova."""
        j = Ac.pegar(banco(), jid)
        if corpo().get("tenho") is not True:
            return pronto(versao=jg.paginas.versao(jid), tenho=Ac.pegar(est.banco.ler(), jid)["versao"])
        if not j["versao_nova"]:
            raise Ac.NaoDa("A Estante não sabe de uma versão nova deste jogo.")
        with est.banco.gravar() as c:
            Ac.mudar(c, jid, versao=j["versao_nova"])
            Ac.anotar(c, jid, "versao")
        return pronto()

    @bp.post("/api/jogos/versoes")
    def versoes():
        banco()
        return jsonify({"ok": True, "paginas": jg.paginas.todas()})

    @bp.post("/api/jogo/<jid>/wand")
    @bp.post("/api/jogo/<jid>/impulse")
    def no_wand(jid):
        """Abre o Impulse para este jogo."""
        j = Ac.pegar(banco(), jid)
        t = jg.sessoes._trainer(j)
        if not t:
            raise Ac.NaoDa("O Impulse não tem este jogo.")
        try:
            wand.abrir_app()
        except OSError as e:
            raise Ac.NaoDa(str(e)) from e
        return jsonify({"ok": True})

    @bp.post("/api/impulse/abrir")
    def abrir_impulse():
        banco()
        try:
            wand.abrir_app()
        except OSError as e:
            raise Ac.NaoDa(str(e)) from e
        return jsonify({"ok": True})

    @bp.post("/api/impulse/atualizar")
    def atualizar_impulse():
        banco()
        r = wand.garantir(forcar=True)
        if r["ok"] and wand.ativo():
            wand.baixar()
        est.avisos.mandar("mudou")
        return jsonify(r)

    @bp.post("/api/jogo/<jid>/pasta")
    def pasta(jid):
        f = Ac.principal(Ac.pegar(banco(), jid))
        p = f["pasta_jogo"] or (str(Path(f["exe"]).parent) if f["exe"] else "")
        if not p or not os.path.isdir(p):
            raise Ac.NaoDa("A pasta desse jogo não está mais no lugar.")
        os.startfile(p)
        return jsonify({"ok": True})

    @bp.post("/api/jogo/<jid>/<any(tirar, devolver):oque>")
    def tirar(jid, oque):
        banco()
        if oque == "tirar" and jid in jg.sessoes.ids():
            raise Ac.NaoDa("Feche o jogo antes de tirar.")
        (Ac.tirar if oque == "tirar" else Ac.devolver)(est.banco, jid)
        return pronto()

    @bp.post("/api/jogo/<jid>/<any(principal, separar):oque>")
    def fonte(jid, oque):
        banco()
        if jid in jg.sessoes.ids():
            raise Ac.NaoDa("Feche o jogo antes de mudar por onde ele abre.")
        i = inteiro(corpo().get("n"))
        if oque == "principal":
            Ac.tornar_principal(est.banco, jid, i)
            return pronto()
        novo, voltou = Ac.separar(est.banco, jid, i)
        if not voltou:
            jg.capas.pedir([(novo, None)])
        return pronto(id=novo, voltou=voltou)

    @bp.post("/api/jogo/<jid>/arquivo")
    def arquivo(jid):
        """Mostrar onde o jogo está agora. O caminho vem da janela do Windows, nunca da página."""
        Ac.pegar(banco(), jid)
        if jid in jg.sessoes.ids():
            raise Ac.NaoDa("Feche o jogo antes de mudar o arquivo dele.")
        arq = escolher("arquivo")
        if not arq:
            return jsonify({"ok": True, "desistiu": True})
        Ac.por_arquivo(est.banco, arq, jid)
        return pronto()

    @bp.post("/api/jogos/novo")
    def novo():
        banco()
        arq = escolher("arquivo")
        if not arq:
            return jsonify({"ok": True, "desistiu": True})
        j, e_novo = Ac.por_arquivo(est.banco, arq)
        jg.capas.pedir([(j["id"], None)])
        return pronto(id=j["id"], novo=e_novo)

    @bp.post("/api/jogos/juntar")
    def juntar():
        banco()
        b = corpo()
        ids = [i for i in b.get("ids") or [] if isinstance(i, str)]
        if b.get("nao"):
            with est.banco.gravar() as c:
                Ac.nao_juntar(c, ids)
            return pronto()
        fica = Ac.juntar(est.banco, ids, b.get("principal"), jg.sessoes.ids())
        return pronto(id=fica, juntou=[i for i in dict.fromkeys(ids) if i != fica])

    @bp.post("/api/jogos/desfazer-juntar")
    def desfazer_juntar():
        banco()
        Ac.desfazer_juntar(est.banco, [i for i in corpo().get("ids") or [] if isinstance(i, str)], jg.sessoes.ids())
        return pronto()

    # ------------------------------------------------------------ capas
    @bp.get("/api/jogo/<jid>/capas")
    def capas(jid):
        banco()
        return jsonify(jg.capas.opcoes(jid, request.args.get("busca", "")))

    @bp.get("/api/jogo/<jid>/capas/<int:n>")
    def olhar_capa(jid, n):
        banco()
        return foto(jg.capas.olhar(jid, n))

    def foto(b):
        if not b:
            abort(404)
        ext = next((e for m, e in TIPOS if b.startswith(m)), ".webp")
        return Response(b, mimetype="image/" + ext[1:].replace("jpg", "jpeg"), headers={"Cache-Control": "max-age=600"})

    @bp.post("/api/jogo/<jid>/capa")
    def por_capa(jid):
        """Uma das opções ({"n": 2}) ou a imagem inteira no corpo do pedido (um arquivo seu)."""
        Ac.pegar(banco(), jid)
        if request.mimetype == "application/json":
            jg.capas.escolher(jid, inteiro(corpo().get("n")))
            return pronto()
        if (request.content_length or MAIOR + 1) > MAIOR:
            raise Ac.NaoDa("Essa imagem é grande demais.")
        if not jg.capas.guardar(jid, request.get_data(), "voce", sua=True):
            raise Ac.NaoDa("Esse arquivo não é uma imagem que a Estante entenda. Use JPG, PNG, WEBP ou GIF.")
        return pronto()

    # ------------------------------------------------------------ de onde os jogos vêm
    @bp.get("/api/origens")
    def origens():
        c = banco()
        ligadas = Ac.ajuste(c, "lojas", {})
        por = dict(c.execute(f"SELECT coalesce(loja,''), count(*) FROM jogos WHERE {Ac.NA_ESTANTE} GROUP BY 1").fetchall())
        lista = lambda onde: [dict(r) for r in c.execute(f"SELECT id, nome, tirado_em, segundos FROM jogos WHERE {onde} ORDER BY nome")]
        sem = [(r["pasta"] or str(Path(r["exe"]).parent)) for r in c.execute(f"SELECT pasta, exe FROM jogos WHERE {Ac.NA_ESTANTE} AND coalesce(exe,'')<>'' AND coalesce(loja,'')=''")]
        trocas = [(j, Ac.mudou_de_pasta(c, j)) for j in Ac.todos(c, f"{Ac.NA_ESTANTE} AND NOT coalesce(escondido, 0) AND id IN (SELECT obra FROM obra_dados WHERE tipo='jogo' AND chave='mudou_de_pasta')")]
        return jsonify({
            "trocas": [{"id": j["id"], "nome": j["nome"], **t} for j, t in sorted((x for x in trocas if x[1] and time.time() - x[1]["em"] < NOVIDADE), key=lambda x: -x[1]["em"])],
            "lojas": [{"loja": l, "nome": n, "ligada": ligadas.get(l, True), "jogos": por.get(l, 0), **{k: v for k, v in jg.lojas.get(l, {}).items() if k != "ligada"}} for l, n in lojas.LOJAS.items()],
            "pastas": [{"caminho": p, "existe": os.path.isdir(p), "jogos": sum(P.dentro(x, [p]) for x in sem)} for p in jg.pastas()],
            "colecoes_pastas": bool(Ac.ajuste(c, "colecoes_pastas", False)), "procurando": jg.procurando,
            "wand": {
                "instalado": bool(wand.pasta()),
                "ligado": wand.ligado({"wand": Ac.ajuste(c, "wand", {})}),
                "versao": wand.versao(),
                "baixando": bool(wand.estado.get("baixando") or wand.estado.get("atualizando")),
                "erro": wand.estado["erro"],
            },
            "tirados": lista("tirado_em IS NOT NULL AND id NOT IN (SELECT obra FROM obra_dados WHERE tipo='jogo' AND chave='juntado_em')"),
            "escondidos": lista(f"{Ac.NA_ESTANTE} AND escondido"), "repetidos": Ac.repetidos(c)})

    @bp.put("/api/origens")
    def mudar_origens():
        banco()
        b = corpo()
        with est.banco.gravar() as c:
            if b.get("loja") in lojas.LOJAS and isinstance(b.get("ligada"), bool):
                Ac.guardar_ajuste(c, "lojas", {**Ac.ajuste(c, "lojas", {}), b["loja"]: b["ligada"]})
            elif isinstance(b.get("wand"), bool):
                Ac.guardar_ajuste(c, "wand", {**Ac.ajuste(c, "wand", {}), "ligado": b["wand"]})
                wand.esquecer_ativo()
            elif isinstance(b.get("colecoes_pastas"), bool):
                Ac.guardar_ajuste(c, "colecoes_pastas", b["colecoes_pastas"])
            else:
                raise Ac.NaoDa("A Estante não entendeu essa mudança.")
        jg.agora()
        return pronto()

    @bp.post("/api/pastas")
    def nova_pasta():
        banco()
        p = escolher("pasta")
        if not p:
            return jsonify({"ok": True, "desistiu": True})
        if not os.path.isdir(p) or Path(p).parent == Path(p) or not sessoes.pasta_so_do_jogo(p):
            raise Ac.NaoDa("Escolha a pasta onde ficam os jogos, e não o disco inteiro nem uma pasta do Windows.")
        with est.banco.gravar() as c:
            l = Ac.ajuste(c, "pastas", [])
            if P.norm_path(p) in {P.norm_path(x) for x in l}:
                raise Ac.NaoDa("A Estante já acompanha essa pasta.")
            Ac.guardar_ajuste(c, "pastas", [*l, p])
        jg.agora()
        return pronto()

    @bp.delete("/api/pastas")
    def tirar_pasta():
        """Deixa de acompanhar. Os jogos dela continuam na estante."""
        banco()
        with est.banco.gravar() as c:
            l = Ac.ajuste(c, "pastas", [])
            fica = [x for x in l if x != corpo().get("caminho")]
            if len(fica) == len(l):
                raise Ac.NaoDa("A Estante não acompanha essa pasta.")
            Ac.guardar_ajuste(c, "pastas", fica)
        return pronto()

    @bp.post("/api/procurar")
    def procurar():
        banco()
        if corpo().get("capas"):
            return jsonify({"ok": True, "fila": jg.capas.pedir(jg.capas.faltando(sempre=True), avisar=True)})
        jg.agora()
        return jsonify({"ok": True})

    return bp

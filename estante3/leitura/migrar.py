"""Migração segura de obras vinculadas a 'Sites que você lê no navegador' (site:<chave>)
para extensões Mihon já instaladas na Estante 3.

- Conversão direta offline quando o formato da URL da extensão é determinístico (ex.: Comix, slugs limpos do Demonic).
- Fallback por busca remota apenas para obras que não podem ser convertidas localmente (ex.: slugs duplamente codificados, Asura Scans).
- Backup automático do banco SQLite (est.copias.guardar('antes')) antes de qualquer alteração.
- Preservação integral de series, caps (lidos/em andamento), cap_posicoes, leituras, capas, status e vínculos.
- Obras não migradas mantêm intacto o vínculo site:<chave> antigo."""
import json
import re
import time
import urllib.parse

from . import navegador as N
from . import obras as O
from .motor import Falha
from .repositorios import NaoDa

# Fallback de associação por pacote quando a extensão ainda não teve baseUrl anotado no estado.json
POR_PACOTE = {
    "eu.kanade.tachiyomi.extension.en.comix": "comix",
    "eu.kanade.tachiyomi.extension.en.asurascans": "asura",
    "eu.kanade.tachiyomi.extension.en.mangademon": "demonic",
}
COMIX_SLUG = re.compile(r"^[a-z0-9]+-[^/\s]+$")
PARAR_BUSCA = ("verificacao", "abrir_site", "venceu", "http", "desligada", "ausente", "motor", "sem_navegador")
ATIVAS = "NOT s.guardada AND s.tirada_em IS NULL AND s.id NOT IN (SELECT sai FROM unioes WHERE situacao='unida')"


def _host(url):
    try:
        h = (urllib.parse.urlsplit(str(url or "")).hostname or "").lower()
    except ValueError:
        return ""
    return h[4:] if h.startswith("www.") else h


def compativeis(est, c):
    """Para cada site do navegador, lista as extensões instaladas compatíveis: {chave_site: [{fonte, nome, pacote, versao}]}."""
    ss = N.sites(c)
    with est.fontes.rep._trava:
        exts = list(est.fontes.rep.e["extensoes"].items())
    r = {}
    for s in ss:
        dominios = {s["dominio"].lower(), *(d.lower() for d in s.get("antigos") or ())}
        achadas = []
        for pacote, e in exts:
            por_pacote = POR_PACOTE.get(pacote) == s["chave"]
            for f in e.get("fontes") or ():
                h = _host(f.get("endereco"))
                if por_pacote or (h and any(h == d or h.endswith("." + d) for d in dominios)):
                    achadas.append({"fonte": f["id"], "nome": f["nome"], "pacote": pacote, "versao": e.get("versao") or ""})
        r[s["chave"]] = achadas
    return r


def _direto(pacote, site, chave, titulo):
    """Converte o slug salvo no site do navegador diretamente para o formato esperado pela extensão.
    Devolve {url, memo, endereco} ou None quando precisa de fallback por busca remota."""
    chave = str(chave or "").strip()
    if not chave:
        return None
    if pacote == "eu.kanade.tachiyomi.extension.en.comix":
        if COMIX_SLUG.fullmatch(chave):
            return {"url": "/" + chave, "memo": None, "endereco": f"https://{site['dominio']}/title/{chave}"}
        return None
    if pacote == "eu.kanade.tachiyomi.extension.en.mangademon":
        # Slugs com encoding duplo/triplo (%25...) vão para o fallback remoto para obter a URL canônica exata
        if "/" not in chave and "?" not in chave and "%25" not in chave.upper():
            return {"url": "/manga/" + chave, "memo": {}, "endereco": f"https://{site['dominio']}/manga/{chave}"}
        return None
    if pacote == "eu.kanade.tachiyomi.extension.en.asurascans":
        # A extensão Asura Scans depende de memo.slug com o sufixo hash de 8 hex
        return None
    return None


def _destino(est, c, chave_site, fonte_id):
    site = next((s for s in N.sites(c) if s["chave"] == chave_site), None)
    if not site:
        raise NaoDa("Esse site não está na lista de sites do navegador.")
    try:
        pacote, f_info = est.fontes.rep.da_fonte(str(fonte_id or ""))
    except Falha:
        raise NaoDa("A extensão de destino não está instalada.") from None
    ext_info = est.fontes.rep.e["extensoes"].get(pacote) or {}
    return site, pacote, f_info, ext_info


def _classificar(c, site, pacote, fonte_id):
    """Classifica as obras ativas de site:<chave> em ja_na_extensao, diretas e busca."""
    fonte_antiga = "site:" + site["chave"]
    linhas = c.execute(
        f"SELECT o.id AS of_id, o.serie, o.chave, o.principal, s.nome "
        f"FROM obra_fontes o JOIN series s ON s.id = o.serie "
        f"WHERE o.fonte=? AND {ATIVAS} ORDER BY s.ordem, o.id",
        (fonte_antiga,),
    ).fetchall()
    ja_tem = {
        r[0]
        for r in c.execute("SELECT DISTINCT serie FROM obra_fontes WHERE fonte=?", (fonte_id,))
    }
    ja, diretas, busca = [], [], []
    vistos = set()
    for r in linhas:
        item = dict(r)
        if item["serie"] in vistos:
            continue
        vistos.add(item["serie"])
        if item["serie"] in ja_tem:
            ja.append(item)
            continue
        conv = _direto(pacote, site, item["chave"], item["nome"])
        if conv:
            diretas.append({**item, **conv})
        else:
            busca.append(item)
    return ja, diretas, busca


def previa(est, chave_site, fonte_id):
    """Simulação somente leitura da migração: quantas entram direto, quantas precisam de busca e quantas já estão na extensão."""
    c = est.banco.ler()
    site, pacote, f_info, ext_info = _destino(est, c, chave_site, fonte_id)
    ja, diretas, busca = _classificar(c, site, pacote, fonte_id)
    return {
        "site": {"chave": site["chave"], "nome": site["nome"], "dominio": site["dominio"]},
        "destino": {"fonte": fonte_id, "nome": f_info["nome"], "pacote": pacote, "versao": ext_info.get("versao") or ""},
        "total": len(ja) + len(diretas) + len(busca),
        "diretas": len(diretas),
        "busca": len(busca),
        "ja_na_extensao": len(ja),
        "amostra_busca": [{"id": x["serie"], "nome": x["nome"]} for x in busca[:20]],
    }


def _slug_limpo(texto):
    t = str(texto or "")
    for _ in range(3):
        t = urllib.parse.unquote(t)
    t = t.strip("/").rpartition("/")[2]
    t = re.sub(r"-(?=[a-f]*\d)[0-9a-f]{8}$", "", t, flags=re.I)
    return O._igual(re.sub(r"[-_]+", " ", t))


def _buscar_uma(est, c, fonte_id, site, item):
    """Fallback remoto conservador: só aceita correspondência única por título ou slug normalizado."""
    nomes_raw = [item["nome"], *(x[0] for x in c.execute("SELECT nome FROM serie_nomes WHERE serie=? ORDER BY ordem LIMIT 6", (item["serie"],)))]
    nomes_busca = list(dict.fromkeys(x.strip() for x in nomes_raw if x and x.strip()))[:3]
    nomes_iguais = {O._igual(x) for x in nomes_raw if x and x.strip()} - {""}
    slug_ref = _slug_limpo(item["chave"]) if item["chave"] else ""
    if not nomes_busca:
        return None, "Obra sem título para procurar na extensão."

    candidatos = {}
    for termo in nomes_busca:
        r = est.fontes.pedir(fonte_id, "buscar", {"texto": termo, "pagina": 1}, 25)
        for o in (r or {}).get("obras") or ():
            u = str(o.get("url") or "").strip()
            t = str(o.get("titulo") or "").strip()
            if not u:
                continue
            memo = o.get("memo") if isinstance(o.get("memo"), dict) else None
            slug_res = _slug_limpo((memo or {}).get("slug") or u)
            if (t and O._igual(t) in nomes_iguais) or (slug_ref and slug_res == slug_ref):
                candidatos[u] = {"url": u, "titulo": t or item["nome"], "capa": o.get("capa"), "memo": o.get("memo")}
        if len(candidatos) == 1:
            break
    if len(candidatos) == 1:
        achado = next(iter(candidatos.values()))
        return achado, None
    if not candidatos:
        return None, "Não achei correspondência exata na extensão."
    return None, "Mais de uma obra parecida na extensão; ligue manualmente."


def _limpar_antigo(c, of_id):
    """Remove o vínculo site:<chave> antigo se não houver capítulos baixados presos às edições dele.
    Mantém intactos caps, cap_posicoes (página/parte), leituras e series."""
    if c.execute("SELECT 1 FROM baixados b JOIN edicoes e ON e.id = b.edicao WHERE e.obra_fonte=?", (of_id,)).fetchone():
        c.execute("UPDATE obra_fontes SET principal=0 WHERE id=?", (of_id,))
        return False
    c.execute("UPDATE cap_posicoes SET edicao=NULL WHERE edicao IN (SELECT id FROM edicoes WHERE obra_fonte=?)", (of_id,))
    c.execute("DELETE FROM edicoes WHERE obra_fonte=?", (of_id,))
    c.execute("DELETE FROM obra_fontes WHERE id=?", (of_id,))
    return True


def migrar(est, chave_site, fonte_id, usar_busca=True, remover_antigo=True, pausa=0.8):
    """Executa a migração com backup prévio obrigatório e relatório final detalhado."""
    c0 = est.banco.ler()
    site, pacote, f_info, _ = _destino(est, c0, chave_site, fonte_id)
    ja, diretas, busca = _classificar(c0, site, pacote, fonte_id)
    if not (ja or diretas or busca):
        return {
            "backup": None,
            "site": site["nome"],
            "destino": f_info["nome"],
            "migradas_diretas": 0,
            "migradas_busca": 0,
            "ja_estavam": 0,
            "removidos_antigos": 0,
            "pendentes": [],
            "erro_fonte": None,
        }

    # Passo A: backup automático obrigatório antes de qualquer escrita
    try:
        backup = est.copias.guardar("antes")
    except Exception as e:
        raise NaoDa(f"Não consegui guardar a cópia de segurança antes de migrar: {e}") from None

    # Passo B: fallback remoto somente para obras que precisam de busca
    achadas, pendentes, erro_fonte = [], [], None
    if busca and not usar_busca:
        pendentes = [{"id": x["serie"], "nome": x["nome"], "motivo": "Precisa de busca na extensão (opção desmarcada)."} for x in busca]
    elif busca:
        for i, item in enumerate(busca):
            if i and pausa > 0:
                time.sleep(pausa)
            try:
                achado, motivo = _buscar_uma(est, est.banco.ler(), fonte_id, site, item)
            except Falha as f:
                if f.codigo in PARAR_BUSCA:
                    erro_fonte = {"codigo": f.codigo, "frase": str(f), "fonte": fonte_id}
                    for resto in busca[i:]:
                        pendentes.append({"id": resto["serie"], "nome": resto["nome"], "motivo": str(f)})
                    break
                pendentes.append({"id": item["serie"], "nome": item["nome"], "motivo": str(f)})
                continue
            if achado:
                achadas.append({**item, **achado})
            else:
                pendentes.append({"id": item["serie"], "nome": item["nome"], "motivo": motivo})

    # Passo C: gravação atômica preservando integralmente progresso, capítulos lidos, posições, capas e histórico
    migradas_diretas = migradas_busca = ja_estavam = removidos = 0
    with est.banco.gravar() as c:
        for item in ja:
            c.execute("UPDATE obra_fontes SET principal=0 WHERE id=?", (item["of_id"],))
            c.execute("UPDATE obra_fontes SET principal=1 WHERE serie=? AND fonte=?", (item["serie"], fonte_id))
            ja_estavam += 1
            if remover_antigo and _limpar_antigo(c, item["of_id"]):
                removidos += 1

        for eh_busca, lista in ((False, diretas), (True, achadas)):
            for item in lista:
                existe = c.execute("SELECT id FROM obra_fontes WHERE serie=? AND fonte=?", (item["serie"], fonte_id)).fetchone()
                if not existe:
                    dados = {k: item.get(k) for k in ("titulo", "capa", "endereco") if item.get(k)}
                    if "titulo" not in dados:
                        dados["titulo"] = item["nome"]
                    memo = json.dumps(item["memo"], ensure_ascii=False) if item.get("memo") is not None else None
                    c.execute(
                        "INSERT INTO obra_fontes (serie, fonte, chave, titulo, dados, memo, origem, principal) VALUES (?,?,?,?,?,?,'pessoa',1)",
                        (item["serie"], fonte_id, item["url"], item.get("titulo") or item["nome"], json.dumps(dados, ensure_ascii=False), memo),
                    )
                    if eh_busca:
                        migradas_busca += 1
                    else:
                        migradas_diretas += 1
                else:
                    c.execute("UPDATE obra_fontes SET principal=1 WHERE id=?", (existe[0],))
                    ja_estavam += 1
                c.execute("UPDATE obra_fontes SET principal=0 WHERE id=?", (item["of_id"],))
                if remover_antigo and _limpar_antigo(c, item["of_id"]):
                    removidos += 1

    est.fontes.vez += 1
    est.avisos.mandar("mudou")
    return {
        "backup": backup,
        "site": site["nome"],
        "destino": f_info["nome"],
        "migradas_diretas": migradas_diretas,
        "migradas_busca": migradas_busca,
        "ja_estavam": ja_estavam,
        "removidos_antigos": removidos,
        "pendentes": pendentes,
        "erro_fonte": erro_fonte,
    }

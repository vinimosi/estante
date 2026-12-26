"""Traz os dados da Estante 2 para o banco da Estante 3.

1. Copia os arquivos antigos para uma pasta temporária e trabalha só com a cópia.
2. Preenche um banco novo, separado (estante.novo.db).
3. Confere: conta os dois lados e refaz os dados antigos a partir do banco, comparando valor por valor.
4. Só se tudo bater o banco novo vira o estante.db. O anterior, se havia, fica guardado com a data.
A pasta da Estante 2 só é lida, do começo ao fim."""
import hashlib
import json
import math
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import antiga as A
from . import lugares
from . import mapa as M
from . import segredos
from .banco import Banco, BancoEstragado, BancoMaisNovo, LIGAR_CAPITULOS, comandos

NOVO, ATUAL = "estante.novo.db", "estante.db"


# ---------------------------------------------------------------- preencher

def _inserir(c, tabela, valores):
    cols = list(valores)
    c.execute(f"INSERT INTO {tabela} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", [valores[k] for k in cols])


def _obra(c, tipo, d, listas, sobra):
    for campo, grupo in listas.items():
        v = sobra.get(campo)
        if v and M.lista_de_textos(v):
            del sobra[campo]
            c.executemany("INSERT INTO etiquetas VALUES (?,?,?,?,?)", [(tipo, d["id"], grupo, i, x) for i, x in enumerate(v)])


def _sobra(c, tipo, ident, sobra):
    c.executemany("INSERT INTO obra_dados VALUES (?,?,?,?)", [(tipo, ident, k, M.texto(v)) for k, v in sobra.items()])


def _jogo(c, d, ordem, guardado):
    cols, sobra = M.colunas({k: v for k, v in d.items() if k != "id"}, M.JOGO)
    if not isinstance(cols.get("nome"), str):
        cols["nome"] = ""
        sobra.setdefault("name", d.get("name"))
    _inserir(c, "jogos", {"id": d["id"], "ordem": ordem, "guardado": guardado, **cols})
    s = sobra.get("sessoes")
    if s and all(isinstance(x, list) and len(x) == 2 and all(M.cabe(y, M.N) and y is not None for y in x) for x in s):
        c.executemany("INSERT INTO jogo_sessoes (jogo, inicio, segundos) VALUES (?,?,?)", [(d["id"], *x) for x in sobra.pop("sessoes")])
    _obra(c, "jogo", d, M.JOGO_LISTAS, sobra)
    _sobra(c, "jogo", d["id"], sobra)


def _sites_regulares(ps):
    return isinstance(ps, dict) and all(
        isinstance(e, dict) and set(e) <= {*M.SITE, "caps"} and all(M.cabe(e.get(k), t) for k, (_, t) in M.SITE.items())
        and isinstance(e.get("caps") or {}, dict) and all(isinstance(v, str) for v in (e.get("caps") or {}).values()) for e in ps.values())


def _numero(rotulo):
    try:
        v = float(rotulo)
        return v if math.isfinite(v) else None
    except ValueError:
        return None


def _serie(c, d, ordem, guardada):
    cols, sobra = M.colunas({k: v for k, v in d.items() if k != "id"}, M.SERIE)
    if not isinstance(cols.get("nome"), str):
        cols["nome"] = ""
        sobra.setdefault("name", d.get("name"))
    _inserir(c, "series", {"id": d["id"], "ordem": ordem, "guardada": guardada, **cols})
    nomes = sobra.get("titulos_alt")
    if nomes and M.lista_de_textos(nomes):
        c.executemany("INSERT INTO serie_nomes VALUES (?,?,?)", [(d["id"], i, x) for i, x in enumerate(sobra.pop("titulos_alt"))])
    if _sites_regulares(sobra.get("por_site") or None):
        for i, (site, e) in enumerate(sobra.pop("por_site").items()):
            _inserir(c, "serie_sites", {"serie": d["id"], "site": site, "ordem": i, **{col: e.get(k) for k, (col, _) in M.SITE.items()}})
            c.executemany("INSERT INTO capitulos VALUES (?,?,?,?,?,?)",
                          [(d["id"], site, k, _numero(k), j, v) for j, (k, v) in enumerate((e.get("caps") or {}).items())])
    p = sobra.get("lendo")
    if isinstance(p, dict) and p.get("n") is not None and set(p) <= set(M.POSICAO) and all(M.cabe(p.get(k), t) for k, (_, t) in M.POSICAO.items()):
        del sobra["lendo"]
        _inserir(c, "posicoes", {"serie": d["id"], **{col: p.get(k) for k, (col, _) in M.POSICAO.items()}})
    _obra(c, "serie", d, M.SERIE_LISTAS, sobra)
    _sobra(c, "serie", d["id"], sobra)


REGISTRO = {"s": ("serie", M.T), "c": ("capitulo", M.N), "t": ("em", M.N), "site": ("site", M.T)}
TOCADA = {"t": ("em", M.N), "k": ("chave", M.T), "titulo": ("titulo", M.T), "artista": ("artista", M.T), "fonte": ("fonte", M.T), "dur": ("duracao", M.N)}


def _registros(c, tabela, itens, campos, arquivo, precisa):
    """Históricos. Um registro fora do formato vai inteiro para as sobras, com a posição dele."""
    for i, x in enumerate(itens):
        cols, sobra = M.colunas(x, campos) if isinstance(x, dict) else ({}, {"?": x})
        if sobra or any(cols.get(k) is None for k in precisa):
            c.execute("INSERT INTO sobras VALUES (?,?,?)", (arquivo, f"{tabela}:{i}", M.texto(x)))
        else:
            _inserir(c, tabela, {"id": i + 1, **cols})


def preencher(banco, tudo, avisar=lambda *a: None):
    lib, lei = tudo["library"], tudo["leitura"]
    for nome, itens in (("um jogo", [*lib.get("games", []), *lib.get("guardados", [])]), ("uma série", [*lei.get("series", []), *lei.get("guardadas", [])])):
        ids = [x.get("id") for x in itens]
        if len(set(ids)) != len(ids) or not all(isinstance(i, str) and i for i in ids):
            raise A.NaoDaParaTrazer(f"Nos dados atuais há mais de {nome} com a mesma identificação. Nada foi trazido, para nenhum se perder.")
    with banco.gravar() as c:
        avisar("jogos", 0)
        for lista, g in (("games", 0), ("guardados", 1)):
            for i, d in enumerate(lib.get(lista, [])):
                _jogo(c, d, i, g)
        todas = [(d, i, g) for lista, g in (("series", 0), ("guardadas", 1)) for i, d in enumerate(lei.get(lista, []))]
        for n, (d, i, g) in enumerate(todas):
            if n % 100 == 0:
                avisar("series", n / len(todas))
            _serie(c, d, i, g)
        avisar("historico", 0)
        _registros(c, "leituras", lei.get("leituras", []), REGISTRO, "leitura", ("serie", "em"))
        _registros(c, "novidades", lei.get("novidades", []), REGISTRO, "leitura", ("serie", "em"))
        _registros(c, "tocadas", tudo["musicas"], TOCADA, "musicas", ("em",))
        c.executemany("INSERT INTO letras VALUES (?,?)", [(k, M.texto(v)) for k, v in tudo["letras"].items() if v is not None])
        ajustes, chaves = segredos.separar(tudo["config"])
        c.executemany("INSERT INTO ajustes VALUES (?,?)", [(k, M.texto(v)) for k, v in ajustes.items()])
        c.executemany("INSERT INTO segredos VALUES (?,?)", [(k, segredos.proteger(v)) for k, v in chaves.items()])
        for arq, d, conhecidas in (("library", lib, {"games", "guardados"}), ("leitura", lei, {"series", "guardadas", "leituras", "novidades"})):
            c.executemany("INSERT INTO sobras VALUES (?,?,?)", [(arq, k, M.texto(v)) for k, v in d.items() if k not in conhecidas])
        for comando in comandos(LIGAR_CAPITULOS):
            c.execute(comando)


# ---------------------------------------------------------------- capas

def _oklch(r, g, b):
    r, g, b = ((x / 255) / 12.92 if x / 255 <= .04045 else ((x / 255 + .055) / 1.055) ** 2.4 for x in (r, g, b))
    l, m, s = ((.4122214708 * r + .5363325363 * g + .0514459929 * b) ** (1 / 3), (.2119034982 * r + .6806995451 * g + .1073969566 * b) ** (1 / 3),
               (.0883024619 * r + .2817188376 * g + .6299787005 * b) ** (1 / 3))
    a, bb = 1.9779984951 * l - 2.428592205 * m + .4505937099 * s, .0259040371 * l + .7827717662 * m - .808675766 * s
    return .2104542553 * l + .793617785 * m - .0040720468 * s, math.hypot(a, bb), math.degrees(math.atan2(bb, a)) % 360


def tinta(arq):
    """(largura, altura, matiz, força): a cor mais presente entre as vivas da capa. (None, ...) se não é uma imagem que abre."""
    from PIL import Image
    try:
        with Image.open(arq) as im:
            larg, alt = im.size
            im.draft("RGB", (80, 112))  # em JPEG, lê já reduzida: bem mais rápido
            pontos = list(im.convert("RGB").resize((20, 28)).getdata())
    except Exception:
        return None, None, None, None
    pesos = {}
    for p in pontos:
        luz, c, h = _oklch(*p)
        if .15 < luz < .95:
            x, w = pesos.setdefault(int(h // 24), [0, 0, 0]), c + .004
            x[0] += (h % 24) * w
            x[1] += c * w
            x[2] += w
    if not pesos:
        return larg, alt, 80, .01
    k, x = max(pesos.items(), key=lambda kv: kv[1][2])
    return larg, alt, round(k * 24 + x[0] / x[2]) % 360, round(x[1] / x[2], 3)


def _resumo(arq):
    return hashlib.sha256(Path(arq).read_bytes()).hexdigest()


def trazer_capas(banco, origem, destino, avisar=lambda *a: None):
    """Copia as capas (cópia conferida pelo conteúdo). Devolve os nomes que as obras usam e que não existem na origem."""
    origem, destino = Path(origem), Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    arquivos = sorted(p for p in origem.glob("*") if p.is_file()) if origem.exists() else []

    def uma(p):
        d = destino / p.name
        r = _resumo(p)
        if not d.exists() or _resumo(d) != r:
            tmp = d.with_name(d.name + ".tmp")
            shutil.copyfile(p, tmp)
            if _resumo(tmp) != r:
                raise OSError(f"a capa {p.name} não foi copiada direito")
            lugares.trocar(tmp, d)
        return (p.name, p.stat().st_size, r, *tinta(d))

    linhas = []
    with ThreadPoolExecutor(8) as ex:
        for i, linha in enumerate(ex.map(uma, arquivos)):
            linhas.append(linha)
            if i % 40 == 0:
                avisar("capas", i / len(arquivos))
    with banco.gravar() as c:
        c.executemany("INSERT INTO capas VALUES (?,?,?,?,?,?,?)", linhas)
    return [r[0] for r in banco.ler().execute(
        "SELECT capa FROM (SELECT capa FROM jogos UNION SELECT capa FROM series) WHERE capa <> '' AND capa NOT IN (SELECT arquivo FROM capas)")]


# ---------------------------------------------------------------- conferir

def refazer(banco):
    """O caminho de volta: os dados no formato da Estante 2, montados só com o que está no banco."""
    c = banco.ler()
    todos = lambda sql, *a: c.execute(sql, a).fetchall()
    sobras = {}
    for r in todos("SELECT * FROM obra_dados"):
        sobras.setdefault((r["tipo"], r["obra"]), {})[r["chave"]] = json.loads(r["valor"])
    etiquetas = {}
    for r in todos("SELECT * FROM etiquetas ORDER BY ordem"):
        etiquetas.setdefault((r["tipo"], r["obra"], r["grupo"]), []).append(r["valor"])

    def obra(r, tipo, campos, listas):
        d = {"id": r["id"], **M.de_volta(r, campos)}
        for campo, grupo in listas.items():
            v = etiquetas.get((tipo, r["id"], grupo))
            if v:
                d[campo] = v
        return d

    sessoes, nomes, sites, caps, posicoes = {}, {}, {}, {}, {}
    for r in todos("SELECT * FROM jogo_sessoes ORDER BY id"):
        sessoes.setdefault(r["jogo"], []).append([r["inicio"], r["segundos"]])
    for r in todos("SELECT * FROM serie_nomes ORDER BY serie, ordem"):
        nomes.setdefault(r["serie"], []).append(r["nome"])
    for r in todos("SELECT * FROM capitulos ORDER BY serie, site, ordem"):
        caps.setdefault((r["serie"], r["site"]), {})[r["rotulo"]] = r["caminho"]
    for r in todos("SELECT * FROM serie_sites ORDER BY serie, ordem"):
        sites.setdefault(r["serie"], {})[r["site"]] = {**M.de_volta(r, M.SITE), "caps": caps.get((r["serie"], r["site"]), {})}
    for r in todos("SELECT * FROM posicoes"):
        posicoes[r["serie"]] = M.de_volta(r, M.POSICAO)

    lib, lei = {"games": [], "guardados": []}, {"series": [], "guardadas": []}
    for r in todos("SELECT * FROM jogos ORDER BY guardado, ordem"):
        d = obra(r, "jogo", M.JOGO, M.JOGO_LISTAS)
        if r["id"] in sessoes:
            d["sessoes"] = sessoes[r["id"]]
        lib["guardados" if r["guardado"] else "games"].append({**d, **sobras.get(("jogo", r["id"]), {})})
    for r in todos("SELECT * FROM series ORDER BY guardada, ordem"):
        d = obra(r, "serie", M.SERIE, M.SERIE_LISTAS)
        for campo, de in (("titulos_alt", nomes), ("por_site", sites), ("lendo", posicoes)):
            if r["id"] in de:
                d[campo] = de[r["id"]]
        lei["guardadas" if r["guardada"] else "series"].append({**d, **sobras.get(("serie", r["id"]), {})})

    fora = {"library": lib, "leitura": lei, "musicas": {}}
    avulsos = {}
    for r in todos("SELECT * FROM sobras"):
        tabela, _, i = r["chave"].partition(":")
        if tabela in ("leituras", "novidades", "tocadas") and i.isdigit():
            avulsos.setdefault(tabela, {})[int(i)] = json.loads(r["valor"])
        else:
            fora[r["arquivo"]][r["chave"]] = json.loads(r["valor"])

    def registros(tabela, campos):
        itens = {r["id"] - 1: M.de_volta(r, campos) for r in todos(f"SELECT * FROM {tabela}")}
        itens.update(avulsos.get(tabela, {}))
        return [itens[i] for i in sorted(itens)]

    lei["leituras"], lei["novidades"] = registros("leituras", REGISTRO), registros("novidades", REGISTRO)
    config = {r["chave"]: json.loads(r["valor"]) for r in todos("SELECT * FROM ajustes")}
    for r in todos("SELECT * FROM segredos"):
        *partes, nome = r["chave"].split(".")
        d = config
        for p in partes:
            d = d.setdefault(p, {})
        d[nome] = segredos.abrir(r["valor"])
    return {"library": lib, "leitura": lei, "config": config, "musicas": registros("tocadas", TOCADA),
            "letras": {r["chave"]: json.loads(r["dados"]) for r in todos("SELECT * FROM letras")}}


def diferencas(a, b, onde="", limite=50):
    """Lugares em que dois dados diferem (só o lugar, nunca o conteúdo: pode haver chave de serviço no meio)."""
    out = []

    def ver(x, y, em):
        if len(out) >= limite:
            return
        if isinstance(x, dict) and isinstance(y, dict):
            for k in {**x, **y}:
                if k not in x or k not in y:
                    out.append(f"{em}.{k}: só em um dos lados")
                else:
                    ver(x[k], y[k], f"{em}.{k}")
        elif isinstance(x, list) and isinstance(y, list):
            if len(x) != len(y):
                out.append(f"{em}: {len(x)} de um lado e {len(y)} do outro")
            for i, (p, q) in enumerate(zip(x, y)):
                ver(p, q, f"{em}[{i}]")
        elif isinstance(x, bool) != isinstance(y, bool) or x != y:
            out.append(f"{em}: valor diferente")

    ver(M.limpar(a), M.limpar(b), onde)
    return out[:limite]


def contar_antiga(tudo):
    j, g = tudo["library"].get("games", []), tudo["library"].get("guardados", [])
    s, gs, lei = tudo["leitura"].get("series", []), tudo["leitura"].get("guardadas", []), tudo["leitura"]
    ps = [e for x in s + gs if isinstance(x.get("por_site"), dict) for e in x["por_site"].values() if isinstance(e, dict)]
    return {
        "Jogos": len(j), "Jogos guardados": len(g), "Segundos jogados": round(sum(x.get("playtime") or 0 for x in j + g)),
        "Sessões de jogo": sum(len(x.get("sessoes") or []) for x in j + g),
        "Séries": len(s), "Séries guardadas": len(gs), "Séries com capítulo lido": sum(x.get("ultimo_lido") is not None for x in s + gs),
        "Capítulos abertos pela metade": sum(bool(x.get("lendo")) for x in s + gs),
        "Outros nomes de séries": sum(len(x.get("titulos_alt") or []) for x in s + gs),
        "Ligações com sites": len(ps), "Links de capítulos": sum(len(e.get("caps") or {}) for e in ps),
        "Histórico de leitura": len(lei.get("leituras", [])), "Novidades": len(lei.get("novidades", [])),
        "Músicas tocadas": len(tudo["musicas"]), "Letras": len(tudo["letras"]), "Configurações": len(tudo["config"]),
    }


def contar_banco(banco):
    um = lambda sql: banco.ler().execute(sql).fetchone()[0] or 0
    fora = lambda t: um(f"SELECT count(*) FROM sobras WHERE chave LIKE '{t}:%'")
    dado = lambda t, k: um(f"SELECT count(*) FROM obra_dados WHERE tipo='{t}' AND chave='{k}'")
    itens = lambda t, k: sum(len(json.loads(r[0])) for r in banco.ler().execute("SELECT valor FROM obra_dados WHERE tipo=? AND chave=?", (t, k)))
    irregulares = [e for r in banco.ler().execute("SELECT valor FROM obra_dados WHERE tipo='serie' AND chave='por_site'")
                   for e in json.loads(r[0]).values() if isinstance(e, dict)]
    segredos_do_topo = um("SELECT count(*) FROM segredos WHERE chave NOT LIKE '%.%'")
    return {
        "Jogos": um("SELECT count(*) FROM jogos WHERE NOT guardado"), "Jogos guardados": um("SELECT count(*) FROM jogos WHERE guardado"),
        "Segundos jogados": round(um("SELECT sum(segundos) FROM jogos")), "Sessões de jogo": um("SELECT count(*) FROM jogo_sessoes") + itens("jogo", "sessoes"),
        "Séries": um("SELECT count(*) FROM series WHERE NOT guardada"), "Séries guardadas": um("SELECT count(*) FROM series WHERE guardada"),
        "Séries com capítulo lido": um("SELECT count(*) FROM series WHERE lido IS NOT NULL"),
        "Capítulos abertos pela metade": um("SELECT count(*) FROM posicoes") + dado("serie", "lendo"),
        "Outros nomes de séries": um("SELECT count(*) FROM serie_nomes") + itens("serie", "titulos_alt"),
        "Ligações com sites": um("SELECT count(*) FROM serie_sites") + len(irregulares),
        "Links de capítulos": um("SELECT count(*) FROM capitulos") + sum(len(e.get("caps") or {}) for e in irregulares),
        "Histórico de leitura": um("SELECT count(*) FROM leituras") + fora("leituras"),
        "Novidades": um("SELECT count(*) FROM novidades") + fora("novidades"),
        "Músicas tocadas": um("SELECT count(*) FROM tocadas") + fora("tocadas"), "Letras": um("SELECT count(*) FROM letras"),
        "Configurações": um("SELECT count(*) FROM ajustes") + segredos_do_topo,
    }


def _baixados(tudo, antiga):
    """Capítulos baixados que a Estante 2 registrou, e quantos arquivos estão no lugar (baixados/<série>/<capítulo>.cbz)."""
    base = Path(antiga) / "baixados"
    esperados = {f"{s['id']}/{k}.cbz" for s in tudo["leitura"].get("series", []) if isinstance(s.get("baixados"), dict) for k in s["baixados"]}
    achados = {p.relative_to(base).as_posix() for p in base.rglob("*.cbz")} if base.exists() else set()
    return {"registrados": len(esperados), "no_lugar": len(esperados & achados), "sem_registro": len(achados - esperados)}


def conferir(banco, tudo, faltam_capas=(), antiga=None):
    a, b = contar_antiga(tudo), contar_banco(banco)
    capas = banco.ler().execute("SELECT count(*) FROM capas").fetchone()[0]
    origem = Path(antiga) / "covers" if antiga else None
    a["Capas"] = sum(p.is_file() for p in origem.glob("*")) if origem and origem.exists() else 0
    b["Capas"] = capas
    b["Capítulos ligados às fontes"] = banco.ler().execute("SELECT count(*) FROM edicoes").fetchone()[0]
    a["Capítulos ligados às fontes"] = banco.ler().execute("SELECT count(*) FROM capitulos").fetchone()[0]
    b["Séries com o mesmo ponto de leitura"] = banco.ler().execute("SELECT count(*) FROM series s WHERE s.lido > 0 AND s.lido = (SELECT max(numero) FROM caps WHERE serie = s.id AND leitura = 'lido')").fetchone()[0]
    a["Séries com o mesmo ponto de leitura"] = sum((x.get("ultimo_lido") or 0) > 0 for x in tudo["leitura"].get("series", []) + tudo["leitura"].get("guardadas", []))
    dif = diferencas({k: v for k, v in tudo.items() if k != "letras"} | {"letras": {k: v for k, v in tudo["letras"].items() if v is not None}}, refazer(banco))
    return {
        "quando": time.time(), "itens": [{"nome": k, "antes": a[k], "agora": b[k]} for k in a], "diferencas": dif,
        "capas_que_ja_faltavam": len(faltam_capas), "letras_estragadas": sum(v is None for v in tudo["letras"].values()),
        "baixados": _baixados(tudo, antiga) if antiga else None,
        "de_fora": [{"nome": k, "motivo": v} for k, v in A.DE_FORA.items() if antiga and (Path(antiga) / k).exists()],
        "certo": not dif and all(a[k] == b[k] for k in a if k != "Letras") and a["Letras"] - b["Letras"] == sum(v is None for v in tudo["letras"].values()),
    }


# ---------------------------------------------------------------- o caminho inteiro

def _o_de_agora(atual, novo):
    """Passa para os dados novos o que é da Estante 3: o tema e o que você fez aqui. {} se ainda não havia dados ou se eles não abrem."""
    from .repor import repor
    if not atual.exists():
        return {}
    try:
        b = Banco(atual)
    except (BancoEstragado, BancoMaisNovo):
        return {}
    try:
        r = b.ler().execute("SELECT valor FROM ajustes WHERE chave='estante3.tela'").fetchone()
        if r:
            with novo.gravar() as c:
                c.execute("INSERT OR REPLACE INTO ajustes VALUES ('estante3.tela', ?)", (r[0],))
        return repor(b, novo)
    finally:
        b.fechar()


def _guardar_o_de_antes(atual):
    """O banco que estava em uso vira estante-antes-<data>.db. Um que não abre é guardado como está."""
    quando = base = time.strftime("%Y%m%d-%H%M%S")
    n = 1
    while any(atual.parent.glob(f"estante-antes-{quando}.db*")):  # nunca por cima de um já guardado no mesmo segundo
        n += 1
        quando = f"{base}-{n}"
    try:
        b = Banco(atual)
    except (BancoEstragado, BancoMaisNovo):
        b = None
    if b is None:
        for resto in ("", "-wal", "-shm"):
            arq = atual.with_name(ATUAL + resto)
            if arq.exists():
                lugares.trocar(arq, atual.with_name(f"estante-antes-{quando}.db{resto}"))
        return
    try:
        b.copiar(atual.with_name(f"estante-antes-{quando}.db"))
        b.ler().execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        b.fechar()
    for resto in ("-wal", "-shm"):
        atual.with_name(ATUAL + resto).unlink(missing_ok=True)


def trazer(antiga, dados, avisar=lambda *a: None, ao_trocar=lambda: None):
    """Faz a conversão. Devolve o relatório da conferência. Se algo não bater, os dados de antes continuam valendo."""
    antiga, dados = Path(antiga), Path(dados)
    if antiga.resolve() == dados.resolve():
        raise A.NaoDaParaTrazer("A Estante 3 não pode usar a mesma pasta de dados da Estante 2.")
    copia, novo, atual = dados / "trazendo", dados / NOVO, dados / ATUAL
    for resto in dados.glob(NOVO + "*"):
        resto.unlink()
    banco = None
    try:
        avisar("copiando", 0)
        tudo = A.abrir(A.copiar(antiga, copia))
        banco = Banco(novo)
        preencher(banco, tudo, avisar)
        faltam = trazer_capas(banco, antiga / "covers", dados / "capas", avisar)
        avisar("conferindo", 0)
        rel = conferir(banco, tudo, faltam, antiga)
        if rel["certo"]:
            rel["voltaram"] = _o_de_agora(atual, banco)
            with banco.gravar() as c:
                c.execute("INSERT OR REPLACE INTO ajustes VALUES ('estante3.conferencia', ?)", (M.texto(rel),))
            banco.ler().execute("PRAGMA wal_checkpoint(TRUNCATE)")
        banco.fechar()
        banco = None
        if rel["certo"]:
            ao_trocar()  # o servidor fecha o banco que está usando
            if atual.exists():
                _guardar_o_de_antes(atual)
            lugares.trocar(novo, atual)
        return rel
    finally:
        if banco:
            banco.fechar()
        shutil.rmtree(copia, ignore_errors=True)
        for resto in dados.glob(NOVO + "*"):
            resto.unlink(missing_ok=True)

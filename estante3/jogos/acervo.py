"""Os jogos no banco: o que entra das lojas e das pastas, o que saiu do lugar, editar, tirar, juntar e separar.

- A Estante nunca apaga um jogo. Desinstalado na loja: `guardado`. Arquivo que sumiu: `fora_desde`. Tirado por você: `tirado_em`.
- O que você muda aqui fica anotado em `mudancas`, para continuar valendo se os dados da Estante 2 forem trazidos de novo.
- Olhar o disco é demorado e fica fora das gravações; dentro delas só se compara e grava."""
import json
import os
import re
import time
import uuid
from pathlib import Path

from . import pastas as P

# campo da fonte (como a Estante 2 grava em outras_fontes) -> coluna do jogo
FONTE = {"loja": "loja", "loja_id": "loja_id", "abrir": "abrir", "exe": "exe", "args": "argumentos", "workdir": "pasta_trabalho", "pasta_jogo": "pasta"}
SITUACOES = ("", "quero", "jogando", "zerei", "larguei")
EDITAVEIS = {"nome": str, "situacao": str, "nota": str, "argumentos": str, "descricao": str, "estudio": str, "ano": int,
             "favorito": bool, "escondido": bool, "pelo_wand": bool, "etiquetas": list}
NA_ESTANTE = "NOT guardado AND tirado_em IS NULL"
# o nome veio de uma loja ou foi você que escreveu: a tela mostra como está (jogo "j" na consulta)
ESCRITO = "(coalesce(j.loja, '') <> '' OR EXISTS (SELECT 1 FROM mudancas m WHERE m.jogo = j.id AND m.campo = 'nome')) AS escrito"


class NaoDa(ValueError):
    """Um pedido que não dá para fazer. O texto vai para a tela."""


# ---------------------------------------------------------------- ler e gravar

def ajuste(c, chave, padrao=None):
    r = c.execute("SELECT valor FROM ajustes WHERE chave=?", (chave,)).fetchone()
    v = json.loads(r[0]) if r else None
    return v if isinstance(v, type(padrao)) or padrao is None else padrao


def guardar_ajuste(c, chave, valor):
    c.execute("INSERT OR REPLACE INTO ajustes VALUES (?,?)", (chave, json.dumps(valor, ensure_ascii=False)))
    anotar(c, "", chave)


def anotar(c, jid, campo):
    c.execute("INSERT OR REPLACE INTO mudancas VALUES (?,?,?)", (jid, campo, time.time()))


def dado(c, jid, chave, padrao=None):
    r = c.execute("SELECT valor FROM obra_dados WHERE tipo='jogo' AND obra=? AND chave=?", (jid, chave)).fetchone()
    return json.loads(r[0]) if r else padrao


def guardar_dado(c, jid, chave, valor):
    if valor in (None, [], {}, ""):
        c.execute("DELETE FROM obra_dados WHERE tipo='jogo' AND obra=? AND chave=?", (jid, chave))
    else:
        c.execute("INSERT OR REPLACE INTO obra_dados VALUES ('jogo',?,?,?)", (jid, chave, json.dumps(valor, ensure_ascii=False)))


def pegar(c, jid):
    r = c.execute("SELECT * FROM jogos WHERE id=?", (jid,)).fetchone()
    if not r:
        raise NaoDa("Esse jogo não está mais na estante.")
    return completo(c, r)


def completo(c, r):
    j = dict(r)
    o = dado(c, j["id"], "outras_fontes", [])
    j["outras"] = [f for f in o if isinstance(f, dict)] if isinstance(o, list) else []
    return j


def todos(c, onde="1"):
    outras = {r[0]: json.loads(r[1]) for r in c.execute("SELECT obra, valor FROM obra_dados WHERE tipo='jogo' AND chave='outras_fontes'")}
    return [{**dict(r), "outras": [f for f in outras.get(r["id"]) or [] if isinstance(f, dict)]} for r in c.execute(f"SELECT * FROM jogos WHERE {onde} ORDER BY ordem")]


def principal(j):
    return {**{k: j.get(col) or "" for k, col in FONTE.items()}, "nome": j["nome"]}


def fontes(j):
    """Todos os jeitos de abrir o jogo, o principal primeiro."""
    return [principal(j)] + [{**{k: f.get(k) or "" for k in FONTE}, "nome": f.get("nome") or j["nome"]} for f in j["outras"]]


def usar(j, f):
    for k, col in FONTE.items():
        j[col] = f.get(k) or ""


def chave_loja(f):
    return f"{f.get('loja')}:{f.get('loja_id')}"


def mudar(c, jid, **colunas):
    c.execute(f"UPDATE jogos SET {', '.join(k + '=?' for k in colunas)} WHERE id=?", (*colunas.values(), jid))


def gravar_fontes(c, j):
    mudar(c, j["id"], **{col: j.get(col) or "" for col in FONTE.values()})
    guardar_dado(c, j["id"], "outras_fontes", j["outras"])


def novo(c, nome, fonte, **campos):
    j = {"id": uuid.uuid4().hex[:12], "nome": nome.strip() or "Jogo sem nome", "outras": []}
    usar(j, fonte)
    ordem = c.execute("SELECT coalesce(max(ordem), -1) + 1 FROM jogos WHERE NOT guardado").fetchone()[0]
    cols = {"id": j["id"], "ordem": ordem, "nome": j["nome"], "aqui": 1, "entrou_em": time.time(), "segundos": 0,
            **{col: j[col] for col in FONTE.values()}, **{k: v for k, v in campos.items() if v}}
    c.execute(f"INSERT INTO jogos ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", tuple(cols.values()))
    return j


def etiquetas(c, jid, grupo, valores):
    c.execute("DELETE FROM etiquetas WHERE tipo='jogo' AND obra=? AND grupo=?", (jid, grupo))
    c.executemany("INSERT INTO etiquetas VALUES ('jogo',?,?,?,?)", [(jid, grupo, i, v) for i, v in enumerate(valores)])


def ler_etiquetas(c, jid, grupo):
    return [r[0] for r in c.execute("SELECT valor FROM etiquetas WHERE tipo='jogo' AND obra=? AND grupo=? ORDER BY ordem", (jid, grupo))]


# ---------------------------------------------------------------- lojas

def aplicar_loja(banco, loja, entradas, abertos=()):
    """Põe na estante o que a loja tem instalado. Devolve o que mudou e os jogos que ainda precisam de capa e dados."""
    fez = {"novos": [], "voltaram": [], "sairam": [], "convertidos": [], "completar": []}
    with banco.gravar() as c:
        jogos = todos(c)
        ignorados = set(ajuste(c, "ignorados_lojas", []))
        mapa = {chave_loja(f): (j, i - 1) for j in reversed(jogos) for i, f in enumerate(fontes(j)) if f["loja"]}
        na_estante = [j for j in jogos if not j["guardado"] and j["tirado_em"] is None]
        vistos = set()
        for e in entradas:
            k = chave_loja(e)
            vistos.add(k)
            f = {"loja": e["loja"], "loja_id": e["loja_id"], "abrir": e.get("abrir") or "", "exe": e.get("exe") or "", "args": e.get("args") or "",
                 "workdir": "", "pasta_jogo": e.get("pasta") or "", "nome": e.get("nome") or ""}
            if k in mapa:
                j, i = mapa[k]
                alvo = principal(j) if i < 0 else j["outras"][i]
                if any((alvo.get(x) or "") != f[x] for x in ("abrir", "exe", "args", "pasta_jogo")):  # mudou de pasta
                    if i < 0:
                        usar(j, {**f, "workdir": j["pasta_trabalho"]})
                    else:
                        j["outras"][i] = {**alvo, **{x: f[x] for x in ("abrir", "exe", "args", "pasta_jogo")}}
                    gravar_fontes(c, j)
                if j["guardado"]:  # foi desinstalado e voltou: volta com tempo, capa e coleções
                    mudar(c, j["id"], guardado=0)
                    if j["tirado_em"] is None:
                        fez["voltaram"].append(j["nome"])
                continue
            if k in ignorados:
                continue
            pasta = e.get("pasta") or ""
            manual = next((j for j in na_estante if not j["loja"] and j["exe"] and pasta and P.dentro(j["exe"], [pasta])), None)
            if manual:  # você já tinha posto esse jogo à mão: passa a abrir pela loja, com tudo o que tinha
                manual["outras"] = [{**principal(manual), "nome": "Arquivo do jogo"}] + manual["outras"]
                usar(manual, f)
                gravar_fontes(c, manual)
                mapa[k] = (manual, -1)
                fez["convertidos"].append(manual["nome"])
                fez["completar"].append((manual["id"], e))
                continue
            j = {**novo(c, e["nome"], f), "guardado": 0, "tirado_em": None}
            mapa[k] = (j, -1)
            fez["novos"].append(j["nome"])
            fez["completar"].append((j["id"], e))
        # o que a loja não mostra mais foi desinstalado, a não ser que o disco esteja desligado
        for j in [x for x in jogos if not x["guardado"] and x["id"] not in abertos]:
            fs = fontes(j)
            ficam = [f for f in fs if not (f["loja"] == loja and chave_loja(f) not in vistos and not P.unidade_ausente(f["pasta_jogo"]))]
            if len(ficam) == len(fs):
                continue
            if not ficam:
                mudar(c, j["id"], guardado=1)
                if j["tirado_em"] is None:
                    fez["sairam"].append(j["nome"])
            else:
                usar(j, ficam[0])
                j["outras"] = ficam[1:]
                gravar_fontes(c, j)
    return fez


# ---------------------------------------------------------------- pastas acompanhadas

def aplicar_pastas(banco, raizes, abertos=(), avisar=print):
    """Jogos novos e versões novas nas pastas acompanhadas. Uma versão nova continua sendo o mesmo jogo, com tudo o que ele tinha."""
    raizes = [p for p in raizes if os.path.isdir(p)]
    fez = {"novos": [], "religados": [], "mudaram": [], "completar": []}
    if not raizes:
        return fez
    de_loja = [f["pasta_jogo"] for j in todos(banco.ler()) for f in fontes(j) if f["loja"] and f["pasta_jogo"]]
    achados = []
    for r in raizes:
        try:
            achados += P.scan_folder(r, de_loja)
        except Exception as e:
            avisar(f"[pastas] não consegui olhar {r}: {e}")
    sem_loja = [j for j in todos(banco.ler()) if not j["loja"] and j["exe"]]
    existe = {j["exe"]: os.path.exists(j["exe"]) for j in sem_loja}
    with banco.gravar() as c:
        jogos = todos(c)
        ignorados, outros = set(ajuste(c, "ignorados", [])), set(ajuste(c, "nao_religar", []))
        conhecidos = {P.norm_path(f["exe"]) for j in jogos for f in fontes(j) if f["exe"]}
        livres = [a for a in achados if not a.get("de_loja") and not a.get("antiga") and not any(P.norm_path(e) in conhecidos for e in a["alternatives"])]
        meus = [j for j in jogos if not j["loja"] and j["exe"] and j["id"] not in abertos]
        pasta_de = lambda j: j["pasta"] or str(Path(j["exe"]).parent)

        def religar(j, a, mesmo=()):
            de = {"exe": j["exe"], "pasta": j["pasta"] or "", "versao": j["versao"], "jogado_em": j["jogado_em"], "em": time.time()}
            j["exe"], j["pasta"] = mesmo[0] if mesmo else a["exe"], a["pasta"]
            guardar_dado(c, j["id"], "mudou_de_pasta", {**de, "para": j["exe"]})  # se era outro jogo, dá para voltar atrás
            fez["mudaram"].append(j["id"])
            gravar_fontes(c, j)
            num = re.sub(r"[^0-9.]", "", j["versao_nova"] or "").strip(".")
            mudar(c, j["id"], fora_desde=None, **({"versao": j["versao_nova"]} if num and num in Path(a["pasta"]).name else {}))
            fez["religados"].append(j["nome"])
            livres.remove(a)

        for j in [x for x in meus if existe.get(x["exe"]) is False]:
            jk, jexe = P.chave_do_jogo(pasta_de(j)), Path(j["exe"]).name.lower()
            for a in livres:
                if marca_de_outro(j["id"], a["pasta"]) in outros:
                    continue
                mesmo = [e for e in a["alternatives"] if Path(e).name.lower() == jexe]
                if (jk and P.chave_do_jogo(a["pasta"]) == jk) or (mesmo and jexe not in P.EXE_GENERICOS):
                    religar(j, a, mesmo)
                    break
        # versão nova ao lado da antiga: o jogo passa a abrir pela mais nova; uma mais velha não vira outro jogo
        vivos = {}
        for j in meus:
            k = P.chave_do_jogo(pasta_de(j))
            if len(k) >= 3 and P.dentro(pasta_de(j), raizes):
                vivos.setdefault(k, []).append(j)
        for a in list(livres):
            iguais = [j for j in vivos.get(P.chave_do_jogo(a["pasta"]), []) if marca_de_outro(j["id"], a["pasta"]) not in outros]
            j = max(iguais, key=lambda x: P.numero_versao(pasta_de(x)), default=None)
            if j and P.numero_versao(a["pasta"]) > P.numero_versao(pasta_de(j)):
                religar(j, a)
            elif j:
                livres.remove(a)
        for a in livres:
            if P.ignorada(a["pasta"], ignorados):
                continue
            meta = a.get("meta") or {}
            j = novo(c, a["name"], {"exe": a["exe"], "pasta_jogo": a["pasta"]}, descricao=meta.get("description"), estudio=meta.get("developer"), pagina=meta.get("url"))
            fez["novos"].append(j["nome"])
            fez["completar"].append((j["id"], {"capa_url": meta.get("image") or ""}))
        for j in todos(c, "exe <> '' AND coalesce(loja, '') = ''"):
            col = P.colecao_da_pasta(j["pasta"] or str(Path(j["exe"]).parent), raizes)
            if col is not None and (j["colecao"] or "") != col:
                mudar(c, j["id"], colecao=col)
    return fez


def marca_de_outro(jid, pasta):
    """Como se anota que a pasta é de outro jogo, e não uma versão nova deste."""
    return f"{jid}|{P.norm_path(pasta)}"


def mudou_de_pasta(c, j):
    """A última troca de pasta que a Estante fez sozinha, se o jogo ainda abre por ela: {"de", "para", "em"}. Senão, None."""
    g = dado(c, j["id"], "mudou_de_pasta")
    if not g or j["loja"] or P.norm_path(g["para"]) != P.norm_path(j["exe"]):
        return None
    onde = lambda exe, pasta: pasta or str(Path(exe).parent)
    return {"de": onde(g["exe"], g["pasta"]), "para": onde(j["exe"], j["pasta"]), "em": g["em"]}


def era_outro_jogo(banco, jid):
    """A pasta nova não era uma versão deste jogo: ele volta para a de antes, e a outra vira um jogo com o que foi jogado nela. Devolve o jogo novo."""
    with banco.gravar() as c:
        j = pegar(c, jid)
        if not mudou_de_pasta(c, j):
            raise NaoDa("Este jogo já não abre por essa pasta.")
        g, nova = dado(c, jid, "mudou_de_pasta"), {"exe": j["exe"], "pasta_jogo": j["pasta"] or ""}
        lugar = nova["pasta_jogo"] or str(Path(nova["exe"]).parent)
        j["exe"], j["pasta"] = g["exe"], g["pasta"]
        gravar_fontes(c, j)
        n = novo(c, P.nice_name(P.pasta_do_titulo(lugar).name), nova)
        jogou = c.execute("SELECT coalesce(sum(segundos), 0), max(inicio + segundos) FROM jogo_sessoes WHERE jogo=? AND inicio >= ?", (jid, int(g["em"]))).fetchone()
        c.execute("UPDATE jogo_sessoes SET jogo=? WHERE jogo=? AND inicio >= ?", (n["id"], jid, int(g["em"])))
        mudar(c, n["id"], segundos=jogou[0], jogado_em=jogou[1])
        mudar(c, jid, versao=g["versao"], segundos=max(0, (j["segundos"] or 0) - jogou[0]), jogado_em=g["jogado_em"] if jogou[1] else j["jogado_em"],
              fora_desde=None if os.path.exists(g["exe"]) or P.unidade_ausente(g["exe"]) else time.time())
        guardar_dado(c, jid, "mudou_de_pasta", None)
        guardar_ajuste(c, "nao_religar", sorted({*ajuste(c, "nao_religar", []), marca_de_outro(jid, lugar)}))
        anotar(c, jid, "fonte")
        return n["id"]


# ---------------------------------------------------------------- está no lugar?

def fonte_fora(f):
    """O arquivo não está mais no lugar. Disco desligado não conta: ele volta sozinho."""
    return bool(not f["loja"] and not f["abrir"] and f["exe"] and not os.path.exists(f["exe"]) and not P.unidade_ausente(f["exe"]))


def conferir_lugar(banco, abertos=()):
    """Marca o que saiu do lugar e desmarca o que voltou. Devolve os nomes dos que saíram agora."""
    olhar = [j for j in todos(banco.ler(), NA_ESTANTE) if j["id"] not in abertos]
    fora = {(j["id"], i) for j in olhar for i, f in enumerate(fontes(j)) if fonte_fora(f)}
    precisam = [j for j in olhar if ((j["id"], 0) in fora) != bool(j["fora_desde"])]
    sairam = []
    if not precisam:
        return sairam
    with banco.gravar() as c:
        for velho in precisam:
            j = pegar(c, velho["id"])
            if fontes(j) != fontes(velho):
                continue  # mudou enquanto a Estante olhava o disco: fica para a próxima vez
            if (j["id"], 0) not in fora:
                mudar(c, j["id"], fora_desde=None)
                continue
            boa = next((i for i in range(len(j["outras"])) if (j["id"], i + 1) not in fora), None)
            if boa is not None:  # ainda abre por outro lugar: passa a abrir por lá
                antiga = {**principal(j), "nome": "Arquivo do jogo"}
                usar(j, j["outras"].pop(boa))
                j["outras"].append(antiga)
                gravar_fontes(c, j)
                mudar(c, j["id"], fora_desde=None)
            else:
                mudar(c, j["id"], fora_desde=time.time())
                sairam.append(j["nome"])
    return sairam


# ---------------------------------------------------------------- o que você faz

def editar(banco, jid, campos):
    with banco.gravar() as c:
        j = pegar(c, jid)
        for k, v in campos.items():
            tipo = EDITAVEIS.get(k)
            if not tipo or not (isinstance(v, tipo) and not (tipo is int and isinstance(v, bool)) or (k == "ano" and v is None)):
                raise NaoDa("A Estante não entendeu essa mudança.")
            if k == "etiquetas":
                limpas = {limpar_colecao(t) for t in v}
                etiquetas(c, jid, "etiqueta", sorted(limpas - {""}, key=str.lower))
            else:
                v = v.strip()[:5000 if k in ("nota", "descricao") else 500] if tipo is str else v
                if k == "situacao" and v not in SITUACOES or k == "nome" and not v or k == "ano" and v is not None and not 1950 <= v <= 2100:
                    raise NaoDa({"nome": "O jogo precisa de um nome.", "ano": "Esse ano não parece certo."}.get(k, "Essa situação não existe."))
                mudar(c, jid, **{k: v})
                if k == "descricao" and v != (j["descricao"] or ""):
                    mudar(c, jid, dados_de="voce")  # a busca automática não troca mais
                    anotar(c, jid, "dados_de")
            anotar(c, jid, k)


def limpar_colecao(t):
    return "/".join(p.strip() for p in str(t).split("/") if p.strip())[:80]


def _um_de_varios(c, o):
    """Muda um jogo e devolve como ele estava, no mesmo formato: mandar de volta desfaz. None se já estava assim."""
    j, antes = pegar(c, o.get("id") if isinstance(o.get("id"), str) else ""), {}
    if "situacao" in o:
        if o["situacao"] not in SITUACOES:
            raise NaoDa("Essa situação não existe.")
        if (j["situacao"] or "") != o["situacao"]:
            antes["situacao"] = j["situacao"] or ""
            mudar(c, j["id"], situacao=o["situacao"])
    if "favorito" in o and bool(j["favorito"]) != bool(o["favorito"]):
        antes["favorito"] = bool(j["favorito"])
        mudar(c, j["id"], favorito=int(bool(o["favorito"])))
    if any(k in o for k in ("etiquetas", "por", "tirar")):
        for k in ("etiquetas", "por", "tirar"):
            if not isinstance(o.get(k, []), list) or not all(isinstance(x, str) for x in o.get(k, [])):
                raise NaoDa("Escreva o nome da coleção.")
        limpas = lambda l: [x for x in dict.fromkeys(limpar_colecao(t) for t in l) if x]
        tem, sai = ler_etiquetas(c, j["id"], "etiqueta"), limpas(o.get("tirar", []))
        fica = limpas(o["etiquetas"]) if "etiquetas" in o else [x for x in dict.fromkeys(tem + limpas(o.get("por", []))) if not any(x == s or x.startswith(s + "/") for s in sai)]
        if fica != tem:
            antes["etiquetas"] = tem
            etiquetas(c, j["id"], "etiqueta", fica)
    for k in antes:
        anotar(c, j["id"], k)
    return {"id": j["id"], **antes} if antes else None


def varios(banco, l):
    """Vários jogos de uma vez: ou mudam todos, ou nenhum."""
    with banco.gravar() as c:
        return [x for x in (_um_de_varios(c, o) for o in l) if x]


def renomear_colecao(banco, de, para):
    """Muda o nome de uma coleção, com as de dentro dela. Sem nome novo, os jogos saem dela. As que vêm das pastas não mudam aqui."""
    de, para = limpar_colecao(de), limpar_colecao(para)
    if not de or para == de or para.startswith(de + "/"):
        raise NaoDa("Escolha outro nome para a coleção.")
    with banco.gravar() as c:
        l = {}
        for r in c.execute("SELECT obra, valor FROM etiquetas WHERE tipo='jogo' AND grupo='etiqueta' ORDER BY ordem").fetchall():
            l.setdefault(r[0], []).append(r[1])
        dentro = lambda x: x == de or x.startswith(de + "/")
        muda = [{"id": i, "etiquetas": [y for y in (((para + x[len(de):]) if para else "") if dentro(x) else x for x in tem) if y]} for i, tem in l.items() if any(map(dentro, tem))]
        if not muda:
            raise NaoDa("Essa coleção vem das pastas dos jogos. Ela muda quando você muda o nome da pasta.")
        return [x for x in (_um_de_varios(c, o) for o in muda) if x]


def zerar(banco, jid, voltar=False):
    """Zera o tempo jogado. O que havia fica guardado no jogo, e dá para voltar atrás."""
    with banco.gravar() as c:
        j = pegar(c, jid)
        if voltar:
            g = dado(c, jid, "zerado")
            if not g:
                raise NaoDa("Não há tempo guardado para devolver.")
            c.executemany("INSERT INTO jogo_sessoes (jogo, inicio, segundos, aqui) VALUES (?,?,?,?)", [(jid, *s) for s in g["sessoes"]])
            mudar(c, jid, segundos=(j["segundos"] or 0) + g["segundos"], jogado_em=max(j["jogado_em"] or 0, g["jogado_em"] or 0) or None)
            guardar_dado(c, jid, "zerado", None)
            c.execute("DELETE FROM mudancas WHERE jogo=? AND campo='zerado'", (jid,))
            return
        g = dado(c, jid, "zerado") or {"segundos": 0, "jogado_em": None, "sessoes": []}  # zerar de novo junta com o de antes
        g["sessoes"] += [list(r) for r in c.execute("SELECT inicio, segundos, aqui FROM jogo_sessoes WHERE jogo=?", (jid,))]
        g.update(segundos=g["segundos"] + (j["segundos"] or 0), jogado_em=j["jogado_em"] or g["jogado_em"])
        guardar_dado(c, jid, "zerado", g)
        c.execute("DELETE FROM jogo_sessoes WHERE jogo=?", (jid,))
        mudar(c, jid, segundos=0, jogado_em=None)
        anotar(c, jid, "zerado")


def nao_e_este(banco, jid):
    """Os dados achados pelo nome são de outro jogo: saem, e a Steam não é mais procurada para este."""
    with banco.gravar() as c:
        j = pegar(c, jid)
        if j["dados_de"] != "steam" or j["loja"] == "steam":
            raise NaoDa("Os dados deste jogo não vieram de uma busca pelo nome.")
        sai = {"descricao": "", "estudio": "", "ano": None, "pagina": "", "dados_de": "", **({"capa": "", "capa_de": ""} if j["capa_de"] == "steam" else {})}
        mudar(c, jid, **sai)
        etiquetas(c, jid, "genero", [])
        guardar_dado(c, jid, "nunca_steam", True)
        for k in (*sai, "nunca_steam"):
            anotar(c, jid, k)


def tirar(banco, jid):
    with banco.gravar() as c:
        pegar(c, jid)
        mudar(c, jid, tirado_em=time.time())
        anotar(c, jid, "tirado_em")


def devolver(banco, jid):
    with banco.gravar() as c:
        pegar(c, jid)
        mudar(c, jid, tirado_em=None, escondido=0)
        anotar(c, jid, "tirado_em")
        anotar(c, jid, "escondido")


def por_arquivo(banco, arq, jid=None):
    """Põe um jogo na estante pelo arquivo dele ou, com jid, corrige onde está um que já existe. Devolve (jogo, é novo?)."""
    from . import atalhos
    arq = os.path.normpath(arq)
    if Path(arq).suffix.lower() not in atalhos.ABRIVEIS or not os.path.isfile(arq):
        raise NaoDa("Escolha um programa (.exe) ou um atalho dele.")
    f = {"exe": arq}
    a = atalhos.alvo(arq)
    if a.get("abrir"):
        f = {"abrir": a["abrir"], "exe": arq}
    elif a:
        f = {"exe": a["exe"], "args": a["argumentos"], "workdir": a["pasta_trabalho"]}
    with banco.gravar() as c:
        jogos = todos(c)
        dono = next((j for j in jogos if j["id"] != jid and any(x["exe"] and P.norm_path(x["exe"]) == P.norm_path(f["exe"]) for x in fontes(j))), None)
        if dono and jid:
            raise NaoDa(f"Esse arquivo já é de {dono['nome']}.")
        if dono:
            mudar(c, dono["id"], tirado_em=None, escondido=0, guardado=0)
            anotar(c, dono["id"], "tirado_em")
            anotar(c, dono["id"], "escondido")
            return dono, False
        if jid:
            j = pegar(c, jid)
            usar(j, f)
            gravar_fontes(c, j)
            mudar(c, jid, fora_desde=None)
            anotar(c, jid, "fonte")
            return j, False
        nome = P.nice_name(Path(arq).stem if Path(arq).suffix.lower() != ".exe" else P.pasta_do_titulo(Path(arq).parent).name if Path(arq).name.lower() in P.EXE_GENERICOS else Path(arq).stem)
        return novo(c, nome, f), True


def _como(f):
    """O que faz dois jeitos de abrir serem o mesmo."""
    return chave_loja(f) if f.get("loja") else f.get("abrir") or P.norm_path(f.get("exe") or "")


SOMADOS = ("segundos", "jogado_em", "entrou_em", "favorito", "descricao", "estudio", "pagina", "ano", "versao", "versao_nova", "estado", "motor", "situacao", "capa",
           "capa_de", "dados_de", "nota")


def juntar(banco, ids, qual, abertos=()):
    """O mesmo jogo de lugares diferentes vira um só, com o tempo e as sessões somados. Os outros ficam fora da estante, sem o que passou para ele.
    Cada um guarda em `juntado` o que deu, para `desjuntar` devolver."""
    with banco.gravar() as c:
        gs = [pegar(c, i) for i in dict.fromkeys(ids)]
        if len(gs) < 2:
            raise NaoDa("Escolha pelo menos dois jogos para juntar.")
        if any(j["id"] in abertos for j in gs):
            raise NaoDa("Feche o jogo antes de juntar.")
        p = next((j for j in gs if j["id"] == qual), gs[0])
        for o in [j for j in gs if j is not p]:
            antes, tinha = {k: p[k] for k in SOMADOS}, [_como(f) for f in fontes(p)]
            deu = {"com": p["id"], "em": time.time(), "segundos": o["segundos"] or 0, "nota": o["nota"] or "", "fontes": fontes(o), "tinha": tinha, "etiquetas": {},
                   "sessoes": [r[0] for r in c.execute("SELECT inicio FROM jogo_sessoes WHERE jogo=?", (o["id"],))]}
            p["outras"] += [f if i or f["loja"] else {**f, "nome": "Arquivo do jogo"} for i, f in enumerate(fontes(o))]
            c.execute("UPDATE jogo_sessoes SET jogo=? WHERE jogo=?", (p["id"], o["id"]))
            datas = lambda k, f: f([x for x in (p[k], o[k]) if x] or [None])
            p.update(segundos=(p["segundos"] or 0) + (o["segundos"] or 0), jogado_em=datas("jogado_em", max), entrou_em=datas("entrou_em", min),
                     favorito=int(bool(p["favorito"] or o["favorito"])))
            for k in ("descricao", "estudio", "pagina", "ano", "versao", "versao_nova", "estado", "motor", "situacao", "capa", "capa_de", "dados_de"):
                p[k] = p[k] or o[k]
            if o["nota"] and o["nota"] not in (p["nota"] or ""):
                p["nota"] = f"{p['nota'] or ''}\n\n{o['nota']}".strip()
            for g in ("etiqueta", "genero"):
                eram = ler_etiquetas(c, p["id"], g)
                deu["etiquetas"][g] = [x for x in ler_etiquetas(c, o["id"], g) if x not in eram]
                etiquetas(c, p["id"], g, list(dict.fromkeys(eram + deu["etiquetas"][g])))
            deu["campos"] = {k: [antes[k], p[k]] for k in SOMADOS if k != "segundos" and antes[k] != p[k]}
            guardar_dado(c, o["id"], "juntado", deu)
            usar(o, {})
            o["outras"] = []
            gravar_fontes(c, o)
            mudar(c, o["id"], segundos=0, tirado_em=time.time())
            guardar_dado(c, o["id"], "juntado_em", p["id"])
        vistas, unicas = {_como(principal(p))}, []
        for f in p["outras"]:
            f = {**{k: "" for k in FONTE}, **f}
            if _como(f) not in vistas:
                vistas.add(_como(f))
                unicas.append(f)
        p["outras"] = unicas
        gravar_fontes(c, p)
        mudar(c, p["id"], **{k: p[k] for k in SOMADOS})
        return p["id"]


def desjuntar(c, oid):
    """Desfaz uma junção: cada um volta com o tempo, as sessões, as notas e a capa que tinha. O que mudou depois de juntar fica com o que estava na estante."""
    o, g = pegar(c, oid), dado(c, oid, "juntado")
    if not g:
        raise NaoDa("Não há como desfazer: esses jogos já estão separados.")
    p = pegar(c, g["com"])
    if p["tirado_em"] is not None:
        raise NaoDa(f"{p['nome']} não está mais na estante. Devolva ele antes.")
    zerou = c.execute("SELECT em FROM mudancas WHERE jogo=? AND campo='zerado'", (p["id"],)).fetchone()
    if g["segundos"] and zerou and zerou[0] > g["em"]:
        raise NaoDa("O tempo foi zerado depois de juntar. Use \"Devolver o tempo de antes\", separe e zere de novo.")
    minhas, tinha, agora = {_como(f) for f in g["fontes"]}, set(g["tinha"]), {_como(f): f for f in fontes(p)}
    ficam = [f for f in fontes(p) if _como(f) not in minhas or _como(f) in tinha]
    if ficam:
        usar(p, ficam[0])
        p["outras"] = ficam[1:]
        gravar_fontes(c, p)
    volta = [{**f, **{k: agora.get(_como(f), f)[k] for k in FONTE}} for f in g["fontes"]]  # a loja pode ter mudado o jogo de pasta enquanto isso
    usar(o, volta[0])
    o["outras"] = volta[1:]
    gravar_fontes(c, o)
    c.execute("UPDATE jogo_sessoes SET jogo=? WHERE jogo=? AND inicio IN (SELECT value FROM json_each(?))", (o["id"], p["id"], json.dumps(g["sessoes"])))
    cols = {k: antes for k, (antes, depois) in g["campos"].items() if p[k] == depois}  # o que você mudou depois não é seu para desfazer
    if "nota" in g["campos"] and "nota" not in cols and g["nota"]:
        n = p["nota"] or ""
        cols["nota"] = n.replace("\n\n" + g["nota"], "", 1) if "\n\n" + g["nota"] in n else n.removeprefix(g["nota"]).lstrip() if n.startswith(g["nota"]) else n
    mudar(c, p["id"], segundos=max(0, (p["segundos"] or 0) - g["segundos"]), **cols)
    for grupo, vieram in g["etiquetas"].items():
        if vieram:
            etiquetas(c, p["id"], grupo, [x for x in ler_etiquetas(c, p["id"], grupo) if x not in vieram])
    mudar(c, o["id"], segundos=g["segundos"], tirado_em=None)
    for k in ("juntado", "juntado_em"):
        guardar_dado(c, o["id"], k, None)
    return p["id"]


def desfazer_juntar(banco, ids, abertos=()):
    with banco.gravar() as c:
        for i in reversed(ids):
            if (dado(c, i, "juntado") or {}).get("com") in abertos:
                raise NaoDa("Feche o jogo antes de separar.")
            desjuntar(c, i)


def tornar_principal(banco, jid, i):
    with banco.gravar() as c:
        j = pegar(c, jid)
        if not 0 <= i < len(j["outras"]):
            raise NaoDa("Esse jeito de abrir não existe mais.")
        antiga = principal(j)
        nova, j["outras"][i] = j["outras"][i], {**antiga, "nome": j["nome"] if antiga["loja"] else "Arquivo do jogo"}
        usar(j, nova)
        gravar_fontes(c, j)
        mudar(c, jid, fora_desde=None)
        anotar(c, jid, "fonte")


def separar(banco, jid, i):
    with banco.gravar() as c:
        j = pegar(c, jid)
        if not 0 <= i < len(j["outras"]):
            raise NaoDa("Esse jeito de abrir não existe mais.")
        f, abre = j["outras"][i], _como(principal(j))
        juntos = [(r[0], json.loads(r[1])) for r in c.execute("SELECT obra, valor FROM obra_dados WHERE tipo='jogo' AND chave='juntado'")]
        juntos = sorted(((o, g) for o, g in juntos if g["com"] == jid), key=lambda x: -x[1]["em"])
        so_dele = lambda g: {_como(x) for x in g["fontes"]} - set(g["tinha"])
        # o jeito de abrir veio de um jogo juntado; ou é o que já era deste, e quem abre hoje é o do outro
        volta = next((o for o, g in juntos if _como(f) in so_dele(g)), None) or next((o for o, g in juntos if _como(f) in g["tinha"] and abre in so_dele(g)), None)
        if volta:
            desjuntar(c, volta)
            nao_juntar(c, [jid, volta])
            anotar(c, jid, "fonte")
            return volta, True
        j["outras"].pop(i)
        gravar_fontes(c, j)
        nome = f.get("nome") if f.get("nome") not in (None, "", "Arquivo do jogo") else j["nome"]
        n = novo(c, nome, f)
        nao_juntar(c, [jid, n["id"]])
        anotar(c, jid, "fonte")
        return n["id"], False


def nao_juntar(c, ids):
    guardar_ajuste(c, "nao_juntar", sorted({*ajuste(c, "nao_juntar", []), "|".join(sorted(ids))}))


def repetidos(c):
    """Grupos com o mesmo nome vindos de lugares diferentes: provavelmente o mesmo jogo."""
    grupos, nao = {}, set(ajuste(c, "nao_juntar", []))
    for r in c.execute(f"SELECT id, nome, loja FROM jogos WHERE {NA_ESTANTE} AND NOT coalesce(escondido, 0) ORDER BY ordem"):
        grupos.setdefault(P._clean(r["nome"]), []).append(dict(r))
    return [g for k, g in grupos.items() if k and len(g) > 1 and len({x["loja"] or "" for x in g}) > 1 and "|".join(sorted(x["id"] for x in g)) not in nao]

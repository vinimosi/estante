"""De qual campo da Estante 2 para qual coluna do banco, nos dois sentidos.

A volta (banco -> formato antigo) existe para a conferência: a conversão só vale se der para refazer os dados
antigos inteiros a partir do banco. Valor com tipo inesperado não é adivinhado: vai para obra_dados como veio."""
import json
import math

T, N, I, B = "texto", "numero", "inteiro", "sim_ou_nao"

JOGO = {
    "name": ("nome", T), "exe": ("exe", T), "args": ("argumentos", T), "workdir": ("pasta_trabalho", T), "pasta_jogo": ("pasta", T),
    "abrir": ("abrir", T), "loja": ("loja", T), "loja_id": ("loja_id", T), "colecao_pasta": ("colecao", T),
    "favorite": ("favorito", B), "hidden": ("escondido", B), "pelo_wand": ("pelo_wand", B),
    "situacao": ("situacao", T), "nota": ("nota", T), "playtime": ("segundos", N), "last_played": ("jogado_em", N), "added": ("entrou_em", N),
    "fora_desde": ("fora_desde", N), "cover": ("capa", T), "capa_de": ("capa_de", T), "dados_de": ("dados_de", T), "year": ("ano", I),
    "description": ("descricao", T), "developer": ("estudio", T), "url": ("pagina", T), "version": ("versao", T),
    "latest_version": ("versao_nova", T), "status": ("estado", T), "engine": ("motor", T), "update_checked": ("conferido_em", N),
}
JOGO_LISTAS = {"tags": "etiqueta", "genres": "genero"}
SERIE = {
    "name": ("nome", T), "description": ("descricao", T), "tipo": ("tipo", T), "autor": ("autor", T), "year": ("ano", I),
    "status": ("publicacao", T), "lista_anilist": ("lista", T), "favorite": ("favorito", B), "hidden": ("escondido", B), "added": ("entrou_em", N),
    "cover": ("capa", T), "capa_manual": ("capa_manual", B), "capa_de": ("capa_de", T), "dados_de": ("dados_de", T),
    "ultimo_lido": ("lido", N), "ultima_leitura": ("lido_em", N), "site_lido": ("lido_site", T), "caminho_lido": ("lido_caminho", T),
    "ultimo_disponivel": ("disponivel", N), "novo_desde": ("novo_desde", N), "verificado_em": ("verificado_em", N),
    "site": ("site", T), "slug": ("slug", T), "anilist_id": ("anilist_id", I), "mal_id": ("mal_id", I), "mu_id": ("mu_id", I),
    "url_anilist": ("pagina_anilist", T), "url_mu": ("pagina_mu", T), "traducao_completa": ("traducao_completa", B),
    "nota_mu": ("nota_mu", N), "votos_mu": ("votos_mu", I),
}
SERIE_LISTAS = {"tags": "etiqueta", "genres": "genero", "temas": "tema"}
SITE = {"slug": ("slug", T), "serie": ("pagina", T), "ultimo": ("ultimo", N), "visto": ("visto", N)}
POSICAO = {"n": ("capitulo", N), "site": ("site", T), "caminho": ("caminho", T), "t": ("em", N), "pct": ("parte", N),
           "pagina": ("pagina", I), "total": ("paginas", I)}


def cabe(v, tipo):
    if v is None:
        return True
    if tipo == T:
        return isinstance(v, str) and "\0" not in v and _utf8(v)
    if tipo == B:
        return isinstance(v, bool)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return False
    return abs(v) < 2 ** 53 and (tipo == N or isinstance(v, int))


def _utf8(v):
    try:
        v.encode("utf-8")
        return True
    except UnicodeEncodeError:
        return False


def vazio(v):
    return v is None or (isinstance(v, (list, dict)) and not v)


def texto(v):
    return json.dumps(v, ensure_ascii=not _utf8(json.dumps(v, ensure_ascii=False)), separators=(",", ":"))


def colunas(d, campos):
    """Separa um dicionário em {coluna: valor} e {campo: valor} do que não coube."""
    cols, sobra = {}, {}
    for k, v in d.items():
        if k in campos and cabe(v, campos[k][1]):
            cols[campos[k][0]] = v
        elif not vazio(v):
            sobra[k] = v
    return cols, sobra


def de_volta(linha, campos):
    out = {}
    for k, (col, tipo) in campos.items():
        v = linha[col]
        if v is not None:
            out[k] = bool(v) if tipo == B else v
    return out


def lista_de_textos(v):
    return isinstance(v, list) and all(isinstance(x, str) and _utf8(x) for x in v)


def limpar(d):
    """Para comparar: campo que falta e campo vazio (None, [] ou {}) são a mesma coisa."""
    if isinstance(d, dict):
        return {k: x for k, x in ((k, limpar(v)) for k, v in d.items()) if not vazio(x)}
    if isinstance(d, list):
        return [limpar(x) for x in d]
    return d

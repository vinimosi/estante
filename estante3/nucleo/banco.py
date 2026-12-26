"""O banco da Estante (SQLite, um arquivo só: estante.db).

- Cada mudança entra inteira ou não entra: `with banco.gravar() as c:` desfaz tudo se algo der errado no meio.
- Um arquivo estragado nunca vira estante vazia: abrir dá BancoEstragado e nada é gravado por cima.
- Mudança de formato: acrescente um passo no fim de PASSOS. Antes de mudar, a Estante guarda uma cópia sozinha.
- Obra e histórico nunca são apagados por aqui; o que sai do disco ganha `fora_desde`."""
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from .lugares import trocar

# Os capítulos da Estante 2 (um número por série e links por site) no formato da Estante 3. Roda na mudança para o formato 4 e ao trazer os dados.
LIGAR_CAPITULOS = """
INSERT INTO obra_fontes (serie, fonte, chave, origem, principal, vista_em)
  SELECT x.serie, 'site:' || x.site, coalesce(x.slug, ''), 'trazido', x.site = coalesce(s.site, ''), x.visto FROM serie_sites x JOIN series s ON s.id = x.serie ORDER BY x.serie, x.ordem;
INSERT INTO caps (serie, numero, rotulo, leitura, leitura_de, lido_em)
  SELECT n.serie, n.numero, 'Capítulo ' || replace(printf('%g', n.numero), '.', ','), iif(n.numero <= s.lido, 'lido', 'nao_lido'), iif(n.numero <= s.lido, 'trazido', NULL),
    iif(n.numero <= s.lido, (SELECT max(em) FROM leituras l WHERE l.serie = n.serie AND l.capitulo = n.numero), NULL)
  FROM (SELECT serie, numero FROM capitulos WHERE numero IS NOT NULL UNION SELECT serie, capitulo FROM leituras WHERE capitulo IS NOT NULL
    UNION SELECT serie, capitulo FROM posicoes UNION SELECT id, lido FROM series WHERE lido > 0) n JOIN series s ON s.id = n.serie ORDER BY n.serie, n.numero;
-- capítulo sem número nunca é juntado com o de outro site: a marca só serve para achar a edição dele logo abaixo
INSERT INTO caps (serie, rotulo, leitura_de) SELECT serie, rotulo, '@' || site FROM capitulos WHERE numero IS NULL ORDER BY serie, site, ordem;
INSERT INTO edicoes (cap, obra_fonte, chave, numero, ordem, memo, na_fonte, vista_em)
  SELECT c.id, o.id, k.rotulo, k.numero, k.ordem, json_object('caminho', k.caminho), 'disponivel', o.vista_em FROM capitulos k JOIN obra_fontes o ON o.serie = k.serie AND o.fonte = 'site:' || k.site
  JOIN caps c ON c.serie = k.serie AND iif(k.numero IS NULL, c.leitura_de = '@' || k.site AND c.rotulo = k.rotulo, c.numero = k.numero);
UPDATE caps SET leitura_de = NULL WHERE leitura_de LIKE '@%';
INSERT INTO cap_posicoes (cap, edicao, pagina, parte, paginas, em)
  SELECT c.id, (SELECT e.id FROM edicoes e JOIN obra_fontes o ON o.id = e.obra_fonte WHERE e.cap = c.id AND o.fonte = 'site:' || p.site LIMIT 1), coalesce(p.pagina, 0), coalesce(p.parte, 0), p.paginas, coalesce(p.em, 0)
  FROM posicoes p JOIN caps c ON c.serie = p.serie AND c.numero = p.capitulo;
UPDATE caps SET leitura = 'andamento', leitura_de = 'trazido' WHERE leitura = 'nao_lido' AND id IN (SELECT cap FROM cap_posicoes);
"""

PASSOS = ["""
CREATE TABLE jogos (
  id TEXT PRIMARY KEY, ordem INTEGER NOT NULL, guardado INTEGER NOT NULL DEFAULT 0,  -- guardado: desinstalado na loja, volta com tudo
  nome TEXT NOT NULL, exe TEXT, argumentos TEXT, pasta_trabalho TEXT, pasta TEXT, abrir TEXT, loja TEXT, loja_id TEXT, colecao TEXT,
  favorito INTEGER, escondido INTEGER, pelo_wand INTEGER,
  situacao TEXT, nota TEXT, segundos REAL, jogado_em REAL, entrou_em REAL, fora_desde REAL,
  capa TEXT, capa_de TEXT, dados_de TEXT, ano INTEGER, descricao TEXT, estudio TEXT, pagina TEXT,
  versao TEXT, versao_nova TEXT, estado TEXT, motor TEXT, conferido_em REAL);
CREATE TABLE jogo_sessoes (id INTEGER PRIMARY KEY, jogo TEXT NOT NULL REFERENCES jogos(id), inicio REAL NOT NULL, segundos REAL NOT NULL);
CREATE INDEX jogo_sessoes_i ON jogo_sessoes(jogo, inicio);
CREATE INDEX jogo_sessoes_t ON jogo_sessoes(inicio);

CREATE TABLE series (
  id TEXT PRIMARY KEY, ordem INTEGER NOT NULL, guardada INTEGER NOT NULL DEFAULT 0,  -- guardada: a pasta dela deixou de ser acompanhada
  nome TEXT NOT NULL, descricao TEXT, tipo TEXT, autor TEXT, ano INTEGER, publicacao TEXT, lista TEXT,
  favorito INTEGER, escondido INTEGER, entrou_em REAL,
  capa TEXT, capa_manual INTEGER, capa_de TEXT, dados_de TEXT,
  lido REAL, lido_em REAL, lido_site TEXT, lido_caminho TEXT, disponivel REAL, novo_desde REAL, verificado_em REAL,
  site TEXT, slug TEXT, anilist_id INTEGER, mal_id INTEGER, mu_id INTEGER, pagina_anilist TEXT, pagina_mu TEXT,
  traducao_completa INTEGER, nota_mu REAL, votos_mu INTEGER);
CREATE TABLE serie_nomes (serie TEXT NOT NULL REFERENCES series(id), ordem INTEGER NOT NULL, nome TEXT NOT NULL, PRIMARY KEY (serie, ordem)) WITHOUT ROWID;
CREATE TABLE serie_sites (serie TEXT NOT NULL REFERENCES series(id), site TEXT NOT NULL, ordem INTEGER NOT NULL,
  slug TEXT, pagina TEXT, ultimo REAL, visto REAL, PRIMARY KEY (serie, site)) WITHOUT ROWID;
CREATE TABLE capitulos (serie TEXT NOT NULL, site TEXT NOT NULL, rotulo TEXT NOT NULL, numero REAL, ordem INTEGER NOT NULL, caminho TEXT,
  PRIMARY KEY (serie, site, rotulo), FOREIGN KEY (serie, site) REFERENCES serie_sites(serie, site)) WITHOUT ROWID;
CREATE TABLE posicoes (  -- onde você parou dentro do capítulo aberto
  serie TEXT PRIMARY KEY REFERENCES series(id), capitulo REAL NOT NULL, site TEXT, caminho TEXT, em REAL, parte REAL, pagina INTEGER, paginas INTEGER) WITHOUT ROWID;

-- grupo: "etiqueta" (posta por você), "genero" ou "tema"
CREATE TABLE etiquetas (tipo TEXT NOT NULL CHECK (tipo IN ('jogo', 'serie')), obra TEXT NOT NULL, grupo TEXT NOT NULL, ordem INTEGER NOT NULL,
  valor TEXT NOT NULL, PRIMARY KEY (tipo, obra, grupo, ordem)) WITHOUT ROWID;
CREATE INDEX etiquetas_v ON etiquetas(tipo, grupo, valor);
-- o que ainda não tem coluna própria (respostas dos serviços, campos que a Estante não conhece), guardado como veio
CREATE TABLE obra_dados (tipo TEXT NOT NULL CHECK (tipo IN ('jogo', 'serie')), obra TEXT NOT NULL, chave TEXT NOT NULL, valor TEXT NOT NULL,
  PRIMARY KEY (tipo, obra, chave)) WITHOUT ROWID;

-- históricos: sem ligação obrigatória com a obra, para um registro nunca se perder por causa dela
CREATE TABLE leituras (id INTEGER PRIMARY KEY, serie TEXT NOT NULL, capitulo REAL, em REAL NOT NULL, site TEXT);
CREATE INDEX leituras_s ON leituras(serie, capitulo);
CREATE INDEX leituras_t ON leituras(em);
CREATE TABLE novidades (id INTEGER PRIMARY KEY, serie TEXT NOT NULL, capitulo REAL, em REAL NOT NULL, site TEXT);
CREATE INDEX novidades_t ON novidades(em);
CREATE TABLE tocadas (id INTEGER PRIMARY KEY, em REAL NOT NULL, chave TEXT, titulo TEXT, artista TEXT, fonte TEXT, duracao REAL);
CREATE INDEX tocadas_t ON tocadas(em);
CREATE TABLE letras (chave TEXT PRIMARY KEY, dados TEXT NOT NULL) WITHOUT ROWID;

-- as capas são arquivos na pasta "capas"; aqui ficam a medida e a tinta (matiz e força) de cada uma
CREATE TABLE capas (arquivo TEXT PRIMARY KEY, bytes INTEGER NOT NULL, sha256 TEXT NOT NULL, largura INTEGER, altura INTEGER, matiz INTEGER, forca REAL) WITHOUT ROWID;

CREATE TABLE ajustes (chave TEXT PRIMARY KEY, valor TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE segredos (chave TEXT PRIMARY KEY, valor BLOB NOT NULL) WITHOUT ROWID;
CREATE TABLE sobras (arquivo TEXT NOT NULL, chave TEXT NOT NULL, valor TEXT NOT NULL, PRIMARY KEY (arquivo, chave)) WITHOUT ROWID;
""", """
-- etapa 2, jogos. "aqui": nasceu na Estante 3 (trazer os dados da Estante 2 de novo não pode levar embora)
ALTER TABLE jogos ADD COLUMN aqui INTEGER;
ALTER TABLE jogos ADD COLUMN tirado_em REAL;  -- você tirou da estante: não volta sozinho, e dá para devolver
ALTER TABLE jogo_sessoes ADD COLUMN aqui INTEGER;
-- a sessão entra no banco enquanto o jogo roda. Só a que está aberta tem os campos daqui para baixo
ALTER TABLE jogo_sessoes ADD COLUMN aberta INTEGER;
ALTER TABLE jogo_sessoes ADD COLUMN ate REAL;
ALTER TABLE jogo_sessoes ADD COLUMN relogio REAL;
ALTER TABLE jogo_sessoes ADD COLUMN pasta TEXT;
-- o que você mudou na Estante 3, campo por campo (jogo vazio: configuração)
CREATE TABLE mudancas (jogo TEXT NOT NULL, campo TEXT NOT NULL, em REAL NOT NULL, PRIMARY KEY (jogo, campo)) WITHOUT ROWID;
""", """
-- etapa 5, música. "ouvida": segundos que tocaram de verdade; "tirada": saiu da vista, e dá para devolver
ALTER TABLE tocadas ADD COLUMN aqui INTEGER;
ALTER TABLE tocadas ADD COLUMN album TEXT;
ALTER TABLE tocadas ADD COLUMN ouvida REAL;
ALTER TABLE tocadas ADD COLUMN tirada REAL;
CREATE INDEX tocadas_c ON tocadas(chave, em);
-- cada gravação (nome, artista e duração) com a letra dela, o acerto do tempo e o disco
CREATE TABLE faixas (id INTEGER PRIMARY KEY, nome TEXT NOT NULL, duracao REAL NOT NULL, titulo TEXT, artista TEXT, atraso REAL NOT NULL DEFAULT 0,
  letra TEXT, letra_em REAL, disco TEXT, disco_em REAL);
CREATE INDEX faixas_n ON faixas(nome, duracao);
CREATE TABLE artistas (id TEXT PRIMARY KEY, dados TEXT NOT NULL, em REAL NOT NULL) WITHOUT ROWID;
""", """
-- etapa 3, leitura. A leitura mora no capítulo da obra; "edicoes" é o mesmo capítulo em cada fonte. leitura_de: trazido (da Estante 2) ou pessoa
ALTER TABLE series ADD COLUMN aqui INTEGER;
ALTER TABLE series ADD COLUMN tirada_em REAL;
CREATE TABLE obra_fontes (id INTEGER PRIMARY KEY, serie TEXT NOT NULL REFERENCES series(id), fonte TEXT NOT NULL, chave TEXT NOT NULL,
  titulo TEXT, dados TEXT, memo TEXT, origem TEXT NOT NULL, principal INTEGER NOT NULL DEFAULT 0, vista_em REAL, situacao TEXT,
  UNIQUE (serie, fonte, chave));
CREATE INDEX obra_fontes_c ON obra_fontes(fonte, chave);
CREATE TABLE caps (id INTEGER PRIMARY KEY, serie TEXT NOT NULL REFERENCES series(id), temporada INTEGER, volume REAL, numero REAL, rotulo TEXT NOT NULL,
  leitura TEXT NOT NULL DEFAULT 'nao_lido' CHECK (leitura IN ('nao_lido', 'andamento', 'lido')), leitura_de TEXT, lido_em REAL);
CREATE INDEX caps_s ON caps(serie, numero);
CREATE TABLE edicoes (id INTEGER PRIMARY KEY, cap INTEGER NOT NULL REFERENCES caps(id), obra_fonte INTEGER NOT NULL REFERENCES obra_fontes(id),
  chave TEXT NOT NULL, nome TEXT, temporada INTEGER, volume REAL, numero REAL, grupos TEXT, idioma TEXT, saiu_em REAL, ordem INTEGER, acesso TEXT, memo TEXT,
  na_fonte TEXT NOT NULL CHECK (na_fonte IN ('disponivel', 'removido', 'desconhecido')), vista_em REAL, sumiu_em REAL,
  UNIQUE (obra_fonte, chave));
CREATE INDEX edicoes_c ON edicoes(cap);
CREATE TABLE cap_posicoes (cap INTEGER PRIMARY KEY REFERENCES caps(id), edicao INTEGER, pagina INTEGER NOT NULL, parte REAL NOT NULL,
  paginas INTEGER, em REAL NOT NULL);
""" + LIGAR_CAPITULOS, """
-- obras repetidas. "dados": cada linha que mudou, para desfazer. negada: a pessoa disse que não são a mesma
CREATE TABLE unioes (id INTEGER PRIMARY KEY, fica TEXT NOT NULL, sai TEXT NOT NULL, situacao TEXT NOT NULL CHECK (situacao IN ('unida', 'desfeita', 'negada')),
  em REAL NOT NULL, desfeita_em REAL, dados TEXT);
CREATE INDEX unioes_s ON unioes(sai);
""", """
-- capítulos baixados e a fila. edicao: de que fonte veio (vazio: copiado da Estante 2). arquivo: dentro de <pasta>/Baixados. problema: ausente ou estragado
CREATE TABLE baixados (id INTEGER PRIMARY KEY, cap INTEGER NOT NULL REFERENCES caps(id), edicao INTEGER,
  situacao TEXT NOT NULL CHECK (situacao IN ('fila', 'baixando', 'pausado', 'erro', 'completo')), ordem INTEGER NOT NULL, codigo TEXT NOT NULL,
  paginas INTEGER, prontas INTEGER NOT NULL DEFAULT 0, erro TEXT, arquivo TEXT, bytes INTEGER, problema TEXT, pedido_em REAL NOT NULL, pronto_em REAL);
CREATE INDEX baixados_c ON baixados(cap);
CREATE INDEX baixados_s ON baixados(situacao, ordem);
-- as páginas de um capítulo que ainda não está completo. arquivo e sha256 só existem depois de a imagem abrir inteira
CREATE TABLE baixar_paginas (baixado INTEGER NOT NULL REFERENCES baixados(id), n INTEGER NOT NULL, url TEXT NOT NULL, imagem TEXT, arquivo TEXT, sha256 TEXT,
  PRIMARY KEY (baixado, n)) WITHOUT ROWID;
""", """
-- o leitor. aqui: capítulo terminado na Estante 3 (trazer os dados da Estante 2 de novo não pode levar embora)
ALTER TABLE leituras ADD COLUMN aqui INTEGER;
""", """
-- biblioteca e contas. nota: a sua, de 0 a 10. Em `mudancas`, uma obra da Leitura entra como "serie:" e o número dela
ALTER TABLE series ADD COLUMN nota REAL;
ALTER TABLE novidades ADD COLUMN aqui INTEGER;
-- cada obra em cada conta (MangaUpdates, MyAnimeList). base: o último valor em que os dois lados concordavam; la: o que o serviço disse por último;
-- perguntar: o que espera a sua decisão. O que falta mandar é a diferença entre a obra e a base: não há outra lista para se perder
CREATE TABLE vinculos (serie TEXT NOT NULL REFERENCES series(id), servico TEXT NOT NULL, codigo INTEGER NOT NULL, base TEXT, la TEXT, perguntar TEXT,
  erro TEXT, em REAL, PRIMARY KEY (serie, servico)) WITHOUT ROWID;
"""]


class BancoEstragado(Exception):
    pass


class BancoMaisNovo(Exception):
    pass


class Leitura(sqlite3.Cursor):
    """Cada passo é feito com a trava da conexão: fechar uma conexão no meio de um passo de outra linha derruba o Python inteiro."""
    def __init__(self, c):
        super().__init__(c)
        self._uso = c.uso


class Conexao(sqlite3.Connection):
    def __init__(self, *a, **k):
        self.uso = threading.RLock()
        super().__init__(*a, **k)

    def cursor(self, factory=Leitura):
        return super().cursor(factory)

    def execute(self, *a):
        return self.cursor().execute(*a)

    def executemany(self, *a):
        return self.cursor().executemany(*a)

    def backup(self, *a, **k):
        with self.uso:
            return super().backup(*a, **k)

    def close(self):
        with self.uso:
            super().close()


def _travado(nome):
    antigo = getattr(sqlite3.Cursor, nome)

    def f(self, *a, **k):
        with self._uso:
            return antigo(self, *a, **k)
    return f


for _n in ("execute", "executemany", "fetchone", "fetchmany", "fetchall", "__next__", "close"):
    setattr(Leitura, _n, _travado(_n))


class Banco:
    def __init__(self, arquivo):
        self.arquivo, self._acabou = Path(arquivo), False
        self._escrita = threading.RLock()  # uma gravação por vez dentro do programa
        # linha de execução -> conexão
        self._abertas, self._trava = {}, threading.Lock()
        try:
            c = self.ler()
            if c.execute("PRAGMA quick_check(1)").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError("quick_check")
            self._atualizar_formato()
        except sqlite3.DatabaseError as e:
            self.fechar()
            if isinstance(e, sqlite3.OperationalError):  # ocupado, sem permissão ou disco cheio: não é estrago
                raise
            raise BancoEstragado("O arquivo de dados da Estante não abre. Nada foi apagado nem gravado por cima.") from e
        except BaseException:
            self.fechar()
            raise

    def ler(self):
        """A conexão desta linha de execução (as leituras não esperam as gravações: modo WAL)."""
        eu = threading.get_ident()
        c = self._abertas.get(eu)
        if c is None:
            c = sqlite3.connect(self.arquivo, timeout=10, isolation_level=None, check_same_thread=False, factory=Conexao)
            c.row_factory = sqlite3.Row
            with self._trava:
                if self._acabou:
                    c.close()
                    raise sqlite3.ProgrammingError("a Estante está trocando ou fechando os dados")
                self._abertas[eu] = c
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("PRAGMA synchronous=FULL")  # o que foi gravado resiste a uma queda de luz
            c.execute("PRAGMA foreign_keys=ON")
        return c

    @contextmanager
    def gravar(self):
        c = self.ler()
        with self._escrita:
            if c.in_transaction:  # gravação dentro de gravação: entra na mesma
                yield c
                return
            c.execute("BEGIN IMMEDIATE")
            try:
                yield c
            except BaseException:
                c.execute("ROLLBACK")
                raise
            c.execute("COMMIT")

    def _atualizar_formato(self):
        c = self.ler()
        v = c.execute("PRAGMA user_version").fetchone()[0]
        if v > len(PASSOS):
            raise BancoMaisNovo("Estes dados são de uma versão mais nova da Estante. Atualize o programa para abrir.")
        if 0 < v < len(PASSOS):
            self.copiar(self.arquivo.with_name(f"{self.arquivo.stem}-antes-do-formato-{len(PASSOS)}.db"))
        for i in range(v, len(PASSOS)):
            with self.gravar() as g:
                for comando in comandos(PASSOS[i]):
                    g.execute(comando)
                g.execute(f"PRAGMA user_version={i + 1}")

    def copiar(self, destino):
        """Cópia inteira e coerente, mesmo com a Estante gravando. Só aparece com o nome certo quando está pronta."""
        destino = Path(destino)
        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp = destino.with_name(destino.name + f".{time.time_ns()}.tmp")
        d = sqlite3.connect(tmp)
        try:
            self.ler().backup(d)
        finally:
            d.close()
        trocar(tmp, destino)
        return destino

    def soltar(self):
        """Fecha a conexão desta linha de execução (o servidor chama no fim de cada pedido)."""
        with self._trava:
            c = self._abertas.pop(threading.get_ident(), None)
        if c is not None:
            c.close()

    def fechar(self):
        """Espera a gravação que estiver no meio. Quem ainda lê recebe um erro comum, e ninguém abre este banco de novo."""
        espera = self._escrita.acquire(timeout=30)
        try:
            with self._trava:
                self._acabou = True
                abertas = list(self._abertas.values())
                self._abertas.clear()
            for c in abertas:
                c.close()
        finally:
            if espera:
                self._escrita.release()


def comandos(texto):
    parte = ""
    for linha in texto.splitlines(keepends=True):
        parte += linha
        if sqlite3.complete_statement(parte):
            yield parte
            parte = ""
    if parte.strip():
        raise ValueError("passo do banco incompleto")

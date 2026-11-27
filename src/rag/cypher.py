"""Consultas Cypher do RAG (ingestão e recuperação). Todas parametrizadas."""

from typing import Final

VECTOR_INDEX: Final = "chunk_embedding"
FULLTEXT_INDEX: Final = "chunk_fulltext"

# --------------------------------------------------------------------------- schema
CONSTRAINTS: Final[tuple[str, ...]] = (
    "CREATE CONSTRAINT documento_fonte IF NOT EXISTS FOR (d:Documento) REQUIRE d.fonte IS UNIQUE",
    "CREATE CONSTRAINT chunk_id IF NOT EXISTS FOR (c:Chunk) REQUIRE c.id IS UNIQUE",
)

# Analisador 'brazilian' (Lucene): stemming e stopwords em português.
# Ex.: "devoluções" e "devolução" viram o mesmo radical.
CRIAR_FULLTEXT: Final = """
CREATE FULLTEXT INDEX chunk_fulltext IF NOT EXISTS
FOR (c:Chunk) ON EACH [c.texto, c.secao, c.titulo]
OPTIONS {indexConfig: {`fulltext.analyzer`: 'brazilian'}}
"""

# A dimensão é inserida no código (comandos de schema não aceitam parâmetros no OPTIONS).
# É seguro porque o valor vem de Settings, validado como int > 0, nunca de entrada do usuário.
CRIAR_VECTOR_TEMPLATE: Final = """
CREATE VECTOR INDEX chunk_embedding IF NOT EXISTS
FOR (c:Chunk) ON (c.embedding)
OPTIONS {{indexConfig: {{`vector.dimensions`: {dimensoes:d},
                        `vector.similarity_function`: 'cosine'}}}}
"""

DIMENSAO_DO_INDICE_VETORIAL: Final = """
SHOW VECTOR INDEXES YIELD name, options
WHERE name = 'chunk_embedding'
RETURN options.indexConfig.`vector.dimensions` AS dimensoes
"""

AGUARDAR_INDICES: Final = "CALL db.awaitIndexes(300)"

# --------------------------------------------------------------------------- ingestão
DOCUMENTOS_EXISTENTES: Final = "MATCH (d:Documento) RETURN d.fonte AS fonte, d.hash AS hash"

REMOVER_CHUNKS_DO_DOCUMENTO: Final = """
MATCH (:Documento {fonte: $fonte})-[:TEM_CHUNK]->(c:Chunk)
DETACH DELETE c
"""

UPSERT_DOCUMENTO: Final = """
MERGE (d:Documento {fonte: $fonte})
SET d.titulo = $titulo, d.hash = $hash, d.atualizado_em = datetime()
"""

# CREATE (e não MERGE) é seguro aqui: os chunks antigos do documento foram apagados
# na mesma transação, e a constraint de unicidade de Chunk.id impede duplicatas.
CRIAR_CHUNKS: Final = """
MATCH (d:Documento {fonte: $fonte})
UNWIND $chunks AS ch
CREATE (c:Chunk {id: ch.id, fonte: $fonte, titulo: ch.titulo, secao: ch.secao,
                 ordem: ch.ordem, texto: ch.texto})
CREATE (d)-[:TEM_CHUNK]->(c)
WITH c, ch
CALL db.create.setNodeVectorProperty(c, 'embedding', ch.embedding)
"""

LIGAR_PROXIMO: Final = """
MATCH (:Documento {fonte: $fonte})-[:TEM_CHUNK]->(c:Chunk)
WITH c ORDER BY c.ordem
WITH collect(c) AS cs
UNWIND range(0, size(cs) - 2) AS i
WITH cs[i] AS atual, cs[i + 1] AS seguinte
MERGE (atual)-[:PROXIMO]->(seguinte)
"""

LIGAR_MENCIONA: Final = """
UNWIND $mencoes AS m
MATCH (c:Chunk {id: m.chunk_id})
MATCH (p:Produto {sku: m.sku})
MERGE (c)-[:MENCIONA]->(p)
"""

REMOVER_DOCUMENTO: Final = """
MATCH (d:Documento {fonte: $fonte})
OPTIONAL MATCH (d)-[:TEM_CHUNK]->(c:Chunk)
DETACH DELETE c, d
"""

# --------------------------------------------------------------------------- recuperação
BUSCA_VETORIAL: Final = """
CALL db.index.vector.queryNodes('chunk_embedding', $k, $embedding)
YIELD node, score
RETURN node.id AS id, score
"""

BUSCA_FULLTEXT: Final = """
CALL db.index.fulltext.queryNodes('chunk_fulltext', $consulta, {limit: $k})
YIELD node, score
RETURN node.id AS id, score
"""

# Expansão no grafo: para cada chunk escolhido, traz documento, vizinhos e produtos citados.
EXPANDIR_CHUNKS: Final = """
UNWIND range(0, size($ids) - 1) AS posicao
WITH posicao, $ids[posicao] AS chunk_id
MATCH (d:Documento)-[:TEM_CHUNK]->(c:Chunk {id: chunk_id})
OPTIONAL MATCH (anterior:Chunk)-[:PROXIMO]->(c)
OPTIONAL MATCH (c)-[:PROXIMO]->(seguinte:Chunk)
OPTIONAL MATCH (c)-[:MENCIONA]->(p:Produto)
OPTIONAL MATCH (f:Fabricante)-[:FABRICA]->(p)
OPTIONAL MATCH (p)-[:PERTENCE_A]->(cat:Categoria)
OPTIONAL MATCH (p)-[:USA_SOQUETE]->(s:Soquete)
OPTIONAL MATCH (p)-[:E_DO_TIPO]->(tm:TipoMemoria)
WITH posicao, c, d, anterior, seguinte,
     collect(DISTINCT CASE WHEN p IS NULL THEN NULL ELSE
       {sku: p.sku, nome: p.nome, fabricante: f.nome, categoria: cat.nome,
        soquete: s.nome, tipo_memoria: tm.nome} END) AS produtos
RETURN c.id AS id, c.texto AS texto, c.secao AS secao, c.ordem AS ordem,
       d.fonte AS fonte, d.titulo AS titulo,
       anterior.id AS anterior_id, anterior.texto AS anterior_texto,
       seguinte.id AS seguinte_id, seguinte.texto AS seguinte_texto,
       produtos
ORDER BY posicao
"""

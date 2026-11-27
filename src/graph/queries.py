"""Consultas Cypher do grafo de produtos.

Todas são PARAMETRIZADAS ($sku, $termo...) e pré-definidas (whitelist):
o LLM nunca escreve Cypher, apenas escolhe qual consulta chamar e com qual parâmetro.
Isso elimina Cypher injection e alucinação de schema.
"""

from typing import Final

# --------------------------------------------------------------------------- schema
CONSTRAINTS: Final[tuple[str, ...]] = (
    "CREATE CONSTRAINT produto_sku IF NOT EXISTS FOR (p:Produto) REQUIRE p.sku IS UNIQUE",
    "CREATE CONSTRAINT fabricante_nome IF NOT EXISTS FOR (f:Fabricante) REQUIRE f.nome IS UNIQUE",
    "CREATE CONSTRAINT categoria_nome IF NOT EXISTS FOR (c:Categoria) REQUIRE c.nome IS UNIQUE",
    "CREATE CONSTRAINT soquete_nome IF NOT EXISTS FOR (s:Soquete) REQUIRE s.nome IS UNIQUE",
    "CREATE CONSTRAINT tipo_memoria_nome IF NOT EXISTS "
    "FOR (t:TipoMemoria) REQUIRE t.nome IS UNIQUE",
)

# --------------------------------------------------------------------------- seed
UPSERT_CATEGORIAS: Final = "UNWIND $nomes AS nome MERGE (:Categoria {nome: nome})"
UPSERT_SOQUETES: Final = "UNWIND $nomes AS nome MERGE (:Soquete {nome: nome})"
UPSERT_TIPOS_MEMORIA: Final = "UNWIND $nomes AS nome MERGE (:TipoMemoria {nome: nome})"
UPSERT_FABRICANTES: Final = "UNWIND $nomes AS nome MERGE (:Fabricante {nome: nome})"

# Cria/atualiza o nó e remove as relações estruturais antigas, que são recriadas a seguir.
# Assim, se o catálogo mudar (ex.: soquete corrigido), o grafo reflete exatamente o catálogo.
UPSERT_PRODUTOS: Final = """
UNWIND $rows AS row
MERGE (p:Produto {sku: row.sku})
SET p = row.props
WITH p
OPTIONAL MATCH (p)-[r:PERTENCE_A|USA_SOQUETE|SUPORTA|E_DO_TIPO]->()
DELETE r
WITH DISTINCT p
OPTIONAL MATCH (:Fabricante)-[rf:FABRICA]->(p)
DELETE rf
"""

LIGAR_CATEGORIA_E_FABRICANTE: Final = """
UNWIND $rows AS row
MATCH (p:Produto {sku: row.sku})
MATCH (c:Categoria {nome: row.categoria})
MATCH (f:Fabricante {nome: row.fabricante})
MERGE (p)-[:PERTENCE_A]->(c)
MERGE (f)-[:FABRICA]->(p)
"""

LIGAR_USA_SOQUETE: Final = """
UNWIND $rows AS row
MATCH (p:Produto {sku: row.sku})
MATCH (s:Soquete {nome: row.alvo})
MERGE (p)-[:USA_SOQUETE]->(s)
"""

LIGAR_SUPORTA_MEMORIA: Final = """
UNWIND $rows AS row
MATCH (p:Produto {sku: row.sku})
MATCH (t:TipoMemoria {nome: row.alvo})
MERGE (p)-[:SUPORTA]->(t)
"""

LIGAR_SUPORTA_SOQUETE: Final = """
UNWIND $rows AS row
MATCH (p:Produto {sku: row.sku})
MATCH (s:Soquete {nome: row.alvo})
MERGE (p)-[:SUPORTA]->(s)
"""

LIGAR_E_DO_TIPO: Final = """
UNWIND $rows AS row
MATCH (p:Produto {sku: row.sku})
MATCH (t:TipoMemoria {nome: row.alvo})
MERGE (p)-[:E_DO_TIPO]->(t)
"""

# Remove do grafo o que saiu do catálogo (o seed é um "espelho" do catálogo).
REMOVER_PRODUTOS_FORA_DO_CATALOGO: Final = (
    "MATCH (p:Produto) WHERE NOT p.sku IN $skus DETACH DELETE p"
)
REMOVER_FABRICANTES_FORA_DO_CATALOGO: Final = (
    "MATCH (f:Fabricante) WHERE NOT f.nome IN $nomes DETACH DELETE f"
)

# --------------------------------------------------------------------------- leitura
CONTAGEM_POR_LABEL: Final = """
MATCH (n) WHERE n:Produto OR n:Fabricante OR n:Categoria OR n:Soquete OR n:TipoMemoria
RETURN labels(n)[0] AS label, count(*) AS total ORDER BY label
"""

PRODUTO_POR_SKU: Final = """
MATCH (p:Produto {sku: $sku})
OPTIONAL MATCH (f:Fabricante)-[:FABRICA]->(p)
OPTIONAL MATCH (p)-[:PERTENCE_A]->(c:Categoria)
OPTIONAL MATCH (p)-[:USA_SOQUETE]->(s:Soquete)
OPTIONAL MATCH (p)-[:E_DO_TIPO]->(tm:TipoMemoria)
OPTIONAL MATCH (p)-[:SUPORTA]->(sup)
RETURN p {.*} AS produto, f.nome AS fabricante, c.nome AS categoria,
       s.nome AS soquete, tm.nome AS tipo_memoria,
       [x IN collect(DISTINCT sup.nome) WHERE x IS NOT NULL] AS suporta
"""

BUSCAR_PRODUTOS: Final = """
MATCH (p:Produto)-[:PERTENCE_A]->(c:Categoria)
WITH p, c, toLower($termo) AS t
WHERE toLower(p.nome) CONTAINS t
   OR toLower(p.sku) CONTAINS t
   OR any(a IN p.aliases WHERE toLower(a) CONTAINS t)
RETURN p.sku AS sku, p.nome AS nome, c.nome AS categoria
ORDER BY p.nome
LIMIT $limite
"""

PRODUTOS_POR_CATEGORIA: Final = """
MATCH (p:Produto)-[:PERTENCE_A]->(:Categoria {nome: $categoria})
MATCH (f:Fabricante)-[:FABRICA]->(p)
RETURN p.sku AS sku, p.nome AS nome, f.nome AS fabricante
ORDER BY p.nome
"""

# Compatibilidade CPU <-> placa-mãe é INFERIDA pelo soquete em comum (sem aresta redundante).
CPUS_PARA_PLACA: Final = """
MATCH (placa:Produto {sku: $sku})-[:PERTENCE_A]->(:Categoria {nome: 'Placa-mãe'})
MATCH (placa)-[:USA_SOQUETE]->(s:Soquete)<-[:USA_SOQUETE]-(cpu:Produto)
      -[:PERTENCE_A]->(:Categoria {nome: 'CPU'})
RETURN cpu.sku AS sku, cpu.nome AS nome, s.nome AS motivo
ORDER BY cpu.nome
"""

PLACAS_PARA_CPU: Final = """
MATCH (cpu:Produto {sku: $sku})-[:PERTENCE_A]->(:Categoria {nome: 'CPU'})
MATCH (cpu)-[:USA_SOQUETE]->(s:Soquete)<-[:USA_SOQUETE]-(placa:Produto)
      -[:PERTENCE_A]->(:Categoria {nome: 'Placa-mãe'})
RETURN placa.sku AS sku, placa.nome AS nome, s.nome AS motivo
ORDER BY placa.nome
"""

MEMORIAS_PARA_PLACA: Final = """
MATCH (placa:Produto {sku: $sku})-[:SUPORTA]->(tm:TipoMemoria)<-[:E_DO_TIPO]-(mem:Produto)
RETURN mem.sku AS sku, mem.nome AS nome, tm.nome AS motivo
ORDER BY mem.nome
"""

PLACAS_PARA_MEMORIA: Final = """
MATCH (mem:Produto {sku: $sku})-[:E_DO_TIPO]->(tm:TipoMemoria)<-[:SUPORTA]-(placa:Produto)
RETURN placa.sku AS sku, placa.nome AS nome, tm.nome AS motivo
ORDER BY placa.nome
"""

# Cooler precisa suportar o soquete E dissipar o TDP da CPU.
COOLERS_PARA_CPU: Final = """
MATCH (cpu:Produto {sku: $sku})-[:PERTENCE_A]->(:Categoria {nome: 'CPU'})
MATCH (cpu)-[:USA_SOQUETE]->(s:Soquete)<-[:SUPORTA]-(cooler:Produto)
WHERE cooler.tdp_max_w >= cpu.tdp_w
RETURN cooler.sku AS sku, cooler.nome AS nome,
       s.nome + ', até ' + toString(cooler.tdp_max_w) + 'W (CPU: '
       + toString(cpu.tdp_w) + 'W)' AS motivo
ORDER BY cooler.nome
"""

CPUS_PARA_COOLER: Final = """
MATCH (cooler:Produto {sku: $sku})-[:SUPORTA]->(s:Soquete)<-[:USA_SOQUETE]-(cpu:Produto)
      -[:PERTENCE_A]->(:Categoria {nome: 'CPU'})
WHERE cooler.tdp_max_w >= cpu.tdp_w
RETURN cpu.sku AS sku, cpu.nome AS nome,
       s.nome + ', TDP ' + toString(cpu.tdp_w) + 'W' AS motivo
ORDER BY cpu.nome
"""

# Fonte é compatível quando a potência atende a recomendação da GPU.
FONTES_PARA_GPU: Final = """
MATCH (gpu:Produto {sku: $sku})-[:PERTENCE_A]->(:Categoria {nome: 'Placa de vídeo'})
MATCH (fonte:Produto)-[:PERTENCE_A]->(:Categoria {nome: 'Fonte'})
WHERE fonte.potencia_w >= gpu.fonte_recomendada_w
RETURN fonte.sku AS sku, fonte.nome AS nome,
       toString(fonte.potencia_w) + 'W >= ' + toString(gpu.fonte_recomendada_w)
       + 'W recomendados' AS motivo
ORDER BY fonte.potencia_w
"""

GPUS_PARA_FONTE: Final = """
MATCH (fonte:Produto {sku: $sku})-[:PERTENCE_A]->(:Categoria {nome: 'Fonte'})
MATCH (gpu:Produto)-[:PERTENCE_A]->(:Categoria {nome: 'Placa de vídeo'})
WHERE fonte.potencia_w >= gpu.fonte_recomendada_w
RETURN gpu.sku AS sku, gpu.nome AS nome,
       'recomenda ' + toString(gpu.fonte_recomendada_w) + 'W' AS motivo
ORDER BY gpu.nome
"""

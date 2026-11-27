"""Seed determinístico e idempotente do grafo a partir do catálogo."""

from __future__ import annotations

from typing import Any, LiteralString

from src.graph import queries as q
from src.graph.catalog import Catalogo, Produto
from src.graph.client import Neo4jClient


def _props(p: Produto) -> dict[str, Any]:
    """Propriedades do nó: campos fixos + specs achatadas (Neo4j não aceita mapas aninhados)."""
    return {"sku": p.sku, "nome": p.nome, "aliases": p.aliases, **p.specs}


def _pares(catalogo: Catalogo, campo: str) -> list[dict[str, str]]:
    """Linhas {sku, alvo} para um campo do produto (valor único ou lista)."""
    linhas: list[dict[str, str]] = []
    for p in catalogo.produtos:
        valor = getattr(p, campo)
        alvos = valor if isinstance(valor, list) else [valor]
        linhas.extend({"sku": p.sku, "alvo": a} for a in alvos if a is not None)
    return linhas


def montar_passos(catalogo: Catalogo) -> list[tuple[LiteralString, dict[str, Any]]]:
    """Lista ordenada de (query, parâmetros). Separada da execução para ser testável."""
    produtos = [
        {
            "sku": p.sku,
            "props": _props(p),
            "categoria": p.categoria,
            "fabricante": p.fabricante,
        }
        for p in catalogo.produtos
    ]
    return [
        (q.UPSERT_CATEGORIAS, {"nomes": catalogo.categorias}),
        (q.UPSERT_SOQUETES, {"nomes": catalogo.soquetes}),
        (q.UPSERT_TIPOS_MEMORIA, {"nomes": catalogo.tipos_memoria}),
        (q.UPSERT_FABRICANTES, {"nomes": catalogo.fabricantes}),
        (q.UPSERT_PRODUTOS, {"rows": produtos}),
        (q.LIGAR_CATEGORIA_E_FABRICANTE, {"rows": produtos}),
        (q.LIGAR_USA_SOQUETE, {"rows": _pares(catalogo, "soquete")}),
        (q.LIGAR_SUPORTA_MEMORIA, {"rows": _pares(catalogo, "memoria_suportada")}),
        (q.LIGAR_SUPORTA_SOQUETE, {"rows": _pares(catalogo, "soquetes_suportados")}),
        (q.LIGAR_E_DO_TIPO, {"rows": _pares(catalogo, "tipo_memoria")}),
        (q.REMOVER_PRODUTOS_FORA_DO_CATALOGO, {"skus": [p.sku for p in catalogo.produtos]}),
        (q.REMOVER_FABRICANTES_FORA_DO_CATALOGO, {"nomes": catalogo.fabricantes}),
    ]


def criar_constraints(client: Neo4jClient) -> None:
    for constraint in q.CONSTRAINTS:
        client.write(constraint)


def seed_graph(client: Neo4jClient, catalogo: Catalogo) -> dict[str, int]:
    """Cria constraints e aplica o catálogo numa ÚNICA transação (tudo ou nada)."""
    criar_constraints(client)
    client.write_transaction(montar_passos(catalogo))
    contagem = client.read(q.CONTAGEM_POR_LABEL)
    return {linha["label"]: linha["total"] for linha in contagem}

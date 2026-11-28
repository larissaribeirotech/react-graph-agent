"""Tools do grafo de produtos. Chamam o repositório (Cypher pré-definido), nunca Cypher livre."""

from __future__ import annotations

from typing import Literal

from langchain_core.tools import BaseTool, tool

from src.graph.repository import ProductGraphRepository
from src.tools._formato import normalizar_sku, para_json

Categoria = Literal[
    "CPU", "Placa-mãe", "Memória RAM", "Placa de vídeo", "Cooler", "Fonte", "Armazenamento"
]

_SKU_DESCONHECIDO = (
    "SKU '{sku}' não existe no catálogo. Use buscar_produto com o nome do produto "
    "para descobrir o SKU correto. Não invente SKUs."
)


def criar_tools_grafo(repo: ProductGraphRepository) -> list[BaseTool]:
    @tool
    def buscar_produto(termo: str) -> str:
        """Encontra produtos do catálogo pelo nome, modelo ou parte dele e devolve o SKU.

        Use SEMPRE que o cliente citar um produto pelo nome (ex.: "B650", "7700X",
        "RTX 4060") e você precisar do SKU para usar outras ferramentas.

        Args:
            termo: nome, modelo ou trecho do nome do produto.
        """
        resultados = repo.buscar_produtos(termo)
        if not resultados:
            return f"Nenhum produto encontrado para '{termo}'. Tente um termo mais curto."
        return para_json([r.model_dump(exclude_none=True) for r in resultados])

    @tool
    def detalhes_produto(sku: str) -> str:
        """Especificações técnicas de um produto (soquete, tipo de memória, TDP, potência...).

        Args:
            sku: SKU exato, ex.: "CPU-AMD-R7-7700X".
        """
        sku = normalizar_sku(sku)
        produto = repo.obter_produto(sku)
        if produto is None:
            return _SKU_DESCONHECIDO.format(sku=sku)
        return para_json(produto.model_dump(exclude_none=True))

    @tool
    def consultar_compatibilidade(sku: str) -> str:
        """Lista os produtos do catálogo compatíveis com o produto informado, por categoria,
        e o MOTIVO da compatibilidade (soquete, tipo de memória, TDP, potência).

        Regras: CPU ↔ placa-mãe pelo soquete; placa-mãe ↔ memória pelo tipo (DDR4/DDR5);
        cooler ↔ CPU pelo soquete e TDP; fonte ↔ placa de vídeo pela potência.
        NÃO informa preço nem estoque.

        Args:
            sku: SKU exato do produto de referência.
        """
        sku = normalizar_sku(sku)
        compativeis = repo.compativeis(sku)
        if not compativeis:
            if repo.obter_produto(sku) is None:
                return _SKU_DESCONHECIDO.format(sku=sku)
            return f"Não há regras de compatibilidade cadastradas para '{sku}'."
        return para_json(
            {
                categoria: [p.model_dump(include={"sku", "nome", "motivo"}) for p in itens]
                for categoria, itens in compativeis.items()
            }
        )

    @tool
    def listar_por_categoria(categoria: Categoria) -> str:
        """Lista todos os produtos de uma categoria do catálogo (sem preço nem estoque).

        Args:
            categoria: uma das categorias do catálogo.
        """
        itens = repo.listar_por_categoria(categoria)
        return para_json([p.model_dump(include={"sku", "nome", "fabricante"}) for p in itens])

    return [buscar_produto, detalhes_produto, consultar_compatibilidade, listar_por_categoria]

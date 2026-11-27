"""Repositório do grafo: API Python tipada sobre as consultas Cypher.

As tools do agente (Etapa 6) vão chamar estes métodos, nunca Cypher direto.
"""

from __future__ import annotations

from typing import Any, Final

from pydantic import BaseModel

from src.graph import queries as q
from src.graph.client import Neo4jClient


class ProdutoResumo(BaseModel):
    sku: str
    nome: str
    categoria: str | None = None
    fabricante: str | None = None
    motivo: str | None = None  # por que é compatível (soquete, tipo de memória, potência...)


class ProdutoDetalhe(BaseModel):
    sku: str
    nome: str
    categoria: str | None
    fabricante: str | None
    soquete: str | None
    tipo_memoria: str | None
    suporta: list[str]
    specs: dict[str, Any]


# Para cada categoria de origem: (categoria de destino, consulta).
# Adicionar uma nova regra de compatibilidade = uma linha aqui + uma query em queries.py.
_REGRAS_COMPATIBILIDADE: Final[dict[str, list[tuple[str, str]]]] = {
    "CPU": [("Placa-mãe", q.PLACAS_PARA_CPU), ("Cooler", q.COOLERS_PARA_CPU)],
    "Placa-mãe": [("CPU", q.CPUS_PARA_PLACA), ("Memória RAM", q.MEMORIAS_PARA_PLACA)],
    "Memória RAM": [("Placa-mãe", q.PLACAS_PARA_MEMORIA)],
    "Cooler": [("CPU", q.CPUS_PARA_COOLER)],
    "Placa de vídeo": [("Fonte", q.FONTES_PARA_GPU)],
    "Fonte": [("Placa de vídeo", q.GPUS_PARA_FONTE)],
}

_CAMPOS_FIXOS: Final = {"sku", "nome", "aliases"}


class ProductGraphRepository:
    def __init__(self, client: Neo4jClient) -> None:
        self._client = client

    def obter_produto(self, sku: str) -> ProdutoDetalhe | None:
        linhas = self._client.read(q.PRODUTO_POR_SKU, {"sku": sku})
        if not linhas:
            return None
        r = linhas[0]
        props: dict[str, Any] = r["produto"]
        return ProdutoDetalhe(
            sku=props["sku"],
            nome=props["nome"],
            categoria=r["categoria"],
            fabricante=r["fabricante"],
            soquete=r["soquete"],
            tipo_memoria=r["tipo_memoria"],
            suporta=sorted(r["suporta"]),
            specs={k: v for k, v in props.items() if k not in _CAMPOS_FIXOS},
        )

    def buscar_produtos(self, termo: str, limite: int = 10) -> list[ProdutoResumo]:
        termo = termo.strip()
        if not termo:
            return []
        linhas = self._client.read(q.BUSCAR_PRODUTOS, {"termo": termo, "limite": limite})
        return [ProdutoResumo(**linha) for linha in linhas]

    def listar_por_categoria(self, categoria: str) -> list[ProdutoResumo]:
        linhas = self._client.read(q.PRODUTOS_POR_CATEGORIA, {"categoria": categoria})
        return [ProdutoResumo(categoria=categoria, **linha) for linha in linhas]

    def compativeis(self, sku: str) -> dict[str, list[ProdutoResumo]]:
        """Produtos compatíveis com `sku`, agrupados por categoria de destino.

        Retorna {} se o SKU não existir ou se a categoria não tiver regras.
        """
        produto = self.obter_produto(sku)
        if produto is None or produto.categoria is None:
            return {}
        resultado: dict[str, list[ProdutoResumo]] = {}
        for categoria_destino, consulta in _REGRAS_COMPATIBILIDADE.get(produto.categoria, []):
            linhas = self._client.read(consulta, {"sku": sku})
            resultado[categoria_destino] = [
                ProdutoResumo(categoria=categoria_destino, **linha) for linha in linhas
            ]
        return resultado

    def mapa_de_aliases(self) -> dict[str, str]:
        """{texto que identifica o produto -> sku}. Usado para ligar chunks a produtos."""
        linhas = self._client.read(
            "MATCH (p:Produto) RETURN p.sku AS sku, p.nome AS nome, p.aliases AS aliases"
        )
        mapa: dict[str, str] = {}
        for linha in linhas:
            for termo in [linha["sku"], linha["nome"], *(linha["aliases"] or [])]:
                mapa[termo] = linha["sku"]
        return mapa

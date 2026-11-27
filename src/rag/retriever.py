"""Pipeline de busca: vetorial + full-text -> fusão RRF -> expansão no grafo."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Sequence
from typing import Any, Literal, Protocol

from langchain_core.embeddings import Embeddings
from pydantic import BaseModel, Field

from src.config import Settings
from src.graph.client import Neo4jClient
from src.rag import cypher

Estrategia = Literal["hibrida", "vetorial", "fulltext"]

# Caracteres com significado especial na sintaxe de consulta do Lucene.
_LUCENE_ESPECIAIS = re.compile(r'([+\-!(){}\[\]^"~*?:\\/]|&&|\|\|)')
_LUCENE_OPERADORES = re.compile(r"\b(AND|OR|NOT|TO)\b")


class ProdutoCitado(BaseModel):
    sku: str
    nome: str
    fabricante: str | None = None
    categoria: str | None = None
    soquete: str | None = None
    tipo_memoria: str | None = None


class ChunkRecuperado(BaseModel):
    id: str
    texto: str
    secao: str
    fonte: str
    titulo: str
    ordem: int
    score: float = Field(description="Score RRF (ou da estratégia única)")
    rank_vetorial: int | None = None
    rank_fulltext: int | None = None
    anterior_texto: str | None = None
    seguinte_texto: str | None = None
    produtos: list[ProdutoCitado] = Field(default_factory=list)


class Retriever(Protocol):
    """Contrato mínimo que a chain de resposta precisa (facilita dublês nos testes)."""

    def buscar(self, pergunta: str) -> list[ChunkRecuperado]: ...


# --------------------------------------------------------------------------- funções puras
def escapar_lucene(texto: str) -> str:
    """Neutraliza a sintaxe do Lucene para que a pergunta seja tratada como texto comum.

    Sem isso, "i5-13400F?" quebraria a consulta (o '-' vira negação e '?' vira curinga).
    """
    texto = _LUCENE_ESPECIAIS.sub(r"\\\1", texto)
    texto = _LUCENE_OPERADORES.sub(lambda m: m.group(1).lower(), texto)
    return " ".join(texto.split())


def fundir_rrf(rankings: Sequence[Sequence[str]], k: int = 60) -> list[tuple[str, float]]:
    """Reciprocal Rank Fusion: score(d) = soma de 1 / (k + posição de d em cada lista).

    Usa só a POSIÇÃO, então combina listas com scores de escalas diferentes
    (cosseno ~0-1 e BM25 sem limite) sem precisar normalizar nada.
    Empates são desfeitos pelo id, para o resultado ser determinístico.
    """
    scores: dict[str, float] = defaultdict(float)
    for ranking in rankings:
        for posicao, doc_id in enumerate(ranking, start=1):
            scores[doc_id] += 1.0 / (k + posicao)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))


# --------------------------------------------------------------------------- retriever
class HybridGraphRetriever:
    def __init__(self, client: Neo4jClient, embeddings: Embeddings, settings: Settings) -> None:
        self._client = client
        self._embeddings = embeddings
        self._s = settings

    def buscar_vetorial(self, pergunta: str, k: int) -> list[str]:
        vetor = self._embeddings.embed_query(self._s.embedding_query_prefix + pergunta)
        linhas = self._client.read(cypher.BUSCA_VETORIAL, {"k": k, "embedding": vetor})
        return [linha["id"] for linha in linhas]

    def buscar_fulltext(self, pergunta: str, k: int) -> list[str]:
        consulta = escapar_lucene(pergunta)
        if not consulta:
            return []
        linhas = self._client.read(cypher.BUSCA_FULLTEXT, {"consulta": consulta, "k": k})
        return [linha["id"] for linha in linhas]

    def buscar(
        self,
        pergunta: str,
        top_k: int | None = None,
        estrategia: Estrategia = "hibrida",
        incluir_vizinhos: bool | None = None,
    ) -> list[ChunkRecuperado]:
        pergunta = pergunta.strip()
        if not pergunta:
            return []
        top_k = top_k or self._s.retriever_top_k
        candidatos = max(self._s.retriever_candidates, top_k)
        vizinhos = (
            self._s.retriever_incluir_vizinhos if incluir_vizinhos is None else incluir_vizinhos
        )

        vetorial = self.buscar_vetorial(pergunta, candidatos) if estrategia != "fulltext" else []
        fulltext = self.buscar_fulltext(pergunta, candidatos) if estrategia != "vetorial" else []

        listas = [lista for lista in (vetorial, fulltext) if lista]
        fundidos = fundir_rrf(listas, k=self._s.rrf_k)[:top_k]
        if not fundidos:
            return []

        ids = [doc_id for doc_id, _ in fundidos]
        scores = dict(fundidos)
        posicao_vet = {doc_id: i for i, doc_id in enumerate(vetorial, start=1)}
        posicao_ft = {doc_id: i for i, doc_id in enumerate(fulltext, start=1)}

        linhas = self._client.read(cypher.EXPANDIR_CHUNKS, {"ids": ids})
        return [
            self._montar(linha, scores, posicao_vet, posicao_ft, set(ids), vizinhos)
            for linha in linhas
        ]

    @staticmethod
    def _montar(
        linha: dict[str, Any],
        scores: dict[str, float],
        posicao_vet: dict[str, int],
        posicao_ft: dict[str, int],
        selecionados: set[str],
        incluir_vizinhos: bool,
    ) -> ChunkRecuperado:
        def vizinho(prefixo: str) -> str | None:
            # Não repete um vizinho que já está entre os resultados (evita contexto duplicado).
            if not incluir_vizinhos or linha[f"{prefixo}_id"] in selecionados:
                return None
            texto: str | None = linha[f"{prefixo}_texto"]
            return texto

        return ChunkRecuperado(
            id=linha["id"],
            texto=linha["texto"],
            secao=linha["secao"],
            fonte=linha["fonte"],
            titulo=linha["titulo"],
            ordem=linha["ordem"],
            score=scores[linha["id"]],
            rank_vetorial=posicao_vet.get(linha["id"]),
            rank_fulltext=posicao_ft.get(linha["id"]),
            anterior_texto=vizinho("anterior"),
            seguinte_texto=vizinho("seguinte"),
            produtos=[ProdutoCitado(**p) for p in linha["produtos"]],
        )

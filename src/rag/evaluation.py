"""Métricas de avaliação do retrieval: hit@k e MRR."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel

from src.rag.retriever import ChunkRecuperado


class Relevante(BaseModel):
    fonte: str
    secao: str | None = None  # trecho do caminho da seção; None = qualquer seção do arquivo


class CasoDeTeste(BaseModel):
    pergunta: str
    relevantes: list[Relevante]


def carregar_golden_set(caminho: Path) -> list[CasoDeTeste]:
    linhas = caminho.read_text(encoding="utf-8").splitlines()
    return [CasoDeTeste.model_validate(json.loads(linha)) for linha in linhas if linha.strip()]


def e_relevante(chunk: ChunkRecuperado, caso: CasoDeTeste) -> bool:
    return any(
        chunk.fonte == r.fonte and (r.secao is None or r.secao.lower() in chunk.secao.lower())
        for r in caso.relevantes
    )


def posicao_do_primeiro_acerto(
    resultados: Sequence[ChunkRecuperado], caso: CasoDeTeste
) -> int | None:
    """Posição (1-based) do primeiro chunk relevante, ou None se nenhum foi recuperado."""
    for posicao, chunk in enumerate(resultados, start=1):
        if e_relevante(chunk, caso):
            return posicao
    return None


def hit_at_k(posicoes: Sequence[int | None], k: int) -> float:
    """Fração das perguntas com pelo menos um acerto entre os k primeiros."""
    if not posicoes:
        return 0.0
    return sum(1 for p in posicoes if p is not None and p <= k) / len(posicoes)


def mrr(posicoes: Sequence[int | None]) -> float:
    """Mean Reciprocal Rank: média de 1/posição do primeiro acerto (0 quando não há acerto)."""
    if not posicoes:
        return 0.0
    return sum(1 / p for p in posicoes if p is not None) / len(posicoes)

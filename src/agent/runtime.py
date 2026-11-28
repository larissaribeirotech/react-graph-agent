"""Monta o agente com as dependências reais (Neo4j, Ollama e API) e as libera no final."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from langgraph.graph.state import CompiledStateGraph

from src.agent.agent import construir_agente
from src.config import Settings
from src.graph.client import Neo4jClient
from src.graph.repository import ProductGraphRepository
from src.llm import get_chat_model, get_embeddings
from src.rag.retriever import HybridGraphRetriever
from src.tools.api_tools import LojaAPIClient, criar_tools_api
from src.tools.graph_tools import criar_tools_grafo
from src.tools.rag_tools import criar_tools_documentacao


@dataclass
class AgenteMontado:
    grafo: CompiledStateGraph[Any, Any, Any, Any]
    api: LojaAPIClient
    neo4j: Neo4jClient


@contextmanager
def montar_agente(settings: Settings) -> Iterator[AgenteMontado]:
    """Composition root: o ÚNICO lugar que conhece as implementações concretas."""
    neo4j = Neo4jClient.from_settings(settings)
    api = LojaAPIClient.from_settings(settings)
    try:
        neo4j.verify()
        retriever = HybridGraphRetriever(neo4j, get_embeddings(settings), settings)
        tools = [
            *criar_tools_documentacao(retriever),
            *criar_tools_grafo(ProductGraphRepository(neo4j)),
            *criar_tools_api(api),
        ]
        # O agente tem a própria chave de raciocínio (AGENT_REASONING), separada da do RAG.
        llm = get_chat_model(
            settings.model_copy(update={"llm_reasoning": settings.agent_reasoning})
        )
        yield AgenteMontado(construir_agente(llm, tools), api, neo4j)
    finally:
        api.close()
        neo4j.close()

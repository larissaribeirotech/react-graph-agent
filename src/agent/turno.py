"""Execução de um turno de conversa, independente de terminal (testável).

Quem chama fornece duas funções:
- ao_passo(no, dados): recebe cada atualização do grafo (para exibir o trace ReAct);
- aprovar(pedido): decide se uma ação sensível pode ser executada (human-in-the-loop).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command

from src.agent.agent import _ultima_ai
from src.rag.chain import limpar_resposta

AoPasso = Callable[[str, dict[str, Any]], None]
Aprovar = Callable[[dict[str, Any]], bool]


def _sem_trace(_no: str, _dados: dict[str, Any]) -> None:
    return None


def executar_turno(
    grafo: CompiledStateGraph[Any, Any, Any, Any],
    entrada: dict[str, Any],
    config: RunnableConfig,
    aprovar: Aprovar,
    ao_passo: AoPasso = _sem_trace,
) -> str:
    """Roda o grafo até a resposta final, tratando quantas pausas de aprovação houver."""
    proxima: dict[str, Any] | Command[Any] = entrada
    while True:
        for atualizacao in grafo.stream(proxima, config, stream_mode="updates"):
            for no, dados in atualizacao.items():
                if no != "__interrupt__" and isinstance(dados, dict):
                    ao_passo(no, dados)

        estado = grafo.get_state(config)
        if estado.interrupts:
            pedido_de_aprovacao: dict[str, Any] = estado.interrupts[0].value
            proxima = Command(resume=aprovar(pedido_de_aprovacao))
            continue

        ultima: AIMessage | None = _ultima_ai(estado.values)  # type: ignore[arg-type]
        return limpar_resposta_final(str(ultima.content)) if ultima else ""


_FONTES_VAZIAS = re.compile(r"\n*\s*Fontes:\s*$", re.IGNORECASE)


def limpar_resposta_final(texto: str) -> str:
    """Remove raciocínio vazado (<think>) e uma linha 'Fontes:' sem conteúdo no final."""
    return _FONTES_VAZIAS.sub("", limpar_resposta(texto)).strip()

r"""Agente ReAct como máquina de estados explícita (LangGraph).

    START -> agente --(sem tool_calls)--------------------------> END
               ^   \--(tool_calls)----------------> ferramentas --+
               |    \--(tool_calls sensíveis)-> aprovacao -/      |
               +--------------------------------------------------+

- agente:      o LLM raciocina (Thought) e decide chamar ferramentas (Action) ou responder.
- aprovacao:   pausa o grafo (interrupt) e espera o humano aprovar ações com efeito colateral.
- ferramentas: executa as chamadas e devolve os resultados (Observation) ao agente.
"""

from __future__ import annotations

import logging
from collections.abc import Collection, Sequence
from datetime import date
from typing import Any, Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, SystemMessage, ToolCall, ToolMessage
from langchain_core.tools import BaseTool
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import interrupt
from pydantic import ValidationError

from src.prompts.agent_system import AGENT_PROMPT
from src.tools.api_tools import FERRAMENTAS_SENSIVEIS

logger = logging.getLogger(__name__)

RECUSA_HUMANA = (
    "AÇÃO NÃO EXECUTADA: o cliente NÃO autorizou esta operação. "
    "Informe que nada foi feito e pergunte se ele deseja alterar algo."
)


class EstadoAgente(MessagesState):
    """Histórico de mensagens + decisões humanas por id de tool call."""

    aprovacoes: dict[str, bool]


ADIADA = (
    "NÃO EXECUTADA: chame uma ferramenta por vez quando uma depende da outra. "
    "Primeiro leia o resultado de '{primeira}' e só então chame as próximas com os dados reais "
    "(ex.: o SKU devolvido por buscar_produto)."
)


def _ultima_ai(estado: EstadoAgente) -> AIMessage | None:
    ultima = estado["messages"][-1] if estado["messages"] else None
    return ultima if isinstance(ultima, AIMessage) else None


def separar_chamadas(chamadas: list[ToolCall]) -> tuple[list[ToolCall], list[ToolCall]]:
    """Decide o que executar agora e o que adiar.

    Várias chamadas da MESMA ferramenta (ex.: estoque de 3 SKUs já conhecidos) são
    independentes e rodam juntas. Ferramentas DIFERENTES no mesmo passo quase sempre
    indicam dependência (ex.: buscar_produto + consultar_compatibilidade com um SKU
    "adivinhado"): só a primeira roda, como no ReAct clássico (uma Action por Thought).
    """
    if len({c["name"] for c in chamadas}) <= 1:
        return chamadas, []
    primeira = chamadas[0]["name"]
    agora = [c for c in chamadas if c["name"] == primeira]
    return agora, [c for c in chamadas if c["name"] != primeira]


def construir_agente(
    llm: BaseChatModel,
    tools: Sequence[BaseTool],
    checkpointer: BaseCheckpointSaver[Any] | None = None,
    sensiveis: Collection[str] = FERRAMENTAS_SENSIVEIS,
    data_atual: date | None = None,
) -> CompiledStateGraph[Any, Any, Any, Any]:
    """Monta o grafo. O LLM e as tools são INJETADOS (nos testes, entram dublês)."""
    llm_com_tools = llm.bind_tools(list(tools))
    por_nome = {t.name: t for t in tools}
    sistema = SystemMessage(
        AGENT_PROMPT.format(data_atual=(data_atual or date.today()).strftime("%d/%m/%Y"))
    )

    # ------------------------------------------------------------------ nós
    # O parâmetro se chama `state` porque o protocolo de nó do LangGraph usa esse nome.
    def no_agente(state: EstadoAgente) -> dict[str, Any]:
        resposta = llm_com_tools.invoke([sistema, *state["messages"]])
        return {"messages": [resposta]}

    def no_aprovacao(state: EstadoAgente) -> dict[str, Any]:
        ultima = _ultima_ai(state)
        agora, _ = separar_chamadas(ultima.tool_calls if ultima else [])
        pendentes = [c for c in agora if c["name"] in sensiveis]
        # interrupt() PAUSA o grafo e devolve o controle para quem o executa (a CLI).
        # Quando a execução é retomada com Command(resume=valor), interrupt() retorna esse valor.
        # Este nó não tem efeito colateral, então pode ser reexecutado na retomada sem risco.
        decisao = interrupt(
            {
                "tipo": "aprovacao",
                "acoes": [
                    {"id": c["id"], "ferramenta": c["name"], "argumentos": c["args"]}
                    for c in pendentes
                ],
            }
        )
        return {"aprovacoes": {str(c["id"]): bool(decisao) for c in pendentes}}

    def no_ferramentas(state: EstadoAgente) -> dict[str, Any]:
        ultima = _ultima_ai(state)
        aprovacoes = state.get("aprovacoes", {})
        agora, adiadas = separar_chamadas(ultima.tool_calls if ultima else [])
        mensagens: list[ToolMessage] = []
        for chamada in agora:
            nome, id_chamada = chamada["name"], str(chamada["id"])
            if nome in sensiveis and not aprovacoes.get(id_chamada, False):
                conteudo = RECUSA_HUMANA
            elif nome not in por_nome:
                conteudo = f"Ferramenta '{nome}' não existe. Use apenas: {sorted(por_nome)}."
            else:
                try:
                    conteudo = str(por_nome[nome].invoke(chamada["args"]))
                except ValidationError as exc:
                    # Argumento inválido é culpa do LLM: o detalhe o ajuda a se corrigir.
                    erros = "; ".join(f"{e['loc']}: {e['msg']}" for e in exc.errors())
                    conteudo = (
                        f"Argumentos inválidos para '{nome}': {erros}. Corrija e tente de novo."
                    )
                except Exception:  # noqa: BLE001 - o erro vira Observation, não crash
                    # Falha interna: o detalhe (host, porta, stack) vai para o LOG, não para o LLM.
                    logger.exception("Falha ao executar a ferramenta %s", nome)
                    conteudo = (
                        f"Falha interna ao executar '{nome}'. Não invente o resultado: "
                        "informe que o serviço está indisponível no momento."
                    )
            mensagens.append(ToolMessage(content=conteudo, tool_call_id=id_chamada, name=nome))
        # Toda tool call precisa de uma resposta (ToolMessage), mesmo as adiadas.
        aviso = ADIADA.format(primeira=agora[0]["name"]) if agora else ""
        mensagens.extend(
            ToolMessage(content=aviso, tool_call_id=str(c["id"]), name=c["name"]) for c in adiadas
        )
        return {"messages": mensagens}

    # ------------------------------------------------------------------ arestas
    def rotear(estado: EstadoAgente) -> Literal["aprovacao", "ferramentas", "__end__"]:
        ultima = _ultima_ai(estado)
        if ultima is None or not ultima.tool_calls:
            return "__end__"  # == END; o literal satisfaz a tipagem do retorno
        agora, _ = separar_chamadas(ultima.tool_calls)
        if any(c["name"] in sensiveis for c in agora):
            return "aprovacao"
        return "ferramentas"

    grafo = StateGraph(EstadoAgente)
    grafo.add_node("agente", no_agente)
    grafo.add_node("aprovacao", no_aprovacao)
    grafo.add_node("ferramentas", no_ferramentas)
    grafo.add_edge(START, "agente")
    grafo.add_conditional_edges("agente", rotear, ["aprovacao", "ferramentas", END])
    grafo.add_edge("aprovacao", "ferramentas")
    grafo.add_edge("ferramentas", "agente")
    # O checkpointer guarda o estado por thread_id: dá memória à conversa e permite o interrupt.
    return grafo.compile(checkpointer=checkpointer or InMemorySaver())

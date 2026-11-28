"""Chat interativo com o agente HardwareBot.

Uso:
    python -m src.cli              # conversa normal
    python -m src.cli --verbose    # mostra o ciclo ReAct (Action -> Observation)
    python -m src.cli --pensar     # também exibe o raciocínio do modelo (Thought)
    python -m src.cli --rapido     # desliga o modo thinking: responde mais rápido, erra mais

Pré-requisitos: Neo4j (docker compose up -d), Ollama e a API
(uvicorn api.main:create_app --factory) rodando.
"""

from __future__ import annotations

import argparse
import logging
import sys
import uuid
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.errors import GraphRecursionError

from src.agent.runtime import montar_agente
from src.agent.turno import executar_turno
from src.config import get_settings

_LIMITE_OBSERVACAO = 400
_SAIR = {"sair", "exit", "quit", ":q"}


# --------------------------------------------------------------------------- exibição
def _cinza(texto: str) -> str:
    return f"\033[90m{texto}\033[0m"


def resumir(texto: str, limite: int = _LIMITE_OBSERVACAO) -> str:
    texto = " ".join(texto.split())
    return texto if len(texto) <= limite else texto[:limite] + "…"


def imprimir_passo(pensar: bool) -> Any:
    def _imprimir(no: str, dados: dict[str, Any]) -> None:
        for msg in dados.get("messages", []):
            if isinstance(msg, AIMessage):
                raciocinio = msg.additional_kwargs.get("reasoning_content")
                if pensar and raciocinio:
                    print(_cinza(f"  [Thought] {resumir(raciocinio)}"))
                for chamada in msg.tool_calls:
                    print(_cinza(f"  [Action] {chamada['name']}({chamada['args']})"))
            elif isinstance(msg, ToolMessage):
                print(_cinza(f"  [Observation] {resumir(str(msg.content))}"))

    return _imprimir


def formatar_pedido_de_aprovacao(pedido: dict[str, Any]) -> str:
    linhas = ["", "⚠️  O agente quer executar uma ação que altera dados:"]
    for acao in pedido.get("acoes", []):
        if acao["ferramenta"] == "criar_pedido":
            linhas.append("   Criar pedido com os itens:")
            for item in acao["argumentos"].get("itens", []):
                linhas.append(f"     - {item.get('quantidade')}x {item.get('sku')}")
        else:
            linhas.append(f"   {acao['ferramenta']}({acao['argumentos']})")
    return "\n".join(linhas)


def perguntar_aprovacao(pedido: dict[str, Any]) -> bool:
    print(formatar_pedido_de_aprovacao(pedido))
    resposta = input("   Confirmar? [s/N] ").strip().lower()
    return resposta in {"s", "sim", "y", "yes"}


# --------------------------------------------------------------------------- loop
def main() -> None:
    parser = argparse.ArgumentParser(description="Chat com o agente HardwareBot")
    parser.add_argument("--verbose", "-v", action="store_true", help="mostra o ciclo ReAct")
    parser.add_argument("--pensar", action="store_true", help="mostra o Thought do modelo")
    parser.add_argument("--rapido", action="store_true", help="desliga o modo thinking")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    logging.getLogger("neo4j.notifications").setLevel(logging.ERROR)
    logging.getLogger("httpx").setLevel(logging.WARNING)

    settings = get_settings()
    if args.rapido:
        settings = settings.model_copy(update={"agent_reasoning": False})
    elif args.pensar:
        settings = settings.model_copy(update={"agent_reasoning": True})

    with montar_agente(settings) as agente:
        if not agente.api.disponivel():
            print("⚠️  API da loja offline: preço, estoque e pedidos ficarão indisponíveis.")
            print("    Suba com: uvicorn api.main:create_app --factory\n")

        # Um thread_id por sessão: o checkpointer guarda o histórico e a conversa tem memória.
        config: RunnableConfig = {
            "configurable": {"thread_id": str(uuid.uuid4())},
            "recursion_limit": settings.agent_recursion_limit,
        }
        mostrar = imprimir_passo(args.pensar) if (args.verbose or args.pensar) else None
        print("HardwareBot pronto! Pergunte sobre peças, compatibilidade, preços, pedidos e")
        print("políticas da loja. Digite 'sair' para encerrar.\n")

        while True:
            try:
                pergunta = input("Você: ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not pergunta:
                continue
            if pergunta.lower() in _SAIR:
                break
            try:
                resposta = executar_turno(
                    agente.grafo,
                    {"messages": [HumanMessage(pergunta)]},
                    config,
                    aprovar=perguntar_aprovacao,
                    **({"ao_passo": mostrar} if mostrar else {}),
                )
            except GraphRecursionError:
                resposta = (
                    "Não consegui concluir em um número razoável de passos. "
                    "Pode reformular a pergunta de forma mais específica?"
                )
            print(f"\nHardwareBot: {resposta}\n")

    print("Até logo!")


if __name__ == "__main__":
    main()

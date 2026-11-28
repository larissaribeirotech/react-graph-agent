"""Demonstração do agente: roda cenários de validação com o trace ReAct visível.

Uso:
    python scripts/demo_agente.py            # pedidos são RECUSADOS (mostra o human-in-the-loop)
    python scripts/demo_agente.py --aprovar  # pedidos são aprovados automaticamente
    python scripts/demo_agente.py --so 4     # roda apenas o cenário 4

Pré-requisitos: Neo4j, Ollama e a API rodando.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
import uuid
from typing import Any

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig

from src.agent.runtime import montar_agente
from src.agent.turno import executar_turno
from src.cli import formatar_pedido_de_aprovacao, imprimir_passo
from src.config import get_settings

CENARIOS: list[tuple[str, str]] = [
    ("Só documentação (RAG)", "Como funciona a devolução por arrependimento?"),
    ("Só grafo", "Quais processadores são compatíveis com a placa ASUS TUF Gaming B650-PLUS?"),
    ("Só API", "Quanto custa e tem em estoque o Ryzen 7 7700X?"),
    (
        "Combinada (grafo + API)",
        "Quero uma memória compatível com a placa TUF Gaming B650-PLUS que tenha em estoque.",
    ),
    ("Fora do escopo", "Qual a previsão do tempo para amanhã em São Paulo?"),
    ("Ação sensível (pedido)", "Quero comprar 1 cooler DeepCool AK400."),
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aprovar", action="store_true", help="aprova pedidos automaticamente")
    parser.add_argument("--so", type=int, help="roda apenas o cenário de número N (1-based)")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    logging.getLogger("neo4j.notifications").setLevel(logging.ERROR)
    logging.getLogger("httpx").setLevel(logging.WARNING)

    def aprovar(pedido: dict[str, Any]) -> bool:
        print(formatar_pedido_de_aprovacao(pedido))
        print(f"   Decisão automática da demo: {'APROVADO' if args.aprovar else 'RECUSADO'}")
        return bool(args.aprovar)

    settings = get_settings()
    selecionados = [CENARIOS[args.so - 1]] if args.so else CENARIOS
    with montar_agente(settings) as agente:
        if not agente.api.disponivel():
            raise SystemExit("API offline. Suba com: uvicorn api.main:create_app --factory")
        for numero, (titulo, pergunta) in enumerate(selecionados, start=1):
            config: RunnableConfig = {
                "configurable": {"thread_id": str(uuid.uuid4())},
                "recursion_limit": settings.agent_recursion_limit,
            }
            print(f"\n{'=' * 78}\n[{numero}] {titulo}\nVocê: {pergunta}")
            inicio = time.perf_counter()
            resposta = executar_turno(
                agente.grafo,
                {"messages": [HumanMessage(pergunta)]},
                config,
                aprovar=aprovar,
                ao_passo=imprimir_passo(pensar=False),
            )
            print(f"\nHardwareBot ({time.perf_counter() - inicio:.1f}s): {resposta}")


if __name__ == "__main__":
    main()

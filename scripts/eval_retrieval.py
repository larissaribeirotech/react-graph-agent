"""Avalia as estratégias de busca (vetorial, full-text, híbrida) no golden set.

Uso:
    python scripts/eval_retrieval.py            # tabela-resumo
    python scripts/eval_retrieval.py --detalhes # posição do acerto por pergunta
"""

import argparse
import logging
from pathlib import Path
from typing import get_args

from src.config import get_settings
from src.graph.client import Neo4jClient
from src.llm import get_embeddings
from src.rag.evaluation import carregar_golden_set, hit_at_k, mrr, posicao_do_primeiro_acerto
from src.rag.retriever import Estrategia, HybridGraphRetriever

GOLDEN_SET = Path("data/eval/golden_set.jsonl")
PROFUNDIDADE = 10  # quantos resultados olhar por pergunta


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--detalhes", action="store_true")
    args = parser.parse_args()
    logging.getLogger("neo4j.notifications").setLevel(logging.ERROR)

    casos = carregar_golden_set(GOLDEN_SET)
    settings = get_settings()
    estrategias: tuple[Estrategia, ...] = get_args(Estrategia)
    posicoes: dict[str, list[int | None]] = {}

    with Neo4jClient.from_settings(settings) as client:
        retriever = HybridGraphRetriever(client, get_embeddings(settings), settings)
        for estrategia in estrategias:
            posicoes[estrategia] = [
                posicao_do_primeiro_acerto(
                    retriever.buscar(
                        c.pergunta,
                        top_k=PROFUNDIDADE,
                        estrategia=estrategia,
                        incluir_vizinhos=False,
                    ),
                    c,
                )
                for c in casos
            ]

    print(f"Golden set: {len(casos)} perguntas · embeddings: {settings.embedding_model}\n")
    print("| Estratégia | hit@1 | hit@3 | hit@5 | MRR |")
    print("|---|---|---|---|---|")
    for estrategia in estrategias:
        p = posicoes[estrategia]
        print(
            f"| {estrategia} | {hit_at_k(p, 1):.0%} | {hit_at_k(p, 3):.0%} | "
            f"{hit_at_k(p, 5):.0%} | {mrr(p):.3f} |"
        )

    if args.detalhes:
        print("\nPosição do primeiro acerto (— = não encontrado no top 10):")
        for i, caso in enumerate(casos):
            cols = "  ".join(f"{e[:3]}={posicoes[e][i] or '—':>2}" for e in estrategias)
            print(f"  {cols}  {caso.pergunta}")


if __name__ == "__main__":
    main()

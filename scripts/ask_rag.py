"""Faz uma pergunta ao pipeline RAG e mostra resposta, fontes e (opcional) os chunks.

Uso:
    python scripts/ask_rag.py "Qual o prazo de garantia de placas de vídeo?"
    python scripts/ask_rag.py --debug "A B760M-A D4 aceita DDR5?"
"""

import argparse
import logging
import time

from src.config import get_settings
from src.graph.client import Neo4jClient
from src.llm import get_chat_model, get_embeddings
from src.rag.chain import RAGChain
from src.rag.retriever import HybridGraphRetriever


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pergunta")
    parser.add_argument("--debug", action="store_true", help="mostra os chunks recuperados")
    args = parser.parse_args()
    logging.getLogger("neo4j.notifications").setLevel(logging.ERROR)

    settings = get_settings()
    with Neo4jClient.from_settings(settings) as client:
        retriever = HybridGraphRetriever(client, get_embeddings(settings), settings)
        chain = RAGChain(retriever, get_chat_model(settings))

        if args.debug:
            print("--- chunks recuperados ---")
            for i, c in enumerate(retriever.buscar(args.pergunta), start=1):
                print(
                    f"[{i}] {c.fonte} § {c.secao}  (rrf={c.score:.4f} "
                    f"vet={c.rank_vetorial} ft={c.rank_fulltext})"
                )
            print()

        inicio = time.perf_counter()
        r = chain.responder(args.pergunta)

    print(r.resposta)
    if r.fontes:
        print("\nFontes:")
        for f in r.fontes:
            print(f"  [{f.numero}] {f.fonte} § {f.secao}")
    print(f"\n({time.perf_counter() - inicio:.1f}s · {r.prompt_version} · recusou={r.recusou})")


if __name__ == "__main__":
    main()

"""Executa o pipeline de ingestão RAG sobre data/docs (idempotente e incremental)."""

import logging

from src.config import get_settings
from src.graph.client import Neo4jClient
from src.graph.repository import ProductGraphRepository
from src.llm import get_embeddings
from src.rag.ingest import IngestionPipeline
from src.rag.linking import DetectorDeProdutos


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # uma linha por chamada HTTP
    logging.getLogger("neo4j.notifications").setLevel(logging.ERROR)  # avisos de "já existe"
    settings = get_settings()

    with Neo4jClient.from_settings(settings) as client:
        client.verify()
        mapa = ProductGraphRepository(client).mapa_de_aliases()
        if not mapa:
            print(
                "AVISO: grafo de produtos vazio. Rode scripts/seed_graph.py antes, "
                "senão os chunks não serão ligados aos produtos."
            )

        pipeline = IngestionPipeline(
            client, get_embeddings(settings), settings, DetectorDeProdutos(mapa)
        )
        pipeline.preparar_schema()
        r = pipeline.executar()

    print(f"\nIngestão concluída em {r.segundos:.1f}s")
    print(f"  novos:       {len(r.novos)} {r.novos}")
    print(f"  atualizados: {len(r.atualizados)} {r.atualizados}")
    print(f"  ignorados:   {len(r.ignorados)} (sem mudança)")
    print(f"  removidos:   {len(r.removidos)} {r.removidos}")
    print(f"  chunks gravados: {r.chunks_gravados} | menções a produtos: {r.mencoes_gravadas}")


if __name__ == "__main__":
    main()

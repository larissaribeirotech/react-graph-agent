"""Popula o grafo de produtos a partir de data/catalogo.json (idempotente)."""

import time

from src.config import get_settings
from src.graph.catalog import carregar_catalogo
from src.graph.client import Neo4jClient
from src.graph.seed import seed_graph


def main() -> None:
    catalogo = carregar_catalogo()
    print(f"Catálogo válido: {len(catalogo.produtos)} produtos")

    inicio = time.perf_counter()
    with Neo4jClient.from_settings(get_settings()) as client:
        client.verify()
        contagem = seed_graph(client, catalogo)

    print(f"Seed aplicado em {time.perf_counter() - inicio:.2f}s")
    for label, total in contagem.items():
        print(f"  {label:<12} {total}")


if __name__ == "__main__":
    main()

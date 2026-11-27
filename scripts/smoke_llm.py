"""Smoke test: confirma que o LLM de chat e o modelo de embeddings respondem."""

import time

from src.config import get_settings
from src.llm import get_chat_model, get_embeddings


def main() -> None:
    s = get_settings()
    print(f"Provider: {s.llm_provider} | Modelo: {s.llm_model} | num_ctx: {s.llm_num_ctx}")

    inicio = time.perf_counter()
    resposta = get_chat_model().invoke("Em uma frase: o que é o soquete AM5?")
    print(f"[chat] {time.perf_counter() - inicio:.1f}s -> {resposta.content}")

    vetor = get_embeddings().embed_query(s.embedding_query_prefix + "placa-mãe B650 com DDR5")
    print(f"[embeddings] dimensões: {len(vetor)}")

    if len(vetor) != s.embedding_dimensions:
        raise SystemExit(f"Esperado {s.embedding_dimensions} dimensões, veio {len(vetor)}")
    print("OK")


if __name__ == "__main__":
    main()

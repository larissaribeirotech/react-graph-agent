"""Fixtures compartilhadas entre os testes."""

import hashlib
from collections.abc import Iterator
from typing import Any

import pytest
from langchain_core.embeddings import Embeddings

from src.config import Settings


class FakeEmbeddings(Embeddings):
    """Embeddings falsos e determinísticos: mesmo texto -> mesmo vetor, sem Ollama.

    Derivados do SHA-256 do texto. Não têm significado semântico, só servem para
    testar o encanamento (dimensão, gravação, idempotência).
    """

    def __init__(self, size: int = 768) -> None:
        self.size = size

    def _vetor(self, texto: str) -> list[float]:
        valores: list[float] = []
        bloco = 0
        while len(valores) < self.size:
            digest = hashlib.sha256(f"{bloco}|{texto}".encode()).digest()
            valores.extend((b / 255.0) - 0.5 for b in digest)
            bloco += 1
        return valores[: self.size]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vetor(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vetor(text)


def make_settings(**overrides: Any) -> Settings:
    """Settings isolado do .env real, com o mínimo obrigatório preenchido."""
    base: dict[str, Any] = {"neo4j_password": "test-pass", "api_key": "chave-de-teste-123456"}
    base.update(overrides)
    return Settings(_env_file=None, **base)  # type: ignore[call-arg]


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture(scope="session")
def neo4j_client() -> Iterator[Any]:
    """Cliente Neo4j real para testes de integração. Pula se o banco não estiver acessível."""
    from src.config import get_settings
    from src.graph.client import Neo4jClient

    try:
        client = Neo4jClient.from_settings(get_settings())
        client.verify()
    except Exception as exc:  # noqa: BLE001 - qualquer falha de conexão deve pular o teste
        pytest.skip(f"Neo4j indisponível: {exc}")
    yield client
    client.close()

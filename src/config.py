"""Configuração central da aplicação, carregada do .env e validada na inicialização."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Todas as configurações do projeto. Nomes mapeiam 1:1 para variáveis do .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ---------- LLM ----------
    llm_provider: Literal["ollama", "anthropic"] = "ollama"
    llm_model: str = "qwen3:8b"
    llm_temperature: float = Field(default=0.0, ge=0.0, le=1.0)
    llm_num_ctx: int = Field(default=8192, ge=512)
    llm_reasoning: bool = False
    ollama_base_url: str = "http://localhost:11434"
    anthropic_api_key: SecretStr | None = None

    # ---------- Embeddings ----------
    embedding_model: str = "nomic-embed-text"
    embedding_dimensions: int = Field(default=768, gt=0)
    embedding_doc_prefix: str = "search_document: "
    embedding_query_prefix: str = "search_query: "

    # ---------- Neo4j ----------
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: SecretStr
    neo4j_database: str = "neo4j"

    # ---------- RAG ----------
    docs_dir: Path = Path("data/docs")
    chunk_size: int = Field(default=800, ge=100)
    chunk_overlap: int = Field(default=100, ge=0)
    retriever_top_k: int = Field(default=4, ge=1, le=20)
    retriever_candidates: int = Field(default=20, ge=1, le=100)
    rrf_k: int = Field(default=60, ge=1)
    retriever_incluir_vizinhos: bool = True

    # ---------- API de negócio (Etapa 5) ----------
    api_base_url: str = "http://localhost:8000"
    api_key: SecretStr

    @model_validator(mode="after")
    def _validar_relacoes(self) -> "Settings":
        """Regras que envolvem mais de um campo."""
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("CHUNK_OVERLAP deve ser menor que CHUNK_SIZE")
        if self.retriever_top_k > self.retriever_candidates:
            raise ValueError("RETRIEVER_TOP_K não pode ser maior que RETRIEVER_CANDIDATES")
        return self


@lru_cache
def get_settings() -> Settings:
    """Retorna uma instância única (cacheada) das configurações."""
    return Settings()

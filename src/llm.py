"""Factory da camada de modelos. O resto do projeto depende só das interfaces do LangChain."""

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_ollama import ChatOllama, OllamaEmbeddings

from src.config import Settings, get_settings


def get_chat_model(settings: Settings | None = None) -> BaseChatModel:
    """Cria o modelo de chat de acordo com LLM_PROVIDER."""
    s = settings or get_settings()

    if s.llm_provider == "ollama":
        return ChatOllama(
            model=s.llm_model,
            base_url=s.ollama_base_url,
            temperature=s.llm_temperature,
            num_ctx=s.llm_num_ctx,
            reasoning=s.llm_reasoning,
        )

    if s.llm_provider == "anthropic":
        try:
            from langchain_anthropic import ChatAnthropic
        except ImportError as exc:
            raise RuntimeError('Instale o extra: pip install -e ".[anthropic]"') from exc
        if s.anthropic_api_key is None:
            raise ValueError("ANTHROPIC_API_KEY não definido no .env")
        modelo: BaseChatModel = ChatAnthropic(
            model=s.llm_model,
            api_key=s.anthropic_api_key,
            temperature=s.llm_temperature,
        )
        return modelo

    raise ValueError(f"Provider não suportado: {s.llm_provider}")


def get_embeddings(settings: Settings | None = None) -> Embeddings:
    """Cria o modelo de embeddings (sempre local, via Ollama)."""
    s = settings or get_settings()
    return OllamaEmbeddings(model=s.embedding_model, base_url=s.ollama_base_url)

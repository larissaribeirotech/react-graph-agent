"""Testes da factory de modelos e da validação de configuração (Etapa 1)."""

import pytest
from langchain_ollama import ChatOllama, OllamaEmbeddings
from pydantic import ValidationError

from src.llm import get_chat_model, get_embeddings
from tests.conftest import make_settings


def test_provider_ollama_retorna_chat_ollama_configurado() -> None:
    llm = get_chat_model(make_settings(llm_model="qwen3:8b", llm_num_ctx=4096))
    assert isinstance(llm, ChatOllama)
    assert llm.model == "qwen3:8b"
    assert llm.num_ctx == 4096


def test_embeddings_usa_modelo_configurado() -> None:
    emb = get_embeddings(make_settings(embedding_model="nomic-embed-text"))
    assert isinstance(emb, OllamaEmbeddings)
    assert emb.model == "nomic-embed-text"


def test_provider_invalido_e_rejeitado() -> None:
    with pytest.raises(ValidationError):
        make_settings(llm_provider="openai")


def test_temperatura_fora_do_intervalo_e_rejeitada() -> None:
    with pytest.raises(ValidationError):
        make_settings(llm_temperature=2.5)


def test_overlap_maior_que_chunk_e_rejeitado() -> None:
    with pytest.raises(ValidationError, match="CHUNK_OVERLAP"):
        make_settings(chunk_size=200, chunk_overlap=200)


@pytest.mark.parametrize("chave", ["curta", "troque-esta-chave-de-exemplo"])
def test_api_key_fraca_ou_de_exemplo_e_rejeitada(chave: str) -> None:
    with pytest.raises(ValidationError, match="API_KEY fraca"):
        make_settings(api_key=chave)


def test_senha_nao_vaza_em_repr() -> None:
    s = make_settings(neo4j_password="super-secreta")
    assert "super-secreta" not in repr(s)


def test_campos_obrigatorios_ausentes_falham() -> None:
    from src.config import Settings

    with pytest.raises(ValidationError):
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_anthropic_sem_chave_falha_com_mensagem_clara() -> None:
    pytest.importorskip("langchain_anthropic")
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        get_chat_model(make_settings(llm_provider="anthropic", anthropic_api_key=None))

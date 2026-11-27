"""Testes do pipeline de ingestão RAG (Etapa 3)."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from langchain_core.documents import Document

from src.rag import cypher
from src.rag.chunking import chunk_document
from src.rag.ingest import IngestionPipeline
from src.rag.linking import DetectorDeProdutos
from src.rag.loaders import calcular_hash, carregar_documentos, normalizar_texto
from tests.conftest import FakeEmbeddings, make_settings

DOCS_REAIS = Path("data/docs")

DOC_EXEMPLO = """# Manual de Teste

Parágrafo de introdução.

## Seção A

Conteúdo da seção A.

### Subseção A1

Conteúdo da subseção A1.

## Seção B

{longo}
"""


def _doc(texto: str, fonte: str = "teste.md") -> Document:
    return Document(page_content=texto, metadata={"fonte": fonte, "titulo": "Manual de Teste"})


# ----------------------------------------------------------------- loaders
def test_normalizacao_ignora_diferencas_de_quebra_de_linha() -> None:
    windows = "# T\r\n\r\n\r\n\r\nTexto   \r\n"
    unix = "# T\n\nTexto\n"
    assert normalizar_texto(windows) == normalizar_texto(unix)
    assert calcular_hash(normalizar_texto(windows)) == calcular_hash(normalizar_texto(unix))


def test_carrega_documentos_reais_com_metadados() -> None:
    docs = carregar_documentos(DOCS_REAIS)
    assert len(docs) >= 8
    for d in docs:
        assert d.metadata["fonte"].endswith(".md")
        assert d.metadata["titulo"] and not d.metadata["titulo"].startswith("#")
        assert len(d.metadata["hash"]) == 64


def test_diretorio_inexistente_falha_com_mensagem_clara() -> None:
    with pytest.raises(FileNotFoundError, match="não encontrado"):
        carregar_documentos(Path("nao/existe"))


# ----------------------------------------------------------------- chunking
def test_chunks_respeitam_tamanho_maximo() -> None:
    longo = " ".join(f"Frase número {i} sobre garantia." for i in range(200))
    chunks = chunk_document(_doc(DOC_EXEMPLO.format(longo=longo)), chunk_size=300, chunk_overlap=50)
    assert chunks
    assert all(len(c.texto) <= 300 for c in chunks)


def test_chunks_registram_hierarquia_da_secao() -> None:
    chunks = chunk_document(_doc(DOC_EXEMPLO.format(longo="Curto.")))
    secoes = [c.secao for c in chunks]
    assert secoes == ["Introdução", "Seção A", "Seção A > Subseção A1", "Seção B"]


def test_chunks_longos_tem_sobreposicao() -> None:
    longo = " ".join(f"Frase {i} do texto." for i in range(100))
    chunks = chunk_document(_doc(DOC_EXEMPLO.format(longo=longo)), chunk_size=200, chunk_overlap=60)
    da_secao_b = [c for c in chunks if c.secao == "Seção B"]
    assert len(da_secao_b) >= 2
    fim_do_primeiro = da_secao_b[0].texto[-30:].split()[-1]
    assert fim_do_primeiro in da_secao_b[1].texto, "o início do chunk seguinte repete o final"


def test_chunking_e_deterministico_e_ids_unicos() -> None:
    doc = _doc(DOC_EXEMPLO.format(longo="Texto " * 300))
    primeira, segunda = chunk_document(doc), chunk_document(doc)
    assert [c.id for c in primeira] == [c.id for c in segunda]
    assert len({c.id for c in primeira}) == len(primeira)
    assert [c.ordem for c in primeira] == list(range(len(primeira)))


def test_texto_para_embedding_inclui_prefixo_e_contexto() -> None:
    chunk = chunk_document(_doc(DOC_EXEMPLO.format(longo="Curto.")))[1]
    texto = chunk.texto_para_embedding("search_document: ")
    assert texto.startswith("search_document: Manual de Teste > Seção A")
    assert chunk.texto in texto


def test_documentos_reais_geram_chunks_dentro_do_limite() -> None:
    s = make_settings()
    for doc in carregar_documentos(DOCS_REAIS):
        chunks = chunk_document(doc, s.chunk_size, s.chunk_overlap)
        assert chunks, doc.metadata["fonte"]
        assert all(len(c.texto) <= s.chunk_size for c in chunks)


# ----------------------------------------------------------------- ligação com produtos
@pytest.fixture
def detector() -> DetectorDeProdutos:
    return DetectorDeProdutos(
        {
            "RX 7600": "GPU-SAPP-RX7600",
            "Ryzen 5 7600": "CPU-AMD-R5-7600",
            "7700X": "CPU-AMD-R7-7700X",
            "Ryzen 7 7700X": "CPU-AMD-R7-7700X",
            "AB": "SKU-CURTO",
        }
    )


def test_detecta_mencoes_sem_confundir_produtos_parecidos(detector: DetectorDeProdutos) -> None:
    assert detector.detectar("Use a RX 7600 em Full HD") == ["GPU-SAPP-RX7600"]
    assert detector.detectar("O Ryzen 5 7600 tem 6 núcleos") == ["CPU-AMD-R5-7600"]


def test_deteccao_ignora_maiusculas_e_deduplica(detector: DetectorDeProdutos) -> None:
    assert detector.detectar("ryzen 7 7700x ou 7700X?") == ["CPU-AMD-R7-7700X"]


def test_deteccao_exige_termo_isolado(detector: DetectorDeProdutos) -> None:
    assert detector.detectar("modelo A7700X ou RX 76000") == []


def test_termos_curtos_sao_ignorados(detector: DetectorDeProdutos) -> None:
    assert detector.detectar("AB testing") == []


# ----------------------------------------------------------------- integração
@pytest.fixture
def pipeline_de_teste(
    neo4j_client: Any, tmp_path: Path
) -> Iterator[tuple[IngestionPipeline, Path]]:
    """Pipeline com embeddings FALSOS (determinísticos) e documentos temporários."""
    settings = make_settings()
    pipeline = IngestionPipeline(
        neo4j_client, FakeEmbeddings(size=settings.embedding_dimensions), settings
    )
    pipeline.preparar_schema()
    yield pipeline, tmp_path
    neo4j_client.write(cypher.REMOVER_DOCUMENTO, {"fonte": "zz-teste-ingestao.md"})


def _contar_chunks(client: Any, fonte: str) -> int:
    linhas = client.read(
        "MATCH (:Documento {fonte: $fonte})-[:TEM_CHUNK]->(c) RETURN count(c) AS n",
        {"fonte": fonte},
    )
    return int(linhas[0]["n"])


@pytest.mark.integration
def test_reingestao_nao_duplica(
    neo4j_client: Any, pipeline_de_teste: tuple[IngestionPipeline, Path]
) -> None:
    pipeline, pasta = pipeline_de_teste
    (pasta / "zz-teste-ingestao.md").write_text(DOC_EXEMPLO.format(longo="Curto."), "utf-8")

    primeira = pipeline.executar(pasta, remover_ausentes=False)
    segunda = pipeline.executar(pasta, remover_ausentes=False)

    assert primeira.novos == ["zz-teste-ingestao.md"]
    assert segunda.ignorados == ["zz-teste-ingestao.md"] and segunda.chunks_gravados == 0
    assert _contar_chunks(neo4j_client, "zz-teste-ingestao.md") == 4


@pytest.mark.integration
def test_documento_alterado_substitui_chunks(
    neo4j_client: Any, pipeline_de_teste: tuple[IngestionPipeline, Path]
) -> None:
    pipeline, pasta = pipeline_de_teste
    arquivo = pasta / "zz-teste-ingestao.md"
    arquivo.write_text(DOC_EXEMPLO.format(longo="Curto."), "utf-8")
    pipeline.executar(pasta, remover_ausentes=False)

    arquivo.write_text("# Manual de Teste\n\nAgora só tem uma seção.\n", "utf-8")
    relatorio = pipeline.executar(pasta, remover_ausentes=False)

    assert relatorio.atualizados == ["zz-teste-ingestao.md"]
    assert _contar_chunks(neo4j_client, "zz-teste-ingestao.md") == 1

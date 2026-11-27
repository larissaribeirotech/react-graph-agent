"""Pipeline de ingestão: Load -> Chunk -> Link -> Embed -> Upsert (idempotente).

Cada documento é processado numa única transação: ou entra inteiro, ou não entra.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, LiteralString

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from src.config import Settings
from src.graph.client import Neo4jClient
from src.rag import cypher
from src.rag.chunking import Chunk, chunk_document
from src.rag.linking import DetectorDeProdutos
from src.rag.loaders import carregar_documentos

logger = logging.getLogger(__name__)


@dataclass
class RelatorioIngestao:
    novos: list[str] = field(default_factory=list)
    atualizados: list[str] = field(default_factory=list)
    ignorados: list[str] = field(default_factory=list)
    removidos: list[str] = field(default_factory=list)
    chunks_gravados: int = 0
    mencoes_gravadas: int = 0
    segundos: float = 0.0


class IngestionPipeline:
    def __init__(
        self,
        client: Neo4jClient,
        embeddings: Embeddings,
        settings: Settings,
        detector: DetectorDeProdutos | None = None,
    ) -> None:
        self._client = client
        self._embeddings = embeddings
        self._settings = settings
        self._detector = detector or DetectorDeProdutos({})

    # ------------------------------------------------------------------ schema
    def preparar_schema(self) -> None:
        """Cria constraints e índices (idempotente) e espera ficarem ONLINE."""
        for constraint in cypher.CONSTRAINTS:
            self._client.write(constraint)

        existente = self._client.read(cypher.DIMENSAO_DO_INDICE_VETORIAL)
        esperado = self._settings.embedding_dimensions
        if existente and existente[0]["dimensoes"] != esperado:
            raise RuntimeError(
                f"O índice vetorial existente tem {existente[0]['dimensoes']} dimensões, "
                f"mas EMBEDDING_DIMENSIONS={esperado}. Trocar o modelo de embeddings exige "
                "apagar o índice (DROP INDEX chunk_embedding) e reingerir os documentos."
            )

        # O template é fixo e a dimensão é um int validado: o conteúdo é confiável.
        criar_vetorial = cypher.CRIAR_VECTOR_TEMPLATE.format(dimensoes=int(esperado))
        self._client.write(criar_vetorial)
        self._client.write(cypher.CRIAR_FULLTEXT)
        self._client.write(cypher.AGUARDAR_INDICES)

    # ------------------------------------------------------------------ execução
    def executar(
        self, diretorio: Path | None = None, remover_ausentes: bool = True
    ) -> RelatorioIngestao:
        """Ingere os documentos do diretório. Só reprocessa o que mudou (por hash).

        remover_ausentes: apaga do grafo documentos que não existem mais no diretório.
        """
        inicio = time.perf_counter()
        relatorio = RelatorioIngestao()
        documentos = carregar_documentos(diretorio or self._settings.docs_dir)
        hashes = {r["fonte"]: r["hash"] for r in self._client.read(cypher.DOCUMENTOS_EXISTENTES)}

        for doc in documentos:
            fonte: str = doc.metadata["fonte"]
            if hashes.get(fonte) == doc.metadata["hash"]:
                relatorio.ignorados.append(fonte)
                continue
            chunks, mencoes = self._ingerir_documento(doc)
            relatorio.chunks_gravados += chunks
            relatorio.mencoes_gravadas += mencoes
            (relatorio.atualizados if fonte in hashes else relatorio.novos).append(fonte)

        if remover_ausentes:
            presentes = {d.metadata["fonte"] for d in documentos}
            for fonte in sorted(set(hashes) - presentes):
                self._client.write(cypher.REMOVER_DOCUMENTO, {"fonte": fonte})
                relatorio.removidos.append(fonte)

        relatorio.segundos = time.perf_counter() - inicio
        return relatorio

    def _ingerir_documento(self, doc: Document) -> tuple[int, int]:
        fonte: str = doc.metadata["fonte"]
        chunks = chunk_document(doc, self._settings.chunk_size, self._settings.chunk_overlap)
        if not chunks:
            logger.warning("Documento sem conteúdo: %s", fonte)

        vetores = self._embutir(chunks)
        linhas = [
            {
                "id": c.id,
                "titulo": c.titulo,
                "secao": c.secao,
                "ordem": c.ordem,
                "texto": c.texto,
                "embedding": v,
            }
            for c, v in zip(chunks, vetores, strict=True)
        ]
        mencoes = [
            {"chunk_id": c.id, "sku": sku}
            for c in chunks
            for sku in self._detector.detectar(f"{c.secao}\n{c.texto}")
        ]

        passos: list[tuple[LiteralString, dict[str, Any]]] = [
            (cypher.REMOVER_CHUNKS_DO_DOCUMENTO, {"fonte": fonte}),
            (
                cypher.UPSERT_DOCUMENTO,
                {"fonte": fonte, "titulo": doc.metadata["titulo"], "hash": doc.metadata["hash"]},
            ),
            (cypher.CRIAR_CHUNKS, {"fonte": fonte, "chunks": linhas}),
            (cypher.LIGAR_PROXIMO, {"fonte": fonte}),
            (cypher.LIGAR_MENCIONA, {"mencoes": mencoes}),
        ]
        self._client.write_transaction(passos)
        logger.info("%s: %d chunks, %d menções", fonte, len(chunks), len(mencoes))
        return len(chunks), len(mencoes)

    def _embutir(self, chunks: list[Chunk]) -> list[list[float]]:
        """Gera os embeddings em LOTE (uma chamada para o documento inteiro)."""
        if not chunks:
            return []
        prefixo = self._settings.embedding_doc_prefix
        textos = [c.texto_para_embedding(prefixo) for c in chunks]
        vetores = self._embeddings.embed_documents(textos)
        esperado = self._settings.embedding_dimensions
        if any(len(v) != esperado for v in vetores):
            raise ValueError(f"Embedding com dimensão diferente de {esperado}")
        return vetores

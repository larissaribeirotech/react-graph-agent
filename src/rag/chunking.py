"""Chunking em duas fases: estrutural (cabeçalhos Markdown) + por tamanho (recursivo)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from langchain_core.documents import Document
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

_CABECALHOS = [("#", "h1"), ("##", "h2"), ("###", "h3")]

# Ordem de preferência para quebrar: parágrafo > linha > frase > palavra > caractere.
_SEPARADORES = ["\n\n", "\n", ". ", "; ", ", ", " ", ""]


@dataclass(frozen=True)
class Chunk:
    id: str
    fonte: str
    titulo: str
    secao: str
    ordem: int
    texto: str

    def texto_para_embedding(self, prefixo: str = "") -> str:
        """Texto que vira vetor: prefixo de tarefa + 'cabeçalho contextual' + conteúdo.

        Incluir título e seção dá ao vetor o contexto que o trecho isolado não tem
        (ex.: "Prazos de análise" sozinho não diz que é sobre GARANTIA).
        """
        return f"{prefixo}{self.titulo} > {self.secao}\n\n{self.texto}"


def gerar_id(fonte: str, ordem: int, texto: str) -> str:
    return hashlib.sha256(f"{fonte}|{ordem}|{texto}".encode()).hexdigest()[:32]


def _caminho_da_secao(metadata: dict[str, str]) -> str:
    """'Garantia contratual > Prazos'. O h1 é o título do documento e fica de fora."""
    partes = [metadata[k] for k in ("h2", "h3") if k in metadata]
    return " > ".join(partes) if partes else "Introdução"


def chunk_document(doc: Document, chunk_size: int = 800, chunk_overlap: int = 100) -> list[Chunk]:
    """Divide um documento em chunks coesos, com tamanho máximo e metadados de seção."""
    fonte: str = doc.metadata["fonte"]
    titulo: str = doc.metadata.get("titulo", fonte)

    por_cabecalho = MarkdownHeaderTextSplitter(headers_to_split_on=_CABECALHOS, strip_headers=True)
    por_tamanho = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=_SEPARADORES,
        keep_separator="end",
        strip_whitespace=True,
    )

    chunks: list[Chunk] = []
    for secao in por_cabecalho.split_text(doc.page_content):
        caminho = _caminho_da_secao(secao.metadata)
        for pedaco in por_tamanho.split_text(secao.page_content):
            if not pedaco.strip():
                continue
            ordem = len(chunks)
            chunks.append(
                Chunk(
                    id=gerar_id(fonte, ordem, pedaco),
                    fonte=fonte,
                    titulo=titulo,
                    secao=caminho,
                    ordem=ordem,
                    texto=pedaco,
                )
            )
    return chunks

"""Leitura e normalização dos documentos-fonte do RAG."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from langchain_core.documents import Document

_MULTIPLAS_LINHAS_EM_BRANCO = re.compile(r"\n{3,}")
_TITULO_H1 = re.compile(r"^#\s+(.+)$", re.MULTILINE)


def normalizar_texto(texto: str) -> str:
    """Padroniza quebras de linha e espaços para que o hash só mude quando o CONTEÚDO mudar."""
    texto = texto.replace("\r\n", "\n").replace("\r", "\n").replace("﻿", "")
    linhas = [linha.rstrip() for linha in texto.split("\n")]
    texto = "\n".join(linhas)
    return _MULTIPLAS_LINHAS_EM_BRANCO.sub("\n\n", texto).strip() + "\n"


def calcular_hash(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def extrair_titulo(texto: str, padrao: str) -> str:
    match = _TITULO_H1.search(texto)
    return match.group(1).strip() if match else padrao


def carregar_documento(caminho: Path) -> Document:
    texto = normalizar_texto(caminho.read_text(encoding="utf-8"))
    return Document(
        page_content=texto,
        metadata={
            "fonte": caminho.name,
            "titulo": extrair_titulo(texto, padrao=caminho.stem),
            "hash": calcular_hash(texto),
        },
    )


def carregar_documentos(diretorio: Path) -> list[Document]:
    """Carrega todos os .md do diretório, em ordem alfabética (determinístico)."""
    if not diretorio.is_dir():
        raise FileNotFoundError(f"Diretório de documentos não encontrado: {diretorio}")
    return [carregar_documento(p) for p in sorted(diretorio.glob("*.md"))]

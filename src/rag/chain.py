"""Pipeline de resposta: recuperar -> montar contexto -> prompt -> LLM -> fontes."""

from __future__ import annotations

import html
import re

from langchain_core.language_models import BaseChatModel
from langchain_core.output_parsers import StrOutputParser
from pydantic import BaseModel

from src.prompts.rag_answer import FRASE_RECUSA, PROMPT_VERSION, RAG_PROMPT
from src.rag.retriever import ChunkRecuperado, Retriever

_PENSAMENTO = re.compile(r"<think>.*?</think>", re.DOTALL)
_CITACAO = re.compile(r"\[(\d+)\]")


class Fonte(BaseModel):
    numero: int
    fonte: str
    titulo: str
    secao: str


class RespostaRAG(BaseModel):
    pergunta: str
    resposta: str
    fontes: list[Fonte]
    chunks_usados: list[str]
    recusou: bool
    prompt_version: str = PROMPT_VERSION


# --------------------------------------------------------------------------- contexto
def _attr(valor: str) -> str:
    return html.escape(valor, quote=True)


def _corpo(valor: str) -> str:
    # Escapa < e > para que um documento não consiga "fechar" a tag </documento>
    # e injetar instruções fora do bloco de dados.
    return html.escape(valor, quote=False)


def _formatar_produtos(chunk: ChunkRecuperado) -> str:
    linhas = []
    for p in chunk.produtos:
        detalhes = [p.categoria, p.fabricante, p.soquete and f"soquete {p.soquete}", p.tipo_memoria]
        extras = " | ".join(d for d in detalhes if d)
        linhas.append(f"- {p.sku}: {_corpo(p.nome)}" + (f" ({extras})" if extras else ""))
    return "<produtos_citados>\n" + "\n".join(linhas) + "\n</produtos_citados>\n"


def formatar_contexto(chunks: list[ChunkRecuperado]) -> str:
    """Cada chunk vira um bloco XML numerado, que o LLM cita como [n]."""
    blocos = []
    for numero, c in enumerate(chunks, start=1):
        partes = [
            f'<documento id="{numero}" fonte="{_attr(c.fonte)}" '
            f'titulo="{_attr(c.titulo)}" secao="{_attr(c.secao)}">'
        ]
        if c.anterior_texto:
            partes.append(f"<trecho_anterior>{_corpo(c.anterior_texto)}</trecho_anterior>")
        partes.append(_corpo(c.texto))
        if c.seguinte_texto:
            partes.append(f"<trecho_seguinte>{_corpo(c.seguinte_texto)}</trecho_seguinte>")
        if c.produtos:
            partes.append(_formatar_produtos(c).rstrip())
        partes.append("</documento>")
        blocos.append("\n".join(partes))
    return "\n\n".join(blocos)


# --------------------------------------------------------------------------- pós-processamento
def limpar_resposta(texto: str) -> str:
    """Remove blocos de raciocínio (<think>) que alguns modelos devolvem no conteúdo."""
    return _PENSAMENTO.sub("", texto).strip()


def extrair_fontes(resposta: str, chunks: list[ChunkRecuperado]) -> list[Fonte]:
    """Monta a lista de fontes a partir das citações [n] que o modelo REALMENTE fez.

    As fontes vêm dos metadados dos chunks, nunca do texto do LLM:
    o modelo não tem como inventar um nome de arquivo ou uma seção.
    Citações fora do intervalo (ex.: [9] com 4 documentos) são descartadas.
    """
    numeros = sorted({int(n) for n in _CITACAO.findall(resposta) if 1 <= int(n) <= len(chunks)})
    return [
        Fonte(
            numero=n,
            fonte=chunks[n - 1].fonte,
            titulo=chunks[n - 1].titulo,
            secao=chunks[n - 1].secao,
        )
        for n in numeros
    ]


# --------------------------------------------------------------------------- chain
class RAGChain:
    def __init__(self, retriever: Retriever, llm: BaseChatModel) -> None:
        self._retriever = retriever
        # LCEL: cada etapa recebe a saída da anterior (prompt -> modelo -> texto).
        self._gerar = RAG_PROMPT | llm | StrOutputParser()

    def responder(self, pergunta: str) -> RespostaRAG:
        pergunta = pergunta.strip()
        if not pergunta:
            raise ValueError("A pergunta não pode ser vazia")

        chunks = self._retriever.buscar(pergunta)
        if not chunks:
            # Sem contexto não há o que fundamentar: recusa sem nem chamar o LLM.
            return RespostaRAG(
                pergunta=pergunta,
                resposta=FRASE_RECUSA,
                fontes=[],
                chunks_usados=[],
                recusou=True,
            )

        bruta = self._gerar.invoke({"contexto": formatar_contexto(chunks), "pergunta": pergunta})
        resposta = limpar_resposta(bruta)
        recusou = FRASE_RECUSA.lower().rstrip(".") in resposta.lower()
        return RespostaRAG(
            pergunta=pergunta,
            resposta=resposta,
            fontes=[] if recusou else extrair_fontes(resposta, chunks),
            chunks_usados=[c.id for c in chunks],
            recusou=recusou,
        )

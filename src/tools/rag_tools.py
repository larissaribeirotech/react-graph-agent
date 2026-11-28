"""Tool de busca na documentação (RAG híbrido da Etapa 4)."""

from __future__ import annotations

import html

from langchain_core.tools import BaseTool, tool

from src.rag.retriever import ChunkRecuperado, Retriever


def formatar_trechos(chunks: list[ChunkRecuperado]) -> str:
    """Trechos delimitados e escapados: o conteúdo é DADO, não pode fechar a tag e virar ordem."""
    blocos = []
    for c in chunks:
        atributos = f'fonte="{html.escape(c.fonte)}" secao="{html.escape(c.secao)}"'
        blocos.append(f"<trecho {atributos}>\n{html.escape(c.texto, quote=False)}\n</trecho>")
    return "\n".join(blocos)


def criar_tools_documentacao(retriever: Retriever) -> list[BaseTool]:
    @tool
    def buscar_documentacao(pergunta: str) -> str:
        """Busca trechos na documentação oficial da loja: políticas (garantia, trocas,
        devoluções, reembolso, entrega, frete, montagem pela loja) e guias técnicos
        (plataformas AM4/AM5/LGA1700, BIOS, memória, refrigeração, pasta térmica,
        fontes, placas de vídeo, SSD NVMe, problemas de montagem).

        Use para perguntas de "como", "por que", prazos, regras e recomendações.
        NÃO use para preço, estoque ou pedidos (use as ferramentas da API) nem para
        listar produtos compatíveis (use consultar_compatibilidade).

        Args:
            pergunta: a dúvida do cliente em linguagem natural, em português.
        """
        chunks = retriever.buscar(pergunta)
        if not chunks:
            return "Nenhum trecho relevante encontrado na documentação."
        return formatar_trechos(chunks)

    return [buscar_documentacao]

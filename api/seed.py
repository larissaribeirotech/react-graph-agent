"""Popula o banco da API com o catálogo (nome, categoria) + dados comerciais (preço, estoque)."""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.models import Produto
from src.graph.catalog import CATALOGO_PADRAO, Catalogo, carregar_catalogo

COMERCIAL_PADRAO = Path("data/comercial.json")


def carregar_comercial(caminho: Path = COMERCIAL_PADRAO) -> dict[str, dict[str, int]]:
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    produtos: dict[str, dict[str, int]] = dados["produtos"]
    return produtos


def montar_produtos(catalogo: Catalogo, comercial: dict[str, dict[str, int]]) -> list[Produto]:
    """Une as duas fontes e exige que tenham EXATAMENTE os mesmos SKUs.

    O SKU é a chave que liga grafo, documentos e API: um SKU que existe em um lugar
    e não no outro faria o agente prometer um produto que a loja não vende.
    """
    skus_catalogo = {p.sku for p in catalogo.produtos}
    skus_comercial = set(comercial)
    if skus_catalogo != skus_comercial:
        faltando = sorted(skus_catalogo - skus_comercial)
        sobrando = sorted(skus_comercial - skus_catalogo)
        raise ValueError(
            f"Catálogo e dados comerciais divergem. Sem preço: {faltando}. Sem catálogo: {sobrando}"
        )
    return [
        Produto(
            sku=p.sku,
            nome=p.nome,
            categoria=p.categoria,
            preco_centavos=comercial[p.sku]["preco_centavos"],
            estoque=comercial[p.sku]["estoque"],
        )
        for p in catalogo.produtos
    ]


def popular_se_vazio(
    session: Session,
    caminho_catalogo: Path = CATALOGO_PADRAO,
    caminho_comercial: Path = COMERCIAL_PADRAO,
) -> int:
    """Insere os produtos apenas se a tabela estiver vazia (não sobrescreve estoque real)."""
    if session.scalar(select(func.count()).select_from(Produto)):
        return 0
    produtos = montar_produtos(
        carregar_catalogo(caminho_catalogo), carregar_comercial(caminho_comercial)
    )
    session.add_all(produtos)
    session.commit()
    return len(produtos)

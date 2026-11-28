"""Rotas HTTP: traduzem requisição -> serviço -> resposta. Sem regra de negócio aqui."""

from __future__ import annotations

import secrets
from collections.abc import Iterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Query, Request, status
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from api import services
from api.schemas import (
    SKU_PATTERN,
    ErroOut,
    EstoqueOut,
    ListaProdutosOut,
    PedidoCreate,
    PedidoOut,
    ProdutoOut,
)
from src.config import Settings


# --------------------------------------------------------------------------- dependências
def get_session(request: Request) -> Iterator[Session]:
    """Uma sessão por requisição, sempre fechada no final (mesmo com erro)."""
    fabrica: sessionmaker[Session] = request.app.state.session_factory
    with fabrica() as session:
        yield session


def exigir_api_key(
    request: Request,
    x_api_key: Annotated[str | None, Header(description="Chave da API")] = None,
) -> None:
    settings: Settings = request.app.state.settings
    esperada = settings.api_key.get_secret_value().encode()
    # compare_digest leva o mesmo tempo para qualquer entrada: evita ataque de temporização.
    # Compara BYTES: com str, um header não ASCII levantaria TypeError (500 em vez de 401).
    recebida = x_api_key.encode("utf-8", "surrogateescape") if x_api_key is not None else None
    if recebida is None or not secrets.compare_digest(recebida, esperada):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "API key ausente ou inválida.")


SessionDep = Annotated[Session, Depends(get_session)]
SkuPath = Annotated[str, Path(pattern=SKU_PATTERN, examples=["CPU-AMD-R7-7700X"])]

router = APIRouter()
_404: dict[int | str, dict[str, Any]] = {404: {"model": ErroOut, "description": "Não encontrado"}}


# --------------------------------------------------------------------------- saúde
@router.get("/health", tags=["infra"])
def health(session: SessionDep) -> dict[str, str]:
    session.execute(text("SELECT 1"))
    return {"status": "ok"}


# --------------------------------------------------------------------------- produtos
@router.get("/produtos", response_model=ListaProdutosOut, tags=["produtos"])
def listar_produtos(
    session: SessionDep,
    categoria: Annotated[str | None, Query(examples=["CPU"])] = None,
    apenas_disponiveis: bool = False,
    limite: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ListaProdutosOut:
    produtos, total = services.listar_produtos(
        session, categoria, apenas_disponiveis, limite, offset
    )
    return ListaProdutosOut(
        itens=[ProdutoOut.model_validate(p) for p in produtos],
        total=total,
        limite=limite,
        offset=offset,
    )


@router.get("/produtos/{sku}", response_model=ProdutoOut, responses=_404, tags=["produtos"])
def obter_produto(sku: SkuPath, session: SessionDep) -> ProdutoOut:
    return ProdutoOut.model_validate(services.obter_produto(session, sku))


@router.get("/produtos/{sku}/estoque", response_model=EstoqueOut, responses=_404, tags=["produtos"])
def consultar_estoque(sku: SkuPath, session: SessionDep) -> EstoqueOut:
    produto = services.obter_produto(session, sku)
    return EstoqueOut(sku=produto.sku, estoque=produto.estoque, disponivel=produto.estoque > 0)


# --------------------------------------------------------------------------- pedidos
@router.post(
    "/pedidos",
    response_model=PedidoOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(exigir_api_key)],
    responses={
        401: {"model": ErroOut, "description": "API key ausente ou inválida"},
        404: {"model": ErroOut, "description": "SKU inexistente"},
        409: {"model": ErroOut, "description": "Estoque insuficiente"},
    },
    tags=["pedidos"],
)
def criar_pedido(dados: PedidoCreate, session: SessionDep) -> PedidoOut:
    return PedidoOut.model_validate(services.criar_pedido(session, dados))


@router.get(
    "/pedidos/{pedido_id}",
    response_model=PedidoOut,
    # Pedidos têm id sequencial: sem autenticação, bastaria iterar 1..N para ver todos.
    dependencies=[Depends(exigir_api_key)],
    responses={
        401: {"model": ErroOut, "description": "API key ausente ou inválida"},
        404: {"model": ErroOut, "description": "Pedido inexistente"},
    },
    tags=["pedidos"],
)
def obter_pedido(pedido_id: Annotated[int, Path(ge=1)], session: SessionDep) -> PedidoOut:
    return PedidoOut.model_validate(services.obter_pedido(session, pedido_id))


@router.patch(
    "/pedidos/{pedido_id}/cancelar",
    response_model=PedidoOut,
    dependencies=[Depends(exigir_api_key)],
    responses={
        401: {"model": ErroOut, "description": "API key ausente ou inválida"},
        404: {"model": ErroOut, "description": "Pedido inexistente"},
        409: {"model": ErroOut, "description": "Pedido já cancelado"},
    },
    tags=["pedidos"],
)
def cancelar_pedido(pedido_id: Annotated[int, Path(ge=1)], session: SessionDep) -> PedidoOut:
    return PedidoOut.model_validate(services.cancelar_pedido(session, pedido_id))

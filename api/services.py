"""Regras de negócio. Não conhecem HTTP: levantam exceções de domínio.

Separar regras das rotas permite testá-las sem servidor e reutilizá-las em outro
transporte (CLI, fila, gRPC) sem reescrever nada.
"""

from __future__ import annotations

from typing import cast

from sqlalchemy import CursorResult, func, select, update
from sqlalchemy.orm import Session

from api.models import ItemPedido, Pedido, Produto, StatusPedido
from api.schemas import PedidoCreate


# --------------------------------------------------------------------------- exceções de domínio
class ErroDeNegocio(Exception):
    """Base das exceções de regra de negócio."""


class ProdutoNaoEncontrado(ErroDeNegocio):
    def __init__(self, sku: str) -> None:
        super().__init__(f"Produto '{sku}' não encontrado.")
        self.sku = sku


class EstoqueInsuficiente(ErroDeNegocio):
    def __init__(self, sku: str, disponivel: int, solicitado: int) -> None:
        super().__init__(
            f"Estoque insuficiente para '{sku}': solicitado {solicitado}, disponível {disponivel}."
        )
        self.sku, self.disponivel, self.solicitado = sku, disponivel, solicitado


class PedidoNaoEncontrado(ErroDeNegocio):
    def __init__(self, pedido_id: int) -> None:
        super().__init__(f"Pedido {pedido_id} não encontrado.")


class TransicaoInvalida(ErroDeNegocio):
    """Ex.: cancelar um pedido que já está cancelado."""


# --------------------------------------------------------------------------- produtos
def listar_produtos(
    session: Session,
    categoria: str | None = None,
    apenas_disponiveis: bool = False,
    limite: int = 20,
    offset: int = 0,
) -> tuple[list[Produto], int]:
    filtros = []
    if categoria:
        filtros.append(Produto.categoria == categoria)
    if apenas_disponiveis:
        filtros.append(Produto.estoque > 0)

    total = session.scalar(select(func.count()).select_from(Produto).where(*filtros)) or 0
    consulta = select(Produto).where(*filtros).order_by(Produto.sku).limit(limite).offset(offset)
    return list(session.scalars(consulta)), total


def obter_produto(session: Session, sku: str) -> Produto:
    produto = session.get(Produto, sku)
    if produto is None:
        raise ProdutoNaoEncontrado(sku)
    return produto


# --------------------------------------------------------------------------- pedidos
def criar_pedido(session: Session, dados: PedidoCreate) -> Pedido:
    """Cria o pedido debitando o estoque. Tudo ou nada: qualquer falha desfaz a transação."""
    try:
        itens: list[ItemPedido] = []
        for item in dados.itens:
            produto = obter_produto(session, item.sku)
            # UPDATE condicional = operação ATÔMICA: verificar e debitar no mesmo comando.
            # Dois pedidos simultâneos não conseguem vender a mesma última unidade,
            # porque o segundo UPDATE encontra estoque insuficiente e não altera nenhuma linha.
            resultado = cast(
                CursorResult[None],
                session.execute(
                    update(Produto)
                    .where(Produto.sku == item.sku, Produto.estoque >= item.quantidade)
                    .values(estoque=Produto.estoque - item.quantidade)
                ),
            )
            if resultado.rowcount == 0:
                raise EstoqueInsuficiente(item.sku, produto.estoque, item.quantidade)
            itens.append(
                ItemPedido(
                    sku=item.sku,
                    quantidade=item.quantidade,
                    preco_unitario_centavos=produto.preco_centavos,
                )
            )

        pedido = Pedido(
            status=StatusPedido.CONFIRMADO,
            total_centavos=sum(i.quantidade * i.preco_unitario_centavos for i in itens),
            itens=itens,
        )
        session.add(pedido)
        session.commit()
    except Exception:
        session.rollback()
        raise
    session.refresh(pedido)
    return pedido


def obter_pedido(session: Session, pedido_id: int) -> Pedido:
    pedido = session.get(Pedido, pedido_id)
    if pedido is None:
        raise PedidoNaoEncontrado(pedido_id)
    return pedido


def cancelar_pedido(session: Session, pedido_id: int) -> Pedido:
    """Cancela o pedido e devolve os itens ao estoque, na mesma transação.

    A transição CONFIRMADO -> CANCELADO é um UPDATE condicional (atômico), pelo mesmo
    motivo do débito de estoque: dois cancelamentos simultâneos não podem devolver o
    estoque duas vezes. Só o primeiro altera a linha; o segundo recebe 409.
    """
    try:
        pedido = obter_pedido(session, pedido_id)
        transicao = cast(
            CursorResult[None],
            session.execute(
                update(Pedido)
                .where(Pedido.id == pedido_id, Pedido.status == StatusPedido.CONFIRMADO)
                .values(status=StatusPedido.CANCELADO)
            ),
        )
        if transicao.rowcount == 0:
            raise TransicaoInvalida(f"Pedido {pedido_id} já está '{pedido.status.value}'.")
        for item in pedido.itens:
            session.execute(
                update(Produto)
                .where(Produto.sku == item.sku)
                .values(estoque=Produto.estoque + item.quantidade)
            )
        session.commit()
    except Exception:
        session.rollback()
        raise
    session.refresh(pedido)
    return pedido

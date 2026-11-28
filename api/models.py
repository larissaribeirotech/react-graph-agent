"""Tabelas (como os dados são ARMAZENADOS). O contrato público fica em schemas.py."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.database import Base


class StatusPedido(StrEnum):
    CONFIRMADO = "confirmado"
    CANCELADO = "cancelado"


class Produto(Base):
    __tablename__ = "produtos"
    __table_args__ = (
        # Defesa em profundidade: mesmo com bug na aplicação, o banco recusa estoque negativo.
        CheckConstraint("estoque >= 0", name="ck_estoque_nao_negativo"),
        CheckConstraint("preco_centavos > 0", name="ck_preco_positivo"),
    )

    sku: Mapped[str] = mapped_column(String(40), primary_key=True)
    nome: Mapped[str] = mapped_column(String(200))
    categoria: Mapped[str] = mapped_column(String(50), index=True)
    # Dinheiro em CENTAVOS (int): float não representa 0,10 com exatidão.
    preco_centavos: Mapped[int]
    estoque: Mapped[int]


class Pedido(Base):
    __tablename__ = "pedidos"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    status: Mapped[StatusPedido] = mapped_column(
        SAEnum(StatusPedido, native_enum=False, values_callable=lambda e: [m.value for m in e]),
        default=StatusPedido.CONFIRMADO,
    )
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    total_centavos: Mapped[int]
    itens: Mapped[list[ItemPedido]] = relationship(
        back_populates="pedido", cascade="all, delete-orphan", lazy="selectin"
    )


class ItemPedido(Base):
    __tablename__ = "itens_pedido"
    __table_args__ = (CheckConstraint("quantidade > 0", name="ck_quantidade_positiva"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    pedido_id: Mapped[int] = mapped_column(ForeignKey("pedidos.id"))
    sku: Mapped[str] = mapped_column(ForeignKey("produtos.sku"))
    quantidade: Mapped[int]
    # Preço CONGELADO no momento da compra: se o preço mudar depois, o pedido não muda.
    preco_unitario_centavos: Mapped[int]

    pedido: Mapped[Pedido] = relationship(back_populates="itens")

"""Contratos públicos da API (Pydantic). Independentes de como os dados são armazenados."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

from api.models import StatusPedido

SKU_PATTERN = r"^[A-Z0-9]+(-[A-Z0-9]+)+$"


def formatar_brl(centavos: int) -> str:
    """123456 -> 'R$ 1.234,56'."""
    texto = f"{centavos / 100:,.2f}"  # '1,234.56'
    return "R$ " + texto.replace(",", "_").replace(".", ",").replace("_", ".")


class ProdutoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    sku: str
    nome: str
    categoria: str
    preco_centavos: int
    estoque: int

    @computed_field  # type: ignore[prop-decorator]
    @property
    def preco_formatado(self) -> str:
        return formatar_brl(self.preco_centavos)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def disponivel(self) -> bool:
        return self.estoque > 0


class ListaProdutosOut(BaseModel):
    itens: list[ProdutoOut]
    total: int
    limite: int
    offset: int


class EstoqueOut(BaseModel):
    sku: str
    estoque: int
    disponivel: bool


class ItemPedidoIn(BaseModel):
    sku: str = Field(pattern=SKU_PATTERN, examples=["CPU-AMD-R7-7700X"])
    quantidade: int = Field(gt=0, le=50, examples=[1])


class PedidoCreate(BaseModel):
    itens: list[ItemPedidoIn] = Field(min_length=1, max_length=10)

    @field_validator("itens")
    @classmethod
    def _skus_unicos(cls, itens: list[ItemPedidoIn]) -> list[ItemPedidoIn]:
        skus = [i.sku for i in itens]
        if len(skus) != len(set(skus)):
            raise ValueError("Cada SKU deve aparecer uma única vez; some as quantidades.")
        return itens


class ItemPedidoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    sku: str
    quantidade: int
    preco_unitario_centavos: int

    @computed_field  # type: ignore[prop-decorator]
    @property
    def subtotal_centavos(self) -> int:
        return self.quantidade * self.preco_unitario_centavos


class PedidoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: StatusPedido
    criado_em: datetime
    total_centavos: int
    itens: list[ItemPedidoOut]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def total_formatado(self) -> str:
        return formatar_brl(self.total_centavos)


class ErroOut(BaseModel):
    detail: str

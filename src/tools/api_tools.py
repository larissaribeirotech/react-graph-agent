"""Tools da API de negócio (preço, estoque e pedidos), via HTTP.

O agente trata a API como um sistema externo com contrato: exatamente como consumiria
um ERP real. Erros HTTP viram mensagens que orientam o próximo passo do agente.
"""

from __future__ import annotations

from typing import Any

import httpx
from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel, Field

from src.config import Settings
from src.tools._formato import normalizar_sku, para_json

FERRAMENTAS_SENSIVEIS = frozenset({"criar_pedido"})


class ErroAPI(Exception):
    """Falha de negócio ou de comunicação, com mensagem pronta para o agente ler."""


class LojaAPIClient:
    """Cliente HTTP fino da API. Aceita um httpx.Client pronto (ex.: TestClient nos testes)."""

    def __init__(self, http: httpx.Client, api_key: str) -> None:
        self._http = http
        self._api_key = api_key

    @classmethod
    def from_settings(cls, settings: Settings) -> LojaAPIClient:
        http = httpx.Client(base_url=settings.api_base_url, timeout=settings.api_timeout_segundos)
        return cls(http, settings.api_key.get_secret_value())

    def _requisitar(self, metodo: str, caminho: str, **kwargs: Any) -> Any:
        try:
            resposta = self._http.request(metodo, caminho, **kwargs)
        except httpx.TimeoutException as exc:
            raise ErroAPI("A API da loja não respondeu a tempo. Tente novamente.") from exc
        except httpx.RequestError as exc:
            raise ErroAPI(
                "A API da loja está indisponível no momento. "
                "Não informe preço, estoque nem status de pedido."
            ) from exc
        if resposta.is_success:
            return resposta.json()
        try:
            detalhe = resposta.json().get("detail", "")
        except ValueError:
            # Corpo que não é JSON (ex.: HTML de um proxy) NÃO vai para o LLM:
            # seria texto arbitrário, sem delimitação, dentro do contexto do agente.
            detalhe = "resposta inesperada do servidor"
        raise ErroAPI(f"API respondeu {resposta.status_code}: {detalhe}")

    def disponivel(self) -> bool:
        try:
            self._requisitar("GET", "/health")
        except ErroAPI:
            return False
        return True

    def produto(self, sku: str) -> dict[str, Any]:
        dados: dict[str, Any] = self._requisitar("GET", f"/produtos/{sku}")
        return dados

    def criar_pedido(self, itens: list[dict[str, Any]]) -> dict[str, Any]:
        dados: dict[str, Any] = self._requisitar(
            "POST", "/pedidos", json={"itens": itens}, headers={"X-API-Key": self._api_key}
        )
        return dados

    def pedido(self, pedido_id: int) -> dict[str, Any]:
        dados: dict[str, Any] = self._requisitar(
            "GET", f"/pedidos/{pedido_id}", headers={"X-API-Key": self._api_key}
        )
        return dados

    def close(self) -> None:
        self._http.close()


class ItemDoPedido(BaseModel):
    sku: str = Field(description="SKU exato do produto")
    quantidade: int = Field(gt=0, le=50, description="Quantidade de unidades")


def criar_tools_api(api: LojaAPIClient) -> list[BaseTool]:
    @tool
    def consultar_preco_estoque(sku: str) -> str:
        """Preço atual e quantidade em estoque de um produto, direto do sistema da loja.

        Use para qualquer pergunta sobre preço, disponibilidade ou "tem em estoque?".
        É a ÚNICA fonte válida de preço e estoque.

        Args:
            sku: SKU exato do produto (descubra com buscar_produto se necessário).
        """
        try:
            p = api.produto(normalizar_sku(sku))
        except ErroAPI as exc:
            return str(exc)
        return para_json(
            {k: p[k] for k in ("sku", "nome", "preco_formatado", "estoque", "disponivel")}
        )

    @tool
    def criar_pedido(itens: list[ItemDoPedido]) -> str:
        """Cria um pedido de compra e debita o estoque. AÇÃO COM EFEITO COLATERAL.

        Chame apenas quando o cliente pedir explicitamente para comprar ou fechar o pedido.
        O sistema mostrará um resumo e pedirá a confirmação do cliente antes de executar.

        Args:
            itens: lista de produtos com SKU exato e quantidade.
        """
        try:
            pedido = api.criar_pedido(
                [{"sku": normalizar_sku(i.sku), "quantidade": i.quantidade} for i in itens]
            )
        except ErroAPI as exc:
            return f"Pedido NÃO criado. {exc}"
        return para_json({k: pedido[k] for k in ("id", "status", "total_formatado", "itens")})

    @tool
    def consultar_pedido(pedido_id: int) -> str:
        """Status, itens e total de um pedido já existente.

        Args:
            pedido_id: número do pedido.
        """
        try:
            pedido = api.pedido(pedido_id)
        except ErroAPI as exc:
            return str(exc)
        return para_json({k: pedido[k] for k in ("id", "status", "total_formatado", "itens")})

    return [consultar_preco_estoque, criar_pedido, consultar_pedido]

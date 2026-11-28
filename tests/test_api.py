"""Testes da API de negócio (Etapa 5). Cada teste usa um SQLite em memória novo."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from api.schemas import formatar_brl
from api.seed import carregar_comercial, montar_produtos
from src.graph.catalog import carregar_catalogo
from tests.conftest import make_settings

CHAVE = "chave-de-teste-123456"
AUTH = {"X-API-Key": CHAVE}


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app(settings=make_settings(api_key=CHAVE, api_database_url="sqlite://"))
    with TestClient(app) as c:  # o "with" executa o lifespan (cria tabelas + seed)
        yield c


def _estoque(client: TestClient, sku: str) -> int:
    return int(client.get(f"/produtos/{sku}/estoque").json()["estoque"])


# ----------------------------------------------------------------- seed e formatação
def test_catalogo_e_dados_comerciais_tem_os_mesmos_skus() -> None:
    produtos = montar_produtos(carregar_catalogo(), carregar_comercial())
    assert len(produtos) == 28


def test_seed_recusa_sku_sem_preco() -> None:
    comercial = carregar_comercial()
    comercial.pop("CPU-AMD-R7-7700X")
    with pytest.raises(ValueError, match="Sem preço"):
        montar_produtos(carregar_catalogo(), comercial)


@pytest.mark.parametrize(
    ("centavos", "esperado"),
    [(179990, "R$ 1.799,90"), (5, "R$ 0,05"), (123456789, "R$ 1.234.567,89")],
)
def test_formatar_brl(centavos: int, esperado: str) -> None:
    assert formatar_brl(centavos) == esperado


# ----------------------------------------------------------------- leitura
def test_health(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_obter_produto(client: TestClient) -> None:
    corpo = client.get("/produtos/CPU-AMD-R7-7700X").json()
    assert corpo["nome"] == "AMD Ryzen 7 7700X"
    assert corpo["preco_formatado"] == "R$ 1.799,90"
    assert corpo["disponivel"] is True


def test_produto_inexistente_retorna_404(client: TestClient) -> None:
    resposta = client.get("/produtos/CPU-NAO-EXISTE")
    assert resposta.status_code == 404
    assert "não encontrado" in resposta.json()["detail"]


def test_sku_com_formato_invalido_retorna_422(client: TestClient) -> None:
    assert client.get("/produtos/sku minusculo").status_code == 422


def test_listar_com_filtros_e_paginacao(client: TestClient) -> None:
    corpo = client.get("/produtos", params={"categoria": "CPU", "limite": 3}).json()
    assert corpo["total"] == 7
    assert len(corpo["itens"]) == 3
    disponiveis = client.get(
        "/produtos", params={"categoria": "CPU", "apenas_disponiveis": True}
    ).json()
    assert all(p["estoque"] > 0 for p in disponiveis["itens"])
    assert disponiveis["total"] == 6  # o Ryzen 7 5700X está sem estoque


# ----------------------------------------------------------------- escrita
def test_criar_pedido_debita_estoque_e_congela_preco(client: TestClient) -> None:
    antes = _estoque(client, "RAM-CORS-D5-32G")
    resposta = client.post(
        "/pedidos", json={"itens": [{"sku": "RAM-CORS-D5-32G", "quantidade": 2}]}, headers=AUTH
    )
    assert resposta.status_code == 201
    pedido = resposta.json()
    assert pedido["status"] == "confirmado"
    assert pedido["total_centavos"] == 2 * 79990
    assert pedido["itens"][0]["subtotal_centavos"] == 2 * 79990
    assert _estoque(client, "RAM-CORS-D5-32G") == antes - 2


def test_pedido_sem_api_key_retorna_401(client: TestClient) -> None:
    corpo = {"itens": [{"sku": "RAM-CORS-D5-32G", "quantidade": 1}]}
    assert client.post("/pedidos", json=corpo).status_code == 401
    assert client.post("/pedidos", json=corpo, headers={"X-API-Key": "errada"}).status_code == 401


def test_estoque_insuficiente_retorna_409(client: TestClient) -> None:
    resposta = client.post(
        "/pedidos", json={"itens": [{"sku": "RAM-KING-D5-16G", "quantidade": 1}]}, headers=AUTH
    )
    assert resposta.status_code == 409
    assert "disponível 0" in resposta.json()["detail"]


def test_pedido_e_atomico_se_um_item_falha_nada_e_debitado(client: TestClient) -> None:
    antes = _estoque(client, "CPU-AMD-R5-7600")
    resposta = client.post(
        "/pedidos",
        json={
            "itens": [
                {"sku": "CPU-AMD-R5-7600", "quantidade": 1},  # tem estoque
                {"sku": "SSD-SAMS-980-1T", "quantidade": 1},  # sem estoque
            ]
        },
        headers=AUTH,
    )
    assert resposta.status_code == 409
    assert _estoque(client, "CPU-AMD-R5-7600") == antes, "o 1º item não pode ficar debitado"


def test_nao_vende_alem_do_estoque(client: TestClient) -> None:
    disponivel = _estoque(client, "CPU-AMD-R9-7900X")
    item = {"itens": [{"sku": "CPU-AMD-R9-7900X", "quantidade": disponivel}]}
    assert client.post("/pedidos", json=item, headers=AUTH).status_code == 201
    um_a_mais = {"itens": [{"sku": "CPU-AMD-R9-7900X", "quantidade": 1}]}
    assert client.post("/pedidos", json=um_a_mais, headers=AUTH).status_code == 409
    assert _estoque(client, "CPU-AMD-R9-7900X") == 0


@pytest.mark.parametrize(
    "corpo",
    [
        {"itens": []},
        {"itens": [{"sku": "CPU-AMD-R5-7600", "quantidade": 0}]},
        {"itens": [{"sku": "CPU-AMD-R5-7600", "quantidade": 51}]},
        {"itens": [{"sku": "CPU-AMD-R5-7600", "quantidade": 1}] * 2},
        {"itens": [{"sku": "cpu errada", "quantidade": 1}]},
    ],
)
def test_payload_invalido_retorna_422(client: TestClient, corpo: dict[str, object]) -> None:
    assert client.post("/pedidos", json=corpo, headers=AUTH).status_code == 422


def test_sku_inexistente_no_pedido_retorna_404(client: TestClient) -> None:
    corpo = {"itens": [{"sku": "CPU-NAO-EXISTE", "quantidade": 1}]}
    assert client.post("/pedidos", json=corpo, headers=AUTH).status_code == 404


def test_cancelar_devolve_estoque_e_nao_cancela_duas_vezes(client: TestClient) -> None:
    antes = _estoque(client, "GPU-GIGA-RTX4060")
    pedido = client.post(
        "/pedidos", json={"itens": [{"sku": "GPU-GIGA-RTX4060", "quantidade": 3}]}, headers=AUTH
    ).json()

    cancelado = client.patch(f"/pedidos/{pedido['id']}/cancelar", headers=AUTH)
    assert cancelado.json()["status"] == "cancelado"
    assert _estoque(client, "GPU-GIGA-RTX4060") == antes

    de_novo = client.patch(f"/pedidos/{pedido['id']}/cancelar", headers=AUTH)
    assert de_novo.status_code == 409


def test_consultar_pedido(client: TestClient) -> None:
    criado = client.post(
        "/pedidos", json={"itens": [{"sku": "COOL-DEEP-AK400", "quantidade": 1}]}, headers=AUTH
    ).json()
    consultado = client.get(f"/pedidos/{criado['id']}", headers=AUTH).json()
    assert consultado == criado
    assert client.get("/pedidos/9999", headers=AUTH).status_code == 404


def test_consultar_pedido_exige_api_key(client: TestClient) -> None:
    # Ids são sequenciais: sem a chave, bastaria iterar 1..N para ver todos os pedidos.
    criado = client.post(
        "/pedidos", json={"itens": [{"sku": "COOL-DEEP-AK400", "quantidade": 1}]}, headers=AUTH
    ).json()
    assert client.get(f"/pedidos/{criado['id']}").status_code == 401


def test_api_key_com_caractere_nao_ascii_retorna_401_e_nao_500(client: TestClient) -> None:
    corpo = {"itens": [{"sku": "COOL-CM-212", "quantidade": 1}]}
    # O Starlette decodifica headers como latin-1: b"\xe9" vira "é" (não ASCII).
    resposta = client.post("/pedidos", json=corpo, headers={"X-API-Key": b"chave-\xe9"})
    assert resposta.status_code == 401


def test_cancelamento_usa_transicao_atomica(client: TestClient) -> None:
    # Um 2º cancelamento não pode devolver o estoque outra vez (o UPDATE condicional
    # só altera a linha quando o status ainda é "confirmado").
    antes = _estoque(client, "PSU-MSI-A650BN")
    pedido = client.post(
        "/pedidos", json={"itens": [{"sku": "PSU-MSI-A650BN", "quantidade": 2}]}, headers=AUTH
    ).json()
    client.patch(f"/pedidos/{pedido['id']}/cancelar", headers=AUTH)
    client.patch(f"/pedidos/{pedido['id']}/cancelar", headers=AUTH)
    assert _estoque(client, "PSU-MSI-A650BN") == antes, "estoque devolvido uma única vez"


def test_documentacao_openapi_disponivel(client: TestClient) -> None:
    esquema = client.get("/openapi.json").json()
    assert "/pedidos" in esquema["paths"]
    assert esquema["info"]["title"].startswith("HardwareBot")

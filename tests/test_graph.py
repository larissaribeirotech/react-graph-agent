"""Testes do grafo de produtos (Etapa 2).

Unitários: catálogo, montagem do seed e repositório com cliente falso.
Integração (marcados): seed real no Neo4j e consultas de compatibilidade.
"""

from typing import Any

import pytest
from pydantic import ValidationError

from src.graph import queries as q
from src.graph.catalog import Catalogo, carregar_catalogo
from src.graph.repository import ProductGraphRepository
from src.graph.seed import montar_passos, seed_graph


# ----------------------------------------------------------------- dublê do cliente
class FakeClient:
    """Registra as consultas recebidas e devolve respostas pré-programadas."""

    def __init__(self, respostas: dict[str, list[dict[str, Any]]] | None = None) -> None:
        self.respostas = respostas or {}
        self.chamadas: list[tuple[str, dict[str, Any]]] = []

    def read(self, query: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        self.chamadas.append((query, params or {}))
        return self.respostas.get(query, [])


def _catalogo_minimo(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "categorias": ["CPU"],
        "soquetes": ["AM5"],
        "tipos_memoria": ["DDR5"],
        "produtos": [
            {
                "sku": "CPU-A-1",
                "nome": "CPU A",
                "categoria": "CPU",
                "fabricante": "X",
                "soquete": "AM5",
            }
        ],
    }
    base.update(overrides)
    return base


# ----------------------------------------------------------------- catálogo
def test_catalogo_real_e_valido() -> None:
    catalogo = carregar_catalogo()
    assert len(catalogo.produtos) >= 20
    assert len({p.sku for p in catalogo.produtos}) == len(catalogo.produtos)


def test_catalogo_rejeita_sku_duplicado() -> None:
    dados = _catalogo_minimo()
    dados["produtos"] = dados["produtos"] * 2
    with pytest.raises(ValidationError, match="duplicados"):
        Catalogo.model_validate(dados)


def test_catalogo_rejeita_soquete_inexistente() -> None:
    dados = _catalogo_minimo()
    dados["produtos"][0]["soquete"] = "AM9"
    with pytest.raises(ValidationError, match="soquete desconhecido"):
        Catalogo.model_validate(dados)


def test_catalogo_rejeita_sku_fora_do_padrao() -> None:
    dados = _catalogo_minimo()
    dados["produtos"][0]["sku"] = "cpu a 1"
    with pytest.raises(ValidationError):
        Catalogo.model_validate(dados)


# ----------------------------------------------------------------- montagem do seed
def test_seed_usa_apenas_merge_e_parametros() -> None:
    passos = montar_passos(carregar_catalogo())
    for query, params in passos:
        assert "CREATE (" not in query, "seed deve usar MERGE para ser idempotente"
        assert params, "todo passo do seed deve ser parametrizado"


def test_seed_e_deterministico() -> None:
    catalogo = carregar_catalogo()
    assert montar_passos(catalogo) == montar_passos(catalogo)


def test_seed_achata_specs_em_propriedades() -> None:
    passos = dict(montar_passos(carregar_catalogo()))
    rows = passos[q.UPSERT_PRODUTOS]["rows"]
    cpu = next(r for r in rows if r["sku"] == "CPU-AMD-R7-7700X")
    assert cpu["props"]["tdp_w"] == 105
    assert all(not isinstance(v, dict) for v in cpu["props"].values())


# ----------------------------------------------------------------- repositório
def test_compativeis_escolhe_consultas_pela_categoria() -> None:
    client = FakeClient(
        {
            q.PRODUTO_POR_SKU: [
                {
                    "produto": {"sku": "MB-X", "nome": "Placa X"},
                    "categoria": "Placa-mãe",
                    "fabricante": "F",
                    "soquete": "AM5",
                    "tipo_memoria": None,
                    "suporta": ["DDR5"],
                }
            ],
            q.CPUS_PARA_PLACA: [{"sku": "CPU-1", "nome": "CPU 1", "motivo": "AM5"}],
        }
    )
    resultado = ProductGraphRepository(client).compativeis("MB-X")  # type: ignore[arg-type]

    assert set(resultado) == {"CPU", "Memória RAM"}
    assert resultado["CPU"][0].sku == "CPU-1"
    consultas = [c[0] for c in client.chamadas]
    assert q.CPUS_PARA_PLACA in consultas and q.MEMORIAS_PARA_PLACA in consultas


def test_compativeis_de_sku_inexistente_retorna_vazio() -> None:
    repo = ProductGraphRepository(FakeClient())  # type: ignore[arg-type]
    assert repo.compativeis("NAO-EXISTE") == {}


def test_busca_vazia_nao_consulta_o_banco() -> None:
    client = FakeClient()
    assert ProductGraphRepository(client).buscar_produtos("   ") == []  # type: ignore[arg-type]
    assert client.chamadas == []


def test_parametros_sao_passados_separados_da_query() -> None:
    client = FakeClient()
    ProductGraphRepository(client).buscar_produtos("x' OR 1=1 //")  # type: ignore[arg-type]
    query, params = client.chamadas[0]
    assert "OR 1=1" not in query
    assert params["termo"] == "x' OR 1=1 //"


# ----------------------------------------------------------------- integração
@pytest.mark.integration
def test_seed_e_idempotente(neo4j_client: Any) -> None:
    catalogo = carregar_catalogo()
    primeira = seed_graph(neo4j_client, catalogo)
    segunda = seed_graph(neo4j_client, catalogo)
    assert primeira == segunda
    assert primeira["Produto"] == len(catalogo.produtos)


@pytest.mark.integration
def test_compatibilidade_real(neo4j_client: Any) -> None:
    seed_graph(neo4j_client, carregar_catalogo())
    repo = ProductGraphRepository(neo4j_client)

    placa = repo.compativeis("MB-ASUS-B650-TUF")
    assert {p.sku for p in placa["CPU"]} == {
        "CPU-AMD-R5-7600",
        "CPU-AMD-R7-7700X",
        "CPU-AMD-R9-7900X",
    }
    assert all(p.motivo == "DDR5" for p in placa["Memória RAM"])

    # Hyper 212 (150W) não dissipa o 7900X (170W)
    coolers = {p.sku for p in repo.compativeis("CPU-AMD-R9-7900X")["Cooler"]}
    assert "COOL-CM-212" not in coolers and "COOL-NOCT-D15" in coolers

"""Cliente fino sobre o driver oficial do Neo4j.

Centraliza conexão, banco alvo e separação explícita entre leitura e escrita.
"""

from __future__ import annotations

from types import TracebackType
from typing import Any, LiteralString

from neo4j import Driver, GraphDatabase, ManagedTransaction, RoutingControl

from src.config import Settings

Registro = dict[str, Any]


class Neo4jClient:
    """Encapsula o Driver do Neo4j. Use como context manager ou chame close()."""

    def __init__(self, driver: Driver, database: str = "neo4j") -> None:
        self._driver = driver
        self._database = database

    @classmethod
    def from_settings(cls, settings: Settings) -> Neo4jClient:
        driver = GraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password.get_secret_value()),
        )
        return cls(driver, database=settings.neo4j_database)

    def verify(self) -> None:
        """Falha cedo se o banco estiver inacessível ou a senha errada."""
        self._driver.verify_connectivity()

    def read(self, query: LiteralString, params: dict[str, Any] | None = None) -> list[Registro]:
        """Executa uma consulta em transação de LEITURA (não consegue escrever)."""
        result = self._driver.execute_query(
            query,
            parameters_=params or {},
            database_=self._database,
            routing_=RoutingControl.READ,
        )
        return [record.data() for record in result.records]

    def write(self, query: LiteralString, params: dict[str, Any] | None = None) -> list[Registro]:
        """Executa uma consulta em transação de ESCRITA (seed, ingestão, schema)."""
        result = self._driver.execute_query(
            query,
            parameters_=params or {},
            database_=self._database,
            routing_=RoutingControl.WRITE,
        )
        return [record.data() for record in result.records]

    def write_transaction(self, passos: list[tuple[LiteralString, dict[str, Any]]]) -> None:
        """Executa vários comandos de escrita numa ÚNICA transação: ou todos, ou nenhum.

        O driver repete a função automaticamente em erros transitórios (ex.: deadlock).
        """

        def _trabalho(tx: ManagedTransaction) -> None:
            for query, params in passos:
                tx.run(query, params).consume()

        with self._driver.session(database=self._database) as session:
            session.execute_write(_trabalho)

    def close(self) -> None:
        self._driver.close()

    def __enter__(self) -> Neo4jClient:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

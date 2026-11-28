"""Engine, sessão e base declarativa do SQLAlchemy."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import StaticPool

_MEMORIA = {"sqlite://", "sqlite:///:memory:"}


class Base(DeclarativeBase):
    """Base de todas as tabelas."""


def criar_engine(url: str) -> Engine:
    """Cria a engine. Para SQLite, ajusta threads, chaves estrangeiras e banco em memória."""
    if not url.startswith("sqlite"):
        return create_engine(url)

    kwargs: dict[str, Any] = {"connect_args": {"check_same_thread": False}}
    if url in _MEMORIA:
        # Banco em memória vive dentro de UMA conexão: StaticPool reaproveita sempre a mesma.
        kwargs["poolclass"] = StaticPool
    else:
        Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)

    engine = create_engine(url, **kwargs)

    @event.listens_for(engine, "connect")
    def _ativar_chaves_estrangeiras(conexao: Any, _registro: Any) -> None:
        # O SQLite só valida FOREIGN KEY quando isso é ligado em cada conexão.
        conexao.execute("PRAGMA foreign_keys=ON")

    return engine

"""Application factory da API.

Execução:
    uvicorn api.main:create_app --factory --reload
Documentação interativa: http://localhost:8000/docs
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy import Engine
from sqlalchemy.orm import sessionmaker

from api import services
from api.database import Base, criar_engine
from api.routes import router
from api.seed import popular_se_vazio
from src.config import Settings, get_settings

# Exceção de domínio -> código HTTP. Um lugar só para essa tradução.
_STATUS_POR_ERRO: dict[type[services.ErroDeNegocio], int] = {
    services.ProdutoNaoEncontrado: status.HTTP_404_NOT_FOUND,
    services.PedidoNaoEncontrado: status.HTTP_404_NOT_FOUND,
    services.EstoqueInsuficiente: status.HTTP_409_CONFLICT,
    services.TransicaoInvalida: status.HTTP_409_CONFLICT,
}


def create_app(
    settings: Settings | None = None,
    engine: Engine | None = None,
    popular: bool = True,
) -> FastAPI:
    """Cria a aplicação. Receber settings/engine por parâmetro permite testes isolados."""
    s = settings or get_settings()
    engine = engine or criar_engine(s.api_database_url)
    fabrica = sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        Base.metadata.create_all(engine)
        if popular:
            with fabrica() as session:
                popular_se_vazio(session)
        yield
        engine.dispose()

    app = FastAPI(
        title="HardwareBot · API de negócio",
        version="1.0.0",
        description=(
            "Produtos, estoque e pedidos da loja. Rotas de escrita exigem o header `X-API-Key`."
        ),
        lifespan=lifespan,
    )
    app.state.settings = s
    app.state.session_factory = fabrica

    @app.exception_handler(services.ErroDeNegocio)
    async def _erro_de_negocio(_: Request, exc: services.ErroDeNegocio) -> JSONResponse:
        codigo = _STATUS_POR_ERRO.get(type(exc), status.HTTP_400_BAD_REQUEST)
        return JSONResponse(status_code=codigo, content={"detail": str(exc)})

    app.include_router(router)
    return app

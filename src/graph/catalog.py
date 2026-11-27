"""Modelo e validação do catálogo de produtos (fonte única da verdade para os SKUs)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, model_validator

CATALOGO_PADRAO = Path("data/catalogo.json")


class Produto(BaseModel):
    sku: str = Field(pattern=r"^[A-Z0-9]+(-[A-Z0-9]+)+$")
    nome: str
    categoria: str
    fabricante: str
    aliases: list[str] = Field(default_factory=list)
    soquete: str | None = None  # CPUs e placas-mãe
    memoria_suportada: str | None = None  # placas-mãe
    tipo_memoria: str | None = None  # memórias
    soquetes_suportados: list[str] = Field(default_factory=list)  # coolers
    specs: dict[str, Any] = Field(default_factory=dict)


class Catalogo(BaseModel):
    categorias: list[str]
    soquetes: list[str]
    tipos_memoria: list[str]
    produtos: list[Produto]

    @model_validator(mode="after")
    def _validar_integridade(self) -> Catalogo:
        """Integridade referencial: todo produto aponta para entidades que existem."""
        skus = [p.sku for p in self.produtos]
        duplicados = {s for s in skus if skus.count(s) > 1}
        if duplicados:
            raise ValueError(f"SKUs duplicados: {sorted(duplicados)}")

        erros: list[str] = []
        for p in self.produtos:
            if p.categoria not in self.categorias:
                erros.append(f"{p.sku}: categoria desconhecida '{p.categoria}'")
            for soq in [p.soquete, *p.soquetes_suportados]:
                if soq is not None and soq not in self.soquetes:
                    erros.append(f"{p.sku}: soquete desconhecido '{soq}'")
            for mem in (p.memoria_suportada, p.tipo_memoria):
                if mem is not None and mem not in self.tipos_memoria:
                    erros.append(f"{p.sku}: tipo de memória desconhecido '{mem}'")
        if erros:
            raise ValueError("; ".join(erros))
        return self

    @property
    def fabricantes(self) -> list[str]:
        return sorted({p.fabricante for p in self.produtos})


def carregar_catalogo(caminho: Path = CATALOGO_PADRAO) -> Catalogo:
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    dados.pop("_comentario", None)
    return Catalogo.model_validate(dados)

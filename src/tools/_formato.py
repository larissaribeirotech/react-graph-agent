"""Utilidades de formatação das saídas das tools (o que o LLM lê como Observation)."""

from __future__ import annotations

import json
from typing import Any


def para_json(dados: Any) -> str:
    """JSON compacto e legível (acentos preservados): menos tokens no contexto do LLM."""
    return json.dumps(dados, ensure_ascii=False, separators=(",", ":"), default=str)


def normalizar_sku(sku: str) -> str:
    """O LLM às vezes manda 'cpu-amd-r7-7700x ' — normalizamos antes de consultar."""
    return sku.strip().upper()

"""Liga trechos de texto aos produtos do grafo (Chunk -[:MENCIONA]-> Produto).

Abordagem determinística: procura SKU, nome ou alias de cada produto no texto.
"""

from __future__ import annotations

import re


class DetectorDeProdutos:
    """Encontra menções a produtos num texto a partir de um mapa {termo -> sku}."""

    def __init__(self, mapa_termos: dict[str, str]) -> None:
        self._padroes: list[tuple[re.Pattern[str], str]] = []
        # Termos mais longos primeiro: só afeta a ordem de avaliação, não o resultado.
        for termo in sorted(mapa_termos, key=len, reverse=True):
            termo_limpo = termo.strip()
            if len(termo_limpo) < 3:  # termos curtos demais geram falsos positivos
                continue
            # (?<!\w) e (?!\w): o termo precisa estar "isolado".
            # Assim 'RX 7600' não casa dentro de 'RX 76000', e '7700X' não casa em 'A7700X'.
            padrao = re.compile(rf"(?<!\w){re.escape(termo_limpo)}(?!\w)", re.IGNORECASE)
            self._padroes.append((padrao, mapa_termos[termo]))

    def detectar(self, texto: str) -> list[str]:
        """SKUs mencionados, sem repetição, em ordem alfabética (determinístico)."""
        return sorted({sku for padrao, sku in self._padroes if padrao.search(texto)})

"""Scoring modules for proposal analysis."""

from src.scoring.calculator import (
    CalculadoraPontuacao,
    DetalhamentoPontuacao,
    DetalheAlinhamento,
    DetalheProjetoSimilar,
    DetalheConformidadeEstrutural,
    DetalheInovacao
)

__all__ = [
    "CalculadoraPontuacao",
    "DetalhamentoPontuacao",
    "DetalheAlinhamento",
    "DetalheProjetoSimilar",
    "DetalheConformidadeEstrutural",
    "DetalheInovacao"
]

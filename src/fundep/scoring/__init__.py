"""Scoring modules for proposal analysis."""

from src.scoring.calculator import (
    CalculadoraPontuacao,
    DetalhamentoPontuacao,
    DetalheAlinhamento,
    DetalheCriterio,
    DetalheProjetoSimilar,
    DetalheConformidadeEstrutural,
    DetalheInovacao
)

__all__ = [
    "CalculadoraPontuacao",
    "DetalhamentoPontuacao",
    "DetalheAlinhamento",
    "DetalheCriterio",
    "DetalheProjetoSimilar",
    "DetalheConformidadeEstrutural",
    "DetalheInovacao"
]

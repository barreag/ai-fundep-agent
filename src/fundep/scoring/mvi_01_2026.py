"""Fundep's MVI 01/2026 call, scoped to the second-stage complete proposal."""

from pathlib import Path

CALL_ID = "fundep-mvi-01-2026-etapa-2"
CALL_URL = "https://mover.fundep.ufmg.br/linha6/chamada-pdi-01-2026/"
RULES_PATH = Path(__file__).with_name("mvi_01_2026_etapa_2.json")


def chamada_mvi() -> dict:
    """Return a proposal-scoring record independent of the MOVER news database."""
    return {
        "id": CALL_ID,
        "titulo": "Fundep PD&I 01/2026 · Mobilidade Veicular Inteligente · 2ª etapa",
        "linha_programa": "Linha VI – Conectividade Veicular",
        "url": CALL_URL,
        "descricao": (
            "Projetos colaborativos de mobilidade veicular inteligente em cidades inteligentes. "
            "A 2ª etapa recebe propostas completas dos proponentes classificados na 1ª etapa."
        ),
        "areas_tematicas_lista": [
            "Conectividade para o meio ambiente e a descarbonização",
            "Comunicação do veículo com usuários e infraestrutura",
            "Privacidade e proteção de dados veiculares",
            "Serviços veiculares, diagnóstico e manutenção preditiva",
        ],
        "valor_por_projeto": "R$ 4.000.000,00 a R$ 5.000.000,00",
        "prazo_submissao": "2027-02-26T17:00:00",
    }

"""Integration coverage for the official MVI 01/2026 stage-two checklist."""

from hashlib import sha256
import json

import pytest

from src.fundep.agents import graph
from src.scoring.eligibility import RevisaoElegibilidade, avaliar_elegibilidade
from src.scoring.mvi_01_2026 import CALL_ID, RULES_PATH, chamada_mvi


@pytest.mark.parametrize(
    "amount, expected_budget, expected_outcome",
    [
        ("R$ 3.999.999,99", "nao_atendido", "inelegivel"),
        ("R$ 4.000.000,00", "atendido", "revisao_humana"),
        ("R$ 5.000.000,00", "atendido", "revisao_humana"),
        ("R$ 5.000.000,01", "nao_atendido", "inelegivel"),
        ("R$ 4,5 milhões", "desconhecido", "revisao_humana"),
    ],
)
def test_official_funding_range(amount, expected_budget, expected_outcome):
    proposal = f"Valor solicitado à Fundep: {amount}"
    result = avaliar_elegibilidade(proposal, chamada_mvi(), RULES_PATH)
    assert result.status == expected_outcome
    criteria = {item.id: item for item in result.criterios}
    assert criteria["aporte_fundep"].status == expected_budget
    assert "Edital" in criteria["aporte_fundep"].fonte_edital
    assert criteria["classificacao_etapa_1"].status == "desconhecido"
    assert criteria["submissao_etapa_2"].status == "desconhecido"
    assert criteria["anuencias_empresas"].status == "desconhecido"
    assert all(item.trecho_edital and item.fonte_edital for item in criteria.values())


def test_failed_stage_one_gate_blocks_an_in_range_proposal():
    proposal = "Valor solicitado à Fundep: R$ 4.500.000,00"
    assessment = avaliar_elegibilidade(proposal, chamada_mvi(), RULES_PATH)
    review = RevisaoElegibilidade.model_validate({
        "referencia": assessment.referencia,
        "revisor": "Revisor de teste",
        "criterios": {
            "classificacao_etapa_1": {
                "status": "nao_atendido",
                "fonte": "Resultado final da 1ª etapa",
                "evidencia": "Caso sintético. O código da proposta está ausente da lista.",
            },
        },
    })
    result = avaliar_elegibilidade(proposal, chamada_mvi(), RULES_PATH, review)
    assert result.status == "inelegivel"


def test_legacy_checklist_review_reference_is_preserved(tmp_path):
    rule = {
        "id": "budget",
        "descricao": "Budget",
        "fonte": "Demo rules",
        "trecho_edital": "Fixed ceiling",
        "limite_centavos": 500,
    }
    path = tmp_path / "rules.json"
    path.write_text(json.dumps({"legacy": [rule]}), encoding="utf-8")
    proposal = "Valor solicitado: R$ 5,00"
    old_reference = sha256(json.dumps(["legacy", proposal, [rule]], sort_keys=True).encode()).hexdigest()
    result = avaliar_elegibilidade(proposal, {"id": "legacy"}, path)
    assert result.referencia == old_reference


async def test_pipeline_loads_published_checklist_without_sync(monkeypatch):
    import src.scoring.calculator as scoring
    import src.storage.kb_indexer as kb
    from src.config.settings import Settings

    monkeypatch.setattr(scoring, "get_settings", lambda: Settings(fundep_eligibility_rules=None))

    async def unexpected_sync():
        pytest.fail("The bundled call should resolve without a MOVER sync")

    def unavailable_index():
        raise RuntimeError("No embeddings in this test")

    monkeypatch.setattr(graph, "_load_chamadas_from_sync", unexpected_sync)
    monkeypatch.setattr(kb, "KnowledgeBaseIndexer", unavailable_index)

    result = await graph.run_analysis_pipeline(
        "Valor solicitado à Fundep: R$ 5.500.000,00", chamada_id=CALL_ID, formatos=[]
    )
    assert result["chamada_selecionada"]["id"] == CALL_ID
    assert result["pontuacao_atual"] is None
    assert result["elegibilidade"]["status"] == "inelegivel"
    assert not result["aprovado"]

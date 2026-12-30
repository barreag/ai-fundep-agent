"""Regression coverage for the proposal calculator and its production graph."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.fundep.agents import graph
from src.scoring.calculator import CalculadoraPontuacao
from src.scoring.eligibility import RevisaoElegibilidade, avaliar_elegibilidade

CALL = {"id": "demo-1", "titulo": "Synthetic call", "url": "https://example.org/call"}
PROPOSAL = "A universidade e a indústria têm experiência em pesquisa e inovação."
BUDGET = "Valor solicitado: R$ 10.000,00"


@pytest.fixture
def rules(tmp_path):
    path = tmp_path / "eligibility.json"
    path.write_text(json.dumps({
        CALL["id"]: [
            {
                "id": "orcamento",
                "descricao": "Teto do valor solicitado",
                "fonte": "Edital de teste, seção 1",
                "trecho_edital": "O limite é R$ 10.000,00.",
                "limite_centavos": 1_000_000,
            },
            {
                "id": "anexo",
                "descricao": "Documento obrigatório",
                "fonte": "Edital de teste, seção 2",
                "trecho_edital": "Anexar carta de parceria assinada.",
            },
        ],
    }), encoding="utf-8")
    return path


def review_for(proposal, rules, *, status="atendido"):
    assessment = avaliar_elegibilidade(proposal, CALL, rules)
    return RevisaoElegibilidade.model_validate({
        "referencia": assessment.referencia,
        "revisor": "Reviewer A",
        "criterios": {
            "anexo": {
                "status": status,
                "fonte": "Pacote de submissão, Anexo 1",
                "evidencia": "Carta de parceria assinada." if status == "atendido"
                else "O anexo apresenta uma carta sem assinatura.",
            },
        },
    })


@pytest.mark.parametrize("proposal", [
    "Orçamento detalhado: R$ 1,00\nValor global: R$ 11.000,00",
    "Valor solicitado: R$ 1.000,00\nValor solicitado: R$ 11.000,00",
    "Valor solicitado: R$ 1 milhão",
    "Valor solicitado: R$ 0,00",
    "A empresa menciona ICT, pesquisa, indústria e orçamento.",
])
def test_ambiguous_or_missing_budget_requires_review(rules, proposal):
    result = avaliar_elegibilidade(proposal, CALL, rules)
    assert result.status == "revisao_humana"
    assert all(criterion.status == "desconhecido" for criterion in result.criterios)


@pytest.mark.parametrize("content", [None, "{}", '{"demo-1": []}', "{broken", '{"demo-1": [{}]}'])
def test_missing_or_invalid_official_checklist_fails_closed(tmp_path, content):
    path = tmp_path / "rules.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    result = avaliar_elegibilidade(PROPOSAL, CALL, path)
    assert result.status == "revisao_humana"
    assert result.referencia is None
    assert result.criterios[0].id == "checklist_edital"
    assert result.criterios[0].evidencia


def test_budget_compares_cents_and_records_source_evidence(rules):
    proposal = f"{PROPOSAL}\n{BUDGET}"
    result = avaliar_elegibilidade(proposal, CALL, rules)
    criterion = result.criterios[0]
    assert criterion.status == "atendido"
    assert BUDGET in criterion.evidencia
    assert "seção 1" in criterion.fonte_edital
    assert criterion.trecho_edital
    assert result.status == "revisao_humana"

    result = avaliar_elegibilidade(proposal.replace("000,00", "000,01"), CALL, rules)
    assert result.status == "inelegivel"
    assert [c.status for c in result.criterios] == ["nao_atendido", "desconhecido"]


def test_human_findings_are_bound_to_proposal_call_and_rules(rules):
    proposal = f"{PROPOSAL}\n{BUDGET}"
    review = review_for(proposal, rules)
    result = avaliar_elegibilidade(proposal, CALL, rules, review)
    assert result.status == "elegivel"
    windows_proposal = proposal.replace("\n", "\r\n")
    assert avaliar_elegibilidade(windows_proposal, CALL, rules, review).status == "elegivel"
    assert result.criterios[1].evidencia == "Carta de parceria assinada."
    assert "Reviewer A" in result.criterios[1].fonte_evidencia
    assert avaliar_elegibilidade(proposal + "\nEdição", CALL, rules, review).status == "revisao_humana"

    data = json.loads(rules.read_text(encoding="utf-8"))
    data["different-call"] = data[CALL["id"]]
    rules.write_text(json.dumps(data), encoding="utf-8")
    alternate = {**CALL, "id": "different-call"}
    assert avaliar_elegibilidade(proposal, alternate, rules, review).status == "revisao_humana"

    data[CALL["id"]][1]["trecho_edital"] = "Anexar carta original assinada."
    rules.write_text(json.dumps(data), encoding="utf-8")
    assert avaliar_elegibilidade(proposal, CALL, rules, review).status == "revisao_humana"


def test_human_pass_cannot_override_over_budget(rules):
    proposal = "Valor solicitado: R$ 12.000,00"
    review = review_for(proposal, rules)
    review.criterios["orcamento"] = review.criterios["anexo"]
    result = avaliar_elegibilidade(proposal, CALL, rules, review)
    assert result.status == "inelegivel"
    assert "R$ 12.000,00" in result.criterios[0].evidencia


@pytest.fixture
def scoring_harness(monkeypatch, rules):
    import src.scoring.calculator as calculator
    import src.storage.kb_indexer as kb

    original_settings = calculator.get_settings()
    monkeypatch.setattr(
        calculator, "get_settings",
        lambda: original_settings.model_copy(update={"fundep_eligibility_rules": rules}),
    )

    class EmptyIndex:
        async def initialize(self):
            pass

        async def search(self, text, top_k):
            return []

    async def load_calls():
        return [CALL]

    monkeypatch.setattr(kb, "KnowledgeBaseIndexer", EmptyIndex)
    monkeypatch.setattr(graph, "_load_chamadas_from_sync", load_calls)
    monkeypatch.setattr(CalculadoraPontuacao, "calcular_alinhamento_chamada", lambda *args: (35, 1, 1, []))
    monkeypatch.setattr(CalculadoraPontuacao, "calcular_conformidade_estrutural", lambda *args: (15, []))


@pytest.mark.parametrize(
    "budget,review_status,outcome,approved",
    [
        (BUDGET, "atendido", "elegivel", True),
        (BUDGET, "nao_atendido", "inelegivel", False),
        (BUDGET, None, "revisao_humana", False),
        ("Valor solicitado: R$ 12.000,00", "atendido", "inelegivel", False),
    ],
)
async def test_high_quality_never_bypasses_eligibility(
    scoring_harness, rules, budget, review_status, outcome, approved
):
    proposal = f"{PROPOSAL}\n{budget}"
    review = review_for(proposal, rules, status=review_status) if review_status else None
    result = await graph.run_analysis_pipeline(
        proposal, chamada_id=CALL["id"], formatos=[], revisao_elegibilidade=review
    )
    assert result["pontuacao_atual"] == 100.0
    assert result["atingiu_limiar_qualidade"] is True
    assert result["elegibilidade"]["status"] == outcome
    assert result["aprovado"] is approved
    assert result["iteracao_atual"] == 0
    assert not result["erros"]


async def test_wrong_call_id_cannot_reuse_another_calls_checklist(scoring_harness, rules):
    proposal = f"{PROPOSAL}\n{BUDGET}"
    result = await graph.run_analysis_pipeline(
        proposal, chamada_id="wrong-id", formatos=[],
        revisao_elegibilidade=review_for(proposal, rules),
    )
    assert result["chamada_selecionada"] is None
    assert result["elegibilidade"]["status"] == "revisao_humana"
    assert not result["aprovado"]


async def test_rewrite_requires_a_new_review_and_preserves_score_history(
    scoring_harness, monkeypatch, rules
):
    proposal = f"{PROPOSAL}\n{BUDGET}"

    def structure(_calculator, text, _projects):
        return (0 if text == proposal else 15), []

    async def rewrite(state):
        return {
            "fase": "analisar",
            "proposta_atual": proposal + "\nNovo texto.",
            "iteracao_atual": state["iteracao_atual"] + 1,
        }

    monkeypatch.setattr(CalculadoraPontuacao, "calcular_conformidade_estrutural", structure)
    monkeypatch.setattr(graph, "node_reescrever_proposta", rewrite)
    result = await graph.run_analysis_pipeline(
        proposal, chamada_id=CALL["id"], limiar=85, formatos=[],
        revisao_elegibilidade=review_for(proposal, rules),
    )
    assert result["iteracao_atual"] == 1
    assert result["pontuacao_atual"] == 100
    assert result["elegibilidade"]["status"] == "revisao_humana"
    assert not result["aprovado"]
    assert [entry["pontuacao"] for entry in result["historico_pontuacoes"]] == [80, 100]


async def test_report_exports_gate_evidence_at_high_quality(scoring_harness, monkeypatch, tmp_path):
    from docx import Document
    from src.reports import gerador

    monkeypatch.setattr(gerador, "get_settings", lambda: SimpleNamespace(base_dir=tmp_path))
    result = await graph.run_analysis_pipeline(
        f"{PROPOSAL}\n{BUDGET}", chamada_id=CALL["id"], formatos=["docx", "pdf"]
    )
    assert result["pontuacao_atual"] == 100
    evidence = "\n".join(p.text for p in Document(result["arquivo_docx"]).paragraphs)
    assert "Revisão humana necessária" in evidence
    assert "carta de parceria assinada" in evidence
    assert BUDGET in evidence
    assert "100.00/100" in evidence
    assert Path(result["arquivo_pdf"]).read_bytes().startswith(b"%PDF")


async def test_cli_can_submit_a_review_for_the_selected_file(
    scoring_harness, rules, monkeypatch, tmp_path, capsys
):
    from cli import create_parser, run_fundep
    from src.reports import gerador

    monkeypatch.setattr(gerador, "get_settings", lambda: SimpleNamespace(base_dir=tmp_path))
    text = f"{PROPOSAL}\n{BUDGET}"
    proposal = tmp_path / "proposal.txt"
    proposal.write_text(text, encoding="utf-8")
    review = tmp_path / "review.json"
    review.write_text(review_for(text, rules).model_dump_json(), encoding="utf-8")

    args = create_parser().parse_args([
        "fundep", "--score", str(proposal), "--call-id", CALL["id"],
        "--eligibility-review", str(review),
    ])
    assert await run_fundep(args) == 0
    output = capsys.readouterr().out
    assert "Eligible" in output
    assert "Reviewer A" in output
    assert "100.00/100" in output


async def test_quality_provider_error_keeps_eligibility_evidence(
    scoring_harness, rules, monkeypatch
):
    import src.storage.kb_indexer as kb

    def unavailable_index():
        raise RuntimeError("Quality provider unavailable")

    monkeypatch.setattr(kb, "KnowledgeBaseIndexer", unavailable_index)
    result = await graph.run_analysis_pipeline(
        f"{PROPOSAL}\n{BUDGET}", chamada_id=CALL["id"], formatos=[]
    )
    assert result["pontuacao_atual"] is None
    assert result["elegibilidade"]["status"] == "revisao_humana"
    assert result["elegibilidade"]["criterios"][0]["status"] == "atendido"
    assert result["erros"]
    assert not result["aprovado"]

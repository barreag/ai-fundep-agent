"""Tests for the improved news filtering pipeline.

Tests the relevance gate, date filtering, past-reference detection,
and title-similarity deduplication.
"""

import sys
from pathlib import Path

# Ensure src is importable without pydantic_settings (which may not be installed)
# We test the standalone utility functions directly.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


# ---------------------------------------------------------------------------
# Import standalone helpers (no heavy deps needed)
# ---------------------------------------------------------------------------
from src.mover.tools.news_search import (
    _jaccard_similarity,
    _tokenize_title,
    extract_deadline_from_text,
)


# ── Jaccard Similarity ────────────────────────────────────────────────────

def test_jaccard_identical():
    t1 = _tokenize_title("Fundep MOVER chamada pública 2026")
    t2 = _tokenize_title("Chamada pública Fundep MOVER 2026")
    assert _jaccard_similarity(t1, t2) == 1.0


def test_jaccard_completely_different():
    t1 = _tokenize_title("Fundep MOVER mobilidade verde")
    t2 = _tokenize_title("FUVEST aprovados vestibular lista")
    assert _jaccard_similarity(t1, t2) < 0.1


def test_jaccard_partial_overlap():
    t1 = _tokenize_title("Fundep MOVER chamada pública edital 2026")
    t2 = _tokenize_title("Fundep MOVER novo edital aberto 2026")
    sim = _jaccard_similarity(t1, t2)
    # Should be moderate overlap but not a full match
    assert 0.2 < sim < 0.8


def test_jaccard_empty():
    assert _jaccard_similarity(set(), {"a", "b"}) == 0.0
    assert _jaccard_similarity({"a"}, set()) == 0.0
    assert _jaccard_similarity(set(), set()) == 0.0


# ── Tokenization ─────────────────────────────────────────────────────────

def test_tokenize_removes_stopwords():
    tokens = _tokenize_title("Chamada de projetos da Fundep para MOVER")
    assert "de" not in tokens
    assert "da" not in tokens
    assert "para" not in tokens
    assert "fundep" in tokens
    assert "mover" in tokens
    assert "chamada" in tokens
    assert "projetos" in tokens


def test_tokenize_lowercase():
    tokens = _tokenize_title("FUNDEP MOVER CHAMADA")
    assert "fundep" in tokens
    assert "mover" in tokens


def test_tokenize_removes_punctuation():
    tokens = _tokenize_title("Fundep: chamada pública (2026)!")
    assert "fundep" in tokens
    assert "chamada" in tokens
    assert "2026" in tokens
    assert ":" not in "".join(tokens)


# ── Relevance Keywords (class-level, test without instantiation) ──────────

def test_relevance_keywords_gate():
    """Test the relevance keyword matching logic (replicating _is_relevant)."""
    from src.mover.tools.news_search import NewsSearcher

    RELEVANCE = NewsSearcher.RELEVANCE_KEYWORDS
    NEGATIVE = NewsSearcher.NEGATIVE_KEYWORDS

    def is_relevant(title: str, snippet: str = "") -> bool:
        text = f"{title} {snippet}".lower()
        has_neg = any(kw in text for kw in NEGATIVE)
        has_rel = any(kw in text for kw in RELEVANCE)
        if has_neg and not has_rel:
            return False
        return has_rel

    # Should pass
    assert is_relevant("Fundep MOVER chamada pública 2026")
    assert is_relevant("BNDES aprova financiamento mobilidade verde")
    assert is_relevant("Novo edital EMBRAPII para eletrificação")
    assert is_relevant("Fundep e FUVEST parceria")  # has both negative and relevant

    # Should fail
    assert not is_relevant("FUVEST 2026 segunda chamada lista de aprovados")
    assert not is_relevant("Inscrições FIES 2026 terminam sexta")
    assert not is_relevant("ENEM 2026 notas disponíveis")
    assert not is_relevant("SISU resultado primeira chamada")
    assert not is_relevant("Vestibular UNICAMP 2026")
    assert not is_relevant("ProUni resultado 2026")


# ── Past Reference Signals ────────────────────────────────────────────────

def test_past_reference_signals():
    """Test past-reference signal detection (replicating _has_past_reference_signal)."""
    from src.mover.tools.news_search import NewsSearcher

    SIGNALS = NewsSearcher.PAST_REFERENCE_SIGNALS

    def has_past_ref(title: str, snippet: str = "") -> bool:
        text = f"{title} {snippet}".lower()
        return any(sig in text for sig in SIGNALS)

    # Should detect past references
    assert has_past_ref("Resultado da chamada 01/2025 publicado")
    assert has_past_ref("Lista de aprovados no edital MOVER")
    assert has_past_ref("Chamada encerrada - prazo expirado")
    assert has_past_ref("", "O edital foi concluído em dezembro")

    # Should NOT detect past references
    assert not has_past_ref("Nova chamada pública MOVER 2026")
    assert not has_past_ref("Inscrições abertas edital Fundep")
    assert not has_past_ref("Prazo até 28/02/2026")


# ── filter_by_sent_titles ────────────────────────────────────────────────

def test_filter_by_sent_titles():
    """Test title-similarity dedup against previously sent titles."""
    from src.mover.tools.news_search import filter_by_sent_titles

    sent_titles = [
        "Fundep MOVER chamada pública 2026",
        "BNDES aprova financiamento mobilidade verde",
    ]

    news_items = [
        # Near-duplicate of sent title — should be filtered
        {"title": "Chamada pública Fundep MOVER 2026", "url": "https://new-url.com"},
        # Genuinely new — should pass
        {"title": "EMBRAPII lança edital para eletrificação veicular", "url": "https://embrapii.com"},
        # Partial overlap but different topic — should pass
        {"title": "Fundep anuncia resultado da chamada 01/2025", "url": "https://fundep.com/result"},
    ]

    filtered = filter_by_sent_titles(news_items, sent_titles, threshold=0.7)
    titles = [item["title"] for item in filtered]

    # The near-duplicate should be gone
    assert "Chamada pública Fundep MOVER 2026" not in titles
    # The genuinely new one should remain
    assert "EMBRAPII lança edital para eletrificação veicular" in titles
    # The partial overlap should also remain (different topic)
    assert "Fundep anuncia resultado da chamada 01/2025" in titles


def test_filter_by_sent_titles_empty_sent():
    """When no titles have been sent, nothing should be filtered."""
    from src.mover.tools.news_search import filter_by_sent_titles

    news_items = [
        {"title": "Fundep MOVER chamada 2026", "url": "https://a.com"},
        {"title": "BNDES mobilidade verde", "url": "https://b.com"},
    ]
    filtered = filter_by_sent_titles(news_items, [], threshold=0.7)
    assert len(filtered) == len(news_items)


# ── Past-Topics Relevance Filter ─────────────────────────────────────────

def test_topic_relevance_filter_keeps_mover():
    """_is_topic_relevant keeps MOVER/Fundep topics."""
    from src.mover.agents.nodes import _is_topic_relevant
    assert _is_topic_relevant("- [2026-02-17] Fundep abre Chamada Pública para projetos (https://mover.fundep.ufmg.br)")
    assert _is_topic_relevant("- [2026-02-13] Linha IV: Conheça as propostas classificadas (https://mover.fundep.ufmg.br)")
    assert _is_topic_relevant("- [2026-02-12] Edital de nucleação Mover Fundep (https://example.com)")


def test_topic_relevance_filter_drops_noise():
    """_is_topic_relevant drops irrelevant topics."""
    from src.mover.agents.nodes import _is_topic_relevant
    assert not _is_topic_relevant("- [2026-02-13] Consórcio do Complexo Nascentes do Pantanal abre Processo Seletivo 2026 (https://example.com)")
    assert not _is_topic_relevant("- [2026-02-12] Inscrições para o Fies 2026 terminam nesta sexta (https://example.com)")
    assert not _is_topic_relevant("- [2026-02-12] IFSertãoPE campus Santa Maria da Boa Vista inscreve para 31 vagas (https://example.com)")
    assert not _is_topic_relevant("- [2026-02-16] Seduc lança edital para estágio com bolsas para jovens (https://example.com)")


# ── Deadline Extraction ──────────────────────────────────────────────────

def test_extract_deadline_dd_mm_yyyy():
    """Extracts DD/MM/YYYY deadline near a keyword."""
    text = "O prazo de submissão é 28/01/2026 às 17h"
    assert extract_deadline_from_text(text) == "28/01/2026"


def test_extract_deadline_portuguese_date():
    """Extracts Portuguese date near a keyword."""
    text = "Inscrições até 15 de março de 2026"
    assert extract_deadline_from_text(text) == "15/03/2026"


def test_extract_deadline_prazo_keyword():
    """Extracts deadline when 'prazo' keyword is present."""
    text = "Chamada pública com prazo final em 30/01/2026 para envio de propostas"
    assert extract_deadline_from_text(text) == "30/01/2026"


def test_extract_deadline_no_keyword():
    """Returns None when no deadline keyword is found near dates."""
    text = "Publicado em 10/02/2026 no portal da Fundep"
    # 'Publicado' is not a deadline keyword, so should return None
    assert extract_deadline_from_text(text) is None


def test_extract_deadline_empty():
    """Returns None for empty text."""
    assert extract_deadline_from_text("") is None
    assert extract_deadline_from_text(None) is None


def test_newsitem_deadline_field():
    """NewsItem.to_dict() includes deadline field."""
    from src.mover.tools.news_search import NewsItem
    item = NewsItem(
        title="Test", url="https://example.com", snippet="...",
        source="ddg", deadline="28/01/2026"
    )
    d = item.to_dict()
    assert d["deadline"] == "28/01/2026"


def test_newsitem_deadline_default_none():
    """NewsItem.to_dict() has deadline=None by default."""
    from src.mover.tools.news_search import NewsItem
    item = NewsItem(title="Test", url="https://example.com", snippet="...", source="ddg")
    d = item.to_dict()
    assert d["deadline"] is None


# ── Run with pytest or standalone ─────────────────────────────────────────

if __name__ == "__main__":
    test_funcs = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    passed = failed = 0
    for fn in test_funcs:
        try:
            fn()
            print(f"  ✅ {fn.__name__}")
            passed += 1
        except Exception as e:
            print(f"  ❌ {fn.__name__}: {e}")
            failed += 1
    print(f"\n{'='*40}")
    print(f"Results: {passed} passed, {failed} failed")
    if failed:
        sys.exit(1)

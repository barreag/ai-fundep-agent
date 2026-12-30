"""State definitions for LangGraph workflows."""

from typing import Annotated, Optional
from datetime import datetime
from src.scoring.eligibility import RevisaoElegibilidade

from typing_extensions import TypedDict
from langgraph.graph import add_messages


def merge_lists(left: list, right: list) -> list:
    """Reducer to merge lists."""
    return left + right


def replace_value(left, right):
    """Reducer to replace value with new one."""
    return right


class IngestionState(TypedDict, total=False):
    """State for knowledge base ingestion pipeline.
    
    Pipeline: search_historical → scrape_pages → extract_projects → embed_and_store
    """
    
    # Current phase
    phase: str
    
    # Search results
    search_results: Annotated[list[dict], merge_lists]
    search_urls: Annotated[list[str], merge_lists]
    
    # Scraped content
    scraped_pages: Annotated[list[dict], merge_lists]
    scraped_count: int
    
    # Extracted projects
    extracted_projects: Annotated[list[dict], merge_lists]
    
    # Embedding status
    embedded_count: int
    
    # Tracking
    errors: Annotated[list[str], merge_lists]
    started_at: str
    completed_at: str


class ScoringState(TypedDict, total=False):
    """State for project scoring and rewriting pipeline.
    
    Pipeline: ingest_project → embed_query → faiss_search → retrieve_context → rewrite_proposal
    """
    
    # Current phase
    phase: str
    
    # User input
    user_project_text: str
    top_k: int
    
    # Embedding
    query_embedding: Optional[list[float]]
    
    # Similarity search results
    similar_project_ids: list[str]
    similarity_scores: list[float]
    similar_projects: list[dict]
    
    # Rewriting
    rewritten_proposal: str
    
    # Tracking
    errors: Annotated[list[str], merge_lists]
    started_at: str
    completed_at: str


class CombinedState(TypedDict, total=False):
    """Combined state that can be used for both pipelines."""
    
    # Phase tracking
    phase: str
    pipeline_type: str  # "ingestion" or "scoring"
    
    # ===== Ingestion fields =====
    search_results: Annotated[list[dict], merge_lists]
    search_urls: Annotated[list[str], merge_lists]
    scraped_pages: Annotated[list[dict], merge_lists]
    scraped_count: int
    extracted_projects: Annotated[list[dict], merge_lists]
    embedded_count: int
    
    # ===== Scoring fields =====
    user_project_text: str
    top_k: int
    query_embedding: Optional[list[float]]
    similar_project_ids: list[str]
    similarity_scores: list[float]
    similar_projects: list[dict]


# =============================================================================
# Estado para Análise de Propostas (Sistema de Pontuação)
# =============================================================================

class EstadoAnaliseProposta(TypedDict, total=False):
    """
    Estado completo para o pipeline de análise e reescrita de propostas.
    
    Pipeline:
    1. carregar_chamadas → lista chamadas públicas abertas
    2. selecionar_chamada → usuário escolhe chamada alvo
    3. analisar_proposta → calcular pontuação detalhada
    4. verificar_limiar → decidir se reescreve
    5. reescrever_proposta → melhorar proposta com base nos gaps
    6. recalcular_pontuacao → verificar nova pontuação
    7. gerar_relatorio → produzir PDF/DOCX
    """
    
    # ===== Fase atual =====
    fase: str  # carregar_chamadas, selecionar_chamada, analisar, reescrever, gerar_relatorio
    
    # ===== Chamadas Públicas =====
    chamadas_disponiveis: list[dict]  # Lista de ChamadaPublica.model_dump()
    chamada_selecionada: Optional[dict]  # ChamadaPublica selecionada
    chamada_id: str | int | None  # ID da chamada selecionada
    
    # ===== Proposta do Usuário =====
    proposta_original: str  # Texto da proposta original
    titulo_proposta: str  # Título extraído ou fornecido
    proposta_atual: str  # Versão atual (original ou reescrita)
    proposta_reescrita: Optional[str]  # Última versão reescrita
    
    # ===== Embedding =====
    embedding_proposta: Optional[list[float]]  # Embedding da proposta atual
    
    # ===== Projetos Similares (Top-5) =====
    projetos_similares: list[dict]  # Lista de ProjetoSimilar.model_dump()
    projetos_ids: list[str]  # IDs dos projetos similares
    scores_similaridade: list[float]  # Scores FAISS brutos
    
    # ===== Pontuação Detalhada =====
    pontuacao_atual: float | None  # Qualidade (0-100), se calculada
    pontos_alinhamento: float  # Componente alinhamento (0-35)
    pontos_conformidade: float  # Componente B1: conformidade estrutural (0-15)
    pontos_inovacao: float  # Componente B2: avaliação de inovação (0-25)
    pontos_similaridade: float  # Componente similaridade legado (0-40) - DEPRECATED
    atingiu_limiar_qualidade: bool
    classificacao_inovacao: str  # Original, Evolução, Variação, Duplicata
    
    detalhamento_alinhamento: dict  # Detalhes do cálculo de alinhamento
    detalhamento_conformidade: dict  # Detalhes de conformidade estrutural (B1)
    detalhamento_inovacao: dict  # Detalhes de inovação (B2)
    detalhamento_similaridade: dict  # Detalhes do cálculo de similaridade (legado)
    
    # ===== Componentes do Alinhamento =====
    alinhamento_tematico: float  # Sub-score: áreas temáticas (40% do componente A)
    alinhamento_chamada_completa: float  # Sub-score: texto completo (60% do componente A)
    chamada_texto_completo: Optional[str]  # Texto completo da chamada pública
    
    # ===== Critérios de Elegibilidade =====
    elegibilidade: dict  # Status, critérios com evidência e referência da revisão
    revisao_elegibilidade: RevisaoElegibilidade | None
    
    # ===== Controle de Iteração =====
    limiar: float  # Limiar de qualidade (default: 80.0)
    aprovado: bool  # Elegível e atingiu o limiar de qualidade
    iteracao_atual: int  # Número da iteração atual (0 = original)
    max_iteracoes: int  # Máximo de iterações permitidas (default: 3)
    
    # ===== Gaps e Recomendações =====
    gaps_identificados: Annotated[list[str], merge_lists]  # Gaps para melhorar
    recomendacoes: Annotated[list[str], merge_lists]  # Sugestões de melhoria
    
    # ===== Histórico de Pontuações =====
    historico_pontuacoes: Annotated[list[dict], merge_lists]  # [{iteracao, pontuacao, detalhes}]
    
    # ===== Relatórios Gerados =====
    arquivo_pdf: Optional[str]  # Caminho do PDF gerado
    arquivo_docx: Optional[str]  # Caminho do DOCX gerado
    formatos_relatorio: list[str]  # Formatos solicitados ["pdf", "docx"]
    
    # ===== Tracking e Erros =====
    erros: Annotated[list[str], merge_lists]
    iniciado_em: str
    finalizado_em: Optional[str]
    
    # ===== Configurações =====
    top_k: int  # Número de projetos similares a buscar (default: 5)
    idioma: str  # Idioma do relatório (default: "pt-BR")
    transparencia: float  # Nível de transparência 0-100% (default: 100)
    rewritten_proposal: str
    
    # ===== Common fields =====
    errors: Annotated[list[str], merge_lists]
    started_at: str
    completed_at: str

"""Data models for Fundep Score Ideation."""

from datetime import datetime
from typing import Optional
import hashlib

from pydantic import BaseModel, Field, computed_field


class FundepProject(BaseModel):
    """Model representing a Fundep project in the knowledge base."""
    
    # Identification
    id: Optional[str] = Field(default=None, description="Unique identifier (hash of url)")
    title: str = Field(..., description="Project title")
    url: str = Field(..., description="Source URL")
    
    # Content
    objectives: Optional[str] = Field(default=None, description="Project objectives")
    description: Optional[str] = Field(default=None, description="Full project description")
    methodology: Optional[str] = Field(default=None, description="Methodology description")
    
    # Funding & Eligibility
    funding_amount: Optional[str] = Field(default=None, description="Funding amount")
    eligibility: Optional[str] = Field(default=None, description="Eligibility criteria")
    
    # Outcomes
    outcomes: Optional[str] = Field(default=None, description="Results/outcomes achieved")
    status: Optional[str] = Field(default=None, description="Project status: aberto, em_andamento, concluido, encerrado")
    
    # Classification
    thematic_area: Optional[str] = Field(default=None, description="Thematic area/category")
    partner_institution: Optional[str] = Field(default=None, description="Partner institution")
    
    # Dates
    start_date: Optional[datetime] = Field(default=None, description="Project start date")
    end_date: Optional[datetime] = Field(default=None, description="Project end date")
    submission_deadline: Optional[datetime] = Field(default=None, description="Submission deadline")
    
    # Metadata
    source_url: str = Field(..., description="URL where this was scraped from")
    discovered_at: datetime = Field(default_factory=datetime.utcnow, description="When discovered")
    
    # Vector store reference
    embedding_id: Optional[int] = Field(default=None, description="FAISS vector index ID")
    
    @computed_field
    @property
    def computed_id(self) -> str:
        """Generate deterministic ID from URL."""
        return hashlib.sha256(self.url.encode()).hexdigest()[:16]
    
    def model_post_init(self, __context) -> None:
        """Set ID after initialization if not provided."""
        if self.id is None:
            self.id = self.computed_id
    
    @property
    def full_text(self) -> str:
        """Combine all text fields for embedding generation."""
        parts = [
            f"Título: {self.title}",
        ]
        if self.objectives:
            parts.append(f"Objetivos: {self.objectives}")
        if self.description:
            parts.append(f"Descrição: {self.description}")
        if self.methodology:
            parts.append(f"Metodologia: {self.methodology}")
        if self.outcomes:
            parts.append(f"Resultados: {self.outcomes}")
        if self.thematic_area:
            parts.append(f"Área: {self.thematic_area}")
        if self.eligibility:
            parts.append(f"Elegibilidade: {self.eligibility}")
        if self.funding_amount:
            parts.append(f"Financiamento: {self.funding_amount}")
        
        return "\n".join(parts)


class UserProject(BaseModel):
    """Model representing a user's project submission for scoring."""
    
    id: Optional[str] = Field(default=None, description="Unique identifier")
    
    # Original content
    original_text: str = Field(..., description="Original project text from user")
    
    # Enhanced content
    enhanced_text: Optional[str] = Field(default=None, description="Rewritten/enhanced proposal")
    
    # Scoring results
    similarity_scores: list[float] = Field(default_factory=list, description="Similarity scores to similar projects")
    similar_project_ids: list[str] = Field(default_factory=list, description="IDs of similar projects")
    
    # Metadata
    created_at: datetime = Field(default_factory=datetime.utcnow, description="Creation timestamp")
    processed_at: Optional[datetime] = Field(default=None, description="Processing timestamp")
    
    @computed_field
    @property
    def computed_id(self) -> str:
        """Generate deterministic ID from original text."""
        text_hash = hashlib.sha256(self.original_text.encode()).hexdigest()[:12]
        timestamp = self.created_at.strftime("%Y%m%d%H%M%S")
        return f"{timestamp}_{text_hash}"
    
    def model_post_init(self, __context) -> None:
        """Set ID after initialization if not provided."""
        if self.id is None:
            self.id = self.computed_id


class SearchResult(BaseModel):
    """Model for search results from Tavily/DuckDuckGo."""
    
    title: str = Field(..., description="Result title")
    url: str = Field(..., description="Result URL")
    snippet: Optional[str] = Field(default=None, description="Text snippet")
    published_date: Optional[str] = Field(default=None, description="Publication date string")
    source: str = Field(..., description="Search source: tavily, duckduckgo, serper")
    
    @computed_field
    @property
    def id(self) -> str:
        """Generate ID from URL."""
        return hashlib.sha256(self.url.encode()).hexdigest()[:16]


class ScrapedPage(BaseModel):
    """Model for a scraped web page."""
    
    url: str = Field(..., description="Page URL")
    title: Optional[str] = Field(default=None, description="Page title")
    content: Optional[str] = Field(default=None, description="Page content (markdown or text)")
    html: Optional[str] = Field(default=None, description="Raw HTML content")
    scraped_at: datetime = Field(default_factory=datetime.utcnow, description="Scrape timestamp")
    source: str = Field(default="firecrawl", description="Scraping source")
    
    @computed_field
    @property
    def id(self) -> str:
        """Generate ID from URL."""
        return hashlib.sha256(self.url.encode()).hexdigest()[:16]


class SimilarityResult(BaseModel):
    """Model for similarity search results."""
    
    project: FundepProject = Field(..., description="Similar project")
    score: float = Field(..., description="Similarity score (0-1)")
    rank: int = Field(..., description="Rank in results (1 = most similar)")


# =============================================================================
# Firecrawl Extraction Schemas
# =============================================================================

class FundepProjectExtraction(BaseModel):
    """Schema for Firecrawl structured extraction of Fundep projects."""
    
    titulo: Optional[str] = Field(default=None, description="Título do projeto")
    objetivos: Optional[str] = Field(default=None, description="Objetivos do projeto")
    descricao: Optional[str] = Field(default=None, description="Descrição completa")
    metodologia: Optional[str] = Field(default=None, description="Metodologia utilizada")
    valor_financiamento: Optional[str] = Field(default=None, description="Valor do financiamento")
    elegibilidade: Optional[str] = Field(default=None, description="Critérios de elegibilidade")
    resultados: Optional[str] = Field(default=None, description="Resultados alcançados")
    status: Optional[str] = Field(default=None, description="Status do projeto")
    area_tematica: Optional[str] = Field(default=None, description="Área temática")
    instituicao_parceira: Optional[str] = Field(default=None, description="Instituição parceira")
    data_inicio: Optional[str] = Field(default=None, description="Data de início")
    data_fim: Optional[str] = Field(default=None, description="Data de término")
    prazo_submissao: Optional[str] = Field(default=None, description="Prazo de submissão")
    
    def to_fundep_project(self, source_url: str) -> FundepProject:
        """Convert extraction to FundepProject model."""
        from dateutil import parser as date_parser
        
        def parse_date(date_str: Optional[str]) -> Optional[datetime]:
            if not date_str:
                return None
            try:
                return date_parser.parse(date_str, dayfirst=True)
            except (ValueError, TypeError):
                return None
        
        return FundepProject(
            title=self.titulo or "Sem título",
            url=source_url,
            objectives=self.objetivos,
            description=self.descricao,
            methodology=self.metodologia,
            funding_amount=self.valor_financiamento,
            eligibility=self.elegibilidade,
            outcomes=self.resultados,
            status=self.status,
            thematic_area=self.area_tematica,
            partner_institution=self.instituicao_parceira,
            start_date=parse_date(self.data_inicio),
            end_date=parse_date(self.data_fim),
            submission_deadline=parse_date(self.prazo_submissao),
            source_url=source_url,
        )


class FundepProjectListExtraction(BaseModel):
    """Schema for extracting multiple projects from a page."""
    
    projetos: list[FundepProjectExtraction] = Field(
        default_factory=list, 
        description="Lista de projetos encontrados na página"
    )


# =============================================================================
# Chamadas Públicas (sincronizadas do mover_agent)
# =============================================================================

class ChamadaPublica(BaseModel):
    """Modelo para chamadas públicas sincronizadas do mover_agent."""
    
    id: Optional[int] = Field(default=None, description="ID local da chamada")
    titulo: str = Field(..., description="Título da chamada")
    url: str = Field(..., description="URL da chamada no portal Fundep")
    
    # Classificação
    linha_programa: Optional[str] = Field(default=None, description="Linha do programa (ex: Linha I, Linha II)")
    area_tematica: Optional[str] = Field(default=None, description="Área temática")
    
    # Valores e prazos
    valor_maximo: Optional[str] = Field(default=None, description="Valor máximo de financiamento")
    prazo_inscricao: Optional[datetime] = Field(default=None, description="Prazo final de inscrição")
    data_publicacao: Optional[datetime] = Field(default=None, description="Data de publicação")
    
    # Status
    status: str = Field(default="aberta", description="Status: aberta, encerrada, em_analise")
    
    # Conteúdo
    resumo: Optional[str] = Field(default=None, description="Resumo/descrição da chamada")
    requisitos: Optional[str] = Field(default=None, description="Requisitos de elegibilidade")
    areas_tematicas_lista: list[str] = Field(default_factory=list, description="Lista de áreas temáticas aceitas")
    
    # Metadados de sincronização
    sincronizado_em: datetime = Field(default_factory=datetime.utcnow, description="Data da sincronização")
    mover_call_id: Optional[str] = Field(default=None, description="ID original no mover_agent")
    
    @computed_field
    @property
    def aberta(self) -> bool:
        """Verifica se a chamada está aberta."""
        if self.prazo_inscricao:
            return datetime.utcnow() < self.prazo_inscricao and self.status == "aberta"
        return self.status == "aberta"
    
    @computed_field
    @property
    def dias_restantes(self) -> Optional[int]:
        """Calcula dias restantes para inscrição."""
        if self.prazo_inscricao:
            delta = self.prazo_inscricao - datetime.utcnow()
            return max(0, delta.days)
        return None


class ProjetoSimilar(BaseModel):
    """Modelo para projetos similares encontrados na busca FAISS."""
    
    posicao: int = Field(..., description="Posição no ranking (1-5)")
    projeto_id: str = Field(..., description="ID do projeto no KB")
    nome: str = Field(..., description="Nome/título do projeto")
    
    # Similaridade
    similaridade: float = Field(..., ge=0.0, le=1.0, description="Score de similaridade (0-1)")
    peso_ponderado: float = Field(..., description="Peso baseado na posição")
    contribuicao_pontos: float = Field(..., description="Contribuição em pontos para score final")
    
    # Contexto
    trecho_relevante: str = Field(..., description="Trecho mais relevante do projeto")
    areas_em_comum: list[str] = Field(default_factory=list, description="Áreas temáticas em comum")
    
    # Metadados do projeto
    coordenador: Optional[str] = Field(default=None, description="Coordenador do projeto")
    instituicao: Optional[str] = Field(default=None, description="Instituição executora")
    valor: Optional[str] = Field(default=None, description="Valor financiado")
    ano: Optional[int] = Field(default=None, description="Ano do projeto")


class CriterioElegibilidade(BaseModel):
    """Modelo para critério de elegibilidade avaliado."""
    
    nome: str = Field(..., description="Nome do critério")
    codigo: str = Field(..., description="Código do critério")
    
    # Avaliação
    atendido: bool = Field(..., description="Se o critério foi atendido")
    pontos: float = Field(..., description="Pontos obtidos")
    maximo: float = Field(..., description="Pontuação máxima")
    
    # Evidência
    evidencia: Optional[str] = Field(default=None, description="Trecho que evidencia o critério")
    sugestao: Optional[str] = Field(default=None, description="Sugestão de melhoria")


class ResultadoAnalise(BaseModel):
    """Modelo completo do resultado da análise de proposta."""
    
    # Identificação
    id: str = Field(..., description="ID único da análise")
    data_analise: datetime = Field(default_factory=datetime.utcnow, description="Data/hora da análise")
    
    # Proposta analisada
    proposta_original: str = Field(..., description="Texto da proposta original")
    proposta_reescrita: Optional[str] = Field(default=None, description="Proposta após reescrita")
    
    # Chamada selecionada
    chamada_id: Optional[int] = Field(default=None, description="ID da chamada selecionada")
    chamada_titulo: Optional[str] = Field(default=None, description="Título da chamada")
    
    # Pontuação
    pontuacao_total: float = Field(..., ge=0, le=100, description="Pontuação total (0-100)")
    pontos_alinhamento: float = Field(..., description="Pontos de alinhamento com chamada (0-35)")
    pontos_similaridade: float = Field(..., description="Pontos de similaridade histórica (0-40)")
    pontos_elegibilidade: float = Field(..., description="Pontos de elegibilidade (0-25)")
    
    # Percentuais
    percentual_alinhamento: float = Field(..., description="Percentual de alinhamento")
    percentual_similaridade: float = Field(..., description="Percentual de similaridade")
    percentual_elegibilidade: float = Field(..., description="Percentual de elegibilidade")
    
    # Limiar e status
    limiar: float = Field(default=80.0, description="Limiar de aprovação")
    aprovado: bool = Field(..., description="Se atingiu o limiar")
    
    # Detalhes
    projetos_similares: list[ProjetoSimilar] = Field(default_factory=list, description="Top-5 projetos similares")
    criterios_elegibilidade: list[CriterioElegibilidade] = Field(default_factory=list, description="Checklist de elegibilidade")
    
    # Reescrita
    iteracoes_reescrita: int = Field(default=0, description="Número de iterações de reescrita")
    gaps_identificados: list[str] = Field(default_factory=list, description="Gaps identificados para melhoria")
    
    # Arquivos gerados
    arquivo_pdf: Optional[str] = Field(default=None, description="Caminho do relatório PDF")
    arquivo_docx: Optional[str] = Field(default=None, description="Caminho do relatório DOCX")
    
    @computed_field
    @property
    def status_descritivo(self) -> str:
        """Retorna status descritivo da análise."""
        if self.aprovado:
            return f"✅ APROVADO ({self.pontuacao_total:.1f}%)"
        else:
            return f"⚠️ ABAIXO DO LIMIAR ({self.pontuacao_total:.1f}% < {self.limiar}%)"

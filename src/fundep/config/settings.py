"""Configuration settings for Fundep Score Ideation."""

from functools import lru_cache
from pathlib import Path
from typing import Optional
import os

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )
    
    # ==========================================================================
    # Google GenAI Configuration
    # ==========================================================================
    google_api_key: Optional[str] = Field(default=None, description="Google API key for Gemini")
    
    # ==========================================================================
    # Groq Configuration (preferred for free tier - 30 RPM, 14,400 RPD)
    # ==========================================================================
    groq_api_key: Optional[str] = Field(default=None, description="Groq API key")
    groq_model: str = Field(default="llama-3.3-70b-versatile", description="Groq model name")
    
    # LLM Provider preference: "auto", "groq", or "gemini"
    llm_provider: str = Field(default="auto", description="LLM provider (auto tries groq first)")
    
    # LLM settings
    gemini_model: str = Field(default="gemini-2.5-flash", description="Gemini model for text generation")
    gemini_temperature: Optional[float] = Field(default=0.7, description="Temperature for generation")
    
    # Embedding settings (Google - legacy)
    embedding_model: str = Field(default="gemini-embedding-001", description="Google embedding model")
    embedding_dimensions: int = Field(default=1536, description="Embedding vector dimensions")
    embedding_task_type_document: str = Field(default="RETRIEVAL_DOCUMENT", description="Task type for indexing")
    embedding_task_type_query: str = Field(default="RETRIEVAL_QUERY", description="Task type for queries")
    
    # ==========================================================================
    # Azure OpenAI Configuration (for embeddings)
    # ==========================================================================
    azure_openai_api_key: Optional[str] = Field(default=None, description="Azure OpenAI API key")
    azure_openai_endpoint: Optional[str] = Field(default=None, description="Azure OpenAI endpoint URL")
    azure_openai_api_version: str = Field(default="2025-01-01-preview", description="Azure OpenAI API version")
    azure_openai_embedding_deployment: str = Field(default="text-embedding-3-large", description="Azure OpenAI embedding deployment name")
    
    # ==========================================================================
    # Search API Keys
    # ==========================================================================
    tavily_api_key: Optional[str] = Field(default=None, description="Tavily API key")
    firecrawl_api_key: Optional[str] = Field(default=None, description="Firecrawl API key")
    serper_api_key: Optional[str] = Field(default=None, description="Serper API key (optional)")
    
    # ==========================================================================
    # Fundep Scraping Configuration
    # ==========================================================================
    fundep_base_urls: list[str] = Field(
        default=[
            "https://fundep.ufmg.br",
            "https://www.fundep.com.br",
        ],
        description="Base URLs for Fundep websites"
    )
    
    fundep_target_paths: list[str] = Field(
        default=[
            "/projetos",
            "/editais",
            "/resultados",
            "/chamadas-publicas",
            "/oportunidades",
        ],
        description="Target paths to scrape on Fundep sites"
    )
    
    # Historical search date range
    search_start_year: int = Field(default=2024, description="Start year for historical search")
    search_end_year: int = Field(default=2026, description="End year for historical search")
    
    # ==========================================================================
    # Storage Configuration
    # ==========================================================================
    base_dir: Path = Field(
        default_factory=lambda: Path(__file__).parent.parent.parent.parent,
        description="Base directory for the project"
    )
    
    @property
    def db_dir(self) -> Path:
        """Database directory."""
        path = self.base_dir / "db"
        path.mkdir(parents=True, exist_ok=True)
        return path
    
    @property
    def data_dir(self) -> Path:
        """Data directory for scraped content."""
        path = self.base_dir / "data" / "knowledge_base"
        path.mkdir(parents=True, exist_ok=True)
        return path
    
    @property
    def logs_dir(self) -> Path:
        """Logs directory."""
        path = self.base_dir / "logs"
        path.mkdir(parents=True, exist_ok=True)
        return path
    
    @property
    def database_path(self) -> Path:
        """SQLite database file path."""
        return self.db_dir / "fundep.db"
    
    @property
    def faiss_index_path(self) -> Path:
        """FAISS index file path."""
        return self.db_dir / "vectors.faiss"
    
    @property
    def faiss_metadata_path(self) -> Path:
        """FAISS metadata mapping file path."""
        return self.db_dir / "vectors_metadata.json"
    
    # ==========================================================================
    # Processing Configuration
    # ==========================================================================
    batch_size: int = Field(default=10, description="Batch size for embedding generation")
    max_search_results: int = Field(default=50, description="Max results per search query")
    similarity_top_k: int = Field(default=5, description="Default number of similar projects to retrieve")
    fundep_eligibility_rules: Path | None = Field(default=None, description="Call-specific eligibility checklist JSON")
    
    # ==========================================================================
    # Proxy Configuration (optional)
    # ==========================================================================
    http_proxy: Optional[str] = Field(default=None, description="HTTP proxy URL")
    https_proxy: Optional[str] = Field(default=None, description="HTTPS proxy URL")
    
    def setup_proxy(self) -> None:
        """Configure proxy environment variables if set."""
        if self.http_proxy:
            os.environ["HTTP_PROXY"] = self.http_proxy
        if self.https_proxy:
            os.environ["HTTPS_PROXY"] = self.https_proxy
    
    # ==========================================================================
    # Validation
    # ==========================================================================
    def validate_google_credentials(self) -> bool:
        """Check if Google API credentials are configured."""
        return bool(self.google_api_key)
    
    def validate_azure_openai_credentials(self) -> bool:
        """Check if Azure OpenAI credentials are configured."""
        return bool(self.azure_openai_api_key and self.azure_openai_endpoint)
    
    def validate_search_credentials(self) -> dict[str, bool]:
        """Check which search APIs are configured."""
        return {
            "tavily": bool(self.tavily_api_key),
            "firecrawl": bool(self.firecrawl_api_key),
            "serper": bool(self.serper_api_key),
        }
    
    def validate_embedding_credentials(self) -> dict[str, bool]:
        """Check which embedding APIs are configured."""
        return {
            "azure_openai": self.validate_azure_openai_credentials(),
            "google": self.validate_google_credentials(),
        }


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    settings = Settings()
    settings.setup_proxy()
    return settings

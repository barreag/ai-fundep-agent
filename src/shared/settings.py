"""Unified configuration settings for AI Fundep Agent.

Combines settings from both mover_agent and fundep_score_ideation.
"""

from functools import lru_cache
from pathlib import Path
from typing import Optional
import os

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Unified application settings loaded from environment variables."""
    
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
    google_genai_use_vertexai: bool = Field(default=False, description="Use Vertex AI backend")
    google_cloud_project: Optional[str] = Field(default=None, description="Google Cloud project ID")
    google_cloud_location: str = Field(default="us-central1", description="Google Cloud location")
    google_application_credentials: Optional[str] = Field(default=None, description="Path to service account JSON")
    
    # LLM settings
    gemini_model: str = Field(default="gemini-2.5-flash", description="Gemini model for text generation")
    gemini_temperature: Optional[float] = Field(default=0.7, description="Temperature for generation")
    gemini_thinking_level: Optional[str] = Field(default=None, description="Thinking level for Gemini")
    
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
    exa_api_key: Optional[str] = Field(default=None, description="Exa API key (optional)")
    anchor_browser_api_key: Optional[str] = Field(default=None, description="Anchor Browser API key")
    hyperbrowser_api_key: Optional[str] = Field(default=None, description="Hyperbrowser API key")
    
    # ==========================================================================
    # Notification Services (Mover Agent)
    # ==========================================================================
    twilio_account_sid: Optional[str] = Field(default=None, description="Twilio Account SID")
    twilio_auth_token: Optional[str] = Field(default=None, description="Twilio Auth Token")
    twilio_whatsapp_from: str = Field(default="whatsapp:+14155238886", description="Twilio WhatsApp sender number")
    
    gmail_address: Optional[str] = Field(default=None, description="Gmail address for sending emails")
    gmail_app_password: Optional[str] = Field(default=None, description="Gmail app password")
    
    # ==========================================================================
    # Proxy Configuration (for corporate networks)
    # ==========================================================================
    http_proxy: Optional[str] = Field(default=None, description="HTTP proxy URL")
    https_proxy: Optional[str] = Field(default=None, description="HTTPS proxy URL")
    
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
    # Agent Settings
    # ==========================================================================
    max_search_results: int = Field(default=10, description="Maximum search results to process")
    scraping_timeout: int = Field(default=30, description="Timeout for scraping operations in seconds")
    
    # Firecrawl Agent settings
    firecrawl_max_credits: int = Field(default=100, description="Maximum Firecrawl API credits to use")
    firecrawl_agent_model: str = Field(default="spark-1-mini", description="Firecrawl agent model")
    
    # ==========================================================================
    # Storage Configuration
    # ==========================================================================
    base_dir: Path = Field(
        default_factory=lambda: Path(__file__).parent.parent.parent,
        description="Base directory for the project"
    )
    
    database_path: str = Field(default="db/mover_calls.db", description="Path to SQLite database")
    
    def __init__(self, **kwargs):
        """Initialize settings and ensure directories exist."""
        super().__init__(**kwargs)
        self.db_dir.mkdir(parents=True, exist_ok=True)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        
        # Set proxy environment variables for libraries that use them
        if self.http_proxy:
            os.environ.setdefault("HTTP_PROXY", self.http_proxy)
            os.environ.setdefault("http_proxy", self.http_proxy)
        if self.https_proxy:
            os.environ.setdefault("HTTPS_PROXY", self.https_proxy)
            os.environ.setdefault("https_proxy", self.https_proxy)
    
    @property
    def db_dir(self) -> Path:
        """Database directory."""
        path = self.base_dir / "db"
        path.mkdir(parents=True, exist_ok=True)
        return path
    
    @property
    def data_dir(self) -> Path:
        """Data directory for scraped content."""
        path = self.base_dir / "data"
        path.mkdir(parents=True, exist_ok=True)
        return path
    
    @property
    def knowledge_base_dir(self) -> Path:
        """Knowledge base directory for Fundep Score."""
        path = self.data_dir / "knowledge_base"
        path.mkdir(parents=True, exist_ok=True)
        return path
    
    @property
    def db_path(self) -> Path:
        """Get full database path."""
        return self.base_dir / self.database_path
    
    @property
    def faiss_index_path(self) -> Path:
        """Path to FAISS index file."""
        return self.db_dir / "knowledge_base.faiss"
    
    @property
    def faiss_metadata_path(self) -> Path:
        """Path to FAISS metadata file."""
        return self.db_dir / "knowledge_base_metadata.json"
    
    @property
    def logs_dir(self) -> Path:
        """Logs directory."""
        path = self.base_dir / "logs"
        path.mkdir(parents=True, exist_ok=True)
        return path
    
    @property
    def httpx_proxy(self) -> Optional[str]:
        """Get proxy URL for httpx client."""
        return self.https_proxy or self.http_proxy


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()

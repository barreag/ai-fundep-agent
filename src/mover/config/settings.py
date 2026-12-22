"""Application settings and configuration management."""

from pathlib import Path
from typing import Optional
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )

    # Google Gemini / Vertex AI
    # - Gemini Developer API: set GOOGLE_API_KEY
    # - Vertex AI backend (recommended for Gemini 3 Pro): set GOOGLE_GENAI_USE_VERTEXAI=true
    #   plus GOOGLE_CLOUD_PROJECT and GOOGLE_CLOUD_LOCATION (typically "global" for Gemini 3 preview models).
    google_api_key: Optional[str] = None
    google_genai_use_vertexai: bool = False
    google_cloud_project: Optional[str] = None
    google_cloud_location: str = "us-central1"
    google_application_credentials: Optional[str] = None

    # Twilio (WhatsApp) - disabled for Brazil due to geo-restrictions
    twilio_account_sid: Optional[str] = None
    twilio_auth_token: Optional[str] = None
    twilio_whatsapp_from: str = "whatsapp:+14155238886"

    # Telegram (recommended - free, no restrictions)
    telegram_bot_token: Optional[str] = None

    # Gmail SMTP
    gmail_address: Optional[str] = None
    gmail_app_password: Optional[str] = None

    # Groq (recommended for free tier - 30 RPM, 14,400 RPD)
    groq_api_key: Optional[str] = None
    groq_model: str = "llama-3.3-70b-versatile"  # or "llama-3.1-8b-instant" for faster
    
    # LLM Provider preference: "auto", "groq", or "gemini"
    llm_provider: str = "auto"  # auto = try groq first, then gemini

    # Search APIs
    tavily_api_key: Optional[str] = None
    serper_api_key: Optional[str] = None
    exa_api_key: Optional[str] = None
    firecrawl_api_key: Optional[str] = None
    anchor_browser_api_key: Optional[str] = None
    hyperbrowser_api_key: Optional[str] = None

    # Proxy Configuration (for corporate networks)
    http_proxy: Optional[str] = None
    https_proxy: Optional[str] = None

    # Database
    database_path: str = "db/mover_calls.db"

    # Application settings
    # project_root goes up from src/mover/config to the actual project root
    project_root: Path = Path(__file__).parent.parent.parent.parent
    data_dir: Path = Path(__file__).parent.parent.parent.parent / "data"
    db_dir: Path = Path(__file__).parent.parent.parent.parent / "db"

    # Gemini model configuration
    # Using stable gemini-2.5-flash model (free tier: 1500 RPD, 15 RPM)
    gemini_model: str = "gemini-2.5-flash"
    gemini_temperature: Optional[float] = None
    gemini_thinking_level: Optional[str] = None

    # Agent settings
    max_search_results: int = 10
    scraping_timeout: int = 30
    
    # Firecrawl Agent settings
    firecrawl_max_credits: int = 100
    firecrawl_agent_model: str = "spark-1-mini"  # "spark-1-mini" or "spark-1-pro"
    
    # Daily API usage limits (0 = unlimited)
    # Firecrawl: search uses ~1 credit/call, agent uses ~5 credits/run
    firecrawl_search_daily_limit: int = 5    # max search API calls per day
    firecrawl_agent_daily_limit: int = 3     # max agent runs per day (free plan: 5/day)
    tavily_daily_limit: int = 10             # max Tavily search calls per day
    serper_daily_limit: int = 10             # max Serper search calls per day

    def __init__(self, **kwargs):
        """Initialize settings and ensure directories exist."""
        import os
        super().__init__(**kwargs)
        self.db_dir.mkdir(parents=True, exist_ok=True)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        
        # Set proxy environment variables for libraries that use them (requests, urllib, etc.)
        if self.http_proxy:
            os.environ.setdefault("HTTP_PROXY", self.http_proxy)
            os.environ.setdefault("http_proxy", self.http_proxy)
        if self.https_proxy:
            os.environ.setdefault("HTTPS_PROXY", self.https_proxy)
            os.environ.setdefault("https_proxy", self.https_proxy)

    @property
    def db_path(self) -> Path:
        """Get full database path."""
        return self.project_root / self.database_path

    @property
    def httpx_proxy(self) -> Optional[str]:
        """Get proxy URL for httpx client.
        
        Returns:
            Proxy URL or None if not configured
        """
        # httpx uses a single proxy URL for both http and https
        return self.https_proxy or self.http_proxy

    def validate_notification_config(self) -> tuple[bool, list[str]]:
        """Validate that notification credentials are configured.
        
        Returns:
            Tuple of (is_valid, missing_fields)
        """
        missing = []
        
        # Check email config
        if not self.gmail_address:
            missing.append("GMAIL_ADDRESS")
        if not self.gmail_app_password:
            missing.append("GMAIL_APP_PASSWORD")
            
        # Check WhatsApp config
        if not self.twilio_account_sid:
            missing.append("TWILIO_ACCOUNT_SID")
        if not self.twilio_auth_token:
            missing.append("TWILIO_AUTH_TOKEN")
            
        return len(missing) == 0, missing

    def validate_llm_config(self) -> tuple[bool, Optional[str]]:
        """Validate LLM authentication/config.

        Returns:
            (is_valid, error_message or None)
        """
        if self.google_genai_use_vertexai:
            # Service-account file path check
            if self.google_application_credentials:
                cred_path = Path(self.google_application_credentials)
                if not cred_path.exists():
                    return (
                        False,
                        f"GOOGLE_APPLICATION_CREDENTIALS points to a missing file: {cred_path}. "
                        "Set it to a valid service account JSON path or use ADC.",
                    )

            # ADC check
            try:
                import google.auth
                from google.auth.exceptions import DefaultCredentialsError

                try:
                    google.auth.default()
                except DefaultCredentialsError:
                    return (
                        False,
                        "Vertex AI is enabled but Application Default Credentials (ADC) were not found.\n"
                        "   Fix: run `gcloud auth application-default login`\n"
                        "   OR set GOOGLE_APPLICATION_CREDENTIALS to a service account JSON path.",
                    )
            except Exception as exc:
                return False, f"Unable to validate Vertex AI credentials: {exc}"

            if not self.google_cloud_project:
                return False, "GOOGLE_CLOUD_PROJECT is required when GOOGLE_GENAI_USE_VERTEXAI=true."
            if not self.google_cloud_location:
                return False, "GOOGLE_CLOUD_LOCATION is required (use 'global' for Gemini 3 preview models)."
            return True, None

        # Gemini Developer API path
        if not self.google_api_key:
            return False, "GOOGLE_API_KEY is required unless GOOGLE_GENAI_USE_VERTEXAI=true."
        return True, None


@lru_cache
def get_settings() -> Settings:
    """Get cached application settings.
    
    Returns:
        Settings instance
    """
    return Settings()

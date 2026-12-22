"""Unified LLM initialization supporting multiple providers.

Supports:
- Groq (recommended for free tier - 30 RPM, 14,400 RPD)
- OpenRouter (fallback - free tier with llama-3.3-70b)
- Google Gemini (backup)
- Azure OpenAI (ultimate fallback - gpt-5.2, paid tier)

Usage:
    from src.shared.llm import get_chat_llm
    
    llm = get_chat_llm()  # Auto-selects based on available API keys
    llm = get_chat_llm(provider="groq")  # Force specific provider
    llm = get_chat_llm(provider="azure_openai")  # Azure OpenAI gpt-5.2
"""

import structlog
from typing import Literal, Optional
from langchain_core.language_models.chat_models import BaseChatModel
import os

logger = structlog.get_logger(__name__)


def _resolve_auto_provider() -> str:
    """Determine the best provider based on available API keys."""
    if os.environ.get("AZURE_OPENAI_API_KEY") and os.environ.get("AZURE_OPENAI_ENDPOINT"):
        return "azure_openai"
    if os.environ.get("GOOGLE_API_KEY"):
        return "gemini"
    if os.environ.get("GROQ_API_KEY"):
        return "groq"
    if os.environ.get("OPENROUTER_API_KEY"):
        return "openrouter"
    raise ValueError(
        "No LLM API key configured. Set GROQ_API_KEY, OPENROUTER_API_KEY, GOOGLE_API_KEY, or AZURE_OPENAI_API_KEY."
    )


def _build_groq(model: Optional[str], temperature: float, timeout: Optional[float]) -> BaseChatModel:
    groq_key = os.environ.get("GROQ_API_KEY")
    if not groq_key:
        raise ValueError("GROQ_API_KEY not configured")
    from langchain_groq import ChatGroq
    return ChatGroq(
        model=model or "llama-3.3-70b-versatile",
        temperature=temperature,
        api_key=groq_key,
        timeout=timeout,
    )


def _build_openrouter(model: Optional[str], temperature: float, timeout: Optional[float]) -> BaseChatModel:
    openrouter_key = os.environ.get("OPENROUTER_API_KEY")
    if not openrouter_key:
        raise ValueError("OPENROUTER_API_KEY not configured")
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(
        model=model or "meta-llama/llama-3.3-70b-instruct:free",
        temperature=temperature,
        api_key=openrouter_key,
        base_url="https://openrouter.ai/api/v1",
        request_timeout=timeout,
        default_headers={
            "HTTP-Referer": "https://github.com/barreag/ai_fundep_agent",
            "X-Title": "AI Fundep Agent",
        },
    )


def _build_gemini(model: Optional[str], temperature: float, timeout: Optional[float]) -> BaseChatModel:
    gemini_key = os.environ.get("GOOGLE_API_KEY")
    if not gemini_key:
        raise ValueError("GOOGLE_API_KEY not configured for Gemini")
    from langchain_google_genai import ChatGoogleGenerativeAI
    return ChatGoogleGenerativeAI(
        model=model or "gemini-2.5-flash",
        temperature=temperature,
        google_api_key=gemini_key,
        timeout=timeout,
    )


def _build_azure_openai(model: Optional[str], temperature: float, timeout: Optional[float]) -> BaseChatModel:
    azure_key = os.environ.get("AZURE_OPENAI_API_KEY")
    azure_endpoint = os.environ.get("AZURE_OPENAI_ENDPOINT")
    if not azure_key or not azure_endpoint:
        raise ValueError(
            "AZURE_OPENAI_API_KEY and AZURE_OPENAI_ENDPOINT must be configured for Azure OpenAI"
        )
    from langchain_openai import AzureChatOpenAI
    default_model = os.environ.get("AZURE_OPENAI_MODEL_DEPLOYMENT") or "gpt-5.2"
    api_version = os.environ.get("AZURE_OPENAI_API_VERSION", "2025-01-01-preview")
    return AzureChatOpenAI(
        azure_deployment=model or default_model,
        temperature=temperature,
        api_key=azure_key,
        azure_endpoint=azure_endpoint,
        api_version=api_version,
        request_timeout=timeout,
    )


_PROVIDER_BUILDERS = {
    "groq": _build_groq,
    "openrouter": _build_openrouter,
    "gemini": _build_gemini,
    "azure_openai": _build_azure_openai,
}


def get_chat_llm(
    provider: Optional[Literal["groq", "openrouter", "gemini", "azure_openai", "auto"]] = "auto",
    temperature: float = 0.3,
    model: Optional[str] = None,
    timeout: Optional[float] = 30.0,
) -> BaseChatModel:
    """Get a chat LLM instance based on available API keys.
    
    Args:
        provider: Which provider to use. "auto" will select based on available keys.
        temperature: Temperature for generation (0.0-1.0)
        model: Override the default model name
        timeout: Request timeout in seconds (default: 30s). None = no timeout.
        
    Returns:
        A LangChain chat model instance
        
    Raises:
        ValueError: If no API keys are configured or unknown provider
    """
    if provider == "auto":
        provider = _resolve_auto_provider()

    builder = _PROVIDER_BUILDERS.get(provider)
    if builder is None:
        raise ValueError(f"Unknown provider: {provider}")

    return builder(model, temperature, timeout)


def get_provider_info() -> dict:
    """Get information about available LLM providers.
    
    Returns:
        Dict with provider availability and recommended settings
    """
    groq_key = os.environ.get("GROQ_API_KEY")
    gemini_key = os.environ.get("GOOGLE_API_KEY")
    openrouter_key = os.environ.get("OPENROUTER_API_KEY")
    
    return {
        "groq": {
            "available": bool(groq_key),
            "models": [
                "llama-3.3-70b-versatile",  # Best quality
                "llama-3.1-8b-instant",      # Fastest
                "mixtral-8x7b-32768",        # Good for long context
            ],
            "free_tier": "30 RPM, 14,400 RPD",
        },
        "openrouter": {
            "available": bool(openrouter_key),
            "models": [
                "meta-llama/llama-3.3-70b-instruct:free",  # Free tier
                "meta-llama/llama-3.1-8b-instruct:free",
            ],
            "free_tier": "Free tier with rate limits",
        },
        "gemini": {
            "available": bool(gemini_key),
            "models": [
                "gemini-2.5-flash",
                "gemini-2.0-flash-exp",
                "gemini-1.5-pro",
            ],
            "free_tier": "15 RPM, 1,500 RPD",
        },
        "azure_openai": {
            "available": bool(os.environ.get("AZURE_OPENAI_API_KEY")),
            "models": [
                os.environ.get("AZURE_OPENAI_MODEL_DEPLOYMENT", "gpt-5.2"),
            ],
            "free_tier": "Paid tier - Azure subscription",
        },
        "recommended": _get_recommended_provider(groq_key, openrouter_key, gemini_key),
    }


def _get_recommended_provider(
    groq_key: Optional[str],
    openrouter_key: Optional[str],
    gemini_key: Optional[str],
) -> Optional[str]:
    """Return the recommended provider name based on available keys."""
    if groq_key:
        return "groq"
    if openrouter_key:
        return "openrouter"
    if gemini_key:
        return "gemini"
    return None


def get_chat_llm_with_fallback(
    temperature: float = 0.3,
    model: Optional[str] = None,
    timeout: Optional[float] = 30.0,
) -> BaseChatModel:
    """Get a chat LLM with automatic fallback between providers.
    
    Tries providers in order: Groq → OpenRouter → Gemini
    If one fails, automatically falls back to the next.
    
    Args:
        temperature: Temperature for generation (0.0-1.0)
        model: Override the default model name (provider-specific)
        
    Returns:
        A LangChain chat model instance
    """
    providers = []
    
    # Azure OpenAI and Gemini first (reliable on corporate networks),
    # then Groq and OpenRouter (may be blocked by firewalls).
    if os.environ.get("AZURE_OPENAI_API_KEY") and os.environ.get("AZURE_OPENAI_ENDPOINT"):
        providers.append("azure_openai")
    if os.environ.get("GOOGLE_API_KEY"):
        providers.append("gemini")
    if os.environ.get("GROQ_API_KEY"):
        providers.append("groq")
    if os.environ.get("OPENROUTER_API_KEY"):
        providers.append("openrouter")
    
    if not providers:
        raise ValueError(
            "No LLM API key configured. Set GROQ_API_KEY, OPENROUTER_API_KEY, GOOGLE_API_KEY, or AZURE_OPENAI_API_KEY."
        )
    
    errors = []
    for provider in providers:
        try:
            llm = get_chat_llm(provider=provider, temperature=temperature, model=model, timeout=timeout)
            logger.info(f"Using LLM provider: {provider}")
            return llm
        except Exception as e:
            errors.append(f"{provider}: {e}")
            logger.warning(f"{provider} failed: {e}, trying next...")
            continue
    
    raise ValueError(f"All LLM providers failed: {errors}")

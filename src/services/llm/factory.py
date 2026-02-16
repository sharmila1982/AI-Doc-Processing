"""
LLM Provider Factory

Creates and manages LLM provider instances based on configuration.
Supports switching between providers without code changes.
"""

import os
import logging
from typing import Optional
from src.services.llm.base import LLMProvider, LLMProviderError

logger = logging.getLogger(__name__)


class LLMProviderFactory:
    """
    Factory for creating LLM provider instances.
    
    Supports multiple providers with fallback mechanism.
    Configuration via environment variables:
    - LLM_PROVIDER: "gemini" (default), "openai", "claude", "cohere"
    - LLM_ENABLE_FALLBACK: "true" (default)
    - LLM_FALLBACK_PROVIDERS: "openai,claude" (comma-separated)
    """
    
    _provider_cache = {}
    _registry = {}
    
    @classmethod
    def register_provider(cls, name: str, provider_class):
        """
        Register a new provider class.
        
        Args:
            name: Provider identifier (e.g., "gemini", "openai")
            provider_class: Provider class (must extend LLMProvider)
        """
        cls._registry[name.lower()] = provider_class
        logger.info(f"Registered LLM provider: {name}")
    
    @classmethod
    def create_provider(
        cls,
        provider_type: Optional[str] = None,
        use_cache: bool = True
    ) -> LLMProvider:
        """
        Create or retrieve an LLM provider instance.
        
        Args:
            provider_type: Provider name (e.g., "gemini", "openai").
                          If None, uses LLM_PROVIDER env var (default: "gemini")
            use_cache: If True, reuse cached provider instance
            
        Returns:
            LLMProvider instance ready to use
            
        Raises:
            LLMProviderError: If provider not found or initialization fails
        """
        if provider_type is None:
            provider_type = os.getenv("LLM_PROVIDER", "gemini").lower()
        
        provider_type = provider_type.lower()
        
        # Check cache first
        if use_cache and provider_type in cls._provider_cache:
            logger.debug(f"Using cached provider: {provider_type}")
            return cls._provider_cache[provider_type]
        
        # Check if provider is registered
        if provider_type not in cls._registry:
            available = list(cls._registry.keys())
            raise LLMProviderError(
                f"Unknown provider: {provider_type}. "
                f"Available: {available}"
            )
        
        # Instantiate provider
        try:
            provider_class = cls._registry[provider_type]
            provider = provider_class()
            
            # Cache for future use
            if use_cache:
                cls._provider_cache[provider_type] = provider
            
            logger.info(f"Created {provider_type} provider: {provider.get_model_name()}")
            return provider
        
        except Exception as e:
            logger.error(f"Failed to create {provider_type} provider: {e}")
            raise LLMProviderError(f"Failed to initialize provider: {e}") from e
    
    @classmethod
    def create_with_fallback(
        cls,
        primary_provider: Optional[str] = None
    ) -> LLMProvider:
        """
        Create a provider with automatic fallback support.
        
        Tries primary provider, falls back to others if unavailable.
        
        Args:
            primary_provider: Primary provider name. If None, uses LLM_PROVIDER env var
            
        Returns:
            First available LLMProvider instance
            
        Raises:
            LLMProviderError: If no providers available
        """
        if primary_provider is None:
            primary_provider = os.getenv("LLM_PROVIDER", "gemini").lower()
        
        fallback_list = os.getenv("LLM_FALLBACK_PROVIDERS", "").split(",")
        fallback_list = [p.strip().lower() for p in fallback_list if p.strip()]
        
        # Try primary provider first
        providers_to_try = [primary_provider] + fallback_list
        
        for provider_name in providers_to_try:
            try:
                logger.info(f"Attempting to create {provider_name} provider...")
                provider = cls.create_provider(provider_name)
                
                # Test if provider is healthy
                if provider.health_check():
                    logger.info(f"Using {provider_name} provider")
                    return provider
            except Exception as e:
                logger.warning(f"Provider {provider_name} unavailable: {e}")
                continue
        
        raise LLMProviderError("No LLM providers available")
    
    @classmethod
    def list_registered_providers(cls) -> list:
        """Get list of registered provider names"""
        return list(cls._registry.keys())
    
    @classmethod
    def clear_cache(cls, provider_type: Optional[str] = None):
        """
        Clear provider cache.
        
        Args:
            provider_type: Specific provider to clear. If None, clears all.
        """
        if provider_type:
            cls._provider_cache.pop(provider_type.lower(), None)
            logger.debug(f"Cleared cache for {provider_type}")
        else:
            cls._provider_cache.clear()
            logger.debug("Cleared all provider cache")


# Register built-in providers
def _register_default_providers():
    """Register default providers on module load"""
    try:
        from src.services.llm.gemini_provider import GeminiProvider
        LLMProviderFactory.register_provider("gemini", GeminiProvider)
    except ImportError:
        logger.warning("GeminiProvider not available")
    
    # Optional: Register other providers when implemented
    # try:
    #     from src.services.llm.openai_provider import OpenAIProvider
    #     LLMProviderFactory.register_provider("openai", OpenAIProvider)
    # except ImportError:
    #     logger.warning("OpenAIProvider not available")


_register_default_providers()

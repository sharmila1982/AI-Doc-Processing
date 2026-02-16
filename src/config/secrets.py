# src/config/secrets.py

"""
Secrets and Sensitive Configuration Management

Uses Pydantic Settings to manage environment variables and secrets.
Supports both .env files and environment variables.

Never hardcode secrets - always load from environment.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, field_validator
from typing import Optional, Dict, Any, List
from functools import lru_cache
import os
import json
import logging

logger = logging.getLogger(__name__)


class SecretsConfig(BaseSettings):
    """
    Secrets and configuration that should not be hardcoded.
    
    Load order (highest priority first):
    1. Environment variables
    2. .env file
    3. Default values
    
    Usage:
        secrets = SecretsConfig()
        api_key = secrets.OPENAI_API_KEY
    """
    
    # Google Cloud Configuration
    VERTEX_AI_SERVICE_ACCOUNT_FILE: Optional[str] = Field(
        default=None,
        description="Path to GCP service account JSON file"
    )
    GOOGLE_CREDENTIALS_JSON: Optional[Dict[str, Any]] = Field(
        default=None,
        description="GCP service account JSON as dictionary (for K8s)"
    )
    GCP_PROJECT_ID: Optional[str] = Field(
        default=None,
        description="GCP Project ID"
    )
    
    # LLM Configuration
    LLM_PROVIDER: str = Field(
        default="gemini",
        description="Primary LLM provider: gemini, openai, claude, etc"
    )
    LLM_ENABLE_FALLBACK: bool = Field(
        default=True,
        description="Enable fallback to secondary LLM providers"
    )
    LLM_FALLBACK_PROVIDERS: str = Field(
        default="",
        description="Comma-separated list of fallback providers"
    )
    
    # Vertex AI Configuration
    VERTEX_AI_MODEL: str = Field(
        default="gemini-2.5-flash-lite",
        description="Vertex AI Gemini model to use"
    )
    VERTEX_AI_LOCATION: str = Field(
        default="us-central1",
        description="Vertex AI location/region"
    )
    
    # OpenAI Configuration (optional)
    OPENAI_API_KEY: Optional[str] = Field(
        default=None,
        description="OpenAI API key for fallback provider"
    )
    OPENAI_MODEL: str = Field(
        default="gpt-4-turbo",
        description="OpenAI model to use"
    )
    
    # Anthropic Claude Configuration (optional)
    ANTHROPIC_API_KEY: Optional[str] = Field(
        default=None,
        description="Anthropic API key for Claude"
    )
    ANTHROPIC_MODEL: str = Field(
        default="claude-3-opus",
        description="Anthropic model to use"
    )
    
    # Database Configuration
    SQLALCHEMY_DATABASE_URL: str = Field(
        default="sqlite:///./database.db",
        description="Database connection URL"
    )
    DB_POOL_SIZE: int = Field(
        default=10,
        description="Database connection pool size"
    )
    DB_MAX_OVERFLOW: int = Field(
        default=20,
        description="Database max overflow"
    )
    DB_POOL_RECYCLE: int = Field(
        default=3600,
        description="Database connection recycle time (seconds)"
    )
    
    # AI API Configuration
    AI_API_TOKEN: Optional[str] = Field(
        default=None,
        description="AI API authentication token"
    )
    ORDER_SAVE_URL: Optional[str] = Field(
        default=None,
        description="AI order save endpoint"
    )
    ORDER_STATUS_URL: Optional[str] = Field(
        default=None,
        description="AI order status endpoint"
    )
    TRACK_ORDER_URL: Optional[str] = Field(
        default=None,
        description="AI track order endpoint"
    )
    PROCESS_ORDER_URL: Optional[str] = Field(
        default=None,
        description="AI process order endpoint"
    )
    
    # Restate Workflow Configuration
    RESTATE_AUTH_TOKEN: Optional[str] = Field(
        default=None,
        description="Restate workflow authentication token"
    )
    
    # Cloud Storage Configuration
    CLOUD_STORAGE_SERVICE_ACCOUNT_FILE: Optional[str] = Field(
        default=None,
        description="GCS service account JSON file path"
    )
    CLOUD_STORAGE_BUCKET_NAME: Optional[str] = Field(
        default=None,
        description="GCS bucket name for uploads"
    )
    
    # Gmail OAuth Configuration
    GMAIL_OAUTH_CREDENTIALS_FILE: Optional[str] = Field(
        default=None,
        description="Gmail OAuth2 client secrets JSON file path"
    )
    GMAIL_TOKEN_FILE: Optional[str] = Field(
        default=None,
        description="Gmail OAuth2 token pickle file path"
    )
    
    # External API Configuration
    CSV_EXTERNAL_URL: Optional[str] = Field(
        default=None,
        description="External CSV upload endpoint"
    )
    CSV_EXTERNAL_AUTH_KEY: Optional[str] = Field(
        default=None,
        description="External CSV API authentication key"
    )
    
    # BigQuery Configuration
    BIGQUERY_CREDENTIALS_PATH: Optional[str] = Field(
        default=None,
        description="Path to BigQuery service account JSON"
    )
    BIGQUERY_PROJECT_ID: Optional[str] = Field(
        default=None,
        description="BigQuery project ID"
    )
    BIGQUERY_DATASET: Optional[str] = Field(
        default=None,
        description="BigQuery dataset name"
    )
    
    # LangSmith/Observability Configuration
    LANGSMITH_TRACING: bool = Field(
        default=False,
        description="Enable LangSmith tracing"
    )
    LANGSMITH_ENDPOINT: Optional[str] = Field(
        default=None,
        description="LangSmith API endpoint"
    )
    LANGSMITH_API_KEY: Optional[str] = Field(
        default=None,
        description="LangSmith API key"
    )
    LANGSMITH_PROJECT: Optional[str] = Field(
        default=None,
        description="LangSmith project name"
    )
    
    # Logfire Configuration
    LOGFIRE_TOKEN: Optional[str] = Field(
        default=None,
        description="Logfire token for observability"
    )
    
    # Application Configuration
    ENVIRONMENT: str = Field(
        default="development",
        description="Environment: development, staging, production, test"
    )
    DEBUG: bool = Field(
        default=False,
        description="Debug mode"
    )
    LOG_LEVEL: str = Field(
        default="INFO",
        description="Logging level: DEBUG, INFO, WARNING, ERROR, CRITICAL"
    )
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="allow"  # Allow extra fields from .env file
    )
    
    @field_validator("VERTEX_AI_SERVICE_ACCOUNT_FILE", mode="before")
    @classmethod
    def resolve_credentials_path(cls, v):
        """
        Resolve credentials path with defaults.
        
        If not set, tries common locations:
        1. VERTEX_AI_SERVICE_ACCOUNT_FILE env var
        2. secrets/AI-c359c40657c8.json (relative to cwd)
        3. None (let Vertex AI use application default credentials)
        """
        if v:
            return v
        
        # Try default credentials file location
        default_cred_path = os.path.join(os.getcwd(), "secrets", "AI-c359c40657c8.json")
        if os.path.exists(default_cred_path):
            logger.debug(f"Using default credentials file: {default_cred_path}")
            return default_cred_path
        
        # Try alternative paths
        alt_paths = [
            os.path.join(os.getcwd(), "secrets", "credentials.json"),
            os.path.join(os.getcwd(), "credentials.json"),
            os.path.expanduser("~/.config/gcloud/application_default_credentials.json"),
        ]
        
        for path in alt_paths:
            if os.path.exists(path):
                logger.debug(f"Found credentials at: {path}")
                return path
        
        logger.debug("No credentials file found, will use application default credentials")
        return None
    
    @field_validator("BIGQUERY_CREDENTIALS_PATH", mode="before")
    @classmethod
    def resolve_bigquery_credentials_path(cls, v):
        """
        Resolve BigQuery credentials path with defaults.
        """
        if v:
            return v
        
        # Try default BigQuery credentials file locations
        default_paths = [
            os.path.join(os.getcwd(), "secrets", "big_query_credentials_cloud.json"),
            os.path.join(os.getcwd(), "secrets", "bigquery_credentials.json"),
        ]
        
        for path in default_paths:
            if os.path.exists(path):
                logger.debug(f"Found BigQuery credentials at: {path}")
                return path
        
        logger.debug("No BigQuery credentials file found")
        return None
    
    @field_validator("CLOUD_STORAGE_SERVICE_ACCOUNT_FILE", mode="before")
    @classmethod
    def resolve_gcs_credentials_path(cls, v):
        """
        Resolve GCS service account file path with defaults.
        Always returns absolute path or None.
        Priority: secrets/ > root directory
        """
        # Try default GCS credentials file locations (secrets first)
        default_paths = [
            os.path.join(os.getcwd(), "secrets", "cloud-storage-sa.json"),
            os.path.join(os.getcwd(), "cloud-storage-sa.json"),
        ]
        
        # If v is provided, resolve it to absolute path
        if v:
            # If it's a relative path, make it absolute
            if not os.path.isabs(v):
                abs_path = os.path.join(os.getcwd(), v)
                if os.path.exists(abs_path):
                    logger.debug(f"Found GCS credentials at: {abs_path}")
                    return abs_path
            # If already absolute, check if it exists
            elif os.path.exists(v):
                logger.debug(f"Found GCS credentials at: {v}")
                return v
        
        # Auto-resolve from default locations (secrets first)
        for path in default_paths:
            if os.path.exists(path):
                logger.debug(f"Found GCS credentials at: {path}")
                return path
        
        logger.debug("No GCS service account file found")
        return None
    
    @field_validator("GMAIL_OAUTH_CREDENTIALS_FILE", mode="before")
    @classmethod
    def resolve_gmail_oauth_credentials_path(cls, v):
        """
        Resolve Gmail OAuth credentials file path with defaults.
        Always returns absolute path or None.
        """
        # Try default Gmail OAuth credentials file locations
        default_paths = [
            os.path.join(os.getcwd(), "client_secret_911185851240-42rvhu7epjo8s82ngo6aonoenvpc1292.apps.googleusercontent.com.json"),
            os.path.join(os.getcwd(), "secrets", "client_secret_911185851240-42rvhu7epjo8s82ngo6aonoenvpc1292.apps.googleusercontent.com.json"),
        ]
        
        # If v is provided, resolve it to absolute path
        if v:
            # If it's a relative path, make it absolute
            if not os.path.isabs(v):
                abs_path = os.path.join(os.getcwd(), v)
                if os.path.exists(abs_path):
                    logger.debug(f"Found Gmail OAuth credentials at: {abs_path}")
                    return abs_path
            # If already absolute, check if it exists
            elif os.path.exists(v):
                logger.debug(f"Found Gmail OAuth credentials at: {v}")
                return v
        
        # Auto-resolve from default locations
        for path in default_paths:
            if os.path.exists(path):
                logger.debug(f"Found Gmail OAuth credentials at: {path}")
                return path
        
        logger.debug("No Gmail OAuth credentials file found")
        return None
    
    @field_validator("GMAIL_TOKEN_FILE", mode="before")
    @classmethod
    def resolve_gmail_token_path(cls, v):
        """
        Resolve Gmail token file path with defaults.
        Always returns absolute path or None.
        """
        # Try default Gmail token file locations
        default_paths = [
            os.path.join(os.getcwd(), "token.pickle"),
            os.path.join(os.getcwd(), "secrets", "token.pickle"),
        ]
        
        # If v is provided, resolve it to absolute path
        if v:
            # If it's a relative path, make it absolute
            if not os.path.isabs(v):
                abs_path = os.path.join(os.getcwd(), v)
                # Token file doesn't need to exist yet (will be created after first auth)
                logger.debug(f"Using Gmail token path: {abs_path}")
                return abs_path
            # If already absolute
            else:
                logger.debug(f"Using Gmail token path: {v}")
                return v
        
        # Auto-resolve from default locations (prefer root directory)
        for path in default_paths:
            logger.debug(f"Using default Gmail token path: {path}")
            return path
        
        return None
    
    @field_validator("ENVIRONMENT")
    @classmethod
    def validate_environment(cls, v):
        """Validate environment"""
        valid_envs = ["development", "beta", "staging", "production", "test"]
        if v.lower() not in valid_envs:
            raise ValueError(f"ENVIRONMENT must be one of {valid_envs}")
        return v.lower()
    
    @field_validator("LOG_LEVEL")
    @classmethod
    def validate_log_level(cls, v):
        """Validate log level"""
        valid_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        if v.upper() not in valid_levels:
            raise ValueError(f"LOG_LEVEL must be one of {valid_levels}")
        return v.upper()
    
    @field_validator("LLM_PROVIDER")
    @classmethod
    def validate_llm_provider(cls, v):
        """Validate LLM provider"""
        valid_providers = ["gemini", "openai", "claude", "cohere"]
        if v.lower() not in valid_providers:
            logger.warning(f"Unknown LLM provider: {v}. Supported: {valid_providers}")
        return v.lower()


@lru_cache(maxsize=1)
def get_secrets_config() -> SecretsConfig:
    """
    Get or create the secrets configuration singleton.
    
    Uses LRU cache to ensure only one instance is created and reused.
    
    Returns:
        SecretsConfig instance
        
    Raises:
        ValueError: If required configuration is missing or invalid
    """
    try:
        config = SecretsConfig()
        logger.info(f"Loaded secrets for environment: {config.ENVIRONMENT}")
        return config
    except Exception as e:
        logger.error(f"Failed to load secrets configuration: {e}")
        raise

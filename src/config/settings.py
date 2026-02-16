"""
Application Settings and Configuration

This module provides centralized access to all configuration through the secrets module.
Do not hardcode configuration values - always load from environment via SecretsConfig.

Usage:
    from src.config.settings import settings
    db_url = settings.SQLALCHEMY_DATABASE_URL
"""

from src.config.secrets import get_secrets_config

# Get the singleton secrets configuration instance
secrets = get_secrets_config()

# ==============================================================================
# ENVIRONMENT & APPLICATION SETTINGS
# ==============================================================================
ENVIRONMENT = secrets.ENVIRONMENT
DEBUG = secrets.DEBUG
LOG_LEVEL = secrets.LOG_LEVEL

# ==============================================================================
# GOOGLE CLOUD & LLM CONFIGURATION
# ==============================================================================
GCP_PROJECT_ID = secrets.GCP_PROJECT_ID
VERTEX_AI_MODEL = secrets.VERTEX_AI_MODEL
VERTEX_AI_LOCATION = secrets.VERTEX_AI_LOCATION
LLM_PROVIDER = secrets.LLM_PROVIDER
LLM_ENABLE_FALLBACK = secrets.LLM_ENABLE_FALLBACK
LLM_FALLBACK_PROVIDERS = secrets.LLM_FALLBACK_PROVIDERS

# ==============================================================================
# DATABASE CONFIGURATION
# ==============================================================================
SQLALCHEMY_DATABASE_URL = secrets.SQLALCHEMY_DATABASE_URL
DB_POOL_SIZE = secrets.DB_POOL_SIZE
DB_MAX_OVERFLOW = secrets.DB_MAX_OVERFLOW
DB_POOL_RECYCLE = secrets.DB_POOL_RECYCLE

# ==============================================================================
# AI API CONFIGURATION
# ==============================================================================
AI_API_TOKEN = secrets.AI_API_TOKEN
ORDER_SAVE_URL = secrets.ORDER_SAVE_URL
ORDER_STATUS_URL = secrets.ORDER_STATUS_URL
TRACK_ORDER_URL = secrets.TRACK_ORDER_URL
PROCESS_ORDER_URL = secrets.PROCESS_ORDER_URL
RESTATE_AUTH_TOKEN = secrets.RESTATE_AUTH_TOKEN

# ==============================================================================
# CLOUD STORAGE CONFIGURATION
# ==============================================================================
CLOUD_STORAGE_SERVICE_ACCOUNT_FILE = secrets.CLOUD_STORAGE_SERVICE_ACCOUNT_FILE
CLOUD_STORAGE_BUCKET_NAME = secrets.CLOUD_STORAGE_BUCKET_NAME

# ==============================================================================
# GMAIL OAUTH CONFIGURATION
# ==============================================================================
GMAIL_OAUTH_CREDENTIALS_FILE = secrets.GMAIL_OAUTH_CREDENTIALS_FILE
GMAIL_TOKEN_FILE = secrets.GMAIL_TOKEN_FILE

# ==============================================================================
# EXTERNAL API CONFIGURATION
# ==============================================================================
CSV_EXTERNAL_URL = secrets.CSV_EXTERNAL_URL
CSV_EXTERNAL_AUTH_KEY = secrets.CSV_EXTERNAL_AUTH_KEY

# ==============================================================================
# BIGQUERY CONFIGURATION
# ==============================================================================
BIGQUERY_CREDENTIALS_PATH = secrets.BIGQUERY_CREDENTIALS_PATH
BIGQUERY_PROJECT_ID = secrets.BIGQUERY_PROJECT_ID
BIGQUERY_DATASET = secrets.BIGQUERY_DATASET

# ==============================================================================
# APPLICATION CONSTANTS
# ==============================================================================
APP_NAME = "AI PDF Extraction"
APP_VERSION = "1.0.0"

# ==============================================================================
# FILE PATHS (Application directories, not sensitive)
# ==============================================================================
import os
UPLOADS_DIR = os.path.join(os.getcwd(), "uploads")
PROCESSED_DIR = os.path.join(os.getcwd(), "Processed_pdfs")
UNPROCESSED_DIR = os.path.join(os.getcwd(), "Unprocessed_pdfs")
TEMP_ORDERS_DIR = os.path.join(os.getcwd(), "temp_orders")

# ==============================================================================
# OBSERVABILITY CONFIGURATION
# ==============================================================================
LANGSMITH_TRACING = secrets.LANGSMITH_TRACING
LANGSMITH_ENDPOINT = secrets.LANGSMITH_ENDPOINT
LANGSMITH_API_KEY = secrets.LANGSMITH_API_KEY
LANGSMITH_PROJECT = secrets.LANGSMITH_PROJECT
LOGFIRE_TOKEN = secrets.LOGFIRE_TOKEN


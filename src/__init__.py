"""
AI PDF Extraction - Source Code Package

This package contains:
- api/: FastAPI application and endpoints
- core/: Core business logic (extractors, OCR, processing)
- database/: Database engine and session management
- models/: SQLAlchemy ORM models
- config/: Configuration and settings
- services/: Service layer (utilities, helpers)
- scripts/: Utility scripts for automation

All logic has been preserved from the original structure.
Import paths updated to reflect new organization.
"""

from src.database import engine, SessionLocal, Base, get_db
from src.models import (
    DocumentUpload,
    DocumentOrder,
    ExtractedDataRevision,
    DocumentUploadStatus,
    DocumentOrderStatus
)
from src.config import (
    PROCESS_ORDER_URL,
    RESTATE_AUTH_TOKEN,
    ENVIRONMENT
)

__version__ = "1.0.0"
__all__ = [
    "engine",
    "SessionLocal",
    "Base",
    "get_db",
    "DocumentUpload",
    "DocumentOrder",
    "ExtractedDataRevision",
    "DocumentUploadStatus",
    "DocumentOrderStatus",
    "PROCESS_ORDER_URL",
    "RESTATE_AUTH_TOKEN",
    "ENVIRONMENT"
]

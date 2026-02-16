"""
AI PDF Extraction - Main FastAPI Application
Entry point for the API server using refactored src/ structure.
"""

import asyncio
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

from src.api import router
from src.services import cleanup_service
from src.scripts import csv_recovery
from src.scripts.gmail_integration import GmailIntegration
from src.scripts.email_monitor_scheduler import start_email_monitor_scheduler, stop_email_monitor_scheduler, get_email_monitor_scheduler
# Load environment variables
load_dotenv()


# ============================================================================
# Lifespan Context Manager - Startup and Shutdown Logic
# ============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    FastAPI lifespan context manager for startup and shutdown events.
    Startup: Initialize cleanup scheduler and recover stale CSV uploads.
    Shutdown: Cleanup resources gracefully.
    """
    # Startup logic
    print("|INFO   | FastAPI started. Initializing cleanup scheduler...")
    print("|INFO   | Running CSV upload recovery mechanism...")
    csv_recovery.recover_stale_csv_uploads()
    cleanup_service.start_cleanup_scheduler()

    # Start email monitoring scheduler
    print("|INFO   | Starting email monitoring scheduler...")
    email_monitor_started = await start_email_monitor_scheduler()
    if email_monitor_started:
        print("|INFO   | Email monitoring scheduler initialized successfully")
    else:
        print("|WARN   | Email monitoring scheduler initialization failed")
    yield
    # Shutdown logic (optional)
    print("|INFO   | FastAPI shutting down...")
    await stop_email_monitor_scheduler()
    print("|INFO   | Email monitoring scheduler stopped")

# ============================================================================
# Application Setup
# ============================================================================

app = FastAPI(
    title="AI PDF Extraction API",
    description="PDF extraction, invoice processing, and order management system",
    version="1.0.0",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include the API router
app.include_router(router)


# ============================================================================
# Directory Initialization
# ============================================================================

def initialize_directories():
    """Create required directories on startup."""
    directories = [
        "uploads",
        "Processed_pdfs",
        "Unprocessed_pdfs",
        "stack_uploads",
        "csv_uploads_cache",
        "temp_orders"
    ]
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
        print(f"|INFO   | Directory initialized: {directory}")


# ============================================================================
# Root Health Check Endpoint
# ============================================================================

@app.get("/")
async def root():
    """Health check endpoint - confirms API is running."""
    return {
        "message": "AI PDF Extraction API",
        "status": "running",
        "version": "1.0.0"
    }


@app.get("/health")
async def health_check():
    """Detailed health check endpoint."""
    return {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "service": "AI PDF Extraction"
    }


# ============================================================================
# Startup Event
# ============================================================================

@app.on_event("startup")
async def startup_event():
    """Initialize application on startup."""
    print("|INFO   | Initializing AI PDF Extraction API...")
    initialize_directories()
    print("|INFO   | Application ready to accept requests")


# ============================================================================
# Entry Point
# ============================================================================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8000,
        log_level="info"
    )
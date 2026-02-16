"""
Abstract base class for LLM providers.

Defines the interface that all LLM providers must implement.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from pydantic import BaseModel
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class DocumentType(str, Enum):
    """Document classification types"""
    DELIVERY_ORDER = "Delivery Order"
    PICKUP_ORDER = "Pickup Order"
    BOL = "BOL"
    OTHERS = "Others"


class LLMResponse(BaseModel):
    """Standard response format from LLM"""
    success: bool
    data: Dict[str, Any]
    error: Optional[str] = None
    model_used: Optional[str] = None
    tokens_used: Optional[Dict[str, int]] = None  # input/output tokens


class DocumentFormattingRequest(BaseModel):
    """Request to format/extract document data"""
    text: str
    organization_code: str
    hints: Optional[Dict[str, Any]] = None  # Additional context


class DocumentClassificationRequest(BaseModel):
    """Request to classify document type"""
    text: str
    organization_code: str
    headers: Optional[List[str]] = None  # Headers found in document


class LLMProvider(ABC):
    """
    Abstract base class for Language Model providers.
    
    All LLM providers must implement this interface to be used
    by the rest of the application.
    """
    
    def __init__(self):
        """Initialize the provider"""
        self.logger = logging.getLogger(self.__class__.__name__)
    
    @abstractmethod
    async def format_document(
        self,
        request: DocumentFormattingRequest
    ) -> LLMResponse:
        """
        Format/extract structured data from document text.
        
        Args:
            request: Document formatting request with text, org code, hints
            
        Returns:
            LLMResponse with extracted structured data
            
        Raises:
            LLMProviderError: If formatting fails
            TimeoutError: If operation times out
        """
        pass
    
    @abstractmethod
    async def classify_document(
        self,
        request: DocumentClassificationRequest
    ) -> LLMResponse:
        """
        Classify document type (Delivery Order, Pickup, BOL, etc).
        
        Args:
            request: Classification request with text, org code, headers
            
        Returns:
            LLMResponse with classification result
            
        Raises:
            LLMProviderError: If classification fails
        """
        pass
    
    @abstractmethod
    async def health_check(self) -> bool:
        """
        Check if provider is available and healthy.
        
        Returns:
            True if provider is healthy, False otherwise
        """
        pass
    
    def get_provider_name(self) -> str:
        """Get the name of this provider"""
        return self.__class__.__name__
    
    def get_model_name(self) -> str:
        """Get the current model name being used"""
        return "unknown"


class LLMProviderError(Exception):
    """Base exception for LLM provider errors"""
    pass


class LLMProviderUnavailableError(LLMProviderError):
    """Raised when provider is unavailable"""
    pass


class LLMProviderTimeoutError(LLMProviderError):
    """Raised when provider request times out"""
    pass


class LLMProviderValidationError(LLMProviderError):
    """Raised when input validation fails"""
    pass

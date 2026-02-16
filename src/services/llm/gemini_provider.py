"""
Google Vertex AI Gemini Provider Implementation

Implements the LLMProvider interface using Google's Gemini models via Vertex AI.
This is the current production provider, now wrapped in the abstraction.
"""

import asyncio
import logging
import os
import json
from typing import Dict, Any, Optional
from functools import lru_cache

from vertexai.generative_models import (
    GenerativeModel,
    SafetySetting,
    HarmCategory,
    HarmBlockThreshold,
)

from src.config.secrets import get_secrets_config
from src.services.llm.base import (
    LLMProvider,
    LLMResponse,
    DocumentFormattingRequest,
    DocumentClassificationRequest,
    LLMProviderError,
    LLMProviderTimeoutError,
)

logger = logging.getLogger(__name__)


class GeminiProvider(LLMProvider):
    """
    Google Vertex AI Gemini LLM Provider
    
    Handles document formatting and classification using Google's Gemini models.
    Supports async operations with timeout handling.
    """
    
    def __init__(self):
        """Initialize Gemini provider with credentials and model"""
        super().__init__()
        self.secrets = get_secrets_config()
        
        # Set up credentials
        self._setup_credentials()
        
        # Initialize model
        self.model = GenerativeModel(self.secrets.VERTEX_AI_MODEL)
        self.model_name = self.secrets.VERTEX_AI_MODEL
        
        logger.info(f"Initialized Gemini provider with model: {self.model_name}")
    
    def _setup_credentials(self):
        """Setup Google Cloud credentials from config"""
        if self.secrets.VERTEX_AI_SERVICE_ACCOUNT_FILE:
            # Use credentials file path
            os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = (
                self.secrets.VERTEX_AI_SERVICE_ACCOUNT_FILE
            )
            logger.debug(f"Set credentials from: {self.secrets.VERTEX_AI_SERVICE_ACCOUNT_FILE}")
        elif self.secrets.GOOGLE_CREDENTIALS_JSON:
            # Use JSON credentials directly
            import tempfile
            with tempfile.NamedTemporaryFile(
                mode='w',
                suffix='.json',
                delete=False
            ) as f:
                json.dump(self.secrets.GOOGLE_CREDENTIALS_JSON, f)
                os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = f.name
            logger.debug("Set credentials from JSON")
    
    async def format_document(
        self,
        request: DocumentFormattingRequest
    ) -> LLMResponse:
        """
        Format document text into structured data.
        
        Args:
            request: Document formatting request
            
        Returns:
            LLMResponse with formatted data
        """
        try:
            # Build prompt specific to organization
            prompt = self._build_format_prompt(
                request.organization_code,
                request.hints
            )
            
            # Call Gemini model asynchronously
            loop = asyncio.get_event_loop()
            response = await asyncio.wait_for(
                loop.run_in_executor(
                    None,
                    self._call_gemini_format,
                    request.text,
                    prompt
                ),
                timeout=300  # 5 minute timeout
            )
            
            # Parse response
            extracted_data = self._parse_format_response(response)
            
            return LLMResponse(
                success=True,
                data=extracted_data,
                model_used=self.model_name
            )
        
        except asyncio.TimeoutError:
            logger.error("Gemini formatting request timed out")
            raise LLMProviderTimeoutError("Gemini formatting timed out")
        
        except Exception as e:
            logger.error(f"Gemini formatting failed: {e}")
            raise LLMProviderError(f"Document formatting failed: {e}") from e
    
    async def classify_document(
        self,
        request: DocumentClassificationRequest
    ) -> LLMResponse:
        """
        Classify document type (Delivery, Pickup, BOL, Other).
        
        Args:
            request: Classification request
            
        Returns:
            LLMResponse with classification result
        """
        try:
            prompt = self._build_classification_prompt(
                request.organization_code,
                request.headers
            )
            
            loop = asyncio.get_event_loop()
            response = await asyncio.wait_for(
                loop.run_in_executor(
                    None,
                    self._call_gemini_classify,
                    request.text,
                    prompt
                ),
                timeout=60  # 1 minute timeout
            )
            
            classification = self._parse_classification_response(response)
            
            return LLMResponse(
                success=True,
                data={"classification": classification},
                model_used=self.model_name
            )
        
        except asyncio.TimeoutError:
            logger.error("Gemini classification request timed out")
            raise LLMProviderTimeoutError("Gemini classification timed out")
        
        except Exception as e:
            logger.error(f"Gemini classification failed: {e}")
            raise LLMProviderError(f"Document classification failed: {e}") from e
    
    async def health_check(self) -> bool:
        """Check if Gemini provider is healthy"""
        try:
            loop = asyncio.get_event_loop()
            await asyncio.wait_for(
                loop.run_in_executor(
                    None,
                    self._test_gemini_connection
                ),
                timeout=10
            )
            logger.debug("Gemini health check passed")
            return True
        except Exception as e:
            logger.warning(f"Gemini health check failed: {e}")
            return False
    
    def get_model_name(self) -> str:
        """Get current Gemini model name"""
        return self.model_name
    
    # Private methods
    
    def _build_format_prompt(
        self,
        organization_code: str,
        hints: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Build prompt for document formatting.
        Can be customized per organization.
        """
        base_prompt = """
        You are an order creation agent working on logistics documents.
        
        Your task is to:
        1. Extract structured data from the document text
        2. Classify the document type
        3. Identify all relevant order information
        4. Return a JSON response with the extracted data
        
        Document Classification Rules:
        - "Delivery Order": Contains delivery/shipment information
        - "Pickup Order": Contains pickup information
        - "BOL": Bill of Lading
        - "Others": Everything else
        
        Return valid JSON only, no markdown or extra text.
        """
        
        if organization_code:
            base_prompt += f"\nOrganization Code: {organization_code}"
        
        if hints:
            base_prompt += f"\nAdditional Context: {json.dumps(hints)}"
        
        return base_prompt
    
    def _build_classification_prompt(
        self,
        organization_code: str,
        headers: Optional[list] = None
    ) -> str:
        """Build prompt for document classification"""
        prompt = """
        Classify this logistics document into ONE of:
        - "Delivery Order"
        - "Pickup Order"
        - "BOL"
        - "Others"
        
        Return only the classification type, no explanation.
        """
        
        if headers:
            prompt += f"\nDocument headers: {', '.join(headers)}"
        
        return prompt
    
    def _call_gemini_format(self, text: str, prompt: str) -> str:
        """Synchronous call to Gemini for formatting"""
        safety_settings = [
            SafetySetting(
                category=HarmCategory.HARM_CATEGORY_UNSPECIFIED,
                threshold=HarmBlockThreshold.BLOCK_NONE,
            ),
        ]
        
        response = self.model.generate_content(
            [prompt, text],
            safety_settings=safety_settings,
            stream=False
        )
        
        return response.text
    
    def _call_gemini_classify(self, text: str, prompt: str) -> str:
        """Synchronous call to Gemini for classification"""
        safety_settings = [
            SafetySetting(
                category=HarmCategory.HARM_CATEGORY_UNSPECIFIED,
                threshold=HarmBlockThreshold.BLOCK_NONE,
            ),
        ]
        
        response = self.model.generate_content(
            [prompt, text],
            safety_settings=safety_settings,
            stream=False
        )
        
        return response.text
    
    def _test_gemini_connection(self) -> bool:
        """Test connection to Gemini API"""
        try:
            response = self.model.generate_content("test")
            return response is not None
        except Exception as e:
            logger.error(f"Gemini connection test failed: {e}")
            raise
    
    def _get_safety_settings(self):
        """Get standard safety settings for Gemini"""
        return [
            SafetySetting(
                category=HarmCategory.HARM_CATEGORY_HATE_SPEECH,
                threshold=HarmBlockThreshold.BLOCK_NONE,
            ),
            SafetySetting(
                category=HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
                threshold=HarmBlockThreshold.BLOCK_NONE,
            ),
            SafetySetting(
                category=HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
                threshold=HarmBlockThreshold.BLOCK_NONE,
            ),
            SafetySetting(
                category=HarmCategory.HARM_CATEGORY_HARASSMENT,
                threshold=HarmBlockThreshold.BLOCK_NONE,
            ),
        ]
    
    def _parse_format_response(self, response_text: str) -> Dict[str, Any]:
        """
        Parse Gemini's formatting response into structured data.
        Handles both JSON and text responses.
        """
        try:
            # Try to parse as JSON first
            return json.loads(response_text)
        except json.JSONDecodeError:
            # If not JSON, return as text with metadata
            return {"raw_text": response_text, "parsed": False}
    
    def _parse_classification_response(self, response_text: str) -> str:
        """Parse Gemini's classification response"""
        response_text = response_text.strip()
        
        valid_classifications = [
            "Delivery Order",
            "Pickup Order",
            "BOL",
            "Others"
        ]
        
        for classification in valid_classifications:
            if classification.lower() in response_text.lower():
                return classification
        
        # Default to Others if unclear
        logger.warning(f"Could not parse classification: {response_text}")
        return "Others"

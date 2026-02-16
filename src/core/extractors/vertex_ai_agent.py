"""
Vertex AI Analysis Agent
Handles document analysis and extraction using Google Vertex AI generative models.
"""

import json
import logging
from typing import Dict, List

from vertexai.generative_models import (
    GenerativeModel,
    SafetySetting,
    HarmCategory,
    HarmBlockThreshold,
    Part,
)

# Configure logging
logger = logging.getLogger(__name__)

# Model configuration
MODEL_ID = "gemini-2.5-flash-lite"


class VertexAIAnalysisAgent:
    """Base agent for Vertex AI powered document analysis"""

    def __init__(self, system_prompt: str, organization_code: str, schema: Dict):
        """
        Initialize the Vertex AI analysis agent.

        Args:
            system_prompt (str): System prompt for the model
            organization_code (str): Organization code for context
            schema (Dict): JSON schema for output validation
        """
        self.model = GenerativeModel(MODEL_ID)
        self.system_prompt = system_prompt
        self.organization_code = organization_code
        self.schema = schema

    def _get_generation_config(self, max_tokens: int = 32000) -> Dict:
        """Get generation configuration for model."""
        return {
            "max_output_tokens": max_tokens,
            "temperature": 0,
            "top_p": 0.8,
            "top_k": 40,
            "stop_sequences": ["\n\n###", "\n\nNote:", "\n\nInstruction:"],
        }

    def _get_safety_settings(self) -> List[SafetySetting]:
        """Get safety settings for model generation."""
        return [
            SafetySetting(
                category=HarmCategory.HARM_CATEGORY_HATE_SPEECH,
                threshold=HarmBlockThreshold.OFF,
            ),
            SafetySetting(
                category=HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
                threshold=HarmBlockThreshold.OFF,
            ),
            SafetySetting(
                category=HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
                threshold=HarmBlockThreshold.OFF,
            ),
            SafetySetting(
                category=HarmCategory.HARM_CATEGORY_HARASSMENT,
                threshold=HarmBlockThreshold.OFF,
            ),
        ]

    def generate_response(self, pdf_path: str) -> str:
        """
        Generate extraction response for a complete PDF.

        Args:
            pdf_path (str): Path to the PDF file

        Returns:
            str: Model's text response
        """
        with open(pdf_path, "rb") as f:
            pdf_data = f.read()

        # Create Parts for prompt + PDF
        prompt_part = Part.from_text(
            f"prompt: {self.system_prompt}\n\nFollow this schema: {json.dumps(self.schema)}"
        )
        pdf_part = Part.from_data(mime_type="application/pdf", data=pdf_data)

        try:
            response = self.model.generate_content(
                [prompt_part, pdf_part],
                generation_config=self._get_generation_config(),
                safety_settings=self._get_safety_settings(),
            )
            return response.text
        except Exception as e:
            logger.error(f"Error in analysis: {str(e)}")
            return f"Error in analysis: {str(e)}"

    def generate_response_for_page(
        self, pdf_path: str, page_num: int, is_first_page: bool = False
    ) -> str:
        """
        Extract data from a single page - optimized for items extraction.

        Args:
            pdf_path (str): Path to the PDF page file
            page_num (int): Page number for logging
            is_first_page (bool): Whether this is the first page

        Returns:
            str: Model's JSON response
        """
        with open(pdf_path, "rb") as f:
            pdf_data = f.read()

        generation_config = {
            "max_output_tokens": 16000,
            "temperature": 0,  # Deterministic for consistency
            "top_p": 0.8,
            "top_k": 40,
        }

        safety_settings = self._get_safety_settings()

        if is_first_page:
            # First page: extract full structure
            prompt_text = f"prompt: {self.system_prompt}\n\nFollow this schema: {json.dumps(self.schema)}"
        else:
            # Subsequent pages: only extract items_details with SAME structure as first page
            items_schema = self.schema.get("properties", {}).get("items_details", {})

            prompt_text = f"""Extract ALL items/products from this page (Page {page_num}).

This is a CONTINUATION page - you must extract EVERY single item/line visible on this page.

Required Schema for items_details:
{json.dumps(items_schema)}

CRITICAL INSTRUCTIONS:
1. Find EVERY item row on this page
2. Extract item fields matching the schema exactly
3. Do NOT skip any items
4. Do NOT add fields not in schema
5. Return only valid JSON

Return format:
{{"items_details": [...]}}"""

        prompt_part = Part.from_text(prompt_text)
        pdf_part = Part.from_data(mime_type="application/pdf", data=pdf_data)

        try:
            response = self.model.generate_content(
                [prompt_part, pdf_part],
                generation_config=generation_config,
                safety_settings=safety_settings,
            )
            return response.text
        except Exception as e:
            logger.error(f"Page {page_num} extraction failed: {e}")
            return "{}"

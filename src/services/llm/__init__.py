# src/services/llm/__init__.py

"""
LLM Service Module - Provider-agnostic language model integration.

This module provides abstraction over different LLM providers, allowing
easy switching between Gemini, OpenAI, Claude, etc. without changing
business logic.

Example:
    from src.services.llm.factory import LLMProviderFactory
    
    # Create provider (auto-selects based on env)
    llm = LLMProviderFactory.create_provider()
    
    # Use provider
    result = await llm.format_document(text, org_code)

Backward Compatibility:
    For legacy code using the old interface, use:
    
    from src.services.llm import run_document_formatter
    
    result = run_document_formatter(pdf_path, organization_code)
"""

import os
import asyncio
import re
import json
from typing import List, Dict, Any
import logging

from .base import LLMProvider, LLMResponse, DocumentFormattingRequest, LLMProviderError
from .factory import LLMProviderFactory
from .gemini_provider import GeminiProvider

logger = logging.getLogger(__name__)


def run_document_formatter(pdf_path: str, organization_code: str, max_retries: int = 1) -> List[Dict[str, Any]]:
    """
    Backward-compatible wrapper for document formatting.
    
    Reads a PDF file and returns structured order information using the
    configured LLM provider (typically Gemini). Includes automatic retry logic
    for 503 GOAWAY errors.
    
    Args:
        pdf_path: Path to PDF file
        organization_code: Organization identifier for context
        max_retries: Number of retries for 503 errors (default: 1)
        
    Returns:
        List of dicts with keys:
        - Account_name: Customer/organization name
        - pages: List of page numbers
        - orders_per_page: "single" or "multi"
        - Document_type: Document classification
        
    Example:
        >>> result = run_document_formatter("invoice.pdf", "VC")
        >>> for order in result:
        ...     print(order['Account_name'], order['pages'])
            
    Raises:
        FileNotFoundError: If PDF file doesn't exist
        LLMProviderError: If provider initialization fails
    """
    try:
        # Validate input
        if not os.path.exists(pdf_path):
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")
        
        logger.info(f"Processing PDF: {pdf_path} for org: {organization_code}")
        
        try:
            # Get provider instance - this may fail if credentials are missing
            provider = LLMProviderFactory.create_provider("gemini")
        except Exception as credentials_error:
            logger.error(f"Failed to initialize LLM provider: {credentials_error}")
            logger.error("Ensure VERTEX_AI_SERVICE_ACCOUNT_FILE or GOOGLE_CREDENTIALS_JSON is set")
            raise LLMProviderError(
                f"LLM provider initialization failed. Please configure Google Cloud credentials. "
                f"Error: {str(credentials_error)}"
            ) from credentials_error
        
        # For now, read PDF and extract text directly
        # The Gemini provider will handle PDF via binary upload
        with open(pdf_path, "rb") as f:
            pdf_data = f.read()
        
        # Call the Gemini provider's PDF formatting method
        # We need to access the low-level method since the async interface
        # expects text, but we have binary PDF
        from vertexai.generative_models import Part
        
        # Build the comprehensive prompt for document extraction, classification, and segregation
        # This is the original detailed prompt from gemini_text_formatter.py
        prompt = _build_extraction_prompt(organization_code)
        
        # Create PDF part
        pdf_part = Part.from_data(mime_type="application/pdf", data=pdf_data)
        
        # Send to Gemini with safety settings
        safety_settings = provider._get_safety_settings()
        response = provider.model.generate_content(
            [prompt, pdf_part],
            generation_config={
                "max_output_tokens": 32000,
                "temperature": 0,
                "top_p": 0.6,
                "top_k": 40
            },
            safety_settings=safety_settings
        )
        
        # Parse response into the expected format
        # First try to extract JSON from response
        response_text = response.text.strip()
        parsed_orders = _parse_pdf_formatter_response(response_text)
        
        # Convert from Gemini response format to legacy format
        if isinstance(parsed_orders, dict) and "orders" in parsed_orders:
            result = []
            for order in parsed_orders.get("orders", []):
                result.append({
                    "Account_name": order.get("customer_name", ""),
                    "pages": order.get("pages", []),
                    "orders_per_page": order.get("orders per page", ""),
                    "Document_type": order.get("classification", "")
                })
            logger.info(f"Successfully processed {len(result)} orders from PDF")
            return result
        else:
            logger.warning(f"Unexpected response format from provider: {response_text[:200]}")
            return []
            
    except FileNotFoundError as e:
        logger.error(f"PDF file error: {e}")
        raise
    except LLMProviderError as e:
        logger.error(f"LLM provider error: {e}")
        raise
    except Exception as e:
        # Handle 503 GOAWAY errors with retry logic
        if "503" in str(e) and max_retries > 0:
            logger.warning(f"503 GOAWAY error received, retrying... (retries left: {max_retries - 1})")
            return run_document_formatter(pdf_path, organization_code, max_retries - 1)
        
        logger.error(f"Document formatting failed: {e}", exc_info=True)
        raise LLMProviderError(f"Unexpected error during document formatting: {e}") from e


def _build_extraction_prompt(organization_code: str) -> str:
    """
    Build the comprehensive prompt for document extraction, classification, and segregation.
    This matches the original detailed prompt from gemini_text_formatter.py
    """
    prompt_text = """
            You are an order creation agent working on logistics documents.
            
            NOTE: Provide a brief analysis of your work, then return the JSON response.
            Keep your analysis concise to ensure complete output - focus on the final JSON structure.

                Classification Prompt: You should classify based on the below rules. Act as a logical classifier

                    classify each document only using the specified keywords and headers.
                    If an order has multiple pages, use the first page for classification.
                    If the header of document contains keywords like "DELIVERY RECEIPT","Delivery Manifest","Delivery Alert", "Delivery Order", "Alert","Recovery Alert","Alert Manifest","Delivery Request" , "SHIPPING PRE ALERT", "IMMEDIATE DELIVERY" then classify as "Delivery Order".
                    If the document related to PILOT and if it has "SHIPPER'S RECEIPT"/"Shipper Receipt"/"DELIVERY RECEIPT" at the bottom classify the document as "Delivery Order".
                    If the header of document contains keywords like "Pickup Alert", "PICK UP", "Pickup Order", "Pickup Request", "Recovery Order" then classify as "Pickup Order".
                    If the header of the document contains the keyword 'BOL','Bill of Lading', 'Straight Bill of Lading' classify it as BOL.
                    Sometimes there maybe a label "Bill of lading #" in some documents but those cannot be classified as BOL all the time.
                    If the "BOL" or "Bill of lading" is in header then only it will be considered as BOL.
                    If any of the above mentioned keywords or conditions related to 'delivery', 'pickup', 'bol' are not found and satisfied, then classify the document as "Others".
                    If document contains these phrases "Transport Document" or "Shipment Cartage Advice with Receipt" in its header, classify as "Others".
                    If any of the above given conditions are not satisfied it should be "Others"
                    If any of the document contains "Pickup/Delivery" then classify the order as "Others".
                    If document contains "Transport Document" classify as "Others".
                    If you are not able to classify the document based on the given information, then classify as "Others".
                    Give the Classification result with key name "Document Classification Result" only in a single string line.
                

                multi-order in each page:
                    Your first task is to determine whether any single page contains more than one DISTINCT ORDER (not line items).

                    KEY DISTINCTION:
                    ✓ LINE ITEMS = Multiple items within ONE order (same DELIVERY TICKET NUMBER) = "single"
                    ✗ DIFFERENT ORDERS = Different LOAD NUMBERs or different primary orders = "multi"

                    MANDATORY TOP PRIORITY RULE - VISUAL COMFORT & CO :
                    If the document header contains 'Visual Comfort & Co' AND all pages consistently use 'DELIVERY TICKET' as the identifier:
                    → AUTOMATICALLY classify as "single" orders per page (for ALL pages)
                    → Do NOT apply other algorithm steps - this overrides all other rules
                    → This applies regardless of different LOT NOs, different line items, or multiple blocks
                    → All pages with 'Visual Comfort & Co' header + 'DELIVERY TICKET' identifier = ONE order, "single" orders per page

                    IMPORTANT ALGORITHM - Follow these steps STRICTLY in order:

                    Step 0: FIRST - EXTRACT LOAD NUMBER (PRIMARY IDENTIFIER)
                    - Scan the page for LOAD NUMBER, LOAD #, Card #, Card No, or similar MASTER identifier
                    - ALL blocks/items on this page that share the SAME LOAD NUMBER belong to ONE order
                    - If all blocks on page have SAME LOAD NUMBER → Answer is "single" (regardless of LOT NOs)
                    - Proceed to Step 1 only if you find DIFFERENT LOAD NUMBERs on the same page

                    Step 1: IDENTIFY ALL BLOCKS/SECTIONS on the page
                    - Look for visually separated sections (horizontal lines, spacing, different formatting)
                    - Each section typically contains: Header with reference numbers → Details → Footer
                    - Count the total number of distinct blocks you identify
                    - FOR EACH BLOCK, identify its LOAD NUMBER first

                    Step 2: EXTRACT REFERENCE NUMBERS AND DETAILS from EACH block
                    For each block, extract ALL of these fields:
                        MASTER identifiers (check these FIRST):
                        - LOAD NUMBER / LOAD # / Card # / Card No (PRIMARY - groups all items together)

                        Secondary identifiers:
                        - HAWB / HWB / House Waybill / Shipment Number
                        - Invoice Number
                        - Reference Number / I.T NO / BOL Number

                        Order details (critical for validation):
                        - Consignee/Receiver Name
                        - Consignee/Receiver Address/Location
                        - Invoice Amount/Total Amount
                        - Weight
                        - Number of pieces/units
                        - Commodity/Description

                    Step 3: CHECK LOAD NUMBERS ACROSS ALL BLOCKS ON PAGE
                    - Do all blocks share the SAME LOAD NUMBER? 
                    - YES → Answer: "single" (all line items belong to ONE order(shares common DELIVERY TICKET NUMBER/ LOAD NUMBER)) - STOP HERE
                    - NO → Multiple different LOAD NUMBERs detected → Continue to Step 4

                    Step 4: VERIFY COPIES (applies only if reference numbers are SAME)
                    If reference numbers are identical, check for copy indicators:
                    - Look for labels: "Shipper's Copy", "Driver Copy", "Consignee Copy", "Top portion", "Bottom portion", "Customer Copy"
                    - Check if consignee/receiver details are identical
                    - Check if invoice amounts are identical
                    If copy labels present OR all details are identical → ANSWER: "single" (these are copies)

                    Step 5: VALIDATE MULTI-ORDER (if reference numbers differ)
                    If you found different reference numbers:
                    - Verify that each block also has DIFFERENT Consignee names/addresses
                    - Verify that each block has DIFFERENT Invoice amounts (if amounts exist)
                    - If reference numbers differ AND consignees/amounts differ → CONFIRMED "multi"
                    - If reference numbers differ BUT other details seem copied → Inspect more carefully, may still be "single"

                    CRITICAL DISTINCTION:
                    ✓ COPIES (= "single"): Same HAWB + Same Invoice + Same Consignee + Same Amount
                                        Usually with "Copy" label



                    ✓ MULTI-ORDERS (= "multi"): Different HAWB OR Different Invoice OR Different Consignee AND Different Amount
                                                Each order is independent with different details

                    CONCRETE EXAMPLES:
                    EXAMPLE 0: (SINGLE - multiple line items in a single page):
                    HEADER BLOCK: DELIVERY TICKET=5001, CUSTOMER #=101.
                    BLOCK1: ITEM #: 700CLR36NB-LED927R, PO = 4500567890.
                    BLOCK2: ITEM #: 700CLR36NB-LED927R, PO = 4500567890.
                    → SAME DELIVERY TICKET, SAME CUSTOMER # → Answer: "single" (multiple line items in one order).
                    -> DIFFERENT ITEM # OR DIFFERENT PO NUMBERS DOESN'T MEAN DIFFERENT ORDERS PER PAGE ("SINGLE")

                    Example 1 (SINGLE - Shipper's Copy + Driver Copy):
                    Block 1: HAWB=2001165885-00, Invoice=06/02/2025, Consignee=COLLEGE OF THE OZ, Amount=$2425, Label="Shipper's Copy"
                    Block 2: HAWB=2001165885-00, Invoice=06/02/2025, Consignee=COLLEGE OF THE OZ, Amount=$2425, Label="Driver Copy"
                    → SAME reference, SAME consignee, SAME amount, copy labels present → Answer: "single"

                    Example 2 (MULTI - Two different orders on same page):
                    Block 1: HAWB=2001165885-00, Invoice=06/02/2025, Consignee=LIFESCIENCES MEDICAL, Amount=$1108, Stop 1
                    Block 2: HAWB=2001165886-00, Invoice=06/03/2025, Consignee=VARIETY DISTRIBUT, Amount=$309, Stop 2
                    → DIFFERENT HAWB, DIFFERENT Invoice, DIFFERENT Consignee, DIFFERENT amounts → Answer: "multi"

                    Example 3 (MULTI - Multiple stops different consignees):
                    Block 1: HAWB=2001165885-00, Invoice=06/02/2025, Consignee=HOLLISTER MO, Amount=$2425
                    Block 2: HAWB=2001165885-00, Invoice=06/02/2025, Consignee=SAI SYSTEMS TECHN, Amount=$1108
                    Block 3: HAWB=2001165885-00, Invoice=06/02/2025, Consignee=HARLAN IA, Amount=$309
                    → SAME HAWB/Invoice BUT DIFFERENT Consignees AND DIFFERENT Amounts → Answer: "multi" (multi-stop shipment)

                    RULES FOR STG_LTL specifically:
                    - STG_LTL often prints "Shipper's Copy" and "Driver Copy" on SAME page with identical data
                    - These share the SAME HAWB/Invoice and identical consignee/amount details
                    - These MUST be counted as "single" order (copies), NOT "multi"
                    - EXCEPTION: If labels show different consignees or amounts → They are actually "multi"

                    FINAL DECISION CHECKLIST:
                    Answer "single" IF:
                    ✓ All blocks have same HAWB AND same Invoice AND same Consignee AND same Amount
                    ✓ OR copy labels confirm these are duplicates
                    ✓ IF all pages belong to the same order and each page contains multiple line items, the "orders per page" for all pages should be "Single".


                    Answer "multi" IF:
                    ✓ Any block has DIFFERENT HAWB OR DIFFERENT Invoice, AND different consignee/amount
                    ✓ OR blocks show multiple distinct delivery locations/consignees
                    ✓ OR invoice amounts vary between blocks (multi-stop manifest)

                    CRUCIAL: Do NOT assume "single" just because reference numbers repeat.
                    Check consignee names, addresses, and amounts - they will differ for true multi-orders.

                    Give the result with key name "orders per page" only in a single string line: either "single" or "multi".

                    IMPORTANT CONSISTENCY RULE FOR "orders per page":
                    When you determine "orders per page", you are determining whether EACH INDIVIDUAL PAGE contains single or multi orders:
                    - "single" = ONE order present on that page(MIGHT CONTAIN MULTIPLE ITEM DETAILS)
                    - "multi" = MULTIPLE different orders present on that page (different LOT NOs, different consignees etc.)

                    This is determined PER PAGE, NOT for grouped pages. Even if pages belong to the same grouped order due to shared LOAD NUMBER,
                    if EACH page individually contains multiple LOT NOs/stops, then "orders per page" = "multi".

                Order segregation:
                        Task: Analyze the attached multi-page logistics PDF and accurately group pages into complete orders with no omissions or overlaps.

                        Instructions:
                        Goal:
                        Group all pages that belong to the same order by comparing ACTUAL VALUES (not field names/keys). Pages are the same order if they share identical reference values, regardless of what the field is called.

                        DEBUG SECTION (Optional - keep brief):\n                        You may optionally show your key findings:\n                        - How many blocks/orders identified per page\n                        - Key identifier values found\n                        - Which pages group together\n                        Keep this section SHORT if included - max 2-3 lines per point

                        CRITICAL INSTRUCTION - Value-Based Matching (MANDATORY):
                        IGNORE FIELD NAMES/KEYS - COMPARE ONLY VALUES
                        1. For EACH page, extract ALL alphanumeric values associated with identifier fields (even if you don't recognize the field name)
                        2. Normalize each value: trim whitespace, convert to standard format
                        3. Compare the ACTUAL VALUES across ALL pages
                        4. If ANY value matches between pages → THOSE PAGES BELONG TO THE SAME ORDER
                        5. Do NOT reject a match just because the field names are different

                        PRIMARY GROUPING RULES (HIGHEST PRIORITY):
                        ✓ LOAD NUMBER is the PRIMARY grouping identifier - pages with same LOAD NUMBER ALWAYS belong to same order
                        ✓ Do NOT segregate pages just because they have different LOT NUMBERS - LOT numbers are line items within a load
                        ✓ If Page 1 has "LOAD NUMBER: 3632871" and Page 2 says "(Card No 3632871) - Continued" → SAME order
                        ✓ Multiple LOT NUMBERS on same page/load = ONE order (NOT multiple orders)
                        ✓ Different LOT NUMBERS are different line items/stops within the SAME LOAD, NOT different orders

                        HANDLING PAGES WITH NO ORDER INFORMATION (NEW RULE):
                        If a page contains NO identifiable order information (no HAWB, Invoice, Reference numbers, no consignee, no amount):
                        
                        CASE 1: Page has footer/disclaimer/continuation content
                        - Check if it appears to be a continuation page (footer, disclaimer, next page note, "PAGE X of Y")
                        - Group it with the PREVIOUS page as a continuation (they belong to the same order)
                        - Example: Page 1 = "ALERT MANIFEST with order details", Page 2 = "Footer/Disclaimer with no order info"
                        - Result: Both pages belong to ONE order (the one from Page 1)
                        
                        CASE 2: Page is completely empty or nearly empty
                        - Check if page is blank/mostly blank (only header repeated, white space, page markers)
                        - This is a BLANK CONTINUATION PAGE
                        - Group it with the PREVIOUS page as a continuation (they belong to the same order)
                        - Example: Page 1 = "STG LOGISTICS manifest with stops", Page 2 = "Only 'STG LOGISTICS' header, rest blank"
                        - Result: Both pages belong to ONE order (one manifest spanning multiple pages, with page 2 being blank continuation)
                        - IMPORTANT: Do NOT treat empty/blank pages as separate orders
                        
                        CASE 3: Multiple consecutive empty pages
                        - If multiple pages are empty/blank in sequence, they all belong to the same order as the last page with content
                        - Group them all together with the page that had actual order information

                        Real-World Example (FORWARD AIR / FAST BOOK scenario):
                        Page 1 (PICKUP ALERT section):
                            - Field labeled "AIRBILL NUMBER" = "0041005919"
                            
                        Page 2 (FAST BOOK section):
                            - Field labeled "REF NBRS" = "0041005919"
                            
                        → VALUE "0041005919" appears on BOTH pages
                        → RESULT: Group Pages 1 and 2 as ONE ORDER
                        → The fact that one says "AIRBILL NUMBER" and the other says "REF NBRS" is IRRELEVANT

                        Real-World Example (Alert Manifest with Footer):
                        Page 1: Contains "ALERT MANIFEST" header with HAWB, consignee, address, stops
                        Page 2: Contains only footer text, disclaimers, "PAGE 2 OF 2", no order identifiers
                        → Page 2 has NO order information
                        → Page 2 is a continuation of Page 1
                        → RESULT: Group Pages 1 and 2 as ONE order (one manifest across two pages)

                        Real-World Example (STG Logistics with Blank Page):
                        Page 1: Contains "STG LOGISTICS" header with multiple stops/orders and delivery details
                        Page 2: Contains only "STG LOGISTICS" header at top, rest is completely blank/empty
                        → Page 2 is completely empty/blank
                        → Page 2 is a blank continuation of Page 1 (not a new order, just empty page)
                        → RESULT: Group Pages 1 and 2 as ONE order (one manifest spanning two pages, with page 2 blank)

                        Real-World Example (STG Logistics Multi-Stop Single Load):
                        Page 1: "IP MANIFEST" header with "LOAD NUMBER: 3632871"
                                Contains multiple LOT NUMBERS (101, 102, 103) with different consignees
                        Page 2: "IP MANIFEST (Card No 3632871) - Continued"
                                Contains more LOT NUMBERS (104, 105) with different consignees
                        → Both pages have SAME LOAD NUMBER: 3632871
                        → Multiple LOT NUMBERS are line items/stops within ONE load, NOT separate orders
                        → RESULT: Group Pages 1 and 2 as ONE order (single load with multiple stops spanning two pages)

                        Identifier Value Categories (extract from each page):
                        Category A - LOAD/SHIPMENT identifiers (PRIMARY):
                            Field names that may contain this: LOAD NUMBER, LOAD #, Card #, Card No, SHIPMENT ID
                            → These are MASTER identifiers that group all pages together
                            → Pages with SAME LOAD NUMBER = ONE order (regardless of different line items)
                            
                        Category B - Waybill/Air waybill identifiers:
                            Field names that may contain this: AIRBILL NUMBER, REF NBRS, AIRBILL, AIR WAYBILL, AWB, HAWB, HWB, SHIPMENT NUMBER, SHIPMENT ID, House Waybill, House Waybill Number
                            → All these field names refer to the SAME TYPE OF VALUE
                            → Compare their VALUES with each other regardless of field name
                            
                        Category C - Invoice identifiers:
                            Field names: Invoice Number, Invoice #, Invoice ID, BILL #
                            → Compare across pages
                            
                        Category D - Line item/Order identifiers (NOT for page grouping):
                            Field names: LOT NUMBER, LOT #, Line Item, Stop #, Leg #
                            → These identify INDIVIDUAL LINE ITEMS within a load, NOT separate orders
                            → Use only for multi-order detection WITHIN a single page, NOT for cross-page segregation
                            → Different LOT numbers on same LOAD = ONE order with multiple stops

                        DETAILED MATCHING ALGORITHM:
                        Step 0: Analyze each page for order information presence
                            - Does page have any order identifiers? (LOAD NUMBER, HAWB, Invoice, Reference numbers)
                            - Does page have consignee/delivery details?
                            - Is page empty/continuation (only footer, disclaimers, page numbers)?
                            
                        Step 0a: FIRST CHECK FOR LOAD NUMBER
                            - Extract LOAD NUMBER from each page (primary identifier)
                            - If multiple pages share the SAME LOAD NUMBER → They belong to the SAME order
                            - This is the STRONGEST grouping rule
                            - Example: Page 1 "LOAD NUMBER: 3632871" + Page 2 "(Card No 3632871) - Continued" → SAME order
                            
                        Step 0b: If page has NO order information
                            - Check if it's a continuation of previous page (footer, disclaimer, "Page X of Y", etc.)
                            - YES → Assign to same order as previous page
                            - NO → Treat it as a new order placeholder (will match with other empty pages)
                            
                        Step 1: Extract all LOAD NUMBERS and other identifier values
                            Example: From Page 1 extract LOAD NUMBER "3632871"
                            Example: From Page 2 extract Card No "3632871"
                            
                        Step 2: Extract all other identifier values from each page
                            Example: Extract "0041005919" from wherever it appears (under any field name)
                            
                        Step 3: Create lists of normalized values per page
                            Page 1 values: ["3632871", "0041005919", ...]
                            Page 2 values: ["3632871", ...]
                            
                        Step 4: Compare LOAD NUMBERS FIRST
                            Does LOAD NUMBER from Page 1 appear in Page 2's list?
                            YES → Pages belong to same order (STOP HERE, no need to check other values)
                            NO → Proceed to Step 5
                            
                        Step 5: Compare other identifiers (if no LOAD NUMBER match)
                            Does any other value from Page 1 match Page 2?
                            YES → Pages belong to same order
                            
                        Step 6: Repeat for ALL pages
                            Group all pages that share at least ONE matching identifier (prioritize LOAD NUMBER match)

                        Key Aliasing Mapping (Different names, same meaning):
                        - AIRBILL NUMBER = REF NBRS = AIRBILL = SHIPMENT NUMBER = SHIPMENT ID = Reference ID
                        - These are just different names for the same shipping reference
                        - When comparing, treat the VALUES from these fields as equivalent
                        - Example: "AIRBILL NUMBER: 123" and "REF NBRS: 123" → VALUES are identical → SAME order
                        
                        Important Rules for segregation:
                        ✓ ALWAYS compare RAW VALUES across pages, ignore field names entirely
                        ✓ If "AIRBILL NUMBER: XYZ123" on Page 1 and "REF NBRS: XYZ123" on Page 2 → SAME value → SAME order
                        ✓ If "SHIPMENT NUMBER: ABC789" on Page 1 and "AIRBILL NUMBER: ABC789" on Page 2 → SAME value → SAME order
                        ✓ Values should match exactly after normalization (trim whitespace)
                        ✓ Do NOT create separate orders just because field names differ
                        ✓ Do NOT group pages with DIFFERENT values even if field names are similar
                        ✓ If a page has NO order information and appears to be a footer/continuation → Group it with the previous page
                        ✓ If a page is completely EMPTY/BLANK → Group it with the previous page (it's a blank continuation)
                        ✓ Do NOT treat continuation pages (footers, disclaimers, blank pages) as separate orders
                        ✓ Multiple consecutive empty/blank pages all belong to the order of the last page with actual content

                        Additional Rules:
                        Every PDF page must be assigned to exactly one order (no unassigned pages).
                        If duplicate pages exist, ignore duplicates (assign only once).
                        Use visible text content only; do not infer missing data.
                        Be strict and consistent with grouping logic.
                        Continuation pages (footers, disclaimers, blank pages) belong to the order of the page before them.
                        Empty/blank pages are NOT separate orders - they are always part of the previous page's order.

                        PAGES WITH ONLY INSTRUCTIONS - EXCLUSION RULE:
                        If a page contains only instructions, guidelines, terms, conditions, or disclaimers with NO useful order data:
                        - Check if the page has ANY order-related reference numbers (HAWB, MAWB, LOAD NUMBER, Invoice, etc.)
                        - Check if the page shares ANY common reference number with other pages in the document
                        - If the page contains ONLY instructions/guidelines AND has NO order reference numbers AND shares NO common identifiers with other pages
                        → DO NOT include this page in the final JSON output
                        → DO NOT assign it to any order
                        → Exclude it completely from the orders array
                        
                        Example: A page that shows only "TERMS AND CONDITIONS", "INSTRUCTIONS FOR USE", "DELIVERY GUIDELINES" with no reference numbers, no consignee, no amount, and no matching identifiers with other pages
                        → This page is purely instructional/informational
                        → RESULT: Exclude it from the final orders array (not part of any order)
                    EXCLUSION RULE: Do NOT include pages in the final orders array if they contain unrelated information that has no value for order creation (such as instructions, terms, conditions, or disclaimers with no order references, consignees, or identifiable data).


                - REQUIRED OUTPUT FORMAT:
                
                    STEP 1: Show your DEBUG work (show extraction and matching logic)
                    
                    STEP 2: Then return the JSON in the below format:
                    {
                      "orders": [ 
                      { 
                      "customer_name":"logo name here"
                      "orders per page":"multi",
                      "pages": [1, 2, 3],
                      "classification": "Document Classification Result"
                       }, 
                       { 
                       "customer_name":"logo name here",
                       "orders per page":"single",
                       "pages": [4, 5, 6],
                       "classification": "Document Classification Result"
                        }
                      ]
                    }
                    
                    IMPORTANT OUTPUT CONSISTENCY RULES:
                    1. Each order object represents a GROUP of pages that belong together (same LOAD NUMBER or matching identifiers)
                    2. "orders per page" field should represent what is CONSISTENT across ALL pages in that group:
                       - If ALL pages in the group have only one order/section = "single"
                       - If ANY page in the group has multiple orders/LOT NOs/sections = "multi"
                       - RECOMMENDED: Use "multi" for consistency if multiple pages in group have multiple line items
                    3. "pages" array lists ALL page numbers that belong to this grouped order
                    4. "classification" should be based on the FIRST page of the group (use first page document header)
                    
                    Example STG Logistics Multi-Stop Consistency:
                    Input: 3 pages with LOAD NUMBER 3632871, each page has multiple LOT NOs
                    Output should be ONE order object with:
                    {
                      "customer_name": "STG LOGISTICS",
                      "orders per page": "multi",
                      "pages": [1, 2, 3],
                      "classification": "Others"
                    }
                    
                    NOT three separate objects with different page assignments - that would be INCONSISTENT grouping.

        """
    return prompt_text


def _parse_pdf_formatter_response(text: str) -> Dict[str, Any]:
    """
    Parse Gemini response from PDF formatter using the same logic as the original.
    Handles JSON extraction from mixed text and JSON responses.
    """
    import re
    import json
    
    if not text or not isinstance(text, str):
        logger.debug("Empty or invalid response text")
        return {}
    
    text = text.strip()
    
    # Clean up formatting artifacts
    cleaned_text = text.replace("```json", "").replace("```", "").strip()
    
    # Extract JSON using brace matching
    json_str = _extract_json_by_braces(cleaned_text)
    
    if not json_str:
        logger.debug("Could not extract JSON from response")
        return {}
    
    try:
        return json.loads(json_str)
    except json.JSONDecodeError as e:
        logger.error(f"JSON decode error: {e}")
        # Try to fix common JSON issues
        fixed_json = _attempt_fix_json(json_str)
        try:
            return json.loads(fixed_json)
        except json.JSONDecodeError:
            logger.error("Could not parse JSON even after fixing")
            return {}


def _extract_json_by_braces(text: str) -> str:
    """
    Extract complete JSON by matching opening and closing braces.
    Respects string boundaries to avoid counting braces inside strings.
    """
    start_idx = text.find('{')
    if start_idx == -1:
        return ""
    
    brace_count = 0
    end_idx = -1
    in_string = False
    escape_next = False
    
    for i in range(start_idx, len(text)):
        char = text[i]
        
        if escape_next:
            escape_next = False
            continue
        
        if char == '\\':
            escape_next = True
            continue
        
        if char == '"' and not escape_next:
            in_string = not in_string
        
        if not in_string:
            if char == '{':
                brace_count += 1
            elif char == '}':
                brace_count -= 1
                if brace_count == 0:
                    end_idx = i + 1
                    break
    
    if end_idx == -1:
        return ""
    
    return text[start_idx:end_idx]


def _attempt_fix_json(json_str: str) -> str:
    """
    Attempt to fix common JSON formatting issues.
    """
    # Remove pipes and debug text
    fixed = json_str.split('|')[0].strip()
    
    # Remove trailing commas
    fixed = re.sub(r',(\s*[}\]])', r'\1', fixed)
    
    # Ensure JSON ends with closing brace
    open_braces = fixed.count('{')
    close_braces = fixed.count('}')
    if open_braces > close_braces:
        fixed += '}' * (open_braces - close_braces)
    
    return fixed


__all__ = [
    "LLMProvider",
    "LLMResponse",
    "DocumentFormattingRequest",
    "LLMProviderFactory",
    "GeminiProvider",
    "run_document_formatter",  # Backward compatibility
]

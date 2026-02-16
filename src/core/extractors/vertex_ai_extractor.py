"""
Vertex AI Extraction Orchestrator
Orchestrates the extraction workflow for PDFs using Vertex AI.
Handles both single-pass and parallel page-by-page extraction.
"""

import json
import logging
import concurrent.futures
from typing import Dict, List, Tuple
from pydantic import BaseModel
from langgraph.graph import StateGraph, END

from src.core.extractors.vertex_ai_agent import VertexAIAnalysisAgent
from src.core.processing.pdf_utils import (
    get_pdf_page_count,
    split_pdf_to_pages,
    cleanup_temp_files,
    merge_extraction_results,
    parse_json_output,
)

# Configure logging
logger = logging.getLogger(__name__)

# Configuration constants
PAGE_BY_PAGE_THRESHOLD = 5
MAX_PARALLEL_WORKERS = 5


class DataExplanationState(BaseModel):
    """State model for data extraction workflow"""

    pdf_path: str = ""
    output: str = ""

    class Config:
        arbitrary_types_allowed = True


class DataExtraction:
    """Data extraction workflow node"""

    def __init__(
        self,
        system_prompt: str,
        organization_code: str,
        schema: Dict,
        orders_per_page: str,
    ):
        """
        Initialize the data extraction node.

        Args:
            system_prompt (str): System prompt for extraction
            organization_code (str): Organization identifier
            schema (Dict): Output schema
            orders_per_page (str): "single" or "multi" order processing mode
        """
        self.agent = VertexAIAnalysisAgent(system_prompt, organization_code, schema)
        self.orders_per_page = orders_per_page

    def __call__(self, state: DataExplanationState) -> Dict:
        """
        Execute extraction workflow.

        Args:
            state (DataExplanationState): Current workflow state

        Returns:
            Dict: State with extraction output
        """
        pdf_output_data = self.agent.generate_response(state.pdf_path)

        # Handle multi vs single JSON structure
        if self.orders_per_page == "multi":
            opening_brace_index = pdf_output_data.find("[")
            if opening_brace_index != -1:
                pdf_output_data = pdf_output_data[opening_brace_index:].replace("```", "")
            else:
                logger.warning("Opening brace '[' not found in the JSON data.")
            return {"output": pdf_output_data}
        else:
            opening_brace_index = pdf_output_data.find("{")
            if opening_brace_index != -1:
                pdf_output_data = pdf_output_data[opening_brace_index:].replace("```", "")
            else:
                logger.warning("Opening brace '{' not found in the JSON data.")
            return {"output": pdf_output_data}


def extract_page_items(
    agent: VertexAIAnalysisAgent, page_path: str, page_num: int, is_first: bool
) -> Dict:
    """
    Extract items from a single page.

    Args:
        agent (VertexAIAnalysisAgent): Analysis agent instance
        page_path (str): Path to the page PDF
        page_num (int): Page number
        is_first (bool): Whether this is the first page

    Returns:
        Dict: Extracted items data
    """
    raw_output = agent.generate_response_for_page(
        page_path, page_num, is_first_page=is_first
    )
    return parse_json_output(raw_output)


def _extract_parallel_pages(
    agent: VertexAIAnalysisAgent,
    page_paths: List[str],
    page_count: int,
) -> Tuple[List[Dict], Dict]:
    """
    Process remaining pages in parallel after first page.

    Args:
        agent (VertexAIAnalysisAgent): Analysis agent
        page_paths (List[str]): List of all page file paths
        page_count (int): Total number of pages

    Returns:
        Tuple[List[Dict], Dict]: Aggregated results and base result
    """
    all_results = []

    # Step 1: Process first page to get base structure (must be sequential)
    logger.info(f"Processing page 1/{page_count} (base structure)")
    base_result = extract_page_items(agent, page_paths[0], 1, is_first=True)
    base_items = base_result.get("items_details", [])
    logger.info(f"Page 1: extracted {len(base_items)} items")
    all_results.append(base_result)

    # Step 2: Process remaining pages in parallel
    if len(page_paths) > 1:
        remaining_pages = [(page_paths[i], i + 1) for i in range(1, len(page_paths))]
        logger.info(
            f"Processing pages 2-{page_count} in parallel (max {MAX_PARALLEL_WORKERS} workers)"
        )

        def process_page(args):
            page_path, page_num = args
            result = extract_page_items(agent, page_path, page_num, is_first=False)
            items = result.get("items_details", [])
            return (page_num, result, len(items))

        with concurrent.futures.ThreadPoolExecutor(
            max_workers=MAX_PARALLEL_WORKERS
        ) as executor:
            futures = {
                executor.submit(process_page, args): args for args in remaining_pages
            }

            for future in concurrent.futures.as_completed(futures):
                page_num, result, items_count = future.result()
                is_last = page_num == page_count

                # Skip last page if it has no items (likely signature page)
                if is_last and items_count == 0:
                    logger.info(
                        f"Page {page_num} has no items (likely signature page), skipping"
                    )
                    continue

                all_results.append(result)
                logger.info(f"Page {page_num}: extracted {items_count} items")

    return all_results, base_result


def _extract_single_pass(
    schema: Dict,
    system_prompt: str,
    organization_code: str,
    pdf_path: str,
    orders_per_page: str,
) -> Dict:
    """
    Execute single-pass extraction workflow.

    Args:
        schema (Dict): Output schema
        system_prompt (str): System prompt
        organization_code (str): Organization code
        pdf_path (str): PDF file path
        orders_per_page (str): Processing mode

    Returns:
        Dict: Extraction result with output key
    """
    logger.debug("Using single-pass extraction")
    workflow = StateGraph(DataExplanationState)
    extraction_node = DataExtraction(
        system_prompt, organization_code, schema, orders_per_page
    )
    workflow.add_node("start process", extraction_node)
    workflow.set_entry_point("start process")
    workflow.add_edge("start process", END)
    agent_graph = workflow.compile()
    initial_state = DataExplanationState(pdf_path=pdf_path)
    result = agent_graph.invoke(initial_state)
    return result


def _extract_page_by_page(
    schema: Dict, system_prompt: str, organization_code: str, pdf_path: str
) -> Dict:
    """
    Execute parallel page-by-page extraction workflow.

    Args:
        schema (Dict): Output schema
        system_prompt (str): System prompt
        organization_code (str): Organization code
        pdf_path (str): PDF file path

    Returns:
        Dict: Extraction result with output key
    """
    logger.info(f"Using PARALLEL page-by-page extraction")
    agent = VertexAIAnalysisAgent(system_prompt, organization_code, schema)
    page_paths = split_pdf_to_pages(pdf_path)
    page_count = len(page_paths)

    try:
        all_results, base_result = _extract_parallel_pages(agent, page_paths, page_count)

        # Merge all results
        if base_result:
            final_result = merge_extraction_results(all_results, base_result)
            total_items = len(final_result.get("items_details", []))
            logger.info(f"Total items extracted: {total_items}")
            return {"output": json.dumps(final_result)}
        else:
            logger.error("No base result from first page")
            return {"output": "{}"}
    finally:
        cleanup_temp_files(page_paths)


def extract_document(
    schema: Dict,
    system_prompt: str,
    organization_code: str,
    pdf_path: str,
    orders_per_page: str = "single",
) -> str:
    """
    Extract data from a PDF document using Vertex AI.

    Supports both single-pass and parallel page-by-page extraction.
    Page-by-page extraction is used for documents with more than
    PAGE_BY_PAGE_THRESHOLD pages (currently enabled for VC organization only).

    Args:
        schema (Dict): JSON schema for output validation
        system_prompt (str): System prompt for extraction
        organization_code (str): Organization identifier
        pdf_path (str): Path to the PDF to process
        orders_per_page (str): "single" or "multi" processing mode

    Returns:
        str: JSON string containing extracted data

    Raises:
        FileNotFoundError: If PDF file not found
        Exception: If extraction fails
    """
    page_count = get_pdf_page_count(pdf_path)

    # Determine extraction strategy
    use_page_by_page = (
        page_count > PAGE_BY_PAGE_THRESHOLD
        and orders_per_page != "multi"
        and organization_code.lower() == "vc"
    )

    if use_page_by_page:
        result = _extract_page_by_page(
            schema, system_prompt, organization_code, pdf_path
        )
    else:
        result = _extract_single_pass(
            schema, system_prompt, organization_code, pdf_path, orders_per_page
        )

    return result["output"]

"""Keyword, technical term, definition, formula, and concept extraction."""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field

from config import load_config
from modules.gemini_client import GeminiAPIError, call_with_retry, get_gemini_client


class KeywordExtractionError(Exception):
    """Raised when keyword and definition extraction fails."""


class ExtractedDefinition(BaseModel):
    """A technical term or keyword with its definition."""

    term: str = Field(description="Keyword or technical term")
    definition: str = Field(description="Concise, accurate definition from the lecture")
    category: str = Field(
        default="Concept",
        description="Category such as 'Technical Term', 'Concept', 'Person/Entity', or 'Keyword'",
    )


class FormulaItem(BaseModel):
    """A mathematical, scientific, or logical formula mentioned in the lecture."""

    name: str = Field(description="Name or purpose of the formula")
    expression: str = Field(description="Formula expression in plain text or Unicode math")
    explanation: str = Field(description="Brief explanation of variables and meaning")


class ExtractedKnowledge(BaseModel):
    """Structured extraction of keywords, terms, definitions, formulas, and entities."""

    keywords: List[str] = Field(description="Core keywords and tags from the lecture")
    technical_terms: List[ExtractedDefinition] = Field(
        description="Technical terms and their definitions"
    )
    formulas: List[FormulaItem] = Field(
        default_factory=list,
        description="Formulas or equations mentioned in the lecture (empty list if none)",
    )
    important_names_and_concepts: List[str] = Field(
        description="Important people, theorems, frameworks, algorithms, or named concepts"
    )


def extract_keywords_and_definitions(
    transcript: str,
    *,
    notes_context: Optional[str] = None,
    api_key: Optional[str] = None,
) -> ExtractedKnowledge:
    """Extract keywords, technical terms, definitions, formulas, and named concepts."""
    cleaned = (transcript or "").strip()
    if not cleaned:
        raise KeywordExtractionError("Cannot extract keywords from an empty transcript.")

    cfg = load_config()
    try:
        client = get_gemini_client(api_key)
    except GeminiAPIError as exc:
        raise KeywordExtractionError(str(exc)) from exc

    context_block = f"\n\nSTRUCTURED NOTES CONTEXT:\n{notes_context}" if notes_context else ""
    prompt = (
        "Extract key academic knowledge from the lecture transcript below.\n"
        "Requirements:\n"
        "- Extract important keywords, technical terms with clear definitions, any formulas/equations "
        "(leave formulas empty if none are discussed), and important names/concepts.\n"
        "- Ground everything strictly in the lecture content; do not invent definitions or formulas.\n\n"
        f"LECTURE TRANSCRIPT:\n{cleaned}{context_block}"
    )

    try:
        response = call_with_retry(
            lambda: client.interactions.create(
                model=cfg.llm_model,
                input=prompt,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": ExtractedKnowledge.model_json_schema(),
                },
            )
        )
    except GeminiAPIError as exc:
        raise KeywordExtractionError(str(exc)) from exc

    raw = (getattr(response, "output_text", None) or "").strip()
    if not raw:
        raise KeywordExtractionError("The AI model returned an empty response during keyword extraction.")

    try:
        return ExtractedKnowledge.model_validate_json(raw)
    except Exception as exc:
        raise KeywordExtractionError(f"Failed to parse extracted keywords: {exc}") from exc

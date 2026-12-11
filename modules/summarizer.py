"""Structured lecture notes generation using Gemini and Pydantic."""

from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from config import load_config
from modules.gemini_client import GeminiAPIError, call_with_retry, get_gemini_client

SummaryLength = Literal["Short", "Medium", "Detailed"]


class SummarizerError(Exception):
    """Raised when lecture note generation fails."""


class TopicSection(BaseModel):
    """A main topic with its detailed explanation."""

    topic: str = Field(description="Concise heading for the topic")
    explanation: str = Field(description="Detailed explanation grounded in the lecture")


class DefinitionItem(BaseModel):
    """A key term and its definition."""

    term: str = Field(description="Term or concept name")
    definition: str = Field(description="Clear definition grounded in the lecture")


class LectureNotes(BaseModel):
    """Structured lecture notes covering all 9 required sections."""

    lecture_title: str = Field(description="Clear, descriptive title for the lecture")
    short_overview: str = Field(description="Concise overview of the lecture")
    main_topics: List[str] = Field(description="Ordered list of main topics covered")
    detailed_explanations: List[TopicSection] = Field(
        description="Topic-by-topic detailed explanations"
    )
    important_definitions: List[DefinitionItem] = Field(
        description="Important definitions introduced in the lecture"
    )
    key_points: List[str] = Field(description="High-yield takeaway bullet points")
    technical_terminology: List[str] = Field(
        description="Technical terms, acronyms, and domain vocabulary"
    )
    examples: List[str] = Field(
        description="Concrete examples, analogies, or case studies from the lecture"
    )
    conclusion: str = Field(description="Closing synthesis and key wrap-up")


_LENGTH_GUIDANCE = {
    "Short": (
        "Keep the notes concise and high-yield: 2-3 sentence overview, 3-5 bullet key points, "
        "brief 1-paragraph explanations per topic."
    ),
    "Medium": (
        "Provide balanced, well-structured university-level notes: clear overview, thorough "
        "multi-sentence explanations per topic, 5-8 key points, and relevant examples."
    ),
    "Detailed": (
        "Provide comprehensive, in-depth study notes: thorough overview, extensive multi-paragraph "
        "explanations per topic, all definitions, 8-12 key points, detailed examples, and full terminology."
    ),
}


def generate_lecture_notes(
    transcript: str,
    *,
    summary_length: SummaryLength = "Medium",
    language_label: str = "Auto-detected",
    api_key: Optional[str] = None,
) -> LectureNotes:
    """Generate structured LectureNotes from a lecture transcript."""
    cleaned = (transcript or "").strip()
    if not cleaned:
        raise SummarizerError("Cannot generate notes from an empty transcript.")

    if summary_length not in _LENGTH_GUIDANCE:
        summary_length = "Medium"

    cfg = load_config()
    try:
        client = get_gemini_client(api_key)
    except GeminiAPIError as exc:
        raise SummarizerError(str(exc)) from exc

    prompt = (
        "You are an expert academic note-taker and educator.\n"
        f"Summary depth: {summary_length}. {_LENGTH_GUIDANCE[summary_length]}\n"
        f"Detected lecture language: {language_label}.\n\n"
        "Instructions:\n"
        "- Ground every statement strictly in the provided lecture transcript. Do not invent facts.\n"
        "- If the transcript is in Kannada or Kannada-English mixed, preserve technical terms in English "
        "and provide clear explanations (preserving Kannada terms where helpful).\n"
        "- Fill every field of the JSON schema accurately.\n\n"
        f"LECTURE TRANSCRIPT:\n{cleaned}"
    )

    try:
        response = call_with_retry(
            lambda: client.interactions.create(
                model=cfg.llm_model,
                input=prompt,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": LectureNotes.model_json_schema(),
                },
            )
        )
    except GeminiAPIError as exc:
        raise SummarizerError(str(exc)) from exc

    raw = (getattr(response, "output_text", None) or "").strip()
    if not raw:
        raise SummarizerError("The AI model returned an empty response while generating notes.")

    try:
        return LectureNotes.model_validate_json(raw)
    except Exception as exc:
        raise SummarizerError(f"Failed to parse structured lecture notes: {exc}") from exc

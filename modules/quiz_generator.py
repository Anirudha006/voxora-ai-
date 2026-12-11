"""Interactive MCQ quiz generator grounded in lecture transcript and notes."""

from __future__ import annotations

import random
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from config import load_config
from modules.gemini_client import GeminiAPIError, call_with_retry, get_gemini_client

QuizDifficulty = Literal["Easy", "Medium", "Hard"]
ALLOWED_QUESTION_COUNTS = (5, 10, 15, 20)


class QuizGenerationError(Exception):
    """Raised when quiz generation or validation fails."""


class QuizQuestion(BaseModel):
    """A single multiple-choice question with 4 options and an explanation."""

    question: str = Field(description="Clear MCQ question grounded in the lecture")
    options: List[str] = Field(
        min_length=4,
        max_length=4,
        description="Exactly four distinct answer choices",
    )
    correct_index: int = Field(
        ge=0,
        le=3,
        description="0-based index (0..3) of the single correct option",
    )
    explanation: str = Field(
        description="Clear explanation of why the correct answer is right based on the lecture"
    )
    difficulty: QuizDifficulty = Field(description="Difficulty level: Easy, Medium, or Hard")

    @field_validator("options")
    @classmethod
    def _validate_options(cls, opts: List[str]) -> List[str]:
        cleaned = [o.strip() for o in opts if o and o.strip()]
        if len(cleaned) != 4:
            raise ValueError("Each question must have exactly 4 non-empty options.")
        return cleaned


class QuizSet(BaseModel):
    """Complete generated quiz."""

    title: str = Field(description="Quiz title matching the lecture")
    difficulty: QuizDifficulty = Field(description="Target difficulty level")
    questions: List[QuizQuestion] = Field(description="List of generated MCQs")


def randomize_quiz(quiz: QuizSet, seed: Optional[int] = None) -> QuizSet:
    """Return a copy of QuizSet with randomized question order."""
    rng = random.Random(seed)
    shuffled = list(quiz.questions)
    rng.shuffle(shuffled)
    return QuizSet(title=quiz.title, difficulty=quiz.difficulty, questions=shuffled)


def calculate_quiz_score(quiz: QuizSet, user_answers: dict[int, int]) -> dict:
    """Compute score, percentage, and per-question review details."""
    total = len(quiz.questions)
    correct_count = 0
    details = []
    for idx, q in enumerate(quiz.questions):
        chosen = user_answers.get(idx)
        is_correct = chosen == q.correct_index
        if is_correct:
            correct_count += 1
        details.append(
            {
                "index": idx,
                "question": q.question,
                "options": q.options,
                "chosen_index": chosen,
                "correct_index": q.correct_index,
                "is_correct": is_correct,
                "explanation": q.explanation,
            }
        )
    pct = (correct_count / total * 100.0) if total > 0 else 0.0
    return {
        "total": total,
        "correct": correct_count,
        "incorrect": total - correct_count,
        "percentage": round(pct, 1),
        "details": details,
    }


def generate_quiz(
    transcript: str,
    *,
    notes_summary: Optional[str] = None,
    num_questions: int = 5,
    difficulty: QuizDifficulty = "Medium",
    randomize: bool = True,
    api_key: Optional[str] = None,
) -> QuizSet:
    """Generate a grounded MCQ QuizSet from lecture transcript and notes."""
    cleaned = (transcript or "").strip()
    if not cleaned:
        raise QuizGenerationError("Cannot generate a quiz from an empty transcript.")

    if num_questions not in ALLOWED_QUESTION_COUNTS:
        raise QuizGenerationError(
            f"Unsupported question count {num_questions}. Choose from {ALLOWED_QUESTION_COUNTS}."
        )

    cfg = load_config()
    try:
        client = get_gemini_client(api_key)
    except GeminiAPIError as exc:
        raise QuizGenerationError(str(exc)) from exc

    notes_block = f"\n\nLECTURE NOTES:\n{notes_summary}" if notes_summary else ""
    prompt = (
        f"Generate exactly {num_questions} multiple-choice questions at '{difficulty}' difficulty "
        "based strictly on the lecture content below.\n\n"
        "Rules:\n"
        "- Every question, option, correct answer, and explanation MUST be grounded in the lecture.\n"
        "- Do NOT invent outside facts.\n"
        "- Each question must have exactly 4 plausible options and 1 unambiguously correct answer.\n"
        "- Provide a concise, helpful explanation for every answer.\n"
        "- Set each question's difficulty field to "
        f"'{difficulty}'.\n\n"
        f"LECTURE TRANSCRIPT:\n{cleaned}{notes_block}"
    )

    try:
        response = call_with_retry(
            lambda: client.interactions.create(
                model=cfg.llm_model,
                input=prompt,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": QuizSet.model_json_schema(),
                },
            )
        )
    except GeminiAPIError as exc:
        raise QuizGenerationError(str(exc)) from exc

    raw = (getattr(response, "output_text", None) or "").strip()
    if not raw:
        raise QuizGenerationError("The AI model returned an empty response while generating the quiz.")

    try:
        quiz = QuizSet.model_validate_json(raw)
    except Exception as exc:
        raise QuizGenerationError(f"Failed to parse generated quiz: {exc}") from exc

    if not quiz.questions:
        raise QuizGenerationError("The AI model returned zero quiz questions.")

    return randomize_quiz(quiz) if randomize else quiz

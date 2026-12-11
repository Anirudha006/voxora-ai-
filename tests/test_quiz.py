"""Tests for MCQ quiz generation, validation, randomization, scoring, and Quiz PDF export."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import fitz
import pytest

from modules.pdf_generator import generate_quiz_pdf
from modules.quiz_generator import (
    QuizGenerationError,
    QuizQuestion,
    QuizSet,
    calculate_quiz_score,
    generate_quiz,
    randomize_quiz,
)


def _sample_quiz(n: int = 5) -> QuizSet:
    questions = [
        QuizQuestion(
            question=f"Question {i + 1}: What is concept {i + 1}?",
            options=["Option A", "Option B", "Option C", "Option D"],
            correct_index=i % 4,
            explanation=f"Option {['A', 'B', 'C', 'D'][i % 4]} is explained in the lecture.",
            difficulty="Medium",
        )
        for i in range(n)
    ]
    return QuizSet(title="AI Lecture Quiz", difficulty="Medium", questions=questions)


def test_generate_quiz_mocked(monkeypatch):
    sample = _sample_quiz(5)
    mock_client = MagicMock()
    mock_client.interactions.create.return_value = SimpleNamespace(
        output_text=sample.model_dump_json()
    )
    monkeypatch.setattr("modules.quiz_generator.get_gemini_client", lambda key=None: mock_client)

    quiz = generate_quiz("Lecture transcript content.", num_questions=5, difficulty="Medium", randomize=False)
    assert len(quiz.questions) == 5
    assert quiz.questions[0].question == sample.questions[0].question


def test_generate_quiz_rejects_invalid_count():
    with pytest.raises(QuizGenerationError, match="Unsupported question count"):
        generate_quiz("Valid transcript.", num_questions=7)


def test_randomize_quiz_preserves_all_questions():
    quiz = _sample_quiz(10)
    shuffled = randomize_quiz(quiz, seed=42)
    assert len(shuffled.questions) == 10
    assert {q.question for q in shuffled.questions} == {q.question for q in quiz.questions}


def test_calculate_quiz_score():
    quiz = _sample_quiz(5)
    answers = {i: quiz.questions[i].correct_index for i in range(3)}
    answers[3] = (quiz.questions[3].correct_index + 1) % 4
    answers[4] = (quiz.questions[4].correct_index + 1) % 4
    summary = calculate_quiz_score(quiz, answers)
    assert summary["total"] == 5
    assert summary["correct"] == 3
    assert summary["incorrect"] == 2
    assert summary["percentage"] == 60.0


def test_quiz_pdf_export():
    quiz = _sample_quiz(5)
    pdf_bytes = generate_quiz_pdf(quiz=quiz, language="English")
    assert pdf_bytes.startswith(b"%PDF")
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    text = "\n".join(page.get_text() for page in doc)
    assert "AI Lecture Quiz" in text
    assert "Answer Key" in text

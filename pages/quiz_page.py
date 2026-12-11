"""Quiz Generator page: MCQ generation, interactive quiz, scoring, and Quiz PDF export."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from modules.database import DatabaseError, save_lecture, update_lecture
from modules.pdf_generator import PDFGenerationError, generate_quiz_pdf
from modules.quiz_generator import (
    ALLOWED_QUESTION_COUNTS,
    QuizGenerationError,
    calculate_quiz_score,
    generate_quiz,
    randomize_quiz,
)
from modules.ui_helpers import get_active_api_key, render_badge, render_metric_card


def render_quiz_page() -> None:
    """Render MCQ quiz configuration, interactive test, answer review, and PDF export."""
    st.markdown("## Quiz Generator")

    transcript = (st.session_state.get("transcript") or "").strip()
    if not transcript:
        st.info(
            "No active lecture transcript found. Transcribe an audio lecture in **New Transcription** "
            "or open a saved lecture from **History** first."
        )
        return

    c1, c2, c3, c4 = st.columns([1, 1, 1, 1.3])
    with c1:
        num_questions = st.selectbox("Questions", options=list(ALLOWED_QUESTION_COUNTS), index=0)
    with c2:
        difficulty = st.selectbox("Difficulty", options=["Easy", "Medium", "Hard"], index=1)
    with c3:
        st.write("")
        st.write("")
        randomize_order = st.checkbox("Randomize order", value=True)
    with c4:
        st.write("")
        btn_label = "Regenerate Quiz" if st.session_state.get("quiz") else "Generate Quiz"
        if st.button(btn_label, type="primary", use_container_width=True):
            notes = st.session_state.get("notes")
            notes_summary = notes.short_overview if notes else None
            with st.spinner(f"Generating {num_questions} {difficulty.lower()} MCQs..."):
                try:
                    quiz = generate_quiz(
                        transcript,
                        notes_summary=notes_summary,
                        num_questions=num_questions,
                        difficulty=difficulty,
                        randomize=randomize_order,
                        api_key=get_active_api_key(),
                    )
                    st.session_state.quiz = quiz
                    st.session_state.quiz_answers = {}
                    st.session_state.quiz_submitted = False

                    if st.session_state.active_lecture_id:
                        update_lecture(
                            st.session_state.active_lecture_id,
                            quiz_json=quiz.model_dump_json(),
                        )
                    else:
                        st.session_state.active_lecture_id = save_lecture(
                            lecture_title=st.session_state.lecture_title or quiz.title,
                            uploaded_filename=st.session_state.uploaded_filename or "lecture",
                            transcript=transcript,
                            detected_language=st.session_state.detected_language or "Unknown",
                            quiz_json=quiz.model_dump_json(),
                        )
                    st.success(f"Generated {len(quiz.questions)} questions!")
                except (QuizGenerationError, DatabaseError) as exc:
                    st.error(str(exc))

    quiz = st.session_state.get("quiz")
    if quiz is None:
        st.warning("Configure options above and click **Generate Quiz** to start.")
        return

    st.divider()

    top_left, top_mid, top_right = st.columns([2.5, 1, 1.3])
    with top_left:
        st.markdown(f"### {quiz.title}")
        st.markdown(
            render_badge(f"Difficulty: {quiz.difficulty}", "amber")
            + render_badge(f"{len(quiz.questions)} Questions"),
            unsafe_allow_html=True,
        )
    with top_mid:
        if st.button("Shuffle Questions", use_container_width=True):
            st.session_state.quiz = randomize_quiz(quiz)
            st.session_state.quiz_answers = {}
            st.session_state.quiz_submitted = False
            st.rerun()
    with top_right:
        safe_stem = Path(st.session_state.get("uploaded_filename") or "lecture").stem
        try:
            quiz_pdf = generate_quiz_pdf(
                quiz=quiz,
                language=st.session_state.detected_language or "Auto-detected",
            )
            st.download_button(
                "Download Quiz (PDF)",
                data=quiz_pdf,
                file_name=f"{safe_stem}_quiz.pdf",
                mime="application/pdf",
                use_container_width=True,
            )
        except PDFGenerationError as exc:
            st.error(str(exc))

    labels = ["A", "B", "C", "D"]
    answers = dict(st.session_state.get("quiz_answers") or {})

    for idx, q in enumerate(quiz.questions):
        st.markdown(f"**Q{idx + 1}. {q.question}**")
        formatted_opts = [f"{labels[i]}. {opt}" for i, opt in enumerate(q.options)]
        current = answers.get(idx)
        chosen = st.radio(
            f"Select answer for Q{idx + 1}",
            options=list(range(4)),
            format_func=lambda i, opts=formatted_opts: opts[i],
            index=current if current is not None else None,
            key=f"quiz_q_{idx}",
            disabled=st.session_state.get("quiz_submitted", False),
            label_visibility="collapsed",
        )
        if chosen is not None:
            answers[idx] = chosen
        st.write("")

    st.session_state.quiz_answers = answers

    sub_col, reset_col = st.columns(2)
    with sub_col:
        if st.button(
            "Submit Quiz",
            type="primary",
            use_container_width=True,
            disabled=st.session_state.get("quiz_submitted", False),
        ):
            if len(answers) < len(quiz.questions):
                st.warning(
                    f"Please answer all {len(quiz.questions)} questions before submitting "
                    f"({len(answers)}/{len(quiz.questions)} answered)."
                )
            else:
                st.session_state.quiz_submitted = True
                st.rerun()

    with reset_col:
        if st.button("Retake Quiz", use_container_width=True):
            st.session_state.quiz_answers = {}
            st.session_state.quiz_submitted = False
            st.rerun()

    if st.session_state.get("quiz_submitted"):
        summary = calculate_quiz_score(quiz, answers)
        st.divider()
        st.markdown("### Performance Summary")

        m1, m2, m3 = st.columns(3)
        with m1:
            render_metric_card("Score", f"{summary['correct']} / {summary['total']}")
        with m2:
            render_metric_card("Accuracy", f"{summary['percentage']}%")
        with m3:
            grade = (
                "Excellent"
                if summary["percentage"] >= 80
                else ("Good" if summary["percentage"] >= 60 else "Needs Review")
            )
            render_metric_card("Performance", grade)

        st.markdown("### Answer Review & Explanations")
        for item in summary["details"]:
            q_num = item["index"] + 1
            chosen_lbl = (
                f"{labels[item['chosen_index']]}. {item['options'][item['chosen_index']]}"
                if item["chosen_index"] is not None
                else "Not answered"
            )
            correct_lbl = f"{labels[item['correct_index']]}. {item['options'][item['correct_index']]}"
            if item["is_correct"]:
                st.success(
                    f"**Q{q_num}: Correct** — {item['question']}\n\n"
                    f"Your answer: **{chosen_lbl}**\n\n"
                    f"Explanation: {item['explanation']}"
                )
            else:
                st.error(
                    f"**Q{q_num}: Incorrect** — {item['question']}\n\n"
                    f"Your answer: **{chosen_lbl}** | Correct answer: **{correct_lbl}**\n\n"
                    f"Explanation: {item['explanation']}"
                )

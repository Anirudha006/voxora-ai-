"""Professional A4 PDF and TXT export with Unicode Kannada font support."""

from __future__ import annotations

import io
import re
from datetime import datetime
from typing import Optional
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from config import FONTS_DIR
from modules.keyword_extractor import ExtractedKnowledge
from modules.quiz_generator import QuizSet
from modules.summarizer import LectureNotes


class PDFGenerationError(Exception):
    """Raised when PDF generation fails."""


_FONTS_REGISTERED = False
_BASE_FONT = "Helvetica"
_KANNADA_FONT = "Helvetica"

_KANNADA_RUN_RE = re.compile(r"([\u0C80-\u0CFF]+(?:[\s\u200c\u200d]+[\u0C80-\u0CFF]+)*)")


def _ensure_fonts_registered() -> tuple[str, str]:
    """Register bundled NotoSans and NotoSansKannada fonts once."""
    global _FONTS_REGISTERED, _BASE_FONT, _KANNADA_FONT
    if _FONTS_REGISTERED:
        return _BASE_FONT, _KANNADA_FONT

    latin_ttf = FONTS_DIR / "NotoSans.ttf"
    kannada_ttf = FONTS_DIR / "NotoSansKannada.ttf"

    if latin_ttf.exists():
        try:
            pdfmetrics.registerFont(TTFont("NotoSans", str(latin_ttf)))
            _BASE_FONT = "NotoSans"
        except Exception:
            _BASE_FONT = "Helvetica"

    if kannada_ttf.exists():
        try:
            pdfmetrics.registerFont(TTFont("NotoSansKannada", str(kannada_ttf)))
            _KANNADA_FONT = "NotoSansKannada"
        except Exception:
            _KANNADA_FONT = _BASE_FONT
    else:
        _KANNADA_FONT = _BASE_FONT

    _FONTS_REGISTERED = True
    return _BASE_FONT, _KANNADA_FONT


def format_multilingual_xml(text: str) -> str:
    """Escape XML and wrap Kannada Unicode runs with the Kannada TTFont tag."""
    if not text:
        return ""
    _, kannada_font = _ensure_fonts_registered()
    escaped = escape(text)
    if kannada_font == _BASE_FONT:
        return escaped.replace("\n", "<br/>")

    def _wrap(match: re.Match[str]) -> str:
        return f'<font name="{kannada_font}">{match.group(1)}</font>'

    wrapped = _KANNADA_RUN_RE.sub(_wrap, escaped)
    return wrapped.replace("\n", "<br/>")


def _build_styles() -> dict[str, ParagraphStyle]:
    base_font, _ = _ensure_fonts_registered()
    sample = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "VNTitle",
            parent=sample["Title"],
            fontName=base_font,
            fontSize=20,
            leading=26,
            textColor=colors.HexColor("#1E1B4B"),
            spaceAfter=6,
        ),
        "meta": ParagraphStyle(
            "VNMeta",
            parent=sample["Normal"],
            fontName=base_font,
            fontSize=9.5,
            leading=14,
            textColor=colors.HexColor("#475569"),
            spaceAfter=10,
        ),
        "h2": ParagraphStyle(
            "VNH2",
            parent=sample["Heading2"],
            fontName=base_font,
            fontSize=13,
            leading=18,
            textColor=colors.HexColor("#312E81"),
            spaceBefore=12,
            spaceAfter=5,
        ),
        "h3": ParagraphStyle(
            "VNH3",
            parent=sample["Heading3"],
            fontName=base_font,
            fontSize=11,
            leading=15,
            textColor=colors.HexColor("#1E293B"),
            spaceBefore=8,
            spaceAfter=3,
        ),
        "body": ParagraphStyle(
            "VNBody",
            parent=sample["Normal"],
            fontName=base_font,
            fontSize=10,
            leading=15,
            textColor=colors.HexColor("#0F172A"),
            spaceAfter=5,
        ),
        "bullet": ParagraphStyle(
            "VNBullet",
            parent=sample["Normal"],
            fontName=base_font,
            fontSize=10,
            leading=14.5,
            leftIndent=14,
            textColor=colors.HexColor("#0F172A"),
            spaceAfter=3,
        ),
    }


def _draw_header_footer(canvas, doc, header_title: str) -> None:
    """Render page header and footer with page numbers on every A4 page."""
    base_font, _ = _ensure_fonts_registered()
    canvas.saveState()
    width, height = A4

    # Header
    canvas.setFont(base_font, 8.5)
    canvas.setFillColor(colors.HexColor("#64748B"))
    canvas.drawString(18 * mm, height - 12 * mm, "VoiceNotes AI  |  Listen. Understand. Learn.")
    truncated = header_title[:55] + ("..." if len(header_title) > 55 else "")
    canvas.drawRightString(width - 18 * mm, height - 12 * mm, truncated)
    canvas.setStrokeColor(colors.HexColor("#CBD5E1"))
    canvas.setLineWidth(0.5)
    canvas.line(18 * mm, height - 14.5 * mm, width - 18 * mm, height - 14.5 * mm)

    # Footer
    canvas.line(18 * mm, 14 * mm, width - 18 * mm, 14 * mm)
    canvas.drawString(18 * mm, 9.5 * mm, "Generated by VoiceNotes AI")
    canvas.drawRightString(width - 18 * mm, 9.5 * mm, f"Page {doc.page}")
    canvas.restoreState()


def generate_lecture_notes_pdf(
    *,
    notes: LectureNotes,
    language: str,
    created_at: Optional[str] = None,
    keywords: Optional[ExtractedKnowledge] = None,
    quiz: Optional[QuizSet] = None,
    transcript: Optional[str] = None,
) -> bytes:
    """Generate a professionally formatted A4 PDF containing full lecture notes."""
    try:
        styles = _build_styles()
        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=A4,
            leftMargin=18 * mm,
            rightMargin=18 * mm,
            topMargin=20 * mm,
            bottomMargin=19 * mm,
            title=notes.lecture_title,
        )
        date_str = created_at or datetime.now().strftime("%Y-%m-%d %H:%M")
        story = []

        story.append(Paragraph(format_multilingual_xml(notes.lecture_title), styles["title"]))
        story.append(
            Paragraph(
                format_multilingual_xml(f"Date: {date_str}   |   Language: {language}"),
                styles["meta"],
            )
        )
        story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#4F46E5")))
        story.append(Spacer(1, 6))

        # 1. Overview
        story.append(Paragraph("Short Overview", styles["h2"]))
        story.append(Paragraph(format_multilingual_xml(notes.short_overview), styles["body"]))

        # 2. Main Topics
        if notes.main_topics:
            story.append(Paragraph("Main Topics", styles["h2"]))
            for idx, topic in enumerate(notes.main_topics, start=1):
                story.append(
                    Paragraph(format_multilingual_xml(f"{idx}. {topic}"), styles["bullet"])
                )

        # 3. Detailed Explanations
        if notes.detailed_explanations:
            story.append(Paragraph("Detailed Explanations", styles["h2"]))
            for section in notes.detailed_explanations:
                story.append(Paragraph(format_multilingual_xml(section.topic), styles["h3"]))
                story.append(Paragraph(format_multilingual_xml(section.explanation), styles["body"]))

        # 4. Important Definitions
        if notes.important_definitions:
            story.append(Paragraph("Important Definitions", styles["h2"]))
            for item in notes.important_definitions:
                line = f"<b>{format_multilingual_xml(item.term)}:</b> {format_multilingual_xml(item.definition)}"
                story.append(Paragraph(line, styles["bullet"]))

        # 5. Key Points
        if notes.key_points:
            story.append(Paragraph("Key Points", styles["h2"]))
            for point in notes.key_points:
                story.append(Paragraph(f"• {format_multilingual_xml(point)}", styles["bullet"]))

        # 6. Technical Terminology
        if notes.technical_terminology:
            story.append(Paragraph("Technical Terminology", styles["h2"]))
            terms_str = ", ".join(notes.technical_terminology)
            story.append(Paragraph(format_multilingual_xml(terms_str), styles["body"]))

        # 7. Examples
        if notes.examples:
            story.append(Paragraph("Examples", styles["h2"]))
            for ex in notes.examples:
                story.append(Paragraph(f"• {format_multilingual_xml(ex)}", styles["bullet"]))

        # 8. Conclusion
        story.append(Paragraph("Conclusion", styles["h2"]))
        story.append(Paragraph(format_multilingual_xml(notes.conclusion), styles["body"]))

        # 9. Keywords & Formulas
        if keywords:
            story.append(Paragraph("Keywords &amp; Concepts", styles["h2"]))
            if keywords.keywords:
                story.append(
                    Paragraph(
                        format_multilingual_xml("Keywords: " + ", ".join(keywords.keywords)),
                        styles["body"],
                    )
                )
            if keywords.formulas:
                story.append(Paragraph("Formulas", styles["h3"]))
                for f in keywords.formulas:
                    story.append(
                        Paragraph(
                            f"<b>{format_multilingual_xml(f.name)}:</b> "
                            f"{format_multilingual_xml(f.expression)} — "
                            f"{format_multilingual_xml(f.explanation)}",
                            styles["bullet"],
                        )
                    )

        # 10. Quiz & Answer Key (if available)
        if quiz and quiz.questions:
            story.append(PageBreak())
            story.append(Paragraph(format_multilingual_xml(f"Practice Quiz ({quiz.difficulty})"), styles["h2"]))
            labels = ["A", "B", "C", "D"]
            for i, q in enumerate(quiz.questions, start=1):
                story.append(
                    Paragraph(format_multilingual_xml(f"Q{i}. {q.question}"), styles["h3"])
                )
                for opt_idx, opt in enumerate(q.options):
                    story.append(
                        Paragraph(
                            format_multilingual_xml(f"{labels[opt_idx]}. {opt}"),
                            styles["bullet"],
                        )
                    )

            story.append(Spacer(1, 10))
            story.append(Paragraph("Answer Key &amp; Explanations", styles["h2"]))
            for i, q in enumerate(quiz.questions, start=1):
                ans_label = labels[q.correct_index]
                ans_text = q.options[q.correct_index]
                story.append(
                    Paragraph(
                        f"<b>Q{i}: {ans_label}</b> ({format_multilingual_xml(ans_text)}) — "
                        f"{format_multilingual_xml(q.explanation)}",
                        styles["bullet"],
                    )
                )

        # Optional Transcript Appendix
        if transcript and transcript.strip():
            story.append(PageBreak())
            story.append(Paragraph("Lecture Transcript", styles["h2"]))
            for para in transcript.strip().split("\n\n"):
                if para.strip():
                    story.append(Paragraph(format_multilingual_xml(para.strip()), styles["body"]))

        on_page = lambda canvas, d: _draw_header_footer(canvas, d, notes.lecture_title)
        doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
        return buf.getvalue()
    except Exception as exc:
        raise PDFGenerationError(f"Failed to generate lecture notes PDF: {exc}") from exc


def generate_quiz_pdf(
    *,
    quiz: QuizSet,
    language: str = "Auto-detected",
    created_at: Optional[str] = None,
) -> bytes:
    """Generate a standalone A4 PDF for the quiz and its answer key."""
    try:
        styles = _build_styles()
        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=A4,
            leftMargin=18 * mm,
            rightMargin=18 * mm,
            topMargin=20 * mm,
            bottomMargin=19 * mm,
            title=f"{quiz.title} - Quiz",
        )
        date_str = created_at or datetime.now().strftime("%Y-%m-%d %H:%M")
        labels = ["A", "B", "C", "D"]
        story = [
            Paragraph(format_multilingual_xml(f"Quiz: {quiz.title}"), styles["title"]),
            Paragraph(
                format_multilingual_xml(
                    f"Difficulty: {quiz.difficulty}   |   Questions: {len(quiz.questions)}   |   "
                    f"Language: {language}   |   Date: {date_str}"
                ),
                styles["meta"],
            ),
            HRFlowable(width="100%", thickness=1, color=colors.HexColor("#4F46E5")),
            Spacer(1, 6),
        ]

        for i, q in enumerate(quiz.questions, start=1):
            story.append(Paragraph(format_multilingual_xml(f"Q{i}. {q.question}"), styles["h3"]))
            for opt_idx, opt in enumerate(q.options):
                story.append(
                    Paragraph(
                        format_multilingual_xml(f"{labels[opt_idx]}. {opt}"),
                        styles["bullet"],
                    )
                )

        story.append(PageBreak())
        story.append(Paragraph("Answer Key &amp; Explanations", styles["h2"]))

        rows = [["#", "Answer", "Explanation"]]
        for i, q in enumerate(quiz.questions, start=1):
            ans = f"{labels[q.correct_index]}. {q.options[q.correct_index]}"
            rows.append(
                [
                    str(i),
                    Paragraph(format_multilingual_xml(ans), styles["body"]),
                    Paragraph(format_multilingual_xml(q.explanation), styles["body"]),
                ]
            )

        table = Table(rows, colWidths=[12 * mm, 56 * mm, 104 * mm], repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#312E81")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, 0), 9.5),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                    ("PADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(table)

        on_page = lambda canvas, d: _draw_header_footer(canvas, d, f"Quiz: {quiz.title}")
        doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
        return buf.getvalue()
    except Exception as exc:
        raise PDFGenerationError(f"Failed to generate quiz PDF: {exc}") from exc


def generate_transcript_txt(
    *,
    transcript: str,
    title: str = "Lecture Transcript",
    language: str = "Auto-detected",
    created_at: Optional[str] = None,
) -> bytes:
    """Export the transcript as a clean UTF-8 encoded TXT file."""
    date_str = created_at or datetime.now().strftime("%Y-%m-%d %H:%M")
    content = (
        f"VoiceNotes AI — Listen. Understand. Learn.\n"
        f"{'=' * 50}\n"
        f"Title: {title}\n"
        f"Language: {language}\n"
        f"Date: {date_str}\n"
        f"{'=' * 50}\n\n"
        f"{transcript.strip()}\n"
    )
    return content.encode("utf-8")

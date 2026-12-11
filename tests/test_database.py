"""Tests for SQLite lecture history persistence."""

from __future__ import annotations

from pathlib import Path

from modules.database import (
    delete_lecture,
    get_dashboard_stats,
    get_lecture,
    init_db,
    list_lectures,
    save_lecture,
    update_lecture,
)


def test_database_crud_and_stats(tmp_path: Path):
    db_file = tmp_path / "test_voicenotes.db"
    init_db(db_file)

    lid1 = save_lecture(
        lecture_title="Data Structures",
        uploaded_filename="ds_01.mp3",
        transcript="Stacks and queues are linear data structures.",
        detected_language="English",
        db_path=db_file,
    )
    lid2 = save_lecture(
        lecture_title="ಕನ್ನಡ ಸಾಹಿತ್ಯ",
        uploaded_filename="kannada_01.wav",
        transcript="ಇಂದು ನಾವು ಕನ್ನಡ ಸಾಹಿತ್ಯದ ಬಗ್ಗೆ ತಿಳಿಯೋಣ.",
        detected_language="Kannada (kn-IN)",
        notes_json='{"lecture_title": "ಕನ್ನಡ ಸಾಹಿತ್ಯ"}',
        quiz_json='{"title": "Quiz"}',
        db_path=db_file,
    )

    rec1 = get_lecture(lid1, db_path=db_file)
    assert rec1 is not None
    assert rec1.lecture_title == "Data Structures"

    update_lecture(
        lid1,
        notes_json='{"lecture_title": "Data Structures"}',
        db_path=db_file,
    )

    stats = get_dashboard_stats(db_path=db_file)
    assert stats.total_transcriptions == 2
    assert stats.total_notes == 2
    assert stats.total_quizzes == 1

    # Search
    kn_results = list_lectures(search_query="ಕನ್ನಡ", db_path=db_file)
    assert len(kn_results) == 1
    assert kn_results[0].id == lid2

    # Delete
    deleted = delete_lecture(lid1, db_path=db_file)
    assert deleted is True
    assert get_lecture(lid1, db_path=db_file) is None
    assert len(list_lectures(db_path=db_file)) == 1

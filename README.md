# VoiceNotes AI — Multilingual AI Lecture Assistant

> **Listen. Understand. Learn.**

VoiceNotes AI is a production-ready, multilingual AI lecture assistant built with **Python**, **Streamlit**, and the **Google Gemini API**. It transforms Kannada, English, and Kannada-English code-mixed lecture recordings or live microphone audio into accurate transcripts, structured study notes, extracted keywords/definitions/formulas, interactive MCQ quizzes, and A4 Unicode PDFs.

---

## Features

- **Multilingual Speech-to-Text (`gemini-3.5-transcribe` + automatic `gemini-4-hydrogen` fallback)**
  - Supports **Kannada (`kn-IN`)**, **English (`en-IN` / `en-US`)**, and **Kannada-English code-mixed** speech.
  - Automatic language detection, smart punctuation/paragraph formatting, optional word-level timestamps, and an editable transcript workspace.
- **Audio Upload & Live Microphone Recording**
  - Drag-and-drop upload for **MP3, WAV, M4A, and MP4** audio tracks with magic-byte container validation and configurable max upload size.
  - Built-in browser microphone recording (`st.audio_input`).
  - Automatic sequential chunking for long recordings (pure-Python WAV splitting + `ffmpeg` support for compressed formats) without silent truncation.
- **Structured Lecture Notes (`gemini-4-hydrogen` + Pydantic)**
  - Generates 9 structured sections: *Lecture Title, Short Overview, Main Topics, Detailed Explanations, Important Definitions, Key Points, Technical Terminology, Examples,* and *Conclusion*.
  - Configurable depth (**Short**, **Medium**, **Detailed**) with one-click regeneration.
- **Keyword, Definition & Formula Extraction**
  - Extracts core keywords, technical terms with definitions, mathematical/scientific formulas, and important named concepts into clean UI cards.
- **Interactive Quiz Generator**
  - Generates **5, 10, 15, or 20** grounded MCQs at **Easy, Medium, or Hard** difficulty.
  - Supports question randomization, interactive answering, score calculation, performance summary, and per-question answer review with explanations.
- **Professional A4 PDF & TXT Export**
  - Generates A4 PDFs with headers, footers, page numbers, and bundled **Noto Sans** + **Noto Sans Kannada** fonts for crisp Unicode Kannada + English rendering.
  - Separate downloads for **Full Lecture Notes PDF**, **Transcript TXT**, and **Quiz PDF**.
- **Local SQLite History**
  - Saves transcripts, notes, extracted concepts, and quizzes locally with full-text search, quick reload, and confirmation-guarded deletion.

---

## Architecture

```mermaid
flowchart TD
    UI["Streamlit Frontend (Dark Mode UI)"] --> Audio["Audio Processor (Validation & Chunking)"]
    Audio --> STT["Transcription Engine (gemini-3.5-transcribe / gemini-4-hydrogen fallback)"]
    STT --> Editor["Editable Transcript Workspace"]
    Editor --> Notes["Structured Notes Generator (Pydantic + gemini-4-hydrogen)"]
    Editor --> Keywords["Keyword & Formula Extractor (Pydantic + gemini-4-hydrogen)"]
    Editor --> Quiz["MCQ Quiz Generator (Pydantic + gemini-4-hydrogen)"]
    Notes --> PDF["PDF & TXT Exporter (ReportLab + NotoSansKannada)"]
    Keywords --> PDF
    Quiz --> PDF
    Editor --> DB["SQLite History Store (voicenotes.db)"]
    Notes --> DB
    Keywords --> DB
    Quiz --> DB
```

---

## Technology Stack

- **Frontend:** Streamlit (`>=1.39.0`)
- **AI & Speech-to-Text:** Google GenAI Python SDK (`google-genai >= 3.9.0`, `gemini-3.5-transcribe`, `gemini-4-hydrogen`)
- **Structured Outputs:** Pydantic v2
- **Audio Processing:** `wave` (stdlib), `mutagen`, optional `ffmpeg` for long compressed files
- **PDF Generation & Verification:** ReportLab (`NotoSans.ttf` + `NotoSansKannada.ttf`), PyMuPDF (`fitz`)
- **Storage & Config:** SQLite (`sqlite3`), `python-dotenv`
- **Testing:** `pytest`

---

## Installation

1. **Clone the repository**
   ```bash
   git clone <your-repo-url>
   cd voicenotes-ai
   ```

2. **Create and activate a virtual environment**
   ```bash
   python -m venv .venv
   # Windows
   .venv\Scripts\activate
   # macOS / Linux
   source .venv/bin/activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. *(Optional)* Install `ffmpeg` and add it to your system `PATH` if you plan to split compressed MP3/M4A/MP4 lectures longer than 25 minutes into chunks.

---

## API Key Setup

1. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
2. Add your Google Gemini API key from [Google AI Studio](https://aistudio.google.com/):
   ```env
   GEMINI_API_KEY=your_actual_gemini_api_key
   MAX_UPLOAD_MB=100
   ```
3. You can also enter a session-only API key in the **Settings** page inside the app (stored in memory only, never persisted to SQLite).

---

## How to Run

```bash
streamlit run app.py
```

The application will open in your browser at `http://localhost:8501`.

---

## Screenshots

- *Dashboard Overview* — `docs/screenshots/dashboard.png` *(placeholder)*
- *Transcription Studio* — `docs/screenshots/transcription.png` *(placeholder)*
- *Structured Notes & Keywords* — `docs/screenshots/notes.png` *(placeholder)*
- *Interactive Quiz Generator* — `docs/screenshots/quiz.png` *(placeholder)*

---

## Testing

Run the automated test suite (uses mocked Gemini API responses for offline deterministic testing):

```bash
pytest tests -v
```

Verify Python compilation:

```bash
python -m compileall -q .
```

---

## Future Improvements

- Real-time streaming live lecture transcription via `gemini-3.5-transcribe-live` WebSockets.
- Multi-speaker lecture diarization labels in the transcript viewer and PDF export.
- Flashcard spaced-repetition export (Anki `.apkg` / CSV).
- Multi-user cloud storage sync.

---

## Contributing & License

Contributions are welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) for local setup and testing guidelines.

Licensed under the [MIT License](LICENSE).

# Contributing to VoiceNotes AI (VOXORA AI)

Thank you for your interest in improving VoiceNotes AI!

## Local Development Setup

1. Clone the repository and create a virtual environment:
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # or .venv\Scripts\activate on Windows
   pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` and add your `GEMINI_API_KEY`.
3. Never commit `.env`, API keys, or local `.db` files.

## Running Tests

Run the full test suite before opening a pull request:

```bash
python -m compileall -q .
pytest tests -v
```

## Guidelines

- Keep functions small, typed, and well-documented.
- Mock external Gemini API calls in unit tests.
- Ensure Kannada and English Unicode rendering remains intact in PDF exports.

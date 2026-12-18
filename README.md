# 0PT160T

Python 3.11 ingestion job and support CLI using Gemini File Search.

### Local setup (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.sample .env -NoClobber
# Set GEMINI_API_KEY in .env before ingestion.
python main.py
python ask.py "How do I add a YouTube video?"
python -m unittest discover -s tests -v
```

Tests run offline. Leave `FILE_SEARCH_STORE_NAME` blank for automatic setup.
The first v2 run creates a **new store** and reindexes once because legacy
state lacks document IDs. The old store is not deleted. Indexing may incur charges.
Use a dedicated empty store if setting an explicit name.

### Docker

After local ingestion, reuse the same state in Windows CMD:

```sh
docker build -t 0pt160t .
docker run --rm --env-file .env -v "%cd%\data:/app/data" 0pt160t
```

For a fresh one-shot run with an exported key: `docker run --rm -e API_KEY 0pt160t`.
Without a mounted data directory this creates a separate store.

### Daily ingestion

[GitHub Actions runs](https://github.com/KeHamTruyen/0pt160t/actions/workflows/daily-ingest.yml)
· [Last successful run data](data/logs/last_run.json). Set the repository secret
`GEMINI_API_KEY`, enable Actions and allow workflow writes. Runs daily at 07:00 UTC or manually.

- Fetch 30 published Zendesk articles plus YouTube if absent. Normalize HTML to Markdown in `data/docs`.
- Compare SHA-256 and chunk settings against `data/state/articles.json`. Upload changes via API, verify active status, checkpoint the new ID, then retire the old ID. Retry pending deletions on the next run.
- Gemini splits Markdown into windows of up to 300 whitespace tokens with 40 tokens of overlap to keep adjacent steps together. `files_uploaded` counts active imports; `chunks_estimated` models those windows locally, not a verified embedding count. Logs also include added, updated and skipped.
- The CLI checks grounding for each step, uses article URLs from state and declines when supporting citations are missing. This does not prove factual correctness.

### AI Studio

![AI Studio: YouTube setup with source URL](Screenshot_18-12-2026_222948_aistudio.google.com.jpeg)

### Terminal: Gemini File Search

![Python CLI: YouTube answer with citation and refusal of an unrelated question](<Screenshot 2026-12-18 222811.png>)

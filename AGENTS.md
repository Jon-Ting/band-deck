# Band-Deck Agent Guide

Flask app — scrapes internet, transposes chords, generates HTML/Marp/YAML slide decks. See `docs/` for architecture, API reference, and data model.

**Start server:** `uv run python src/main.py` (port 5000; set `FLASK_DEBUG=1` for auto-reload)

**Deploy:** Docker image runs gunicorn on `$PORT` with Node 20, Marp CLI, `/app/data` volume support, and HTTP Basic auth. See `docs/DEPLOYMENT.md`.

## Data Flow

```
Search → chordpro_parser → SongYAML → marp_generator → html_renderer → slide_storage
```

## Key Modules (`src/utils/`)

| Module | Purpose |
|---|---|
| `search.py` | Internet scraping, chord extraction, transposition |
| `yaml_models.py` | `SongYAML` / `SongSection` dataclasses — core data model |
| `marp_generator.py` | `SongYAML` → Marp markdown |
| `html_renderer.py` | Marp markdown → HTML via Marp CLI |
| `song_validator.py` | Structural errors, overflow warnings, licensing check |
| `arrangement_engine.py` | Propose/validate/update section arrangement |
| `compiler.py` | Bundle saved slides → single HTML deck with index |
| `slide_storage.py` | UUID-based save/list/get/update/delete |
| `migration.py` | Backfill YAML/Marp/HTML for legacy slides (idempotent) |
| `skill_adapter.py` | `SongYAML` ↔ canonical deck shape for `band-deck-slide-generator/` |

## Agent Layer (`src/agents/`)

| Module | Purpose |
|---|---|
| `planner.py` | Deterministic G1 (make a deck), G2 (fix a deck), G3 (build a set), and G4 (check sources and rights) plans |
| `runtime.py` | Plan, run, and approve runs; JSON records in `data/runs/`; compiled deck and export file lookup |
| `conductor.py` | Optional AI request parsing with deterministic fallback |
| `research_agent.py` | Optional AI song match check |
| `improvement_agent.py` | Optional AI metadata, arrangement, and fix-note help |
| `deck_fixes.py` | Deterministic G2 fix proposals and validation |
| `library_agent.py` | Resolve saved slides, parse setlist and rights requests, optional AI set order suggestion |
| `rights_review.py` | Deterministic G4 source and rights review summary and JSON export |
| `guardrails.py` | Detect and redact prompt-injection lines in untrusted scraped text |
| `evaluation.py` / `eval_fixtures.json` | Offline evaluation fixtures and metrics (match, validation, edits, fallback, latency, cost) |
| `skills/` | Skill manifests, registry, and deterministic executors |
| `config.py` / `llm.py` | AI mode, limits, OpenAI-compatible provider adapter, retry and metering |
| `runs.py` / `contracts.py` | Run record storage and shared dataclasses |

## API (`/api/*`)

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/search` | Scrape; params: `song`, `artist`, `key` |
| `GET` | `/health` | Marp CLI status + storage stats (auth required when password is set) |
| `GET` | `/healthz` | Unauthenticated liveness probe |
| `GET` | `/support` | Donation appeal settings for the web UI (default Ko-fi link) |
| `POST` | `/generate_yaml` | Raw chart data → SongYAML |
| `POST` | `/preview` | SongYAML → rendered HTML |
| `POST` | `/regenerate` | Edited SongYAML → re-rendered HTML |
| `POST` | `/validate` | SongYAML → errors + warnings |
| `POST` | `/save_slide` | Persist as yaml + marp + html (pdf optional) |
| `GET` | `/saved_slides` | List saved slides |
| `GET` | `/saved_slide/<id>/download/<format>` | Download yaml / marp / html / pdf |
| `DELETE/PUT` | `/saved_slide/<id>` | Delete or update a slide |
| `POST` | `/compile` | Combine slides → single HTML deck |
| `GET` | `/ai/status` | AI mode and provider configuration status |
| `POST` | `/agent/plan` | Goal G1-G4 → plan only (no side effects) |
| `POST` | `/agent/runs` | Run a G1-G4 goal; stops at approval gates |
| `GET` | `/agent/runs/<id>` | Get a stored run record |
| `POST` | `/agent/runs/<id>/approve` | Approve the pending save, fix apply, compile, or export |
| `GET` | `/agent/runs/<id>/compiled` | Download the compiled setlist deck (G3) |
| `GET` | `/agent/runs/<id>/export` | Download the rights review JSON (G4) |

## Conventions

- Song title: prefer `search_name` (user input) over `title` (scraped).
- Business logic in `src/utils/` only; route handlers are thin wrappers.
- Save formats: `{yaml, marp, html}` always; `{pdf, pptx}` are opt-in (generated via Marp CLI; PPTX requires Marp Core v3+ to support `--pptx`).
- `data/saved_slides/`, `data/runs/`, and `data/exports/` are runtime data — never commit their contents. `BAND_DECK_DATA_DIR` moves this data root (Docker uses `/app/data`).
- `src/auth.py` adds optional HTTP Basic auth via `BAND_DECK_PASSWORD`; the Docker entrypoint sets `BAND_DECK_REQUIRE_AUTH=1` so startup fails if the password is missing.

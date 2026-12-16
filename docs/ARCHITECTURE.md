# 🏗️ Band-Deck Architecture

## Overview

Band-Deck is a single-server Flask web application with a vanilla JS frontend. There is no build step, no database, and no external message queue. All song slides are persisted as files on local disk.

```
Browser (Vanilla JS)
       │  HTTP (JSON / file download)
       ▼
Flask App
       │
       ├── routes/api.py               ← HTTP boundary; thin handlers only
       │
       ├── utils/search.py             ← Pluggable chord/lyric scrapers + chord transposition
       ├── utils/yaml_converter.py     ← Raw chart data → typed SongYAML
       ├── utils/yaml_api.py           ← /generate_yaml response builder
       ├── utils/marp_generator.py     ← SongYAML → Marp markdown
       ├── utils/html_renderer.py      ← Marp markdown → HTML via Marp CLI
       ├── utils/preview.py            ← /preview & /regenerate orchestration
       ├── utils/song_validator.py     ← Validation + overflow estimation
       ├── utils/arrangement_engine.py ← Section arrangement proposal/validation
       ├── utils/compiler.py           ← Multi-slide HTML deck assembly
       └── utils/slide_storage.py      ← File-based persistence
                 │
                 └── data/saved_slides/   ← .yaml / .marp.md / .html / .json artefacts
```

---

## Module Responsibilities

### `src/routes/api.py`
- Defines the Flask Blueprint `api_bp` mounted at `/api/`.
- Each route handler is a thin wrapper: validate input → call a utility → return JSON or stream a file.
- **Does not** contain business logic.

### `src/utils/search.py`
- Tries Worship Together first and falls back to WorshipCommons (`src/utils/worship_commons_search.py`) when no page is found. New sources register their own fetch + parse helpers; source selection lives in `search_song()`.
- Parses `<div class="chord-pro-line">` / `<div class="chord-pro-segment">` elements (the granularity used by the current bootstrap source) to extract interleaved chord + lyric pairs, grouped into named sections.
- Transposes chords: reads the original key from source metadata (the current bootstrap reads `<meta property="cludo:originalKey">`), calculates semitone shift, and rewrites each chord symbol.
- Returns a plain dict with an optional `source_name`; knows nothing about PowerPoint or HTTP.

### `src/utils/worship_commons_search.py`
- Searches the public ChurchApps WorshipCommons catalog by `q` and accepts only an exact title match (plus an artist match when a non-generic artist is given).
- Fetches the song detail and converts its ChordPro into the same sectioned plain-text shape as `search.py`.
- Records the song page URL, writer, original key, and CCLI number when the source provides them.

### `src/utils/yaml_converter.py`
- Converts the raw scraped output from `search.py` (plain-text sections with chord/lyric lines) into a typed `SongYAML` dataclass tree (`src/utils/yaml_models.py`).
- Infers section types (`verse`, `chorus`, `bridge`, `intro`, …) from section names via `infer_section_type()`.

### `src/utils/marp_generator.py`
- `generate_marp(song, style, options)` — emits a Marp markdown deck for either the `practice` (chord-over-lyric) or `performance` (lyric only) preset.
- Anchors chord columns above the syllable they apply to so the chord stays aligned with its lyric in the rendered HTML.
- Emits an embedded `<style>` block with the band's typography preferences and slide theme (see `_css_template` for the exact rule set). All slides use a warm paper backdrop with soft indigo and amber light washes, a slim brand bar at the top, and a quiet sound-ring motif in the bottom-right corner.

### `src/utils/html_renderer.py`
- `render_html(marp_markdown, output_path, timeout)` — shells out to the `marp` CLI to convert Marp markdown into a self-contained HTML file.
- `verify_marp_cli()` — used by `/api/health` to report whether the CLI is on the `PATH`; the API returns `status: degraded` if it is missing.
- Adds a versioned Node.js 18+ directory (for example an `nvm` install) to `PATH` for Marp calls when the default `node` is older.
- Enforces an upper bound (`MAX_MARKDOWN_BYTES`) and a per-call timeout (`DEFAULT_RENDER_TIMEOUT_SECONDS`) so a malicious or pathological input cannot run unbounded.

### `src/utils/preview.py`
- `generate_preview(payload)` / `generate_regeneration(payload)` — orchestrate the `SongYAML → Marp → HTML` pipeline for the `/api/preview` and `/api/regenerate` endpoints.

### `src/agents/` (agent skill layer)
- `contracts.py` — `SkillManifest`, `SkillResult`, and `PlanStep` dataclasses.
- `skills/definitions.py` — the skill manifests: the ten Phase-1 skills (`request-intake`, `song-research`, `metadata-source`, `chart-normalise`, `transpose-key`, `arrangement-plan`, `deck-build`, `deck-validate`, `library-store`, `setlist-compile`) plus `deck-fix` from Phase 3 and `rights-review` from Phase 4.
- `skills/registry.py` — validated skill lookup.
- `skills/executors.py` — deterministic skill executors that wrap the existing utilities.
- `planner.py` — G1-G4 planners; reads `BAND_DECK_AI_MODE` (default `off`) and marks fallback when a requested mode cannot use AI. `assist` and `agent` currently share the same planner path. A single failed AI step falls back for that step only; later AI steps stay active. The model does not choose or call tools; skill `tools` entries are descriptive only.
- `runtime.py` — plan, run, and approve manager for `POST /api/agent/plan`, `POST /api/agent/runs`, `GET /api/agent/runs/<id>`, `POST /api/agent/runs/<id>/approve`, and the G3/G4 file downloads. It enforces step and time limits, keeps the elapsed time budget across approval, and stores `limits`, `metrics`, and per-step `model`, `prompt_version`, and `duration_ms` in each run record.
- `runs.py` — JSON run records in `data/runs/<run_id>.json`.
- `config.py` — AI mode, provider, and limit environment settings. `assist` and `agent` currently select the same fixed pipeline; see ADR-015.
- `llm.py` — optional OpenAI-compatible JSON completion adapter (`BAND_DECK_AI_BASE_URL`, `BAND_DECK_AI_API_KEY`, `BAND_DECK_AI_MODEL`), with one retry by default and a `MeteredProvider` wrapper for AI call and cost limits. The wrapper meters each retry attempt and failed-attempt usage.
- `guardrails.py` — detects instruction-like phrases in untrusted scraped text, replaces matching lines before AI calls, and adds a review note.
- `evaluation.py` / `eval_fixtures.json` — offline evaluation harness and fixed G1-G4 plus failure-path fixtures that report match, validation, edit, fallback, latency, and cost measures without network or Marp calls.
- `conductor.py` — optional AI request parsing with structured-field precedence and deterministic fallback.
- `research_agent.py` — research step with an optional AI candidate match check and deterministic fallback.
- `improvement_agent.py` — optional AI metadata extraction (grounded in the matching source fields), arrangement suggestion (only when asked), and plain-language fix notes. Every AI result must pass a deterministic check or the step falls back. Unsafe fix notes that claim a licence is approved or say issues can be ignored are rejected.
- `deck_fixes.py` — deterministic G2 fix rules (prune missing arrangement references, restore a missing target key, switch deck type for overflow) and the check that runs before each fix is applied.
- `library_agent.py` — deterministic saved-slide title/id resolution, setlist and rights text parsing, and an optional AI set order suggestion. The AI order must use each resolved slide exactly once, or the step falls back to the given order.
- `rights_review.py` — deterministic G4 source and rights summary (sources, confidence, licence and copyright status, review items) and JSON export under `data/exports/`.
- `text_request.py` — deterministic parser for simple free-text deck requests.

### `src/utils/skill_adapter.py`
- Translates app `SongYAML` data to the canonical deck shape required by `band-deck-slide-generator/`, and back.
- Injects safe defaults for missing metadata and sources so the portable skill package accepts the result.
- Keeps the skill package Flask-free; the adapter lives on the app side.

### `src/utils/compiler.py`
- `compile_slides_html(slide_ids)` — merges saved slides into a single HTML deck with a clickable index page. The output is an HTML file (not a binary presentation): slides load via anchors pointing at the per-deck `<section id="…">` blocks.

### `src/utils/slide_storage.py`
- Each saved slide is a **UUID-named artefact set**: `<uuid>.yaml`, `<uuid>.marp.md`, `<uuid>.html`, plus the `<uuid>.json` metadata sidecar (optional `<uuid>.pdf` if the renderer can produce one).
- The JSON sidecar stores `{id, title, artist, key, filenames, created_at, updated_at, …}` — it is the source of truth for listing, downloading, and updating.
- Each storage function (`save_slide`, `list_slides`, `get_slide`, `delete_slide`, `update_slide`, `get_slide_file`, `clear_temp_files`) reads/writes under `SLIDES_DIR` (defined as `<project_root>/data/saved_slides/`).

---

## Key Data Structures

### Song Data Dict (passed between modules)
```python
{
    'title': str,           # Title from the scraped page <h1>
    'search_name': str,     # User's original search input (used on slides)
    'artist': str,
    'content': str,         # Plain-text sections separated by \n\n
                            # Each section: header line, then alternating chord/lyric lines
    'source_url': str,
    'original_key': str | None,
    'key': str | None,      # Target key (added by API layer)
}
```

### `content` String Format
```
Verse 1
G          Em
I love You Lord
C          D
For Your mercy never fails me

Chorus
G    D    Em   C
All my life    You have been faithful
```

---

## Chord Transposition Algorithm

1. Extract `original_key` from the scraped page (the active scraper exposes it however its source page provides it).
2. Compute `semitones = (target_index - original_index) % 12` using the chromatic scale.
3. For each chord token (regex `[A-G][b#]?...`):
   - Split on `/` to handle bass notes (e.g. `C/G → E/B`).
   - Look up root note index, add semitones mod 12, look up new root.
   - Preserve suffix (e.g. `m7`, `sus4`, `dim`).
4. Use flats if the target key contains `b` (e.g. `Bb`, `Eb`).
5. Handle enharmonic equivalents (e.g. `C#` ↔ `Db`) via fallback mapping in `get_note_index()`.

---

## Slide Overflow Estimation

Overflow warnings come from `src/utils/song_validator.py:estimate_slide_overflow(song, style)` rather than from a Python-side PowerPoint layout picker. The estimator counts chord + lyric lines per section in the chosen style (`practice`, `performance`, `simple`) and flags any section whose line count exceeds the configured per-slide cap.

- Each section is treated as a contiguous block (not interleaved) so narrative flow is preserved across slides.
- The estimator surfaces a `suggestion` string per overflow (e.g. split verse, reduce repeats, switch style) that the editor UI displays next to the offending section.

---

## Rate Limiting

- Rate limiting is currently disabled.
- For public or multi-user deployments, add a limiter at the Flask or reverse-proxy layer with shared external state, such as `Flask-Limiter` backed by Redis.

---

## File Storage Layout

```
data/saved_slides/
├── <uuid>.yaml       ← Structured SongYAML source
├── <uuid>.marp.md    ← Marp markdown deck
├── <uuid>.html       ← Rendered HTML deck (Marp CLI output)
├── <uuid>.json       ← Metadata sidecar
├── ...
└── (all_songs.html   ← Compiled deck filename emitted by /api/compile and G3)

data/runs/            ← Agent run records (<run_id>.json)
data/exports/         ← G4 rights review exports (rights-review-<uuid>.json)
```

`clear_temp_files()` deletes everything in `data/saved_slides/` whose extension is not in `{.yaml, .marp.md, .html, .json}` (PDF artefacts are also kept if present).

---

## Frontend (Vanilla JS)

- Single-page app in `src/static/index.html` + `src/static/js/{app,slide_preview,song_editor,arrangement_editor}.js`. The page uses a warm paper backdrop with soft indigo and amber light washes, subtle sound-ring arcs at the viewport corners, and a matching accent bar on the search card.
- No framework, no build step.
- Communicates with the Flask API via `fetch()`.
- Live preview is rendered by loading the `html_content` field returned by `POST /api/preview` (and `/api/regenerate` after edits) into an `<iframe srcdoc="…">` in the editor pane.
- The goal panel at the top calls `POST /api/agent/runs`. It shows the step list, source labels (`AI assist`, `Deterministic`, or fallback), sources, G4 rights review details (authors, licence and copyright status, source URLs, and confidence), review items, proposed fixes, and the result list with download links for a compiled setlist or rights review export. The Approve button calls `POST /api/agent/runs/<id>/approve` to save a deck, apply fixes, compile a setlist, or export a rights review. When a deck is ready, it loads the same preview and editors. Goals that start with "fix" or "improve" use G2; "build/make a set" or "setlist" goals use G3; "check sources/rights" goals use G4 and include the open deck when one is loaded; other goals use G1.
- The Checks panel shows fix notes from validation next to errors, warnings, overflow, and licensing.

---

## Known Limitations & Future Considerations

| Area | Current | Future Option |
|------|---------|--------------|
| Song source | Pluggable chord/lyric scrapers, one wired in by default | Add more public chord/lyric sources (e.g. Ultimate Guitar, OpenSong, Chordie) |
| Storage | Local disk | Swap `slide_storage.py` for a DB-backed implementation |
| Rate limiting | Disabled | Flask-Limiter + Redis |
| Multi-user | Not supported | Session-scoped slide libraries |
| Auth | None | Add auth if multi-user is needed |

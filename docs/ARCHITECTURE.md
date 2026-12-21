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
       ├── utils/yaml_converter.py     ← Facade for band_deck_core/yaml_converter.py
       ├── utils/yaml_api.py           ← /generate_yaml response builder
       ├── utils/marp_generator.py     ← Facade for band_deck_core/marp_generator.py
       ├── utils/html_renderer.py      ← Marp markdown → HTML via Marp CLI
       ├── utils/preview.py            ← /preview & /regenerate orchestration
       ├── utils/song_validator.py     ← Validation + overflow estimation
       ├── utils/arrangement_engine.py ← Section arrangement proposal/validation
       ├── utils/compiler.py           ← Multi-slide HTML deck assembly
       └── utils/slide_storage.py      ← File-based persistence
                 │
                 └── data/saved_slides/   ← .yaml / .marp.md / .html / .json artefacts
```

`band_deck_core/` is a neutral, standard-library-only package at the repository root. It owns the shared chord and ChordPro parsers, `SongYAML` models, converter, slide layout, brand asset, canonical deck adapter, and Marp renderer. The matching `src/utils/` modules are thin compatibility facades that re-export it. The `band-deck-slide-generator` skill imports `band_deck_core` directly. Neither the app nor the skill imports the other, so the skill can be extracted later by copying `band_deck_core/` with it.

---

## Module Responsibilities

### `src/routes/api.py`
- Defines the Flask Blueprint `api_bp` mounted at `/api/`.
- Each route handler is a thin wrapper: validate input → call a utility → return JSON or stream a file.
- **Does not** contain business logic.

### `src/utils/search.py`
- Routes searches in `search_song()` by artist type: CityAlight, Sovereign Grace Music, and Emu Music aliases try public chord charts first (with official lyrics fallback for CityAlight and Emu when no chart exists, and official Sovereign Grace Music charts last for Sovereign Grace Music); generic or empty artists try public-domain traditional-song chord charts first, then WorshipCommons, then Worship Together, then Ultimate Guitar, with Lyrics Hymn as the last lyrics-only fallback; other explicit artists keep Worship Together then WorshipCommons first, with the new sources as fallbacks. New sources register their own fetch + parse helpers.
- Parses Worship Together `<div class="chord-pro-line">` / `<div class="chord-pro-segment">` elements to extract interleaved chord + lyric pairs, grouped into named sections. Retries a title-only slug after an artist slug returns 404, validates the page H1 title, and validates `cludo:writer` / `cludo:worshipLeader` / `cludo:ministry` metadata against an explicit artist. For generic or empty artists, a failed direct slug falls back to Worship Together's public Cludo search and checks each result page title and metadata.
- Transposes chords: reads the original key from source metadata (`<meta property="cludo:originalKey">` for Worship Together), calculates semitone shift, and rewrites each chord symbol.
- Returns a plain dict with an optional `source_name` and optional `license_number`; knows nothing about PowerPoint or HTTP.

### `src/utils/song_matching.py`
- Shared title and artist normalisation for search sources: punctuation/case folding, digit-group folding (`10,000` / `10000`), `&`/`and` folding, artist aliases (`City Alight` → `CityAlight`, `Sovereign Grace` → `Sovereign Grace Music`, `Emu` → `Emu Music`), and generic/songbook labels (`Traditional`, `Mission Praise`, `Believer's Hymnbook`, and similar).
- Provides exact title matching (ignoring a trailing parenthetical subtitle on a numbered title such as `10,000 Miles (Live Version)`, while two different subtitles do not match), `query_title()` for search requests so `&` and `and` search the same, and artist matching so a search does not return a different song.

### `src/utils/ultimate_guitar_search.py`
- Searches Ultimate Guitar with the song title plus canonical artist, filters to public `Chords` results with an exact title and matching artist, and reads the embedded `.js-store` JSON.
- Converts `[tab]` / `[ch]` content, inline chord tags, CRLF line endings, repeat markers, and section headers into the shared sectioned plain-text shape, with transposition when the source key is known.

### `src/utils/hymn_search.py`
- Searches public-domain traditional songs on WorshipChordBook first, then Hymnal.net for chord charts, with an optional Lyrics Hymn lyrics-only fallback. It accepts an exact title match (plus writer match for a non-generic artist) and parses the chart HTML into the shared sectioned plain-text shape.
- Transposes each chord token from the chart's key metadata when a target key is requested.

### `src/utils/hymnal_search.py`
- Searches Hymnal.net and parses its verse chord containers into aligned chord/lyric rows, including split syllables and combined chord spans.
- Uses the displayed chord key from the page so transposition matches the chart content, and records the lyricist/composer when present.

### `src/utils/lyricshymn_search.py`
- Searches Lyrics Hymn for traditional-song lyrics when no chord chart is found, and splits the lyrics into numbered verse sections.
- Checks the songbook name against an explicit artist and returns lyrics-only results with no key.

### `src/utils/official_lyrics_search.py`
- Provides lyrics-only fallbacks from official CityAlight song pages and Emu Music song/product pages when no public chord chart exists.
- Stops at credits and metadata lines, keeps repeated section names distinct, and records CCLI numbers when present.

### `src/utils/sovereign_grace_search.py`
- Searches the official Sovereign Grace Music WordPress search API, accepts only exact song titles, and selects an official chart from the song page (ChordPro first, then Guitar Chart PDF, Lead Sheet, or Piano/Score).
- Parses official PDF charts with `pdfminer.six` character coordinates into aligned chord/lyric rows, filters title, credit, notation, and footer rows, keeps section labels, transposes to the target key, and records the chart key and CCLI number when present. For lead sheets, it splits chord and lyric rows at the horizontal position of mid-row section labels, moves a trailing hyphenated syllable into a section that starts on a new system, and numbers unnumbered `Verse` labels.

### `src/utils/worship_commons_search.py`
- Searches the public ChurchApps WorshipCommons catalog by `q` and accepts only an exact title match (plus an artist match when a non-generic artist is given).
- Fetches the song detail and converts its ChordPro into the same sectioned plain-text shape as `search.py`.
- Records the song page URL, writer, original key, and CCLI number when the source provides them.

### `src/utils/yaml_converter.py`
- Compatibility facade for `band_deck_core/yaml_converter.py`.
- Converts raw scraped output from `search.py` (plain-text sections with chord/lyric lines) into a typed `SongYAML` dataclass tree (`band_deck_core/yaml_models.py`).
- Infers section types (`verse`, `chorus`, `bridge`, `intro`, …) from section names via `infer_section_type()`.

### `band_deck_core/`
- Neutral shared package with no imports from `src/`, the skill package, or Flask.
- `chord_parser.py`: shared chord grammar, transposer, and chord HTML helpers.
- `chordpro_parser.py`: ChordPro parsing, highlight spans, and scripture markup.
- `yaml_models.py` and `yaml_converter.py`: `SongYAML` dataclasses and raw chart conversion.
- `slide_layout.py`: section/slide splitting and practice-note keys.
- `brand.py` and `assets/band-deck-stamp.svg`: bundled brand stamp for standalone decks.
- `canonical.py`: `SongYAML` ↔ canonical deck conversion and `marp_from_canonical`.
- `marp_generator.py`: shared Marp slide renderer for the app and skill.

### `src/utils/marp_generator.py`
- Compatibility facade for `band_deck_core/marp_generator.py`.
- `generate_marp(song, style, options)` — emits a Marp markdown deck for either the `musician` (chords, notes, navigation) or `audience` (centered lyrics using the Font Size setting, with a default guess that fits the longest lyric line, and copyright and license number) preset.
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
- `llm.py` — optional OpenAI-compatible JSON completion adapter (`BAND_DECK_AI_BASE_URL`, `BAND_DECK_AI_API_KEY`, `BAND_DECK_AI_MODEL`), with one retry by default and a `MeteredProvider` wrapper for AI call, prompt token, completion token, and cost limits. The wrapper meters each retry attempt and failed-attempt usage.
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
- Compatibility facade for `band_deck_core/canonical.py`.
- Translates app `SongYAML` data to the canonical deck shape, and back.
- `marp_from_canonical` renders canonical YAML through shared `generate_marp`; the skill scripts call it so app and skill slides share one renderer.
- Injects safe defaults for missing metadata and sources so the canonical contract accepts the result.
- Does not import skill code; the shared core has no Flask or app imports.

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
G       C    D       Em
We sing with joy, we sing again

Chorus
G  D     Em       C
We share the road side by side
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

Overflow warnings come from `src/utils/song_validator.py:estimate_slide_overflow(song, style)` rather than from a Python-side PowerPoint layout picker. The estimator counts lyric lines per section in the chosen style (`musician`, `audience`) and flags any section whose line count exceeds the configured per-slide cap.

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

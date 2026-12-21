# 🔌 Band-Deck API Reference

All endpoints are registered under the `/api/` prefix. General API rate limiting is disabled. When `BAND_DECK_PASSWORD` is set, every `/api/` endpoint requires HTTP Basic authentication (username `BAND_DECK_USERNAME`, default `band`). After 5 failed password attempts in 5 minutes from one client IP, that client gets HTTP `429` with a `Retry-After` header and `{"error": "Too many failed password attempts. Try again in N minutes."}` until the lockout ends. `GET /healthz` is the unauthenticated health probe.

---

## Endpoint index

| Method | Endpoint | Purpose |
| :----- | :------- | :------ |
| GET | `/api/search` | Search a song by title, artist, and optional key |
| GET | `/api/health` | Marp CLI status and storage usage (auth required when a password is set) |
| GET | `/healthz` | Public liveness probe (no login required) |
| GET | `/api/support` | Donation appeal settings for the web UI |
| GET | `/api/ai/status` | AI mode and provider configuration status |
| POST | `/api/generate_yaml` | Convert raw chart data into SongYAML |
| POST | `/api/preview` | Render an HTML preview deck from SongYAML |
| POST | `/api/regenerate` | Re-render after edits to SongYAML |
| POST | `/api/validate` | Return validation errors, warnings, overflow, and licensing notices |
| POST | `/api/download/<format>` | Render the open editor deck as HTML, Marp, PDF, or PPTX |
| POST | `/api/save_slide` | Save a slide as YAML, Marp Markdown, HTML, and JSON metadata |
| GET | `/api/saved_slides` | List metadata for every saved slide |
| GET | `/api/saved_slide/<id>/preview` | Return rendered HTML preview data for a saved slide |
| GET | `/api/saved_slide/<id>/download/<format>` | Download a saved slide in the requested format |
| PUT | `/api/saved_slide/<id>` | Update a saved slide with edited SongYAML |
| DELETE | `/api/saved_slide/<id>` | Delete a saved slide |
| POST | `/api/compile` | Combine selected saved slides into one HTML deck |
| POST | `/api/clear_temp_files` | Remove temporary files in `data/saved_slides/` |
| POST | `/api/agent/plan` | Build a plan for a G1-G4 goal (no side effects) |
| POST | `/api/agent/runs` | Run a G1-G4 goal; stops at approval gates |
| GET | `/api/agent/runs/<id>` | Get a stored run record |
| POST | `/api/agent/runs/<id>/approve` | Approve the pending save, fix apply, compile, or export |
| GET | `/api/agent/runs/<id>/compiled` | Download the compiled setlist deck (G3) |
| GET | `/api/agent/runs/<id>/export` | Download the rights review JSON (G4) |

---

## Endpoints

### `GET /api/search`

Search for a song and return structured lyrics/chords. The app routes the search by artist: CityAlight, Sovereign Grace Music, and Emu Music aliases try Ultimate Guitar public chord charts first (with official lyrics-only fallback for CityAlight and Emu when no public chart exists, and official Sovereign Grace Music charts last for Sovereign Grace Music); empty or generic artist labels such as `Traditional`, `Mission Praise`, or `Believer's Hymnbook` try WorshipChordBook and Hymnal.net traditional-song chords first, then WorshipCommons, then Worship Together, then Ultimate Guitar, and use Lyrics Hymn lyrics last; other explicit artists keep Worship Together then WorshipCommons first, with Ultimate Guitar and traditional-song sources as fallbacks. Worship Together also uses its public site search for generic or empty artists when the direct URL fails. All sources match the title exactly (a trailing parenthetical subtitle on a numbered title is ignored), so a different song is not substituted. `&` and `and` are treated the same in titles and search queries. `source_name` reports which source matched (for example `Worship Together`, `WorshipCommons`, `Ultimate Guitar`, `WorshipChordBook`, `Hymnal.net`, `Lyrics Hymn`, `CityAlight`, `Emu Music`, or `Sovereign Grace Music`).

**Query Parameters**

| Parameter | Required | Description |
|-----------|----------|-------------|
| `song` | ✅ | Song name (e.g. `Amazing Grace`) |
| `artist` | ❌ | Artist name or songbook label (e.g. `Bethel`, `City Alight`, `Mission Praise`) |
| `key` | ❌ | Target key for transposition (e.g. `G`, `F#`, `Bb`) |

**Example**
```bash
curl "http://localhost:5000/api/search?song=Amazing%20Grace&artist=Traditional&key=G"
```

**Success Response** `200 OK`
```json
{
  "title": "Amazing Grace",
  "search_name": "Amazing Grace",
  "artist": "Traditional",
  "content": "Verse 1\nG       G7         C         G\nAmazing grace, how sweet the sound\n...",
  "source_url": "https://worshipchordbook.com/hymns/amazing-grace",
  "source_name": "WorshipChordBook",
  "original_key": "G",
  "key": "G"
}
```

The response key `key` is present when a target key is requested. Official lyrics-only fallbacks (CityAlight and Emu Music) have no chords or key, so they return `original_key: null`. Some sources also include `license_number` when a CCLI number is found.

**Error Responses**

| Status | Body | Cause |
|--------|------|-------|
| `400` | `{"error": "Song name is required"}` | Missing `song` param |
| `404` | `{"error": "Song not found"}` | Scrape returned no result |

---

### `POST /api/download/<format>`

Render the song currently in the editor as a downloadable file. `format` is one of `html`, `marp`, `pdf`, or `pptx`. HTML/PDF/PPTX rendering needs Marp CLI (and a compatible browser for PDF). Optional `style` and `options` fields match the `/api/regenerate` payload so the file matches the preview.

**Request Body** — JSON:
```json
{
  "song": { "title": "Amazing Grace", "authors": ["Traditional"], "target_key": "G", "sections": {}, "arrangement": [] },
  "style": "musician"
}
```

**Responses**

| Status | Body | Cause |
|--------|------|-------|
| `200` | File attachment (`.html`, `.md`, `.pdf`, or `.pptx`) | Success |
| `400` | `{"error": "..."}` | Unknown format, missing song, or validation error |
| `500` | `{"error": "..."}` | Marp CLI could not render the file |

---

### `POST /api/save_slide`

Save a song in the requested formats (YAML, Marp markdown, HTML, and optionally PDF or PPTX) plus a JSON metadata sidecar. Structured `SongYAML` payloads with `sections` produce real YAML/Marp/HTML artefacts; legacy raw payloads keep placeholder files. PPTX requires Marp Core v3+ (it shells out to `marp --pptx`).

**Request Body** — JSON (same shape as the `search` response, without `pptx_preview`):
```json
{
  "title": "Amazing Grace",
  "search_name": "Amazing Grace",
  "artist": "Traditional",
  "content": "...",
  "original_key": "A",
  "key": "G"
}
```

**Success Response** `200 OK`
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "title": "Amazing Grace",
  "artist": "Traditional",
  "key": "G",
  "filename": "550e8400-e29b-41d4-a716-446655440000.pptx"
}
```

**Error Responses**

| Status | Body | Cause |
|--------|------|-------|
| `400` | `{"error": "No song data provided"}` | Empty or missing JSON body |

---

### `GET /api/saved_slides`

List all slides currently in the library.

**Example**
```bash
curl "http://localhost:5000/api/saved_slides"
```

**Success Response** `200 OK`
```json
[
  {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "title": "Amazing Grace",
    "artist": "Traditional",
    "key": "G",
    "filename": "550e8400-e29b-41d4-a716-446655440000.pptx"
  }
]
```

Returns an empty array `[]` if no slides are saved.

---

### `GET /api/saved_slide/<slide_id>/preview`

Return preview data for one saved slide. The response includes `id`, `title`, `html_content`, `slide_count`, `warnings`, and `source` (`html`, `yaml`, or `marp`). The stored HTML artefact is used when present. Slides saved without HTML are rendered on the fly from their stored YAML or Marp markdown.

**Success Response** `200 OK`
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "title": "Amazing Grace",
  "html_content": "<!DOCTYPE html>...",
  "slide_count": 6,
  "warnings": [],
  "source": "html"
}
```

**Error Responses**

| Status | Body | Cause |
|--------|------|-------|
| `404` | `{"error": "Slide not found"}` | Unknown `slide_id` |
| `404` | `{"error": "No previewable format is available for this slide", "available_formats": [...]}` | The slide has no HTML, YAML, or Marp artefact |
| `500` | `{"error": "Failed to render saved slide preview"}` | Marp CLI could not render the fallback preview |

---

### `GET /api/saved_slide/<slide_id>`

**Stub for the retired unversioned download endpoint.** Returns 404 with an explanatory message pointing callers to the per-format download route (`/api/saved_slide/<id>/download/<format>`).

The original route defaulted to PowerPoint; PowerPoint export is now retired, so the stub is the live behaviour of this URL.

---

### `DELETE /api/saved_slide/<slide_id>`

Delete a saved slide (removes both the `.pptx` and `.json` sidecar).

**Example**
```bash
curl -X DELETE "http://localhost:5000/api/saved_slide/550e8400-e29b-41d4-a716-446655440000"
```

**Success Response** `200 OK`
```json
{ "success": true }
```

**Error Responses**

| Status | Body | Cause |
|--------|------|-------|
| `404` | `{"error": "Slide not found"}` | Unknown `slide_id` |

---

### `GET /api/compile_slides`

**Removed.** This endpoint used to compile all saved slides into a single `.pptx` with a clickable index slide; PowerPoint export has been retired. The replacement is `POST /api/compile`, which assembles a single HTML deck with a clickable index for the supplied list of slide IDs.

---

### `POST /api/clear_temp_files`

Delete every file in `data/saved_slides/` that is not part of the saved-slide artefact set (i.e. anything other than `.yaml`, `.marp.md`, `.html`, `.json`, and any opt-in `.pdf`). This is safe to run at any time; it will never delete a saved slide or a compiled deck.

**Example**
```bash
curl -X POST "http://localhost:5000/api/clear_temp_files"
```

**Success Response** `200 OK`
```json
{ "success": true, "message": "Temporary files cleared." }
```

---

### `GET /api/support`

Report whether the donation appeal is enabled and the settings the web UI uses. This endpoint reads environment variables only. `BAND_DECK_DONATE_URL` defaults to `https://ko-fi.com/jonting`. The web UI uses these settings for the footer card, the header Support link, and the small reminder after a successful download or save.

**Success Response** `200 OK` (example with `BAND_DECK_COST_NOTE` set; the default response has `"cost_note": ""`)
```json
{
  "enabled": true,
  "url": "https://ko-fi.com/jonting",
  "button_label": "Support Band-Deck",
  "cost_note": "about $5 per month for hosting"
}
```

`enabled` is `true` when the donation URL is a valid `http(s)` URL. The default is `https://ko-fi.com/jonting`. Set `BAND_DECK_DONATE_URL` to another URL to change it, or to an empty or invalid value to hide the appeal; when the appeal is off, `url` is `""`. `button_label` is always `Support Band-Deck`. `cost_note` comes from `BAND_DECK_COST_NOTE` and is `""` when unset. No payment data is accepted or handled by the app.

---

### `GET /api/ai/status`

Report whether optional AI assistance is available for the current server configuration. This endpoint checks environment settings only. It does not call the AI provider.

**Success Response** `200 OK`
```json
{
  "available": true,
  "mode": "assist",
  "configured": true,
  "reason": "ready",
  "message": "AI is on. AI can help read goals and check search results. Assist and agent modes run the same fixed steps. If the AI service fails, the app uses built-in steps."
}
```

AI is available only when `BAND_DECK_AI_MODE` is `assist` or `agent` and the base URL, API key, and model are set. `reason` is `ready`, `mode_off`, or `provider_not_configured`. The response never includes the API key. `assist` and `agent` currently behave the same: both use the same fixed pipeline, checks, limits, and approval gates. The model does not choose or call tools.

---

### `POST /api/agent/plan`

Build a plan for one goal and write a run record to `data/runs/<run_id>.json`. This endpoint runs no song search, no render, no compile, no export, and no save. Supported goals: `G1` (make one deck), `G2` (fix an open deck or a saved slide), `G3` (build a set from saved slides), and `G4` (check sources and rights).

**Request Body** — JSON:
```json
{
  "goal": "G1",
  "mode": "off",
  "request": {
    "song": "Amazing Grace",
    "artist": "Traditional",
    "key": "G",
    "style": "musician",
    "outputs": ["yaml", "marp", "html"]
  }
}
```

- `goal` is optional and defaults to `G1`. Use `G2` (also `fix a deck` or `improve a deck`) to fix a deck. A G2 request needs either `request.song` (a SongYAML object), `request.song_yaml`, or `request.slide_id`.
- Use `G3` (also `build a set` or `setlist`) to build a set from saved slides. A G3 request needs `request.slide_ids` (ordered saved slide ids) or `request.songs` (saved song titles, or a comma-separated string). Free text such as `Build a set with Amazing Grace and Example Song` is parsed deterministically. Set `suggest_order: true` (or write `suggest an order`) to let AI propose the order when available; the order must be a full permutation of the resolved slides. An unknown or unclear song returns `status: "needs_input"`.
- Use `G4` (also `check sources and rights`) to review sources and rights. A G4 request needs `request.song` / `request.song_yaml` (an open deck), `request.slide_id`, `request.slide_ids`, or `request.songs`. Free text such as `Check sources and rights for Amazing Grace` is parsed deterministically.
- `mode` is optional and defaults to `BAND_DECK_AI_MODE` (`off` when unset). `assist` and `agent` use the AI provider when `BAND_DECK_AI_BASE_URL`, `BAND_DECK_AI_API_KEY`, and `BAND_DECK_AI_MODEL` are set. `assist` and `agent` are aliases today: both use the same fixed steps, AI roles, checks, limits, and approval gates. The model does not choose or call tools. Without a provider, the request uses deterministic planning for all steps and sets `fallback_reason`. When a provider is set, a failed AI step falls back for that step only, and later AI steps still use the provider.
- `request` accepts form fields at the top level as well. Either `song` or free text in `text` is required to produce a plan. Simple free text such as `Make a musician deck for Amazing Grace in G` is parsed deterministically when AI is off.
- `suggest_arrangement: true` lets AI propose a section order when the user gives no order. The order is checked before it is used.
- `style` is `musician` or `audience` (default `musician`).
- `outputs` defaults to `["yaml", "marp", "html"]`.

**Success Response** `200 OK`
```json
{
  "run_id": "uuid",
  "goal": "G1",
  "mode": "off",
  "requested_mode": "off",
  "model": null,
  "prompt_version": null,
  "status": "planned",
  "request": {"song": "Amazing Grace", "key": "G", "style": "musician", "outputs": ["yaml", "marp", "html"]},
  "questions": [],
  "fallback_reason": null,
  "steps": [
    {"step_id": 1, "skill": "request-intake", "mode": "deterministic", "source": "deterministic", "requires_approval": false, "status": "planned", "model": null, "prompt_version": null, "duration_ms": null}
  ]
}
```

Each step includes `skill`, `goal`, `reason`, `inputs`, `mode`, `source`, `requires_approval`, `status`, `model`, `prompt_version`, `duration_ms`, and `result` (`null` until execution). `source` is `deterministic`, `ai-assist`, or `deterministic-fallback`. `model` and `prompt_version` are set when that step uses AI; `duration_ms` is recorded when the step runs. The run record also stores the top-level `model` and `prompt_version` when AI is active. `library-store`, the G2 `deck-fix` apply step, the G3 `setlist-compile` compile step, and the G4 `rights-review` export step always have `requires_approval: true`.

If a required field is missing or invalid, the response is still `200 OK` with `status: "needs_input"`, empty `steps`, and a `questions` list. A non-object JSON body returns `400`.

---

### `POST /api/agent/runs`

Plan and execute one G1-G4 goal. `assist` and `agent` currently run the same fixed pipeline and have the same behavior. In either mode with a configured AI provider, AI assists with request parsing, the song candidate check, metadata extraction (grounded in the matching source fields only), arrangement suggestions (only when asked), plain-language fix notes, and setlist order suggestions (only when asked). The model does not pick skills or call tools; the runtime picks the skill path from the goal. Every AI step falls back to deterministic code if the provider fails or the result fails a deterministic check, and a single failed step does not turn off AI for later steps. Side effects stop at the approval gate.

A found song without a source URL, or an AI match check that returns `uncertain`, stops the run with `status: "needs_input"` and a question. Missing keys stay `unknown` across the app and agent layer and add review warnings or items; no module defaults a missing key to `C`. The generated slide HTML guesses a missing or unknown target key from the first chord and shows `(guessed)` in the metadata bar. `/api/validate` reports these as warnings for missing or unknown original and target keys. Unsafe AI fix notes (for example, text that claims a licence is approved or says issues can be ignored) are rejected, and the deterministic fix notes are used.

**Request Body** — same shape as `POST /api/agent/plan`.

**Response** `200 OK` — the stored run record, including step results and `artefacts`:

- `status: "awaiting_approval"` when all steps before `library-store` pass (G1), when fixes are proposed (G2), when the ordered set is proposed (G3), or when the rights review is ready (G4). `pending_step` names the step that needs approval. No slide is saved, no fix is applied, no deck is compiled, and no review file is written.
- `status: "needs_review"` when validation returns errors. `library-store` is marked `blocked`.
- `status: "failed"` when a skill fails (for example, song not found or Marp CLI missing). `error` explains why.
- `status: "needs_input"` when the request is missing a song, deck data, or saved slides, or when a found song has no citation URL or an uncertain match.

`artefacts` contains `canonical_yaml`, `song_yaml`, `sources`, `marp_markdown`, `html_content`, `slide_count`, `validation`, `transposition`, `arrangement_source`, `review_items`, `fixes`, `applied_fixes`, `style`, `saved_slide`, `slide_ids`, `setlist`, `setlist_order_source`, `compiled_path`, `rights_review`, and `export_path`. `validation.fix_notes` lists plain-language fix suggestions; `validation.plain_fix_notes` holds the AI wording when AI assist succeeded.

Run records also include `limits` (`max_steps`, `max_seconds`, `max_ai_calls`, `max_ai_cost_aud`, `max_prompt_tokens`, `max_completion_tokens`, `ai_retries`, and AI price settings) and `metrics` (`elapsed_ms`, `step_count`, `executed_steps`, `ai_steps`, `fallback_steps`, `llm_calls`, `prompt_tokens`, `completion_tokens`, `estimated_cost_aud`, and `llm_latency_ms`). Each step stores `model`, `prompt_version`, and `duration_ms` when it runs. A plan longer than `max_steps` returns `status: "failed"` with a clear error. A run that reaches `max_seconds` stops with `status: "failed"`; the elapsed time budget is kept across approval. An AI call that would exceed `max_ai_calls`, `max_prompt_tokens`, `max_completion_tokens`, or `max_ai_cost_aud` falls back to deterministic code for that step and records the reason. Each retry attempt counts as an AI call and adds its token usage when reported, or an input estimate when it is not.

---

### `GET /api/agent/runs/<run_id>`

Return a stored run record from `data/runs/<run_id>.json`. Returns `404` for an unknown or malformed id.

---

### `POST /api/agent/runs/<run_id>/approve`

Approve the pending action of a run and continue it.

- G1: runs `library-store` with approval and saves the slide. The new metadata is in `artefacts.saved_slide`.
- G2: applies only the proposed fixes that pass the deterministic checks, re-validates, and rebuilds the preview. When the request used `slide_id`, the saved slide is updated and its metadata is in `artefacts.saved_slide`.
- G3: runs `setlist-compile` with approval and writes one compiled HTML deck. The file path is in `artefacts.compiled_path`.
- G4: runs `rights-review` with approval and writes a JSON review summary under `data/exports/`. The file path is in `artefacts.export_path`.

Returns the updated run record with `200 OK`. Returns `404` for an unknown run, and `409` when the run has no pending action.

---

### `GET /api/agent/runs/<run_id>/compiled`

Download the compiled setlist HTML deck from an approved G3 run as `Compiled_Slide_Deck.html`. Returns `404` for an unknown run or missing file, and `409` when the run has no compiled deck yet.

---

### `GET /api/agent/runs/<run_id>/export`

Download the source and rights review summary from an approved G4 run as `rights-review.json`. The file lists each song's authors, licence number, copyright, source URLs with confidence, licence and copyright status, and items that need a human check. Returns `404` for an unknown run or missing file, and `409` when the run has no exported review yet.

---

## Content Format

The `content` field returned by `/api/search` is a plain-text string with sections separated by `\n\n`. Each section starts with a header line, followed by alternating chord and lyric lines:

```
Verse 1
G       C    D       Em
We sing with joy, we sing again

Chorus
G  D     Em       C
We share the road side by side
```

Chord lines and lyric lines are space-aligned so chords appear directly above the corresponding syllables.

# 📋 Architecture Decision Records

This file tracks significant design decisions made during development of Band-Deck. Each entry explains the **context**, the **decision**, and the **rationale**. This helps future contributors (and LLMs) understand *why* the code is the way it is.

---

## ADR-001 — Pluggable multi-source scraping

**Date**: Initial development  
**Status**: Active

### Context
Band-Deck needs reliable sources for songs with both lyrics and chords in a machine-parseable format, across many song genres. Most chord/lyric sites on the internet use inconsistent HTML, require accounts, or both, so the architecture is designed to be extended with additional pluggable scrapers, one at a time, as they become available.

### Decision
Design the scraping layer so the app can pull lyrics and chords from any number of public chord/lyric sites on the internet. Ship one default scraper registered in `src/utils/search.py` and consumed by the `/api/search` route so the rest of the pipeline can be validated end to end. Source registration lives behind a single seam — `src/utils/search.py` itself — so additional scrapers are added at that boundary without disturbing routes, validate, or slide generation.

### Rationale
- A pluggable, multi-source architecture keeps the app usable for as wide a range of songs as possible instead of being locked to a single catalogue; many sources are expected to ship over the app's lifetime.
- The boundary between scraping and the rest of the pipeline (`search_song` returning the same dict shape regardless of source) means new scrapers can be added without touching routes, validate, or slide generation.
- Shipping one default scraper today (rather than building an upfront plugin registry) keeps the seam small until a second source is wired in, which is exactly what motivates a fuller registry.

### Trade-offs
- Today's user-visible song catalogue mirrors whichever scrapers are wired in. Coverage widens as more scrapers ship, without further architectural change.
- Any single source may change its HTML structure without notice, breaking that scraper. The pluggable shape limits the blast radius so only one scraper needs fixing at a time; `src/utils/search.py` keeps fetch, parse, and transposition separable for that reason.
- The default scraper ships with two source-specific helpers — `format_worship_together_url()` and `extract_wt_chordpro_sections()` — whose names carry source-specific scope; deferring a rename or registry refactor until a second source is wired in keeps the change well-motivated.

---

## ADR-002 — Adaptive column layout instead of fixed layout

**Date**: Early development  
**Status**: Active

### Context
Songs vary enormously in length — a 2-verse song and a 6-section song with a bridge and tag need very different layouts to be readable on a projector.

### Decision
Dynamically determine column count (2–4) and font size (4–10pt) by iterating combinations until content fits within the slide bounds.

### Rationale
- A fixed layout would either waste space for short songs or overflow for long ones.
- Musicians project slides in real-time; overflow is not acceptable.
- The iteration approach is simple and deterministic (no ML, no heuristics beyond the grid math).

### Trade-offs
- Very long songs may still be unreadably small at 4pt / 4 columns. This is a hard limit of the approach.
- Section distribution is naive (even split by count, not by line density), so columns can be uneven.

---

## ADR-003 — Use `search_name` (user input) as the slide title and filename

**Date**: Early development  
**Status**: Active

### Context
The scraped `<h1>` title often differs from what users search for. For example, searching "10000 Miles" returns a page titled "10,000 Miles (Live)".

### Decision
Store and display the user's original search string as `search_name`, preferring it over `title` for slide headings and filenames.

### Rationale
- Musicians search by the name they know. The slide should match their expectation.
- Snake-cased `search_name` makes filenames predictable (e.g. `10000_miles.pptx`).

### Trade-offs
- If a user misspells the song name, the slide title will also be misspelled.

---

## ADR-004 — File-based storage with UUID filenames

**Date**: Initial development  
**Status**: Active

### Context
Band-Deck is a personal tool. Adding a database would increase operational complexity with no real benefit at this scale.

### Decision
Store each saved slide as a UUID-named pair: `<uuid>.pptx` + `<uuid>.json`. List slides by scanning for `.json` files.

### Rationale
- Zero infrastructure — no database server, no migrations.
- UUIDs avoid filename collisions even for songs with the same name.
- The JSON sidecar keeps metadata queryable without opening binary PPTX files.

### Trade-offs
- Not suitable for concurrent multi-user deployments (no locking, no transactions).
- Listing slides requires a directory scan, which is O(n) and has no indexing.
- If a `.pptx` is deleted without its `.json` (or vice versa), the pair is orphaned.

---

## ADR-005 — Monospace font (Consolas) for chord+lyric alignment

**Date**: Early development  
**Status**: Active

### Context
Chords must appear directly above the syllable they apply to. This alignment is encoded via space-padding in the `content` string.

### Decision
Use Consolas (a monospace font) for all slide content.

### Rationale
- With a proportional font, space-padded alignment breaks because characters have different widths.
- Consolas is available on all major platforms (Windows, macOS, Linux) and is embedded in the PPTX.

### Trade-offs
- Monospace fonts are less aesthetically pleasing than proportional fonts.
- No fallback if Consolas is unavailable on an unusual system.

---

## ADR-006 — In-memory rate limiting

**Date**: Initial development  
**Status**: Superseded; rate limiting is currently disabled

### Context
Band-Deck's `/api/` endpoints scrape an external site. Unbounded scraping risks being blocked or causing harm to the source site.

### Decision
The previous simple per-IP timestamp dictionary in `api.py` was removed. Band-Deck currently does not enforce application-level request throttling.

### Rationale
- Keeps local rehearsal workflow requests from being blocked by app-level throttling.
- Avoids maintaining a single-process limiter that does not behave correctly under multi-worker deployment.

### Trade-offs
- No app-level protection against bulk requests.
- Recommendation: add `Flask-Limiter` + Redis, or equivalent reverse-proxy throttling, before any public deployment.

---

## ADR-007 — Vanilla JS frontend (no framework, no build step)

**Date**: Initial development  
**Status**: Active

### Context
The frontend is a single-page UI for searching, previewing, and managing slides.

### Decision
Use plain HTML, CSS, and JavaScript served directly by Flask's `static` folder. No npm, no bundler.

### Rationale
- Zero build tooling to maintain or break.
- The UI is simple enough that a framework adds no real value.
- Python developers maintaining this project don't need to manage a JS ecosystem.

### Trade-offs
- No hot module reload during development.
- Refactoring the JS is harder without module bundling for large feature additions.

---

## ADR-008 — Deterministic agent skill layer with canonical deck adapter

**Date**: Phase 1 implementation  
**Status**: Active

### Context
Band-Deck is moving to goal-driven agents, but the current Python pipeline is deterministic and must keep working when AI is off or unavailable. The portable `band-deck-slide-generator` package also uses a canonical deck shape that differs from the app's `SongYAML` model.

### Decision
- Add `src/agents/` with typed skill manifests, a registry, deterministic executors, a G1 planner, a run manager, and JSON run records under `data/runs/`.
- Expose `POST /api/agent/plan`, `POST /api/agent/runs`, and `GET /api/agent/runs/<run_id>`.
- Default `BAND_DECK_AI_MODE` to `off`. Phase 1 executes only deterministic skills; a request for `assist` or `agent` mode is marked as a deterministic fallback.
- Stop execution before `library-store` until the user approves.
- Add `src/utils/skill_adapter.py` to translate `SongYAML` ↔ canonical deck shape. The portable skill package stays Flask-free.

### Rationale
- Existing utilities stay the source of truth for parsing, transposition, validation, rendering, and storage.
- A common skill layer lets AI steps be added per skill in later phases without changing the deterministic path.
- Run records make every plan and fallback visible and repeatable.

### Trade-offs
- Phase 1 has no approval endpoint or UI yet, so a run stops at `awaiting_approval` and does not save.
- `library-store` wraps the existing `save_slide` path, which still writes placeholder format files on first save.
- The adapter adds `app_type` on canonical sections when the app section type is outside the canonical enum (`outro`, `interlude`).
- Phase 1 supported only `off`; ADR-009 adds optional AI assist.

---

## ADR-009 — Optional OpenAI-compatible AI assist with deterministic fallback

**Date**: Phase 2 implementation  
**Status**: Active

### Context
Phase 2 adds AI assistance to the G1 song-to-deck flow: parsing unclear free-text requests and checking the found song match. The app must still work with no AI key, and users need to see when AI was or was not used.

### Decision
- Add `src/agents/llm.py`, a provider-neutral JSON completion adapter for OpenAI-compatible chat completion endpoints. Provider settings come only from environment variables (`BAND_DECK_AI_BASE_URL`, `BAND_DECK_AI_API_KEY`, `BAND_DECK_AI_MODEL`, optional `BAND_DECK_AI_TIMEOUT`).
- Add deterministic free-text parsing for common request forms in `src/agents/text_request.py`.
- Use AI in `assist` and `agent` modes only for request parsing and the research candidate check. Structured request fields always win over AI output. AI output goes through the same deterministic validation as form input.
- Every AI call falls back to deterministic code when the provider is missing, fails, or returns invalid data. Results record `source` as `ai-assist`, `deterministic`, or `deterministic-fallback`, and the run records `fallback_reason`.
- Add a goal input and run panel to the frontend. It shows steps, source labels, sources, review items, and loads the preview when the run stops at `awaiting_approval` or `needs_review`.

### Rationale
- The app stays fully usable with AI off.
- One small provider interface avoids coupling the app to a vendor and keeps tests network-free through a fake provider.
- The same deterministic checks gate both AI and form input.

### Trade-offs
- Only two steps use AI in this phase; other skills remain deterministic even in `assist` mode.
- A real AI run needs a compatible provider endpoint and credentials; there is no built-in model.
- The goal UI does not yet include the approval action for saving; saving still uses the existing Save Slide button.

---

## ADR-010 — Fallback song source and Marp Node.js resolution

**Date**: Bug fix after live testing  
**Status**: Active

### Context
Worship Together has no page for a traditional song, so the G1 run stopped at song research. Also, Marp was installed under an `nvm` Node.js 24 directory, but the `marp` command used the old system Node.js 12 and failed.

### Decision
- Add WorshipCommons (ChurchApps) as a second public source in `src/utils/worship_commons_search.py`. `search_song()` tries Worship Together first and then WorshipCommons.
- WorshipCommons accepts only an exact title match. When the user gives an artist, it must match the writer unless the artist is a generic label such as "Traditional". This prevents substitution of a different song.
- Convert WorshipCommons ChordPro into the existing sectioned plain-text search shape, so normalisation, transposition, rendering, validation, and approval stay unchanged.
- In `html_renderer.py`, find a Node.js 18+ binary in a versioned install directory near Marp or under `~/.nvm` and add its directory to `PATH` for Marp calls.
- The goal run panel shows plain status words instead of the raw `mode: off` value.

### Trade-offs
- A live song search needs network access to one of the public sources.
- The Node.js path fix relies on a versioned folder name such as `v24.18.1`; a Node.js 18+ system install on `PATH` needs no fix.
- AI mode remains available through the API and environment, but the goal panel does not show the raw mode value.

---

## ADR-011 — Phase 3 improvement agents, G2 fix flow, and approval endpoint

**Date**: Phase 3 implementation  
**Status**: Active

### Context
Phase 2 left several AI roles unused (`metadata-source`, `arrangement-plan`, `deck-validate`), had no G2 goal, and had no way to approve the pending `library-store` step. Users could see validation warnings but had to fix them by hand.

### Decision
- Add `src/agents/improvement_agent.py`. `MetadataAgent` accepts AI metadata only when every value appears in the source data and passes basic type and key checks. `ArrangementAgent` asks AI for a section order only when the request sets `suggest_arrangement`, and checks the order with `validate_arrangement` and a full-section check. `ReviewAgent` adds deterministic `fix_notes` to validation and stores AI wording in `plain_fix_notes`; the verdict and all deterministic lists stay unchanged.
- Add the `deck-fix` skill and `src/agents/deck_fixes.py`. Proposed fixes are small typed changes: prune arrangement references to missing sections, set a missing target key from the original key, or switch to a deck type with more room when overflow is found. Each fix is checked again when it is applied, and lyrics must stay identical.
- Add goal G2 (`fix a deck`): `deck-validate` → `deck-fix` (propose) → `deck-fix` (apply, approval required) → `deck-build`. The run stops at the apply step. Approval applies only validated fixes, re-validates, rebuilds the preview, and updates the saved slide when `slide_id` was given.
- Add `POST /api/agent/runs/<run_id>/approve`. G1 approval runs `library-store`; G2 approval applies fixes. The run record stays stored with the new status and artefacts.
- `library-store` now passes the full structured song to `save_slide`, so an approved G1 save writes real YAML, Marp, and HTML artefacts.
- The goal panel adds an Approve button, a proposed-fix list, and G2 routing for goals that start with "fix" or "improve". The Checks panel shows fix notes.

### Rationale
- Validation, transposition, rendering, storage, and licence verdicts stay deterministic.
- AI output never reaches the song data without a deterministic check in front of it.
- Approval is recorded in the run record before any side effect runs.

### Trade-offs
- G2 fixes cover only issues that can be fixed without inventing content. Invalid chords, missing authors, and licence gaps stay as review items.
- AI metadata extraction reads only the stored source data, not the live web page, so it can add only fields that the scraper already captured.
- A G2 run stops for approval even when no automatic fix is proposed; the user still sees the validation review items.

---

## ADR-012 — Phase 4 library agent (G3 setlist), rights review (G4), and export

**Date**: Phase 4 implementation  
**Status**: Active

### Context
Users could save slides and compile selected slides by hand, but the agent layer only handled G1 and G2. There was no goal to build a set from saved slides, no AI order suggestion, and no exportable source and rights review list.

### Decision
- Add `src/agents/library_agent.py`. Saved slides are resolved by exact title (with an optional artist check and a substring fallback) or by slide id. An unclear or missing match returns a question, not a guess. Simple setlist and rights requests are parsed deterministically.
- Add goal G3 (`build a set` / `setlist`): `setlist-compile` proposes the resolved order (no side effects), then `setlist-compile` compiles the HTML deck only after approval. AI may suggest the order only when `suggest_order` is set or the text asks for one. An AI order must be a full permutation of the resolved slide ids; otherwise the given order is used and the step is marked fallback.
- Add the `rights-review` skill and `src/agents/rights_review.py`. It builds a deterministic summary per song: authors, licence number, copyright, source URLs with confidence, licence and copyright status, and items that need a human check. Missing facts never become facts. The export step writes a JSON file under `data/exports/` only after approval.
- Add goal G4 (`check sources and rights`): `rights-review` collects the summary, then `rights-review` exports it on approval. G4 accepts an open deck (`song` / `song_yaml`), a saved slide id, an ordered list of slide ids, or saved song titles.
- Add `GET /api/agent/runs/<run_id>/compiled` and `GET /api/agent/runs/<run_id>/export` to download the G3 deck and G4 review file. `library-store`, `setlist-compile` (compile step), and `rights-review` (export step) keep `side_effects: approval-required`.
- The goal panel routes G3 and G4 text goals, shows the setlist entries and download links after approval, and changes the Approve button label for compile and export steps.

### Rationale
- Order suggestions and rights facts stay checked by deterministic code. AI cannot add songs, reorder to a partial list, or mark a licence as approved.
- Both new side effects (compile and export) follow the same approval gate as save and fix apply.
- Exports are plain JSON so they can be read, stored, or attached to a rehearsal or event plan.

### Trade-offs
- Title matching is simple. Two saved slides with the same title return a question; the user must use a slide id.
- Free-text setlist splitting uses commas and "and", so a title that contains "and" needs an explicit `songs` list or `slide_ids`.
- The rights review reads stored song data only. It does not fetch live pages or check a licence database.

---

## ADR-013 — Phase 5 offline evaluation, prompt-injection guards, retries, and limits

**Date**: Phase 5 implementation  
**Status**: Active

### Context
Phase 5 needs fixed product measures, protection against instructions in scraped pages, and hard limits so a run cannot use unbounded steps, time, AI calls, or AI spend.

### Decision
- Add `src/agents/guardrails.py`. It detects common instruction-like phrases in untrusted data, replaces matching lines with a marker before the data goes to a model, and returns a review item when found. Song research, metadata extraction, research checks, arrangement suggestions, review notes, and setlist order prompts all mark untrusted data and use the cleaned copy.
- Add a retry rule to `OpenAICompatibleProvider`: one retry by default (`BAND_DECK_AI_RETRIES`, default `1`) for a failed request or invalid JSON. Final failures still become a per-step deterministic fallback.
- Add `MeteredProvider` in `src/agents/llm.py`. It counts AI calls, prompt and completion tokens, latency, and estimated cost, and enforces `BAND_DECK_AI_MAX_CALLS` and `BAND_DECK_AI_MAX_COST_USD`. Token counts come from provider usage when present; otherwise they use a simple character estimate. Prices come from `BAND_DECK_AI_PRICE_INPUT_PER_1K` and `BAND_DECK_AI_PRICE_OUTPUT_PER_1K`.
- Enforce plan and run limits in `runtime.py`: `BAND_DECK_AGENT_MAX_STEPS` and `BAND_DECK_AGENT_MAX_SECONDS`. A plan that is too long, or a run that runs out of time, stops with a clear error before the next side effect. Run records store `limits` and `metrics` (`elapsed_ms`, `step_count`, `executed_steps`, `ai_steps`, `fallback_steps`, `llm_calls`, token counts, `estimated_cost_usd`, and `llm_latency_ms`).
- Add `src/agents/eval_fixtures.json` (fixed offline G1-G4 requests, saved slides, song YAML, and failure-path scenarios) and `src/agents/evaluation.py`. The harness patches song search, preview rendering, saved slides, and export paths, writes run records to a temporary folder, makes no network or Marp calls, and reports expectation match rate, validation pass rate, edit count, fallback rate, latency, and estimated cost.

### Rationale
- Scraped lyric and chord pages must never direct agent behavior. Cleaning untrusted text and keeping every deterministic check in place limits the effect of an injection.
- Per-step fallback keeps the flow usable when a limit is reached; the fallback source label and reason stay visible in the run record.
- Fixed offline fixtures give repeatable measures without network flakiness or cost.

### Trade-offs
- Injection detection uses a short list of phrase patterns and removes whole lines. Creative wording may not match, and a normal lyric line that matches is removed from the AI input only, not from the saved song.
- Cost is an estimate. Default prices are placeholders and should be set to the provider's prices for real accounting.
- The offline fixture set is small and covers G1 requests only. A larger set can be added without changing the harness.

---

## ADR-014 — Hardening follow-up after the Phase 5 assessment

**Date**: Hardening review  
**Status**: Active

### Context
A review of `docs/AGENTIC_PLAN.md` found gaps between the plan and the Phase 5 implementation: a failed request-intake call disabled AI for the rest of the run, uncited or uncertain song matches continued, missing keys became `C`, unsafe AI fix notes were shown, run records lacked model provenance, G4 details were missing from the UI, the time budget reset on approval, and retries were under-metered.

### Decision
- Keep the requested AI mode active after one step falls back. Only that step is marked `deterministic-fallback`; later AI steps still call the provider.
- Stop with `needs_input` when a found song has no source URL or the AI match check is `uncertain`.
- Use `unknown` plus a review item for missing keys in `metadata-source`, `chart-normalise`, and `transpose-key`; never default to `C`. Missing keys stay `unknown` across the app model, converter, preview, compiler, migration, API payload mapping, storage, and adapter, and `validate_song` emits review warnings for missing or unknown keys. The generated slide HTML guesses a missing or unknown target key from the first chord and marks it `(guessed)` in the metadata bar.
- Reject unsafe AI fix notes (licence approval claims, ignore-issue text, or instruction-like phrases) and keep the deterministic fix notes.
- Store top-level `model` and `prompt_version` and per-step `model`, `prompt_version`, and `duration_ms` in run records.
- The goal panel shows G4 rights review details and sends the open deck for G4 goals even when the text contains "for".
- Keep the elapsed time budget across approval, and meter each retry attempt and its usage in `MeteredProvider`.

### Rationale
- Per-step fallback keeps later AI steps available while keeping each result's source visible.
- Stopping on weak citations or uncertain matches avoids using the wrong song or hiding an uncited source.
- Provenance and correct metering make run records and cost limits trustworthy.

### Trade-offs
- An uncited song or uncertain match now needs a user answer instead of continuing with a note.
- Retry attempts add to AI call counts and estimated cost; failed attempts without usage use an input-token estimate.
- The time limit counts active run time across approval, not time spent waiting for the user.

---

## ADR-015 — Keep `assist` and `agent` modes the same for now

**Date**: Mode decision follow-up  
**Status**: Active

### Context
The agentic plan described `assist` and `agent` as different modes, but the implementation runs the same fixed G1-G4 pipeline in both. The model never selects tools: the runtime picks skills from the goal, and each skill runs one deterministic executor. Skill manifest `tools` entries list the utilities a skill wraps, not actions the model can call.

### Decision
- Keep `assist` and `agent` as aliases for the same fixed pipeline. Both modes use the same plan, skills, AI roles, checks, limits, retries, fallbacks, and approval gates. Only the recorded `mode` and `requested_mode` values differ.
- Document the shared behavior in the agentic plan, API reference, architecture, deployment guide, and AI status message.
- Add tests that compare an `assist` run with an `agent` run and require the same step skills, sources, statuses, approval flags, AI calls, and artefacts.
- Do not add a tool allow-list while the model cannot choose tools. If future work lets the model select tools, add an enforced per-skill allow-list first and limit model-selected tools to `agent` mode.

### Rationale
- An allow-list has nothing to enforce when every tool call comes from a fixed runtime plan. Documenting the alias is more accurate and safer than implying that `agent` mode has extra autonomy.
- Keeping one path avoids drift between two modes while the approval gates and deterministic checks already cover side effects.
- A behavior test makes the shared contract visible and prevents accidental divergence.

### Trade-offs
- The `agent` name does not yet unlock autonomous tool selection. Users get the same behavior from either AI mode.
- A future model-driven tool mode needs its own allow-list, tests, and documentation before it can ship.

---

## ADR-016 — Expanded search sources for CityAlight, Sovereign Grace Music, Emu Music, and traditional songs

**Date**: December 16, 2026  
**Status**: Active

### Context
Users want songs from CityAlight, Sovereign Grace Music, Emu Music, and older traditional songs from songbooks such as Believer's Hymnbook or Mission Praise, in addition to the existing Hillsong, Chris Tomlin, and Phil Wickham coverage. The existing search only tried Worship Together and WorshipCommons, and the Worship Together artist slug failed for some songs whose page uses a shorter slug.

### Decision
- Add Ultimate Guitar public chord-chart search in `src/utils/ultimate_guitar_search.py`. It requires an exact title and a matching artist (unless the artist is generic), skips private and marketing duplicates, parses embedded `.js-store` JSON, and converts `[tab]`/`[ch]` content into the shared sectioned plain-text shape with transposition when the source key is known.
- Add WorshipChordBook public-domain traditional-song search in `src/utils/hymn_search.py`. It accepts an exact title match plus writer match for a non-generic artist, parses the chart HTML into aligned chord/lyric rows, and transposes from the chart's key metadata.
- Add lyrics-only fallbacks from official CityAlight and Emu Music pages in `src/utils/official_lyrics_search.py` for songs that have no public chord chart. They drop credits and metadata, keep repeated section names distinct, and record CCLI numbers when present.
- Add `src/utils/song_matching.py` for shared title/artist normalisation, known aliases (`City Alight` → `CityAlight`, `Sovereign Grace` → `Sovereign Grace Music`, `Emu` → `Emu Music`), and generic labels (`Traditional`, `Mission Praise`, `Believer's Hymnbook`, and similar).
- Route searches in `search_song()`: CityAlight, Sovereign Grace Music, and Emu Music aliases try Ultimate Guitar first (with CityAlight/Emu official lyrics as the next fallback); empty or generic artists try traditional-song sources first; other explicit artists keep Worship Together then WorshipCommons first, with Ultimate Guitar and traditional-song sources as fallbacks.
- Keep the existing search-result shape unchanged, with optional `license_number` from new sources. Retry a title-only Worship Together slug after an artist-slug 404, and reject it when the page writer or `cludo:worshipLeader` metadata does not match an explicit artist.

### Rationale
- The new sources cover the requested artists and older traditional songs without changing the UI or the downstream YAML, validation, or rendering pipeline.
- Exact title and artist checks prevent substituting a different song, which matters when a query has no artist or uses a songbook label.
- Routing by artist type keeps mainstream searches on the existing sources and adds extra requests only where they are likely to help.

### Trade-offs
- New sources depend on third-party HTML and JSON shapes, which can change without notice; a failed or malformed response returns `None` and the next source is tried.
- CityAlight and Emu Music fallback results are lyrics-only when no public chord chart exists.
- Traditional-song sources return public-domain charts; copyrighted modern songs still depend on the public chord sources and the user's own licence.

---

## ADR-017 — Fix Mission Praise title matching, add official Sovereign Grace Music charts, and fold `&`/`and`

**Date**: December 16, 2026  
**Status**: Active

### Context
A search with the generic `Mission Praise` label matched the wrong Worship Together page because the direct artist and title slugs did not find the correct artist page. Five Sovereign Grace Music songs had no usable public chart from the existing sources. A CityAlight search for a title with `&` failed on Ultimate Guitar because the `&` was dropped from the query, while `and` found the chart.

### Decision
- Add `query_title()` in `src/utils/song_matching.py` to replace `&` with `and`, and use it for search queries and URL slugs in all sources.
- Let `title_matches()` ignore a trailing parenthetical subtitle on a numbered title, so `10,000 Miles` matches `10,000 Miles (Live Version)`, while still rejecting extra non-parenthetical words and two different parenthetical subtitles.
- Validate the Worship Together page H1 title with `title_matches()`. For generic or empty artists only, fall back to Worship Together's public Cludo search when the direct slugs fail or do not match, and check each result page title and artist metadata.
- Add `src/utils/sovereign_grace_search.py` using the official Sovereign Grace Music WordPress search API and official song pages. Prefer ChordPro, then Guitar Chart PDF, Lead Sheet, and Piano/Score. Parse PDF charts with `pdfminer.six` character coordinates, transpose to the target key, and record the chart key and CCLI number.
- Add `sovereign_grace` last in the Sovereign Grace Music routing order so existing public chart matches keep priority.

### Rationale
- Using the site's own search avoids guessing slugs for songbook labels and still rejects a page with a different title or artist.
- Official Sovereign Grace Music charts fill the missing-song gap with accurate chords and keys.
- Normalising `&` to `and` makes both spellings return the same chart without changing title matching rules.

### Trade-offs
- The Cludo search endpoint and response shape are third-party and can change; a failed search returns no candidates and the next source is tried.
- PDF chart parsing depends on the chart layout. Lead sheets with notation may produce hyphenated lyric syllables. Mid-row section labels are split using their horizontal position, a trailing hyphenated syllable moves into a section that starts on a new system, and unnumbered `Verse` labels are numbered in order.
- `pdfminer.six` adds a PDF parsing dependency.

---

## ADR-018 — Add Hymnal.net and Lyrics Hymn fallbacks for Believer's Hymnbook songs

**Date**: December 16, 2026  
**Status**: Active

### Context
WorshipChordBook has no match for several songs with the Believer's Hymnbook label. Hymnal.net has public chord charts for some of them, and Lyrics Hymn has the Believer's Hymnbook lyrics for all of them.

### Decision
- Add `src/utils/hymnal_search.py` to search Hymnal.net and parse its verse chord containers into aligned chord/lyric rows. Use the displayed chord key from the page so transposition matches the chart content.
- Add `src/utils/lyricshymn_search.py` to search Lyrics Hymn and return sectioned lyrics-only results when no chord chart is found.
- Keep `search_hymn()` as the traditional-song entry point and try WorshipChordBook, then Hymnal.net, then Lyrics Hymn. Stop after a WorshipChordBook artist mismatch so an explicit wrong artist does not fall through to another source.

### Rationale
- Hymnal.net provides chords for most missing traditional songs, and Lyrics Hymn covers the remaining titles with clean verse lyrics.
- Keeping the fallback order inside `search_hymn()` leaves the main search routing and result shape unchanged.

### Trade-offs
- Hymnal.net and Lyrics Hymn depend on third-party HTML shapes that can change without notice.
- Lyrics Hymn results have no chords or key, so they return `original_key: null`.
- Hymnal.net can display chords in a different key from the printed original; the app records the displayed chord key.

---

## ADR-019 — Prefer traditional-song chord charts before Lyrics Hymn

**Date**: December 17, 2026  
**Status**: Active

### Context
A generic Mission Praise search matched a Lyrics Hymn page for a different song with the same title before Worship Together could return the correct chart. Another Mission Praise search matched short lyrics from a different song. The lyrics-only Lyrics Hymn fallback ran before the mainstream chord sources.

### Decision
- Keep `search_hymn()` as the traditional-song entry point, with `include_lyrics=False` to skip the Lyrics Hymn fallback.
- Route generic and empty artists through traditional-song chord charts (WorshipChordBook, Hymnal.net), then WorshipCommons, then Worship Together, then Ultimate Guitar, and use Lyrics Hymn last.
- Keep existing routing for explicit artists.

### Rationale
- Chord charts should win over lyrics-only fallbacks for traditional-song queries.
- Worship Together has the correct chart for the first case, and WorshipCommons has the correct traditional-song chart for the second case.
- Believer's Hymnbook titles without a chord chart still reach the Lyrics Hymn fallback.

### Trade-offs
- Generic searches can make one extra chord-source request before using Lyrics Hymn.
- The source order in `search_song()` now differs between generic and explicit artists.

---

## ADR-020 — Add prompt and completion token limits per run

**Date**: December 21, 2026  
**Status**: Active

### Context
AI cost limits depend on price settings. If prices are wrong or change, the cost limit can be too loose or too strict. A token limit uses the token counts reported by the provider and needs no price data.

### Decision
- Add `BAND_DECK_AI_MAX_PROMPT_TOKENS` (default `20000`) and `BAND_DECK_AI_MAX_COMPLETION_TOKENS` (default `4000`) to `get_agent_limits()`.
- Enforce both limits in `MeteredProvider._enforce_limits()` before each AI call and retry attempt, the same way as `BAND_DECK_AI_MAX_CALLS` and `BAND_DECK_AI_MAX_COST_USD`. A reached limit raises `LLMError` and the step falls back to deterministic code.
- Keep the price estimate and the AI cost limit alongside the token limits.

### Rationale
- Separate prompt and completion limits match the two token prices and do not depend on price configuration.
- Keeping the cost limit still caps spend when prices are set correctly.

### Trade-offs
- The token limits check tokens used by earlier calls, not the size of the next call, so one large call can pass the limit.
- The defaults are placeholders and may need tuning for larger runs or larger models.

---

## ADR-021 — Use AUD for AI cost estimates and limits

**Date**: December 21, 2026  
**Status**: Active

### Context
AI cost estimates and limits were named and shown in USD. The project needs AUD as the price unit.

### Decision
- Rename `BAND_DECK_AI_MAX_COST_USD` to `BAND_DECK_AI_MAX_COST_AUD` (default `0.50`). The old variable is no longer read.
- Rename the limit and metric keys `max_ai_cost_usd` to `max_ai_cost_aud` and `estimated_cost_usd` to `estimated_cost_aud`. The evaluation summary uses `total_estimated_aud` and `average_estimated_aud`, and fixtures use `min_estimated_cost_aud`.
- Treat `BAND_DECK_AI_PRICE_INPUT_PER_1K` and `BAND_DECK_AI_PRICE_OUTPUT_PER_1K` as AUD prices per 1,000 tokens. Default values stay the same as placeholders.
- Show the cost limit error and evaluation report cost in `A$`.

### Rationale
- One currency for limits, prices, metrics, and reports keeps the cost estimate consistent.

### Trade-offs
- Existing run records and scripts that read the old USD keys or environment variable need an update.
- The numeric defaults are not converted. Set real AUD prices to match your provider.

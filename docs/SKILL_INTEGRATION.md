# 🧩 Band-Deck Skill Integration Plan

> **Status:** Phase 1 adapter implemented (`src/utils/skill_adapter.py`, used by the agent layer). Phase 2 and Phase 3 items are still open.
> **Audience:** Contributors and reviewers working across the Flask app (`src/`) and the portable skill package (`band-deck-slide-generator/`)
> **Goal:** Make the `band-deck-slide-generator` skill the preferred deck-rendering engine inside the `band-deck` Flask app, without sacrificing the skill's portability for LLM-agent use.

---

## 1. Why this plan exists

Band-Deck already renders Marp decks through `src/utils/marp_generator.py`, and the `band-deck-slide-generator` skill package already ships an independent Marp generator (`scripts/band_deck_helpers.py::generate_practice_marp`). Today these two generators drift independently, and only a fraction of the skill's features (render config, overflow splitting, source attribution, review mode) is reachable from the Flask app.

The shared surface between them is already concrete:

- `src/utils/chord_parser.py` is imported by the skill scripts (`CHORD_BRACKET_RE`, `format_chord_inner`, `transpose_chord_string`). This is the only seam the two codebases share today — and it should remain the only Flask-side module the skill depends on.
- `tests/test_band_deck_skill_package.py` already proves the skill scripts run as a portable CLI.

What the skill gives us that the app does not:

| Skill capability | Available in app today? |
|---|---|
| `overflow_strategy: split` with `cont.` continuation slides | No — app warns but does not split |
| Per-slide `max_line_pairs_per_slide`, `font_size_px`, `lyric/chord/bar_font_px` | No — only one global `MarpOptions.font_size` |
| Now / Next / After context sidebar | Partial — current/next only |
| Source-attribution panel and `review` mode | No |
| `validation.human_review_required` + `verification.{lyrics,chords,ccli}` surfaced on slides | No |
| CLI transposition `--to-key` that round-trips back into the YAML | No — only at search time, not persisted |
| Canonical JSON Schema contract (`schema/song-deck.schema.yaml`) | Partial — `src/schema/song.schema.json` is a parallel schema |

See `docs/ARCHITECTURE.md` for the current Flask-app data flow and `docs/DECISIONS.md` for prior architectural choices.

---

## 2. Integration shapes considered

### A. Adapter — use the skill as a library (recommended)

A thin `src/utils/skill_adapter.py` translates `SongYAML` ↔ the canonical dict shape and delegates Marp generation to the skill's `generate_practice_marp`. The Flask app keeps its own data model, editors, and storage; the skill becomes the **preferred** Marp producer.

### B. Subprocess delegation

Call `validate_deck.py` / `yaml_to_marp.py` / `regenerate_outputs.py` from `slide_storage.save_slide` and `/validate` / `/regenerate` routes via `subprocess.run`, and write the skill's `.marp.md` and `.html` directly into `data/saved_slides/<id>/`.

### C. Canonical YAML as the on-disk source of truth

Restructure the app so `data/saved_slides/<id>.yaml` already uses the canonical shape, and have `generate_practice_marp` consume it directly. Editors round-trip through a `SongYAML ↔ canonical` translator.

| | A — Adapter | B — Subprocess | C — Canonical YAML |
|---|---|---|---|
| Implementation effort | Medium | Lowest | Highest |
| Skill stays LLM-callable | ✅ | ✅ | ✅ |
| `SongYAML` data model kept intact | ✅ | ✅ | ❌ (large refactor) |
| Skill features reach users quickly | ✅ | ✅ | ✅ |
| Error handling | Python exceptions | Exit codes + stderr | Python exceptions |
| Frontend changes | Small (pass `render` block) | None | Large (canonical shape on the wire) |
| Per-save cost | One Python call + one Marp CLI invocation | One Python startup + one Marp CLI invocation + spawn churn | One Python call + one Marp CLI invocation |

**Why A wins over B:** `tests/test_band_deck_skill_package.py` proves the skill scripts run as subprocesses, so B *works* — but every preview/save pays a Python startup + spawn cost and converts clean Python errors into "did exit code 0?". Library import is faster, gives typed errors, and lets the adapter reuse parts of `preview.py` / `slide_storage.py` directly. C is the eventual shape but is a multi-week refactor; A moves us there over time without blocking.

---

## 3. Boundary (applies to every option)

```
src/  ──imports──►  band-deck-slide-generator/
band-deck-slide-generator/  ──does NOT import──►  src/routes/, src/main.py
                                              ──does NOT import──►  Flask
allow-listed shared module: src/utils/chord_parser.py  (pure functions only)
```

The skill **must remain Flask-free** so it stays usable from an LLM agent on a fresh checkout. This is the single most important constraint in the whole integration. The `src/utils/chord_parser.py` contract (a flat functional API) is the template the adapter must follow — no Flask globals, no database, no environment coupling.

---

## 4. Recommended plan — three phases

### Phase 1 — Thin slice that proves the integration

Objective: route one render path through the skill without rewriting the app.

1. **`src/utils/chordpro_parser.py`:** use the existing `reconstruct_brackets(line: ChordProLine) -> str` (or add a thin `ChordProLine.to_chordpro_text()` wrapper if the bare name is too generic) to re-stringify the AST back into `"[G]Amazing grace…"`. Loss of trailing spaces will silently shift rendered columns, so the round-trip must be covered by tests with whitespace and multi-chord fixtures.
2. **New `src/utils/skill_adapter.py`** with two public functions:
   - `canonical_from_song(song, *, request=None, sources=None, validation=None) -> dict` — translates a `SongYAML` into the canonical shape the skill requires.
   - `song_from_canonical(canonical: dict) -> SongYAML` — round-trip back, for when an LLM agent hands canonical YAML to the app.
3. **Default-value injection:** the adapter must always provide non-empty defaults for the skill's `require_canonical_deck_shape` strict contract, otherwise it raises `ValueError`:
   ```python
   {"request": ..., "metadata": ..., "sources": {"metadata": [], "lyrics_chords": []},
    "normalised_chordpro": {"sections": ...}, "arrangement": {"sequence": ...},
    "verification": {"lyrics": "unknown", "chords": "unknown", "ccli": "unknown"}}
   ```
4. **Branch on a new API flag** — `use_skill_generator: bool` (default `True`) — in:
   - `POST /api/preview` / `POST /api/regenerate` (via `src/utils/preview.py`)
   - `POST /api/save_slide` and `PUT /api/saved_slide/<id>` (via `src/utils/slide_storage.py`)
   - `POST /api/compile` (via `src/utils/compiler.py::_generate_combined_marp`)
5. **Sidebarcar field** — write `"generator": "band-deck-slide-generator"` (or `"legacy"`) into `<uuid>.json` so saved slides can re-render with the same engine later.
6. **Tests:**
   - Round-trip `SongYAML → canonical → SongYAML` (preserve whitespace, chord positions, line ordering, all metadata fields).
   - Golden-file test against `band-deck-slide-generator/examples/amazing-grace.input.yaml` — `.marp.md` output should match a known snapshot.
   - Validate pathway happy path: `generate_preview` returns skill-rendered HTML for the canonical payload.

### Phase 2 — Surface the skill's unique features in the UI

Objective: expose overflow splitting, review mode, per-slide overrides through the editor.

1. **`src/static/js/song_editor.js`** — add a "Render options" expander:
   - `overflow_strategy: split | none`
   - `show_pagination: bool`
   - `font_size_px` slider clamped to 22–38 (matches `band_deck_generator/render_options.py::DEFAULT_FONT_SIZE_PX` range)
   - Optional "Review mode" toggle that surfaces `validation.human_review_required` content on every section slide
2. **`src/static/js/arrangement_editor.js`** — when a section has a `render: {…}` block, expose inline controls (`max_line_pairs_per_slide`, `font_size_px`, `lyric/chord/bar_font_px`).
3. **Sidebarcar schema extended** to include the chosen `render` block so re-renders are idempotent.
4. **New endpoint `POST /api/transpose`** — re-uses the skill's `--to-key` logic in memory (call `src.utils.chord_parser.transpose_chord_string` with the canonical semitone shift), updates both the canonical `metadata.target_key` and ChordPro tokens, and persists the new key into `<uuid>.json`.
5. **Migration safety:** when a sidecar has no `render` field, fall back to the global defaults from `band_deck_generator/render_options.py`. This makes Phase-2 users see a working deck even if their saved YAML pre-dates the field.

### Phase 3 — Long-horizon convergence (optional, deferred)

Objective: collapse the two generators into one, with shared CSS and a single on-disk schema.

1. **Dual-write to `data/songs/<title>/<title>.yaml` in canonical shape** from `slide_storage.save_slide`, alongside the existing `data/saved_slides/<id>.yaml`. The skill's `regenerate_outputs.py` can bulk rebuild from this tree without needing the app to be running.
2. **Promote canonical YAML to the on-disk format**; `SongYAML` becomes an in-memory optimisation only.
3. **Replace `src/schema/song.schema.json`** with a generated subset/wrapper of `band-deck-slide-generator/schema/song-deck.schema.yaml` so the app and skill cannot drift on validation rules.
4. **Share CSS** — move the canonical Marp CSS in `templates/practice-deck.marp.md` into a shared module that both generators consume so visual drift is impossible.

---

## 5. Risks and mitigations

| Risk | Mitigation |
|---|---|
| AST re-stringification loss of fidelity (chord-column alignment breaks silently) | Round-trip unit tests with explicit whitespace checks; lock column widths to the same Unicode markers `format_chord_inner` produces |
| `require_canonical_deck_shape` raises `ValueError` on otherwise-valid app songs | Adapter always injects the default `request`/`metadata`/`sources`/`verification` blocks; reviewed per release |
| Two parallel Marp generators producing different decks for the same song | Default saved slides to the skill generator and ship a "Regenerate with legacy generator" button so A/B comparison is possible before Phase 3 |
| Schema drift (`src/schema/song.schema.json` vs. `band-deck-slide-generator/schema/song-deck.schema.yaml`) | Phase 3 step 3 — generate the app's JSON Schema from the skill's YAML schema |
| Two-way imports slipping into the skill (e.g. importing `src.utils.html_renderer` for shared render code) | Add a CI check that `git grep -n "from src\." band-deck-slide-generator/` only matches `src.utils.chord_parser` |
| Marp CLI invocation count rises (skill produces Marp, app still renders to HTML) | Reuse `src/utils/html_renderer.render_html` in Phase-1 compile/preview paths; do not shell out twice |

---

## 6. Phase-1 readiness checklist

When Phase 1 is implemented, the following should hold:

- [ ] `tests/test_skill_integration.py` covers `canonical_from_song` / `song_from_canonical` round trip and skill-rendered `.marp.md` golden file
- [ ] `slide_storage.update_slide` accepts `use_skill_generator` and writes `generator` into the JSON sidecar
- [ ] `compiler._generate_combined_marp` uses `generate_practice_marp` per song when the flag is on
- [ ] `api_validate_song` returns the skill's JSON Schema errors as an extra `schema_errors` field (does not replace the existing route shape)
- [ ] CI grep enforces no `src.routes` / `src.main` imports inside the skill directory
- [ ] `docs/ARCHITECTURE.md` updated to mention the adapter module
- [ ] `docs/DECISIONS.md` gains ADR-008 recording this integration boundary

---

## 7. See also

- `docs/ARCHITECTURE.md` — current Flask-app module layout and data flow.
- `docs/DECISIONS.md` — prior architectural choices and the integration boundary recorded as ADR-008 once Phase 1 lands.
- `docs/DATA_MODEL.md` — current `SongYAML` shape that the adapter translates.
- `docs/API.md` — current REST surface that the new `use_skill_generator` flag and `/api/transpose` are added onto.
- `band-deck-slide-generator/SKILL.md` — the portable skill's contract that this integration must not violate.
- `band-deck-slide-generator/schema/song-deck.schema.yaml` — the canonical JSON Schema the adapter must produce.
- `tests/test_band_deck_skill_package.py` — the existing test suite that proves the skill scripts run as subprocesses (the safety net for any regression on the boundary).

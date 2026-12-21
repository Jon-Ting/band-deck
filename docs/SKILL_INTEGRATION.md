# 🧩 Band-Deck Skill Integration

> **Status:** Implemented. `band_deck_core/marp_generator.py` is the single shared slide renderer. The app and the skill package do not import each other.
> **Audience:** Contributors and reviewers working across the Flask app (`src/`), the neutral shared core (`band_deck_core/`), and the canonical skill package (`band-deck-slide-generator/`).
> **Goal:** Keep the skill's canonical YAML workflow for sourced song requests while every rendered deck uses the shared slide styles, layout, and CSS. Keep a clean boundary so the skill can be extracted later.

---

## 1. Current Rendering Path

Both the app and the skill call the same renderer through the neutral core:

```text
App routes / preview / storage / compiler
  └─► src.utils.marp_generator (compatibility facade)
        └─► band_deck_core.marp_generator.generate_marp(SongYAML)

Agent `deck-build`
  ├─► src.utils.skill_adapter (compatibility facade)
  │     └─► band_deck_core.canonical.canonical_from_song(SongYAML)
  └─► src.utils.marp_generator.generate_marp(SongYAML)

Skill scripts (`yaml_to_marp.py`, `regenerate_outputs.py`)
  └─► band_deck_helpers.generate_practice_marp(canonical)
        └─► band_deck_core.canonical.marp_from_canonical(canonical)
              ├─► band_deck_core.canonical.song_from_canonical(canonical)
              └─► band_deck_core.marp_generator.generate_marp(SongYAML)
```

- `band_deck_core/canonical.py` provides three public functions:
  - `canonical_from_song(song, *, request=None, sources=None, validation=None) -> dict`
    translates `SongYAML` data into the canonical deck shape used by the
    agent layer and skill scripts.
  - `song_from_canonical(canonical: dict) -> SongYAML` translates canonical
    YAML back into the song model for rendering.
  - `marp_from_canonical(canonical, *, style=None, options=None) -> str` calls
    the shared renderer. The `generate_practice_marp` name in the skill helper
    is kept for script compatibility; it does not contain its own layout engine.
- `src/utils/skill_adapter.py` and `src/utils/marp_generator.py` are thin
  compatibility facades. They re-export the shared symbols so existing app code
  and tests keep their import paths. The app does not import skill code.
- The skill package no longer carries its own CSS, section splitter, sidebar,
  or slide loop. Changes to the shared renderer apply to both paths
  automatically.
- `band_deck_helpers.py` still owns canonical schema checks and semantic
  validation so the CLI scripts keep the same input contract.

---

## 2. Slide Behavior (Shared Renderer)

The shared renderer controls slide types, layout, splitting, styling, and credits.

| Area | Behavior |
|---|---|
| Slide styles | `musician` (default) and `audience`. Select with `request.style` or `deck.style`. Unknown or missing values fall back to `musician`. |
| Musician style | Warm paper theme, brand stamp, title metadata and credits, navigation strip, chords above lyrics, clickable section markers, practice notes in the sidebar, footer credits, pagination. |
| Audience style | Centered lyrics only, font size guessed from the longest lyric line when no size is set, copyright and licence footer, no chords, navigation, or notes. |
| Section context | Navigation strip in `musician` style. There is no Now / Next / After sidebar. |
| Splits | Blank lines and the global line limit split sections. Headings use `Section (1 of 2)`, `Section (2 of 2)`, etc. There are no `cont.` labels. |
| Practice notes | Title cues use `practice_notes.general`. Section slides use `practice_notes` keys for the section, split part, and repeat, plus `section.notes`. |
| Metadata | Metadata bar includes display key, target key, BPM, time signature, and capo. A missing or unknown target key can be guessed from the chords and is marked `(guessed)`. |
| Review and sources | Source records and `validation.human_review_required` stay in canonical YAML and command output. They are not drawn on slides. |
| Credits | Licence and copyright appear on the title slide and in section-slide footer credits when present. |

### Canonical options mapped to renderer options

The canonical adapter maps top-level `render` values to the shared global
`MarpOptions`:

- `max_line_pairs_per_slide` → `MarpOptions.max_lines_per_slide`. The renderer clamps
  this value to 2–10.
- `font_size_px` or `chart_font_px` → `MarpOptions.font_size`.
- Optional renderer keys accepted in `render`: `show_metadata`,
  `show_practice_notes`, and `aspect_ratio`.

When a key is absent, the style default applies. Do not set `font_size_px`
in generated canonical YAML unless the user asked for an explicit size; the
renderer guesses the audience size when the key is absent.

Legacy fields such as `render.mode: review`, `show_pagination`,
`overflow_strategy`, `show_full_song_map`, `continuation_labels`, and
per-arrangement `render` overrides remain valid under the schema for older
files, but they do not change the layout. Arrangement `label` and `cue`
values are also not drawn on slides.

Instrumental `bars` are converted to plain chart lines such as
`| Em - E - |` so their content is not lost. `bars_per_line` groups adjacent
bars. The renderer draws these lines with its normal chart markup, not a
separate bar-line component.

---

## 3. Boundary And Future Extraction

```text
app code (`src/`)
  └─► band_deck_core               (through thin `src/utils/` facades)
      └─► Python standard library only

skill package (`band-deck-slide-generator/`)
  ├─► band_deck_core               (direct imports from scripts and tests)
  └─► skill-local modules
      └─► no `src`, Flask, routes, storage, or main imports

band_deck_core/
  ├─► chord_parser.py              parser, transposer, chord HTML
  ├─► chordpro_parser.py           ChordPro and highlight parsing
  ├─► yaml_models.py               SongYAML, SongSection, SongMetadata
  ├─► yaml_converter.py            section parsing, transposition, SongYAML conversion
  ├─► slide_layout.py              slide splits and practice-note keys
  ├─► brand.py + assets/           bundled brand stamp SVG
  ├─► canonical.py                 canonical deck conversion and render bridge
  └─► marp_generator.py            slide styles, layout, CSS, credits
```

`band_deck_core/` sits at the repository root and has no imports from `src/`,
`band-deck-slide-generator/`, or Flask. The app and the skill both depend on
it, but neither depends on the other.

To extract the skill later:

1. Copy `band_deck_core/` (including `assets/band-deck-stamp.svg`) to
   `band-deck-slide-generator/scripts/band_deck_core/`. Keep the import name
   `band_deck_core`. The `scripts/` directory is already on Python's import
   path for the CLI scripts and tests.
2. Install the standalone skill dependencies: Python 3.11+, PyYAML, and
   jsonschema. Tests need pytest. HTML, PDF, and PPTX rendering also needs
   the Marp CLI.
3. Run the skill tests from the extracted package. No app code is required.

The boundary test in `tests/test_skill_adapter.py` reads imports from every
Python file in `src/`, `band_deck_core/`, and `band-deck-slide-generator/`.
It fails if app code imports a skill module or if skill/core code imports app
code or Flask.

---

## 4. Implementation Checklist

- [x] Move shared parsing, models, canonical conversion, brand asset, and Marp rendering into `band_deck_core/`.
- [x] Keep `band_deck_core/marp_generator.py` as the only Marp renderer.
- [x] Keep `src/utils/` modules as thin compatibility facades.
- [x] Make the skill scripts and tests import `band_deck_core`, not `src`.
- [x] Add app-side and skill-local boundary tests that block cross-imports between app, skill, and core.
- [x] Map canonical `request.style` and `deck.style` to `musician` / `audience` styles.
- [x] Map optional global render values to shared `MarpOptions`.
- [x] Convert canonical instrumental bars into chart lines without losing HTML escaping.
- [x] Update skill tests to compare skill output byte-for-byte with shared `generate_marp` output.
- [x] Update skill documentation, template, and example output to match the shared slides.
- [x] Update this integration document to match the implemented path and exact extraction steps.

Not introduced by this unification:

- No `use_skill_generator` API flag or saved-slide `generator` field is needed because there is only one renderer.
- No app UI controls were added for canonical-only render fields.
- No `/api/transpose` endpoint was added.
- Canonical YAML is still the skill input format, not the app's on-disk saved-slide format.
- Source and review panels, Now / Next / After context, per-slide font overrides, and review mode are not added to the app; the shared slides remain authoritative.

---

## 5. Verification

Focused tests:

```bash
uv run pytest -q tests/test_skill_adapter.py tests/test_band_deck_skill_package.py band-deck-slide-generator/tests/test_band_deck_helpers.py
```

The skill tests check byte-for-byte parity with shared `generate_marp` for both
`musician` and `audience` styles, style selection, global option mapping,
practice notes, split headings, scripture and chord markup, and canonical bar
conversion.

---

## 6. See also

- `band_deck_core/marp_generator.py` — shared slide styles, CSS, splitting, and credits.
- `band_deck_core/canonical.py` — canonical conversion and render bridge.
- `src/utils/marp_generator.py`, `src/utils/skill_adapter.py`, and sibling facades — app compatibility re-exports.
- `band-deck-slide-generator/scripts/band_deck_helpers.py` — canonical validation and generator entry point.
- `band-deck-slide-generator/SKILL.md` — skill contract for sourced canonical decks.
- `band-deck-slide-generator/schema/song-deck.schema.yaml` — canonical input schema.
- `docs/ARCHITECTURE.md` — current Flask app and shared core layout.
- `docs/DATA_MODEL.md` — `SongYAML` model and practice-note keys.
- `tests/test_skill_adapter.py` — canonical round-trip, schema, and boundary tests.
- `band-deck-slide-generator/tests/test_band_deck_helpers.py` — skill/shared renderer parity tests.
- `tests/test_band_deck_skill_package.py` — skill script CLI tests.

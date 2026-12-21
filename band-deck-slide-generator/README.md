# Band Deck Slide Generator

Reusable skill package for generating band-practice decks from song requests, sourced metadata, lyrics/chords, ChordPro, canonical YAML, Marp Markdown, and rendered outputs.

The workflow is source-traced and conservative: do not invent lyrics, chords, authors, arrangements, or copyright details.

Marp generation uses the shared, app-independent core in `band_deck_core/marp_generator.py`. The skill converts canonical YAML to the shared song model and calls the same `generate_marp` function as the web app, so both paths produce the same slides. The skill imports no app modules.

`band_deck_core/` is a neutral package at the repository root. It contains no imports from the app or from the skill package. When the skill is extracted later, copy `band_deck_core/` (including its `assets/` folder) to `band-deck-slide-generator/scripts/band_deck_core/`. That `scripts/` directory is already on Python's import path for the CLI scripts and tests. No app code is needed.

Standalone skill dependencies: Python 3.11+ or later, PyYAML, and jsonschema. Tests need pytest. HTML, PDF, and PPTX rendering also need the Marp CLI.

Decks use Band-Deck slide styles:

- `musician` (default): warm paper theme, brand stamp, navigation strip, chords above lyrics, metadata, practice notes, footer credits, and pagination.
- `audience`: centered lyrics only, with an auto-guessed font size and copyright/license footer.

Long sections split at line boundaries and use `Section (1 of 2)` headings. Shared renderer behavior replaces the old skill-only Now / Next / After sidebar, `cont.` labels, review mode, and per-slide render overrides.

## Target Architecture

```text
Band Deck Slide Generator Skill
  Metadata Sourcing Module
  Lyrics and Chords Sourcing Module
  ChordPro Normalisation Module
  Arrangement Module
  Deck Input Builder
  Shared Renderer Bridge
  Renderer
  QA/Validation
```

## Files

```text
band_deck_core/                (repository root; neutral shared code; copy to scripts/band_deck_core/ when extracting)
schema/song-deck.schema.yaml
docs/source-and-copyright.md
docs/workflow.md
docs/validation-checklist.md
docs/arrangement-rules.md
docs/chordpro-normalisation.md
docs/marp-style-guide.md
scripts/band_deck_generator/
scripts/band_deck_helpers.py
scripts/update_render_docs.py
scripts/yaml_to_marp.py
scripts/validate_deck.py
scripts/regenerate_outputs.py
scripts/render_marp.sh
templates/practice-deck.marp.md
```

## Standard Commands

Validate canonical YAML:

```bash
python band-deck-slide-generator/scripts/validate_deck.py song.yaml
```

Generate Marp:

```bash
python band-deck-slide-generator/scripts/yaml_to_marp.py song.yaml
```

Render outputs:

```bash
band-deck-slide-generator/scripts/render_marp.sh song.marp.md html
band-deck-slide-generator/scripts/render_marp.sh song.marp.md pdf
```

To regenerate Marp, HTML, and PPTX for canonical song YAML files, run:

```bash
python band-deck-slide-generator/scripts/regenerate_outputs.py song.yaml
```

## Canonical YAML

The canonical deck input uses these top-level fields:

```yaml
request:
metadata:
sources:
normalised_chordpro:
arrangement:
render:
deck:
validation:
verification:
```

Use `schema/song-deck.schema.yaml` as the contract between modules. Non-canonical top-level shapes are rejected instead of being adapted.

Select the shared slide style with `deck.style` (or `request.style`):

```yaml
deck:
  style: musician
```

Optional global render values map to renderer options:

<!-- render-options:start -->
```yaml
render:
  max_line_pairs_per_slide: 6
  font_size_px: 28
```

These render values are optional global overrides. Omit them to use the style defaults.

Supported chart font sizes: 22–38px.
<!-- render-options:end -->

`max_line_pairs_per_slide` is clamped by the renderer to 2–10. `font_size_px` or `chart_font_px` sets a global chart size.

Instrumental `bars` become plain chart lines such as `| Em - E - |`. Per-entry `render` overrides, arrangement `label`/`cue` text, review mode, and source panels stay in canonical YAML for compatibility but are not drawn on slides.

## Copyright Caution

Store full lyrics/chords only when supplied by the user or covered by the user's licence/workflow. Otherwise use placeholders and record human review requirements.

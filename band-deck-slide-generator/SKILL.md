---
name: band-deck-slide-generator
description: Use when generating band-practice slides from a song title, song metadata, sourced lyrics/chords, ChordPro, arrangements, canonical YAML, Marp Markdown, or rendered HTML/PDF deck requests.
---

# Band Deck Slide Generator Skill

Generate rehearsal-focused band decks from a song request through a modular, source-traced pipeline. Deck rendering uses the shared, app-independent core in `band_deck_core/marp_generator.py`. The web app also uses this core, so app and skill slides share one layout and style system. The skill imports no app code.

## Core Rules

- Do not invent lyrics, chords, authors, license numbers, keys, BPM, time signatures, or copyright details.
- Do not rewrite, paraphrase, localise, correct spelling, alter punctuation, or normalise capitalisation in lyrics. Render lyric text exactly as supplied in the input.
- Do not silently transpose chords.
- Do not guess arrangements unless the user asks for a generated draft.
- Cite or record sources for metadata, lyrics/chords, and arrangement.
- Retrieve lyrics/chords from accessible internet sources when the user has not supplied them, then record the source and mark the result for copyright/licence review.
- Produce canonical YAML before Marp or rendered outputs, and reject legacy/non-canonical deck shapes.
- When filling YAML, use the plain ASCII chord grammar described in `docs/chordpro-normalisation.md`, not Unicode superscripts or glyphs. Write `[G7]`, `[D/F#]`, `[Csus4]`, and plain ASCII repetition ordinals such as `1st time`, `2nd time`. The renderer adds superscript markup for chord suspensions, added-tone suffixes, extensions, and repetition ordinals.
- Use Band-Deck slide styles: `deck.style: musician` (default) for chords, metadata, navigation, practice notes, and credits; use `deck.style: audience` for large centered lyrics only.
- For long sections, the renderer splits slides at chord/lyric line boundaries. Split headings use `Section (1 of 2)`. Use `practice_notes` keys for `general`, section names, split parts, and repeats.
- Do not rely on legacy review mode, Now / Next / After sidebars, source boxes, or per-slide render overrides in slide output. Keep sources, verification, and review notes in canonical YAML and command output.
- Mark uncertainty as `unknown`, `requires review`, or `human_review_required`.

## Pipeline

1. Parse the user's input: song title plus optional artist, key, metadata, arrangement, notes, and requested outputs.
2. Identify the requested song from the input. If multiple songs match, ask or mark the match uncertain.
3. Source missing metadata: authors, license, key, BPM, time signature, capo, copyright.
4. Source lyrics and chords, plus arrangement if available. Record every source.
5. Normalise lyrics/chords into sectioned ChordPro.
6. Generate or revise the arrangement sequence.
7. Produce canonical YAML matching `schema/song-deck.schema.yaml`.
8. Generate Marp Markdown from YAML with the shared renderer.
9. Render HTML or PDF from Marp when requested.
10. Run validation checks and report human review items.

Read `docs/workflow.md` for the full module contract.

## Modules And Resources

| Module | Use |
| --- | --- |
| Metadata Sourcing | Read `docs/source-and-copyright.md`; fill `metadata` and `sources.metadata`. |
| Lyrics and Chords Sourcing | Read `docs/source-and-copyright.md`; fill `sources.lyrics_chords`. |
| ChordPro Normalisation | Read `docs/chordpro-normalisation.md`; fill `normalised_chordpro.sections`. |
| Arrangement | Read `docs/arrangement-rules.md`; fill `arrangement.sequence`. |
| Deck Input Builder | Validate against `schema/song-deck.schema.yaml`. |
| Marp Deck Generator | Use `scripts/yaml_to_marp.py`. Rendering delegates to `band_deck_core/marp_generator.py` through `band_deck_core/canonical.py`. |
| Renderer | Use `scripts/render_marp.sh` for one-off HTML/PDF renders or `scripts/regenerate_outputs.py` to refresh Marp, HTML, and PPTX from YAML together. |
| QA/Validation | Use `scripts/validate_deck.py` and `docs/validation-checklist.md`. |

## Canonical YAML

Canonical YAML is the only supported deck shape and must include:

```yaml
request:
metadata:
sources:
normalised_chordpro:
arrangement:
deck:
validation:
```

Prefer these optional fields when producing decks:

<!-- render-options:start -->
```yaml
deck:
  style: musician

render:
  max_line_pairs_per_slide: 6
  font_size_px: 28

verification:
  lyrics: unverified
  chords: unverified
  ccli: unverified
```

These render values are optional global overrides. Omit them to use the style defaults.

Supported chart font sizes: 22–38px.
<!-- render-options:end -->

Choose the slide style under `deck.style` (or `request.style`):

```yaml
deck:
  style: musician
```

Top-level `render.max_line_pairs_per_slide` and `render.font_size_px` map to
the renderer's global slide options. Omit them to use the style defaults. Other
legacy render fields are accepted for older files but do not change the layout.

Use `practice_notes` to attach cues to the title slide (`general`) or to a
section slide. Split and repeat keys follow the shared data model:

```yaml
practice_notes:
  general:
    - Restrained opening; build dynamics through the verses.
  Verse 1:
    - Start soft.
  Verse 1 (slide 2):
    - Add harmony on the second slide.
  Chorus (repeat 2):
    - Full band.
```

Instrumental `bars` are converted to plain chart lines such as
`| Em - E - |`; `bars_per_line` groups adjacent bars. Arrangement `label`,
`cue`, and per-entry `render` values stay in canonical YAML for review but are
not drawn on slides.

Use `schema/song-deck.schema.yaml` for validation. Keep source confidence and review notes in the YAML, not only in chat. Do not pass legacy top-level shapes like `title` / `sections` / list-form `arrangement` directly to the generator scripts.

Standalone runtime dependencies: Python 3.11+, PyYAML, and jsonschema. Tests need pytest. HTML, PDF, and PPTX rendering also need the Marp CLI. Copy `band_deck_core/` to `scripts/band_deck_core/` when the skill is extracted from this repository.

## Script Commands

```bash
python band-deck-slide-generator/scripts/validate_deck.py song.yaml
python band-deck-slide-generator/scripts/yaml_to_marp.py song.yaml
band-deck-slide-generator/scripts/render_marp.sh song.marp.md html
band-deck-slide-generator/scripts/render_marp.sh song.marp.md pdf
```

Use `scripts/regenerate_outputs.py song.yaml` when you want the script to regenerate `song.marp.md`, `song.html`, and `song.pptx` together.

## Output Contract

Unless the user asks for only one artifact, return or create:

1. canonical YAML;
2. Marp Markdown;
3. requested rendered files;
4. validation result;
5. human review notes.

For internet-sourced content, include source labels/URLs and explicitly flag copyright-sensitive material for licence review. Retrieval is expected; the review flag does not block sourcing.

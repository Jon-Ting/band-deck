# Validation Checklist

Run this checklist before finalising a generated deck.

## Identity And Metadata

- [ ] Title matches the user's request or chosen canonical title.
- [ ] Authors are present or marked `unknown`.
- [ ] License number is present or marked `unknown`.
- [ ] Copyright text is present or marked `requires review`.
- [ ] Target key appears in YAML and in musician-style metadata bars.
- [ ] BPM and time signature are present or marked `unknown`.
- [ ] Capo is present or marked `none` or `unknown`.
- [ ] Optional: `metadata.search_name` mirrors the user-input title from `request`.
- [ ] Optional: `metadata.artist` mirrors the user-input artist from `request`.
- [ ] Optional: `metadata.highest_note` / `metadata.lowest_note` are in scientific pitch notation (`C5`, `A3`, `F#4`) or `unknown`/`none`.
- [ ] Optional: `metadata.source_urls` aggregates the URLs referenced from `sources.metadata[]`.
- [ ] Optional: `practice_notes` keys use `general`, section names, and `Section (slide 2)` / `Section (repeat 2, slide 2)` as needed.

## Sources

- [ ] Metadata sources are recorded.
- [ ] Lyrics/chords sources are recorded.
- [ ] Arrangement source is recorded or marked `generated`.
- [ ] Source confidence is recorded for uncertain fields.
- [ ] External content has a human copyright/licence review note.
- [ ] Review notes are reported in command output and canonical YAML, even though the renderer does not draw them on slides.

## ChordPro And Arrangement

- [ ] Every arrangement item maps to a section or cue.
- [ ] Repeated sections are expanded in `arrangement.sequence` or clearly labelled.
- [ ] Chords remain attached to the intended lyric line.
- [ ] No lyrics were invented.
- [ ] No chords were invented.
- [ ] Transposition, if any, is disclosed with source and target keys.
- [ ] Unusual chords are flagged, not deleted.

## Deck And Render

- [ ] `deck.style` or `request.style` is `musician` or `audience` (default is `musician`).
- [ ] Musician title slide shows brand, title, metadata, authors, and credits.
- [ ] Musician section slides show heading, navigation strip, metadata, chart lines, and practice notes.
- [ ] Audience slides show lyrics only with credits in the footer.
- [ ] Long sections split at chord/lyric line boundaries and use `Section (1 of 2)` headings.
- [ ] Instrumental bars keep their content as chart lines (`| Em - E - |`).
- [ ] Optional global `render.font_size_px` / `max_line_pairs_per_slide` values are understood; omitted values use style defaults.
- [ ] Rendered HTML/PDF has no clipped lyrics or overlapping text.
- [ ] Final review notes list every uncertainty.

## Commands

```bash
python band-deck-slide-generator/scripts/validate_deck.py song.yaml
python band-deck-slide-generator/scripts/yaml_to_marp.py song.yaml
band-deck-slide-generator/scripts/render_marp.sh song.marp.md html
```

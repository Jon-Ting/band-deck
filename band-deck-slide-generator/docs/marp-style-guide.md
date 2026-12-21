# Marp Style Guide

The shared Band-Deck renderer (`band_deck_core/marp_generator.py`) is the single source of truth for slide layout and CSS. The skill scripts use it through `band_deck_core/canonical.py`, so the style guide below describes the shared output.

## Slide Styles

Select `musician` (default) or `audience` with `deck.style` or `request.style`.

### Musician

- Title slide: brand stamp, title, metadata bar, authors, general practice notes, copyright and licence credits.
- Section slides: section heading, navigation strip with the current section highlighted, metadata bar, chart lines with chords above lyrics, practice notes in the sidebar, and footer credits.
- Long sections split at blank lines and the global line limit.
- Pagination is on.
- A missing or unknown key can be guessed from the chords and is marked `(guessed)`.

### Audience

- Title slide: title and authors only.
- Section slides: centered lyrics only, using a guessed font size when no size is set.
- Copyright and licence appear in the footer.
- No chords, metadata bar, navigation strip, practice notes, or branding.

## Layout

- Use 16:9.
- Put chorded lyrics in the main column, with chords above the lyric line.
- Keep metadata visible on every musician section slide.
- Use the warm paper theme, indigo section marker, and orange-brown chords.
- Keep the navigation strip on musician section slides only.
- Use split headings such as `Verse 1 (1 of 2)` and `Verse 1 (2 of 2)`.
- Put practice cues in the sidebar for musician section slides.
- Source records and review notes stay in canonical YAML and command output; they are not drawn on slides.

## Optional Render Values

<!-- render-options:start -->
```yaml
deck:
  style: musician

render:
  max_line_pairs_per_slide: 6
  font_size_px: 28
```

These render values are optional global overrides. Omit them to use the style defaults.

Supported chart font sizes: 22–38px.
<!-- render-options:end -->

Top-level `max_line_pairs_per_slide` maps to the global line limit and is clamped to 2–10. `font_size_px` or `chart_font_px` maps to the global font size. For audience decks, omit the font size unless the user asked for a fixed value so the renderer can guess the best fit.

Per-entry `render` overrides, legacy review mode, and `bars_per_line` are not applied as slide-specific layout by the renderer. `bars` convert to plain chart lines; `bars_per_line` groups adjacent bars into one line.

## Rendering

Generate Marp first, then render:

```bash
python band-deck-slide-generator/scripts/yaml_to_marp.py song.yaml
band-deck-slide-generator/scripts/render_marp.sh song.marp.md html
band-deck-slide-generator/scripts/render_marp.sh song.marp.md pdf
```

After rendering, inspect each output for clipped lines, unreadable chords, missing slides, and unsupported HTML.

# Arrangement Rules

The arrangement module turns sourced or user-supplied song order into a clear sequence for rehearsal slides.

## Inputs

- user-provided arrangement;
- chart-provided arrangement;
- section names found in the ChordPro content;
- practice cues such as intro, tag, stop, repeat, or ending.

## Rules

- Preserve the user's arrangement when supplied.
- Do not guess an arrangement unless the user asks for a generated draft.
- When generating a draft, mark `arrangement.source: generated`.
- Expand compact repeats only when they are unambiguous.
- Keep cue-only items in the sequence only when they affect rehearsal navigation.
- Flag any section named in the arrangement that has no lyrics/chords or cue.
- Make repeated sections occurrence-aware when practice notes differ by occurrence.
- Use `display_title` on sections when the internal ID is machine-style, such as `IntroTurn`.

## Canonical Examples

Compact request:

```text
Intro, Verse x2, Chorus, Bridge x2, Chorus, Ending
```

Canonical YAML:

```yaml
arrangement:
  source: user-supplied
  sequence:
    - section: Intro
    - section: Verse
    - section: Verse
    - section: Chorus
    - section: Bridge
    - section: Bridge
    - section: Chorus
    - section: Ending
```

## Shared Slide Behaviour

- Use exact section names in YAML. The navigation strip lists section names in `arrangement.sequence` order and highlights the current entry.
- Repeat a section by repeating its entry in `arrangement.sequence`.
- Put section cues under `practice_notes` instead of relying on arrangement `cue` text. Title cues use `general`. Section cues use the section name, split part, or repeat key, for example `Verse 1`, `Verse 1 (slide 2)`, or `Chorus (repeat 2)`.
- Use `label`, `cue`, and per-entry `render` values only as extra canonical metadata. The shared renderer does not draw or apply them.
- The renderer uses section headings such as `Verse 1 (1 of 2)` for split parts. It does not draw a separate song map or Now / Next / After panel.

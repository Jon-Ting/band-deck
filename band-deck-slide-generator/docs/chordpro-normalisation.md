# ChordPro Normalisation

The ChordPro normalisation module converts sourced charts into consistent sectioned lines.

## Section Shape

```yaml
normalised_chordpro:
  source_format: chordpro
  sections:
    Verse 1:
      type: verse
      lyric_status: user-supplied
      lines:
        - chordpro: "[G]<licensed lyric line>"
```

## Rules

- Preserve user-supplied lyric text exactly. Do not rewrite, paraphrase, localise, correct spelling, alter punctuation, or normalise capitalisation in lyrics.
- Preserve all user-supplied chords exactly unless asked to transpose.
- Do not add missing lyrics or chords.
- Convert inline chords to `[Chord]lyric` format.
- Preserve highlighted lyric styling (the `scriptures` field and `.scripture` CSS class) written as `{{highlighted text}}`. Do not strip the double curly brackets or convert them to chords. For example, `We [G]{{sing}} with joy` highlights the word inside the double brackets.
- **Use plain ASCII chord grammar (described below), not Unicode superscripts.** The shared grammar in `band_deck_core/chord_parser.py` recognises everything from `G` and `Bm` through `Bm7b5`, `G7b9`, `G7b9#11`, and `G7b9#11b13`. Unicode-typed chord text from older sources is normalised transparently on load.
- Store instrumental progressions as bars when possible.
- Split sections by musical function: intro, verse, pre-chorus, chorus, bridge, tag, ending.
- Store uncertainty in `validation.human_review_required`.

The shared renderer draws chord rows above lyric rows, with extensions as superscript markup and slash bass in a styled span.

## Instrumentals

For instrumental sections, prefer bar structure over spacing-only chord lines:

```yaml
IntroTurn:
  type: instrumental
  display_title: Intro / Turnaround
  bars:
    - [Bm, G, D, A]
```

### Sustained Beats with `-`

Use `-` inside a bar cell to indicate the previous chord rings through that beat. Cell contents render inline between bars `| ... |`, separated by spaces, so `[Em, -, E, -]` renders as `| Em - E - |`.

```yaml
IntroTurn:
  type: instrumental
  bars:
    - [Em, -, E, -]   # Em sustains for beats 1-2, E sustains for beats 3-4
    - [G, D, C, -]    # G, D, C, then rest
```

List-based bars are rendered with cells separated by spaces inside `| ... |` (for example `[G, D, C, G]` becomes `| G D C G |`). Single-string bars pass through unchanged, so use them when you need custom formatting. The canonical bridge passes these bars to the shared renderer as plain chart lines, so they use the renderer's normal lyric/chart line markup.

### Grouping Bars with `bars_per_line`

To keep several bars on the same line (so the bar boundary `|` stays visible for counting), set `bars_per_line` inside the section's `render` block. The default is `1`.

```yaml
Intro:
  type: instrumental
  render:
    bars_per_line: 2
  bars:
    - [Em, -, E, -]
    - [A, D, G, D]
    - [B, E]
    - [C, F]
```

With `bars_per_line: 2`, the rendered line content becomes:

```text
| Em - E - | A D G D |
| B E | C F |
```

Adjacent bars share a single `|` between them. Values of `0`, negative numbers, and non-integers fall back to `1`. `bars_per_line` is applied when canonical bars are converted to chart lines.

## Chord Handling

Use the unified ASCII chord grammar owned by `band_deck_core/chord_parser.py`. The parser auto-detects alterations, so author what the chart actually says without Unicode tricks.

### Accepted chord grammar

```text
[A-G]                            Root letter.
[b#]?                            Optional flat or sharp on the root.
(m | maj | min |                 Quality (optional; default = major).
 dim | aug |
 sus[24]? | add[0-9]+)?
([b#]?[0-9]+)*                  Extensions and alterations
                                  (one or more ``[b#]?``+digits tokens).
(sus[24]? | add[0-9]+)?         Optional trailing suspension or added tone.
(/[A-G][b#]?)?                   Optional slash bass.
```

Examples (all valid under the grammar):

```text
G        Bm       D/F#     Cmaj7    Asus4
Cadd9    Bm7b5    G7b9     G7#9b13  G7b9#11
F#m7b5   Ebsus4   Gadd9    C7/Bb    G7b9#11b13
G7sus4   G9sus4   G7add9   Gsus4add9
```

### How alterations parse

`G7b9` means "G dominant seventh with a flat ninth" — the parser
splits it as `root=G, quality=major (default), extensions=[(7), (b,9)]`.
Stacks read left-to-right, so `G7b9#11b13` is a fully altered
dominant that marches through every alteration.

Avoid authoring chords as bare `b5` / `#9` (without an extension
prefix) — write them as `7b5`, `7#9`, `7b9#11` etc. to keep the
intent unambiguous.

### Slash-bass and double-slur

`D/F#` means "D with F# in the bass". `G7/B` means "G dominant with
B in the bass". Both root and bass shift cleanly under transposition.

### Legacy Unicode

Incoming data that still carries Unicode typography (`G\u2077`,
`D/F\u266f`, `F\u266fm\u2077`) loads correctly via
`normalize_chord_superscripts`, but always author new material in
ASCII to keep YAML diffs readable.

### Repetition ordinals

Cues and practice notes should use plain ASCII ordinals
(`1st time soft, 2nd time full`) — the older `1ˢᵗ time` superscript form
is no longer recommended because it complicates search and grep.

If a chord is unusual but plausible, keep it and flag it for review. If transposition is requested, record source key, target key, and method in `normalised_chordpro.transposition`.

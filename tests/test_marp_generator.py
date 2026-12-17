"""Tests for generating Marp markdown from structured song YAML."""

import re

import pytest

from src.utils.chordpro_parser import ChordPosition, ChordProLine, ScriptureSpan
from src.utils.marp_generator import MarpOptions, STYLE_PRESETS, generate_marp
from src.utils.yaml_models import SongSection, SongYAML


def make_song() -> SongYAML:
    return SongYAML(
        title="Example Song",
        authors=["Example Writer", "Second Writer"],
        license_number="1234567",
        copyright="Copyright 2026 Example Publisher",
        original_key="G",
        target_key="D",
        bpm=74,
        time_signature="6/8",
        capo="2",
        sections={
            "Verse 1": SongSection(
                name="Verse 1",
                type="verse",
                lines=[
                    ChordProLine(
                        text="Placeholder lyric line",
                        chords=[ChordPosition(chord="D", position=0)],
                    )
                ],
                notes=["Keep the first pass restrained"],
            ),
            "Chorus": SongSection(
                name="Chorus",
                type="chorus",
                lines=[
                    ChordProLine(
                        text="Lift the placeholder hook",
                        chords=[
                            ChordPosition(chord="G", position=0),
                            ChordPosition(chord="A", position=9),
                        ],
                    )
                ],
            ),
        },
        arrangement=["Verse 1", "Chorus", "Verse 1"],
        practice_notes={"general": ["Watch the push into the chorus"]},
        source_urls=["https://example.test/song"],
    )


def test_generate_marp_includes_frontmatter_css_and_title_slide_metadata():
    result = generate_marp(make_song())

    assert result.startswith("---\nmarp: true\n")
    assert "size: 16:9" in result
    assert "<style>" in result
    assert ".chord" in result
    assert ".lyric" in result
    assert ".meta" in result
    assert ".slide-sidebar" in result
    assert ".current" in result
    assert ".cue-box" in result
    assert "# Example Song" in result
    assert "Example Writer, Second Writer" in result
    assert "License: 1234567" in result
    assert "Copyright 2026 Example Publisher" in result
    assert "Display Key: D" in result
    assert "Target Key: D" in result
    assert "BPM: 74" in result
    assert "Time: 6/8" in result
    assert "Capo: 2" in result
    assert "Verse 1" in result
    assert "Chorus" in result
    assert "Watch the push into the chorus" in result


def test_generate_marp_creates_section_slides_with_aligned_chords_and_cues():
    result = generate_marp(make_song())

    assert result.count("\n\n---\n\n##") == 3
    assert "## Verse 1" in result
    assert "## Chorus" in result
    assert '<div class="chord-row"><span class="chord">D</span></div>' in result
    assert (
        '<div class="chord-row"><span class="chord">G        A</span></div>' in result
    )
    assert (
        '<div class="lyric-row"><span class="lyric">Placeholder lyric line</span></div>'
        in result
    )
    assert (
        '<div class="lyric-row"><span class="lyric">Lift the placeholder hook</span></div>'
        in result
    )
    assert (
        '<div class="navigation-strip"><span class="current">Verse 1</span>'
        "<span>Chorus</span><span>Verse 1</span></div>"
    ) in result
    assert (
        '<div class="navigation-strip"><span>Verse 1</span>'
        '<span class="current">Chorus</span><span>Verse 1</span></div>'
    ) in result
    assert "&rarr;" not in result
    assert "Next:" not in result
    assert "Keep the first pass restrained" in result


class TestTitleSlideStructure:
    """Unit tests for title slide completeness"""

    def test_title_slide_contains_title_and_authors(self):
        song = make_song()
        result = generate_marp(song)

        assert "# Example Song" in result
        assert "Example Writer, Second Writer" in result

    def test_title_slide_contains_license_when_present(self):
        song = make_song()
        result = generate_marp(song)

        assert "License: 1234567" in result

    def test_title_slide_omits_license_when_missing(self):
        song = make_song()
        song.license_number = None
        result = generate_marp(song)

        assert "License:" not in result

    def test_title_slide_contains_copyright_when_present(self):
        song = make_song()
        result = generate_marp(song)

        assert "Copyright 2026 Example Publisher" in result

    def test_title_slide_omits_copyright_when_missing(self):
        song = make_song()
        song.copyright = None
        result = generate_marp(song)

        assert "Copyright 2026 Example Publisher" not in result

    def test_title_slide_has_no_song_map(self):
        song = make_song()
        result = generate_marp(song)

        assert "Song map:" not in result
        assert "&rarr;" not in result

    def test_title_slide_hides_metadata_when_disabled(self):
        song = make_song()
        options = MarpOptions(show_metadata=False)
        result = generate_marp(song, options=options)

        assert '<div class="meta">' not in result
        assert "Target Key: D" not in result

    def test_title_slide_shows_metadata_by_default(self):
        song = make_song()
        result = generate_marp(song)

        assert '<div class="meta">' in result
        assert "Display Key: D" in result
        assert "Target Key: D" in result
        assert "BPM: 74" in result
        assert "Time: 6/8" in result
        assert "Capo: 2" in result

    def test_title_slide_shows_general_practice_notes_by_default(self):
        song = make_song()
        result = generate_marp(song)

        assert "Watch the push into the chorus" in result
        assert '<div class="cue-box">' in result

    def test_title_slide_hides_practice_notes_when_disabled(self):
        song = make_song()
        options = MarpOptions(show_practice_notes=False)
        result = generate_marp(song, options=options)

        assert "Watch the push into the chorus" not in result
        assert '<div class="cue-box">' not in result

    def test_title_slide_handles_empty_arrangement(self):
        song = make_song()
        song.arrangement = []
        result = generate_marp(song)

        assert "# Example Song" in result
        assert "Song map:" not in result

    def test_title_slide_escapes_html_special_characters(self):
        song = make_song()
        song.title = "Song <script> & Test"
        result = generate_marp(song)

        assert "<script>" not in result
        assert "&lt;script&gt;" in result
        assert "&amp;" in result


class TestSectionSlideStructure:
    """Unit tests for section slide completeness"""

    def test_section_slide_contains_section_heading(self):
        song = make_song()
        result = generate_marp(song)

        assert "## Verse 1" in result
        assert "## Chorus" in result

    def test_section_slide_contains_lyrics_with_aligned_chords(self):
        song = make_song()
        result = generate_marp(song)

        assert '<div class="chord-row"><span class="chord">D</span></div>' in result
        assert (
            '<div class="lyric-row"><span class="lyric">Placeholder lyric line</span></div>'
            in result
        )
        assert '<span class="lyric">' in result
        assert '<div class="line">' in result

    def test_section_slide_preserves_chord_positions_as_spaced_rows(self):
        song = make_song()
        song.sections["Verse 1"].lines[0] = ChordProLine(
            text="Who else commands the time",
            chords=[ChordPosition("Bm", 4), ChordPosition("G", 22)],
        )
        result = generate_marp(song)

        assert (
            '<div class="chord-row"><span class="chord">    Bm                G</span></div>'
            in result
        )
        assert (
            '<div class="lyric-row"><span class="lyric">Who else commands the time</span></div>'
            in result
        )
        assert 'Who <span class="chord">Bm</span>else' not in result

    def test_section_slide_contains_metadata_bar_by_default(self):
        song = make_song()
        result = generate_marp(song)

        assert '<div class="meta">' in result
        assert "Display Key: D" in result
        assert "Target Key: D" in result

    def test_section_slide_hides_metadata_when_disabled(self):
        song = make_song()
        options = MarpOptions(show_metadata=False)
        result = generate_marp(song, options=options)

        # Title slide still has authors, but metadata bar should not appear
        # anywhere after the frontmatter CSS block
        after_css = result.split("</style>")[1]
        assert '<div class="meta">' not in after_css

    def test_section_slide_contains_navigation_strip_with_current_highlight(self):
        song = make_song()
        result = generate_marp(song)

        # First section (Verse 1) should be highlighted
        assert (
            '<div class="navigation-strip"><span class="current">Verse 1</span>'
            "<span>Chorus</span><span>Verse 1</span></div>"
        ) in result
        # Second section (Chorus) should be highlighted
        assert (
            '<div class="navigation-strip"><span>Verse 1</span>'
            '<span class="current">Chorus</span><span>Verse 1</span></div>'
        ) in result

    def test_section_slide_has_no_song_map_or_next_cue(self):
        song = make_song()
        result = generate_marp(song)

        after_css = result.split("</style>")[1]
        assert "Song map:" not in after_css
        assert "&rarr;" not in after_css
        assert "Next:" not in after_css

    def test_section_slide_places_practice_notes_in_right_sidebar(self):
        song = make_song()
        song.practice_notes = {"Verse 1": ["Soft dynamics"]}
        result = generate_marp(song)

        verse_slide = result.split("## Verse 1")[1].split("## Chorus")[0]
        assert '<div class="slide-sidebar">' in verse_slide
        sidebar_html = verse_slide.split('<div class="slide-sidebar">')[1]
        assert "Soft dynamics" in sidebar_html

    def test_section_slide_shows_section_notes_when_present(self):
        song = make_song()
        result = generate_marp(song)

        assert "Keep the first pass restrained" in result

    def test_section_slide_shows_practice_notes_when_present(self):
        song = make_song()
        song.practice_notes = {"Verse 1": ["Soft dynamics"]}
        result = generate_marp(song)

        assert "Soft dynamics" in result
        # Plain section keys still apply to every repeat.
        assert result.count("Soft dynamics") == 2

    def test_repeated_section_slides_can_target_notes_per_occurrence(self):
        song = make_song()
        song.practice_notes = {
            "Verse 1 (repeat 1)": ["First pass cue"],
            "Verse 1 (repeat 2)": ["Second pass cue"],
        }

        result = generate_marp(song)
        chunks = result.split("\n\n---\n\n")
        verse_chunks = [chunk for chunk in chunks if "## Verse 1" in chunk]

        assert len(verse_chunks) == 2
        assert "First pass cue" in verse_chunks[0]
        assert "Second pass cue" not in verse_chunks[0]
        assert "Second pass cue" in verse_chunks[1]
        assert "First pass cue" not in verse_chunks[1]

    def test_section_slide_hides_notes_when_practice_notes_disabled(self):
        song = make_song()
        options = MarpOptions(show_practice_notes=False)
        result = generate_marp(song, options=options)

        assert "Keep the first pass restrained" not in result

    def test_blank_line_splits_section_into_multiple_slides_with_targeted_notes(self):
        song = make_song()
        song.sections["Verse 1"].lines = [
            ChordProLine(text="First part lyric", chords=[ChordPosition("D", 0)]),
            ChordProLine(text="", chords=[]),
            ChordProLine(text="", chords=[]),
            ChordProLine(text="Second part lyric", chords=[ChordPosition("G", 0)]),
        ]
        song.practice_notes = {
            "Verse 1": ["Note for slide one"],
            "Verse 1 (slide 2)": ["Note for slide two"],
        }

        result = generate_marp(song)

        assert "## Verse 1 (1 of 2)" in result
        assert "## Verse 1 (2 of 2)" in result
        assert "First part lyric" in result
        assert "Second part lyric" in result
        assert "Next:" not in result

        first_slide = result.split("## Verse 1 (1 of 2)")[1].split(
            "## Verse 1 (2 of 2)"
        )[0]
        second_slide = result.split("## Verse 1 (2 of 2)")[1].split(
            "## Chorus"
        )[0]

        assert "First part lyric" in first_slide
        assert "Second part lyric" not in first_slide
        assert "Note for slide one" in first_slide
        assert "Note for slide two" not in first_slide
        assert first_slide.index("First part lyric") < first_slide.index(
            "Note for slide one"
        )
        assert 'class="cue-box slide-notes"' in first_slide

        assert "Second part lyric" in second_slide
        assert "First part lyric" not in second_slide
        assert "Note for slide two" in second_slide
        assert "Note for slide one" not in second_slide
        assert second_slide.index("Second part lyric") < second_slide.index(
            "Note for slide two"
        )

    def test_section_slide_escapes_html_in_lyrics(self):
        song = make_song()
        song.sections["Verse 1"].lines[0].text = "Line <script> test"
        result = generate_marp(song)

        assert "<script>" not in result
        assert "&lt;script&gt;" in result

    def test_section_slide_escapes_html_in_chords(self):
        song = make_song()
        song.sections["Verse 1"].lines[0].chords[0].chord = "C<"
        result = generate_marp(song)

        assert "C<" not in result
        assert "C&lt;" in result

    @pytest.mark.parametrize("style", ["musician", "audience"])
    def test_generate_marp_accepts_all_styles(self, style):
        song = make_song()
        result = generate_marp(song, style=style)

        assert "# Example Song" in result
        if style == "musician":
            assert "## Verse 1" in result
        else:
            assert "## Verse 1" not in result


def _content_after_css(result: str) -> str:
    return result.split("</style>", 1)[1].strip()


def _slides_after_css(result: str) -> list[str]:
    return _content_after_css(result).split("\n\n---\n\n")


class TestAudienceStyle:
    """Unit tests for the audience style: large lyrics only."""

    def test_style_presets_define_two_styles(self):
        assert tuple(STYLE_PRESETS) == ("musician", "audience")

    def test_audience_title_slide_shows_only_title_and_authors(self):
        result = generate_marp(make_song(), style="audience")
        title_slide = _slides_after_css(result)[0]

        assert "# Example Song" in title_slide
        assert "**Authors:** Example Writer, Second Writer" in title_slide
        assert "brand-lockup" not in title_slide
        assert 'class="meta"' not in title_slide
        assert "License:" not in title_slide
        assert "Copyright" not in title_slide
        assert "Watch the push into the chorus" not in title_slide

    def test_audience_section_slides_show_lyrics_only_with_credits(self):
        result = generate_marp(make_song(), style="audience")
        content = _content_after_css(result)

        assert "## Verse 1" not in content
        assert "## Chorus" not in content
        assert "chord-row" not in content
        assert 'class="chord"' not in content
        assert "navigation-strip" not in content
        assert "slide-sidebar" not in content
        assert "cue-box" not in content
        assert "Display Key" not in content
        assert "Keep the first pass restrained" not in content
        assert "Watch the push into the chorus" not in content
        assert (
            '<div class="line line--lyrics">'
            '<div class="lyric-row"><span class="lyric">Placeholder lyric line</span></div>'
            "</div>"
        ) in content
        assert (
            '<div class="lyric-row"><span class="lyric">Lift the placeholder hook</span></div>'
            in content
        )
        assert "Copyright 2026 Example Publisher" in content
        assert "License: 1234567" in content

    def test_audience_short_lyrics_start_at_60px(self):
        result = generate_marp(make_song(), style="audience")
        css = result.split("</style>", 1)[0]
        empty_options = generate_marp(
            make_song(),
            style="audience",
            options=MarpOptions(),
        ).split("</style>", 1)[0]

        assert "font_size" not in STYLE_PRESETS["audience"]
        assert re.search(r"\.audience-stage\s*\{[^}]*font-size:\s*60px", css)
        assert re.search(r"\.line\s*\{[^}]*font-size:\s*60px", css)
        assert re.search(
            r"\.audience-stage\s*\{[^}]*font-size:\s*60px", empty_options
        )

    def test_audience_guesses_font_size_from_longest_lyric(self):
        song = make_song()
        song.sections["Verse 1"].lines = [
            ChordProLine(
                text="This is a much longer lyric line that should fit on one line",
                chords=[ChordPosition(chord="D", position=0)],
            )
        ]
        result = generate_marp(song, style="audience")
        css = result.split("</style>", 1)[0]
        match = re.search(
            r"\.audience-stage\s*\{[^}]*font-size:\s*(\d+)px", css
        )
        assert match is not None
        guessed_size = int(match.group(1))
        assert 16 <= guessed_size < 60

        explicit = generate_marp(
            song,
            style="audience",
            options=MarpOptions(font_size="60px"),
        )
        assert re.search(
            r"\.audience-stage\s*\{[^}]*font-size:\s*60px",
            explicit.split("</style>", 1)[0],
        )

    def test_audience_guess_uses_glyph_widths_and_aspect_ratio(self):
        normal = make_song()
        normal.sections["Verse 1"].lines = [
            ChordProLine(
                text="This is a much longer lyric line that should fit on one line",
                chords=[],
            )
        ]
        wide = make_song()
        wide.sections["Verse 1"].lines = [
            ChordProLine(text="W" * 30, chords=[])
        ]

        def stage_font(song, aspect_ratio="16:9"):
            result = generate_marp(
                song,
                style="audience",
                options=MarpOptions(aspect_ratio=aspect_ratio),
            )
            match = re.search(
                r"\.audience-stage\s*\{[^}]*font-size:\s*(\d+)px",
                result.split("</style>", 1)[0],
            )
            assert match is not None
            return int(match.group(1))

        normal_size = stage_font(normal)
        wide_size = stage_font(wide)
        narrow_size = stage_font(normal, "4:3")
        assert normal_size == 46
        assert wide_size == 40
        assert narrow_size == 34

        with_unused = make_song()
        with_unused.sections["Unused"] = SongSection(
            name="Unused",
            type="verse",
            lines=[ChordProLine(text="W" * 80, chords=[])],
        )
        assert stage_font(with_unused) == 60

        title_only = make_song()
        title_only.arrangement = []
        title_only.sections["Unused"] = SongSection(
            name="Unused",
            type="verse",
            lines=[ChordProLine(text="W" * 80, chords=[])],
        )
        assert stage_font(title_only) == 60

    def test_audience_respects_custom_font_size(self):
        for size in ("16px", "22px", "28px", "44px", "60px"):
            options = MarpOptions(font_size=size)
            result = generate_marp(make_song(), style="audience", options=options)
            css = result.split("</style>", 1)[0]

            assert re.search(
                rf"\.audience-stage\s*\{{[^}}]*font-size:\s*{size}", css
            )
            assert re.search(rf"\.line\s*\{{[^}}]*font-size:\s*{size}", css)

    def test_audience_centers_every_slide_with_chosen_font_size(self):
        result = generate_marp(
            make_song(),
            style="audience",
            options=MarpOptions(font_size="44px"),
        )
        css = result.split("</style>", 1)[0]

        stage_rule = re.search(r"\.audience-stage\s*\{([^}]*)\}", css)
        assert stage_rule is not None
        assert "position: absolute" in stage_rule.group(1)
        assert "align-items: center" in stage_rule.group(1)
        assert "justify-content: center" in stage_rule.group(1)
        assert "text-align: center" in stage_rule.group(1)
        assert "font-size: 44px" in stage_rule.group(1)
        footer_rule = re.search(
            r"\.slide-footer\s*\{([^}]*)\}", css.split(".audience-stage", 1)[1]
        )
        assert footer_rule is not None
        assert "left: 50%" in footer_rule.group(1)
        assert "text-align: center" in footer_rule.group(1)
        assert re.search(
            r"\.audience-stage--title h1\s*\{[^}]*font-size:\s*2em", css
        )

        slides = _slides_after_css(result)
        assert slides[0].startswith(
            '<div class="audience-stage audience-stage--title"'
        )
        assert 'style="' not in _content_after_css(result)
        assert "audience-lyrics-" not in _content_after_css(result)
        for slide in slides[1:]:
            assert slide.startswith(
                '<div class="audience-stage audience-stage--lyrics"'
            )

    def test_audience_disables_pagination(self):
        audience = generate_marp(make_song(), style="audience")
        musician = generate_marp(make_song(), style="musician")

        assert "paginate: false" in audience
        assert "paginate: true" in musician

    def test_audience_skips_chord_only_lines(self):
        song = make_song()
        song.sections["Verse 1"].lines = [
            ChordProLine(text="", chords=[ChordPosition("D", 0)]),
            ChordProLine(text="", chords=[]),
            ChordProLine(text="Sung line", chords=[ChordPosition("D", 0)]),
        ]
        result = generate_marp(song, style="audience")
        content = _content_after_css(result)

        assert "Sung line" in content
        assert content.count('class="line line--lyrics"') == 3


class TestCssInclusion:
    """Unit tests for CSS template inclusion"""

    def test_css_is_included_in_output(self):
        result = generate_marp(make_song())

        assert "<style>" in result
        assert "</style>" in result

    def test_css_contains_required_classes(self):
        result = generate_marp(make_song())
        css_start = result.index("<style>")
        css_end = result.index("</style>")
        css_block = result[css_start:css_end]

        required_classes = [
            ".chord",
            ".lyric",
            ".meta",
            ".slide-sidebar",
            ".current",
            ".cue-box",
            ".line",
            ".layout",
        ]
        for cls in required_classes:
            assert cls in css_block, f"Missing CSS class: {cls}"

    def test_css_uses_designed_slide_background(self):
        result = generate_marp(make_song())
        css_block = result[result.index("<style>") : result.index("</style>")]
        section_block = css_block.split("section {", 1)[1].split("}", 1)[0]
        motif_block = css_block.split("section::before {", 1)[1].split("}", 1)[0]

        assert "background-color: #faf7f1" in section_block
        assert "linear-gradient(90deg" in section_block
        assert "radial-gradient(" in section_block
        assert "print-color-adjust: exact" in section_block
        assert "repeating-radial-gradient(" in motif_block
        assert re.search(r"right:\s*0;", motif_block)
        assert re.search(r"bottom:\s*0;", motif_block)
        assert "right: -" not in motif_block
        assert "bottom: -" not in motif_block
        # Slide content must paint above the decorative corner layer.
        assert re.search(r"section > \*\s*\{[^}]*z-index:\s*1;", css_block)
        # Keep small chord text and pagination readable on the warm washes.
        assert re.search(r"\.chord\s*\{[^}]*color:\s*#9a3412", css_block)
        assert re.search(r"\.chord \.bass\s*\{[^}]*color:\s*#4b5563", css_block)
        assert re.search(r"section::after\s*\{[^}]*color:\s*#3730a3", css_block)

    def test_css_uses_default_font_size(self):
        result = generate_marp(make_song())

        assert "font-size: 22px" in result

    def test_css_uses_custom_font_size(self):
        song = make_song()
        options = MarpOptions(font_size="32px")
        result = generate_marp(song, options=options)

        assert "font-size: 32px" in result
        assert "font-size: 22px" not in result

    def test_css_uses_default_aspect_ratio(self):
        result = generate_marp(make_song())

        assert "size: 16:9" in result

    def test_css_uses_custom_aspect_ratio(self):
        song = make_song()
        options = MarpOptions(aspect_ratio="4:3")
        result = generate_marp(song, options=options)

        assert "size: 4:3" in result
        assert "size: 16:9" not in result

    def test_css_escapes_font_size_value(self):
        song = make_song()
        options = MarpOptions(font_size="24px; </style><script>")
        result = generate_marp(song, options=options)

        assert "<script>" not in result
        assert "&lt;script&gt;" in result
        assert "</style>" not in result or "&lt;/style&gt;" in result

    def test_css_overrides_body_background_to_white(self):
        """Regression: Marp's default theme sets ``body`` to ``#000``, which
        turns the in-app preview iframe black when a section SVG doesn't
        fully cover the viewport. The bundled CSS overrides this so the
        embedded preview shows on a light surface."""
        result = generate_marp(make_song())

        css_block = result[
            result.index("<style>") : result.index("</style>") + len("</style>")
        ]
        assert "body" in css_block
        assert "#ffffff" in css_block.lower() or "white" in css_block.lower()


def test_generate_marp_renders_scripture_span_and_keeps_chord_alignment():
    song = make_song()
    song.sections["Verse 1"].lines = [
        ChordProLine(
            text="For God so loved",
            chords=[ChordPosition("D", 0), ChordPosition("G", 11)],
            scriptures=[ScriptureSpan(4, 7)],
        )
    ]

    result = generate_marp(song)

    assert ".scripture" in result
    assert (
        '<div class="lyric-row"><span class="lyric">For '
        '<span class="scripture">God</span> so loved</span></div>'
    ) in result
    assert (
        f'<div class="chord-row"><span class="chord">D{" " * 10}G</span></div>'
        in result
    )


def test_generate_marp_escapes_scripture_markup_content():
    song = make_song()
    song.sections["Verse 1"].lines = [
        ChordProLine(
            text="A <b>God</b> & love",
            chords=[],
            scriptures=[ScriptureSpan(2, 12)],
        )
    ]

    result = generate_marp(song)

    assert "<b>" not in result
    assert (
        '<span class="scripture">&lt;b&gt;God&lt;/b&gt;</span> &amp; love'
        in result
    )


def test_audience_style_renders_scripture_span():
    song = make_song()
    song.sections["Verse 1"].lines = [
        ChordProLine(
            text="For God so loved",
            chords=[],
            scriptures=[ScriptureSpan(4, 7)],
        )
    ]

    result = generate_marp(song, style="audience")
    content = result.split("</style>", 1)[1]

    assert (
        '<div class="line line--lyrics"><div class="lyric-row">'
        '<span class="lyric">For <span class="scripture">God</span> so loved'
        "</span></div></div>"
    ) in content

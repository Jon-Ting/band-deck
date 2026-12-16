"""Checks for the portable band-deck skill package."""

import os
import subprocess
import sys
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / "band-deck-slide-generator"


REQUIRED_ARCHITECTURE_FILES = [
    "schema/song-deck.schema.yaml",
    "docs/source-and-copyright.md",
    "docs/workflow.md",
    "docs/validation-checklist.md",
    "docs/arrangement-rules.md",
    "docs/chordpro-normalisation.md",
    "docs/marp-style-guide.md",
    "scripts/band_deck_helpers.py",
    "scripts/yaml_to_marp.py",
    "scripts/validate_deck.py",
    "scripts/regenerate_outputs.py",
    "scripts/render_marp.sh",
    "templates/practice-deck.marp.md",
]


def test_skill_package_exposes_requested_architecture_files() -> None:
    missing = [
        relative_path
        for relative_path in REQUIRED_ARCHITECTURE_FILES
        if not (SKILL_DIR / relative_path).is_file()
    ]

    assert missing == []


def test_song_deck_schema_documents_canonical_pipeline_modules() -> None:
    schema = yaml.safe_load((SKILL_DIR / "schema/song-deck.schema.yaml").read_text())

    properties = set(schema["properties"])
    assert {
        "request",
        "metadata",
        "sources",
        "normalised_chordpro",
        "arrangement",
        "deck",
        "validation",
    }.issubset(properties)


def test_skill_requires_exact_lyric_text_preservation() -> None:
    skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    docs = (SKILL_DIR / "docs/source-and-copyright.md").read_text(encoding="utf-8")

    assert "Render lyric text exactly as supplied" in skill or (
        "Render lyric text exactly as supplied" in docs
    )


def test_skill_documents_chord_and_repetition_superscripts() -> None:
    skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    chordpro_docs = (
        SKILL_DIR / "docs/chordpro-normalisation.md"
    ).read_text(encoding="utf-8")

    assert "superscript" in skill.lower()
    assert "1st" in chordpro_docs
    assert "1ˢᵗ" in chordpro_docs


def test_validate_deck_accepts_minimal_canonical_yaml(tmp_path: Path) -> None:
    deck_yaml = tmp_path / "deck.yaml"
    deck_yaml.write_text(
        """
request:
  title: Example Song
metadata:
  title: Example Song
  authors:
    - Example Writer
  target_key: G
  bpm: unknown
  time_signature: 4/4
sources:
  metadata:
    - label: user supplied
      url: null
  lyrics_chords:
    - label: user supplied
      url: null
normalised_chordpro:
  sections:
    Verse 1:
      type: verse
      lines:
        - chordpro: "[G]<licensed lyric line>"
arrangement:
  sequence:
    - section: Verse 1
deck:
  output_formats:
    - marp
  slides:
    include_overview: true
validation:
  human_review_required:
    - verify licensed lyrics before use
""".lstrip(),
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            str(SKILL_DIR / "scripts/validate_deck.py"),
            str(deck_yaml),
            "--schema",
            str(SKILL_DIR / "schema/song-deck.schema.yaml"),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert "valid" in result.stdout.lower()


def test_yaml_to_marp_generates_practice_deck(tmp_path: Path) -> None:
    deck_yaml = tmp_path / "deck.yaml"
    marp_path = tmp_path / "deck.marp.md"
    deck_yaml.write_text(
        """
request:
  title: Example Song
metadata:
  title: Example Song
  authors:
    - Example Writer
  target_key: G
  bpm: 72
  time_signature: 4/4
  capo: none
sources:
  metadata:
    - label: user supplied
      url: null
  lyrics_chords:
    - label: user supplied
      url: null
normalised_chordpro:
  sections:
    Verse 1:
      type: verse
      lines:
        - chordpro: "[G]<licensed lyric line>"
arrangement:
  sequence:
    - section: Verse 1
deck:
  output_formats:
    - marp
  slides:
    include_overview: true
validation:
  human_review_required:
    - verify licensed lyrics before use
""".lstrip(),
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            str(SKILL_DIR / "scripts/yaml_to_marp.py"),
            str(deck_yaml),
            "--output",
            str(marp_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    marp = marp_path.read_text(encoding="utf-8")
    assert marp.startswith("---\nmarp: true")
    assert "# Example Song" in marp
    assert "## Verse 1" in marp
    assert '<div class="chord-line">G</div>' in marp


def test_yaml_to_marp_defaults_to_neighboring_marp_file(tmp_path: Path) -> None:
    deck_yaml = tmp_path / "deck.yaml"
    marp_path = tmp_path / "deck.marp.md"
    deck_yaml.write_text(
        """
request:
  title: Example Song
metadata:
  title: Example Song
  authors:
    - Example Writer
  target_key: G
  bpm: 72
  time_signature: 4/4
  capo: none
sources:
  metadata:
    - label: user supplied
      url: null
  lyrics_chords:
    - label: user supplied
      url: null
normalised_chordpro:
  sections:
    Verse 1:
      type: verse
      lines:
        - chordpro: "[G]<licensed lyric line>"
arrangement:
  sequence:
    - section: Verse 1
deck:
  output_formats:
    - marp
validation:
  human_review_required:
    - verify licensed lyrics before use
""".lstrip(),
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            str(SKILL_DIR / "scripts/yaml_to_marp.py"),
            str(deck_yaml),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout == f"wrote: {marp_path}\n"
    marp = marp_path.read_text(encoding="utf-8")
    assert marp.startswith("---\nmarp: true")
    assert "# Example Song" in marp


def test_yaml_to_marp_dry_run_without_output_does_not_write_files(
    tmp_path: Path,
) -> None:
    deck_yaml = tmp_path / "deck.yaml"
    marp_path = tmp_path / "deck.marp.md"
    deck_yaml.write_text(
        """
request:
  title: Example Song
metadata:
  title: Example Song
  authors:
    - Example Writer
  target_key: G
  bpm: 72
  time_signature: 4/4
  capo: none
sources:
  metadata:
    - label: user supplied
      url: null
  lyrics_chords:
    - label: user supplied
      url: null
normalised_chordpro:
  sections:
    Verse 1:
      type: verse
      lines:
        - chordpro: "[G]<licensed lyric line>"
arrangement:
  sequence:
    - section: Verse 1
deck:
  output_formats:
    - marp
validation:
  human_review_required:
    - verify licensed lyrics before use
""".lstrip(),
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            str(SKILL_DIR / "scripts/yaml_to_marp.py"),
            str(deck_yaml),
            "--to-key",
            "A",
            "--dry-run",
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert not marp_path.exists()
    assert "# Example Song" in result.stdout
    assert "--- transposed yaml (dry run) ---" in result.stdout


def _write_minimal_canonical_deck(deck_yaml: Path) -> None:
    deck_yaml.write_text(
        """
request:
  title: Example Song
metadata:
  title: Example Song
  authors:
    - Example Writer
  target_key: G
  bpm: 72
  time_signature: 4/4
  capo: none
sources:
  metadata:
    - label: user supplied
      url: null
  lyrics_chords:
    - label: user supplied
      url: null
normalised_chordpro:
  sections:
    Verse 1:
      type: verse
      lines:
        - chordpro: "[G]<licensed lyric line>"
arrangement:
  sequence:
    - section: Verse 1
deck:
  output_formats:
    - marp
    - html
validation:
  human_review_required:
    - verify licensed lyrics before use
""".lstrip(),
        encoding="utf-8",
    )


# Fake ``marp`` CLI used by every ``regenerate_outputs`` test. Always
# writes ``<html>Rendered</html>`` to the output path (whether ``--html``
# or ``--pptx`` is asked for) so tests can assert the file was materialised
# regardless of which derived format was requested. Records every
# invocation to ``marp-calls.txt`` in append mode since the script now
# shells out twice per YAML (once per derived format).
#
# When ``MARP_REJECT_PPTX=1`` is set in the environment the binary
# exits with a Marp-CLI-style "unknown option --pptx" stderr so the
# script's graceful-degradation path can be exercised end-to-end.
FAKE_MARP_TEMPLATE = """#!/usr/bin/env python3
import os
import pathlib
import sys

args = sys.argv[1:]
calls = pathlib.Path(__file__).parents[1] / "marp-calls.txt"
with open(calls, "a", encoding="utf-8") as handle:
    handle.write(" ".join(args) + "\\n")

if "--pptx" in args and os.environ.get("MARP_REJECT_PPTX") == "1":
    sys.stderr.write("Error: unknown option '--pptx'\\n")
    raise SystemExit(2)

pathlib.Path(args[-1]).write_text("<html>Rendered</html>", encoding="utf-8")
"""


def _setup_fake_marp(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    """Lay out a minimal fixture for a ``regenerate_outputs`` test.

    Returns (fake_bin, deck_yaml, marp_path, calls_path).
    """
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    (fake_bin / "marp").write_text(FAKE_MARP_TEMPLATE, encoding="utf-8")
    (fake_bin / "marp").chmod(0o755)

    deck_yaml = tmp_path / "deck.yaml"
    _write_minimal_canonical_deck(deck_yaml)

    marp_path = tmp_path / "deck.marp.md"
    calls_path = fake_bin.parent / "marp-calls.txt"
    return fake_bin, deck_yaml, marp_path, calls_path


def test_regenerate_outputs_renders_marp_html_and_pptx(tmp_path: Path) -> None:
    """Default behaviour: writes Marp source, HTML, and PPTX deliverables."""
    fake_bin, deck_yaml, marp_path, calls_path = _setup_fake_marp(tmp_path)
    html_path = tmp_path / "deck.html"
    pptx_path = tmp_path / "deck.pptx"

    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:{env['PATH']}"
    result = subprocess.run(
        [
            sys.executable,
            str(SKILL_DIR / "scripts/regenerate_outputs.py"),
            str(deck_yaml),
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert result.returncode == 0, result.stderr
    assert marp_path.exists()
    assert html_path.read_text(encoding="utf-8") == "<html>Rendered</html>"
    # Don't pin PPTX content: a real PowerPoint file starts with
    # ``PK\x03\x04``; the fake writes placeholder bytes. We only
    # care that the script materialised the artefact, not what is in
    # it.
    assert pptx_path.exists()
    marp_calls = calls_path.read_text(encoding="utf-8")
    # Both Marp-CLI invocations were recorded (the fake appends, so both
    # the html and pptx calls survive).
    assert "--html" in marp_calls
    assert "--pptx" in marp_calls
    assert str(marp_path) in marp_calls
    assert str(html_path) in marp_calls
    assert str(pptx_path) in marp_calls
    # Each per-file ``Wrote ...`` line shows up exactly twice in stdout
    # for the two derived deliverables plus once for the marp source.
    assert result.stdout.count(f"Wrote {marp_path}") == 1
    assert result.stdout.count(f"Wrote {html_path}") == 1
    assert result.stdout.count(f"Wrote {pptx_path}") == 1


def test_regenerate_outputs_skips_pptx_when_formats_is_html_only(
    tmp_path: Path,
) -> None:
    """``--formats=html`` must skip PowerPoint entirely."""
    fake_bin, deck_yaml, marp_path, calls_path = _setup_fake_marp(tmp_path)
    html_path = tmp_path / "deck.html"
    pptx_path = tmp_path / "deck.pptx"

    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:{env['PATH']}"
    result = subprocess.run(
        [
            sys.executable,
            str(SKILL_DIR / "scripts/regenerate_outputs.py"),
            str(deck_yaml),
            "--formats=html",
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert result.returncode == 0, result.stderr
    assert marp_path.exists()
    assert html_path.read_text(encoding="utf-8") == "<html>Rendered</html>"
    # PPTX was not requested so neither the invocation nor the artefact
    # should exist.
    assert not pptx_path.exists()
    marp_calls = calls_path.read_text(encoding="utf-8")
    assert "--html" in marp_calls
    assert "--pptx" not in marp_calls
    assert f"Wrote {pptx_path}" not in result.stdout


def test_regenerate_outputs_gracefully_skips_pptx_on_older_marp_cli(
    tmp_path: Path,
) -> None:
    """Older Marp CLIs reject ``--pptx``; the script must downgrade to a
    one-shot warning, keep HTML / Marp source successful, and leave the
    PPTX artefact unwritten rather than emit a corrupted stub file."""
    fake_bin, deck_yaml, marp_path, calls_path = _setup_fake_marp(tmp_path)
    html_path = tmp_path / "deck.html"
    pptx_path = tmp_path / "deck.pptx"

    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:{env['PATH']}"
    env["MARP_REJECT_PPTX"] = "1"
    result = subprocess.run(
        [
            sys.executable,
            str(SKILL_DIR / "scripts/regenerate_outputs.py"),
            str(deck_yaml),
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    # Script exits 0 because the supported deliverables succeeded; the
    # unsupported PPTX was downgraded to a warning.
    assert result.returncode == 0, result.stderr
    assert marp_path.exists()
    assert html_path.read_text(encoding="utf-8") == "<html>Rendered</html>"
    assert not pptx_path.exists()
    assert "PPTX export skipped" in result.stderr
    assert "Marp Core v3+" in result.stderr
    marp_calls = calls_path.read_text(encoding="utf-8")
    assert "--html" in marp_calls
    assert "--pptx" in marp_calls  # We attempted it; the fake rejected it.
    assert f"Wrote {pptx_path}" not in result.stdout
    assert f"Wrote {html_path}" in result.stdout


def test_regenerate_outputs_rejects_unknown_format_token(tmp_path: Path) -> None:
    """``--formats`` values not in the supported derived set must fail fast."""
    fake_bin, deck_yaml, _, _ = _setup_fake_marp(tmp_path)

    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:{env['PATH']}"
    result = subprocess.run(
        [
            sys.executable,
            str(SKILL_DIR / "scripts/regenerate_outputs.py"),
            str(deck_yaml),
            "--formats=pdf",
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert result.returncode == 2
    assert "Invalid formats" in result.stderr
    assert "'pdf'" in result.stderr


def test_regenerate_outputs_rejects_marp_token_in_formats(tmp_path: Path) -> None:
    """``marp`` is the source (always written) and must be rejected from --formats
    so users don't accidentally ask for "only marp" and silently get no
    derived outputs."""
    fake_bin, deck_yaml, _, _ = _setup_fake_marp(tmp_path)

    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:{env['PATH']}"
    result = subprocess.run(
        [
            sys.executable,
            str(SKILL_DIR / "scripts/regenerate_outputs.py"),
            str(deck_yaml),
            "--formats=marp",
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    assert result.returncode == 2
    assert "'marp'" in result.stderr
    assert "always written" in result.stderr


def test_regenerate_outputs_skips_corrupt_yaml_in_single_file_mode(
    tmp_path: Path,
) -> None:
    """Single-file mode (multiple positional YAMLs) must downgrade a
    :class:`yaml.YAMLError` from a malformed deck to a logged exit-2,
    not crash with an uncaught traceback. (The bulk-mode equivalent
    iterates ``regenerate_all`` and continues; this test exercises the
    ``main`` branch which exits-on-first-error.)"""
    fake_bin, _, _, _ = _setup_fake_marp(tmp_path)
    songs_dir = tmp_path / "songs"
    songs_dir.mkdir()

    # Two valid decks + one malformed YAML in between.
    (songs_dir / "good-one.yaml").write_text(
        """request:\n  title: One\nmetadata:\n  title: One\n  target_key: G\n  bpm: 72\n  time_signature: 4/4\nsources:\n  metadata:\n    - label: user supplied\n      url: null\n  lyrics_chords:\n    - label: user supplied\n      url: null\nnormalised_chordpro:\n  sections:\n    Verse 1:\n      type: verse\n      lines:\n        - chordpro: "[G]one"\narrangement:\n  sequence:\n    - section: Verse 1\ndeck:\n  output_formats:\n    - marp\nvalidation: {human_review_required: []}\n""",
        encoding="utf-8",
    )
    (songs_dir / "corrupt.yaml").write_text(
        "request:\n  title: Two\nmetadata:\n  :: invalid yaml\n",
        encoding="utf-8",
    )
    (songs_dir / "good-two.yaml").write_text(
        """request:\n  title: Three\nmetadata:\n  title: Three\n  target_key: G\n  bpm: 72\n  time_signature: 4/4\nsources:\n  metadata:\n    - label: user supplied\n      url: null\n  lyrics_chords:\n    - label: user supplied\n      url: null\nnormalised_chordpro:\n  sections:\n    Verse 1:\n      type: verse\n      lines:\n        - chordpro: "[G]three"\narrangement:\n  sequence:\n    - section: Verse 1\ndeck:\n  output_formats:\n    - marp\nvalidation: {human_review_required: []}\n""",
        encoding="utf-8",
    )

    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:{env['PATH']}"
    result = subprocess.run(
        [
            sys.executable,
            str(SKILL_DIR / "scripts/regenerate_outputs.py"),
            str(songs_dir / "good-one.yaml"),
            str(songs_dir / "corrupt.yaml"),
            str(songs_dir / "good-two.yaml"),
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    # Single-file mode (multiple positional YAMLs) surfaces status 2 on
    # the first failed YAML: ``main`` iterates ``args.yaml_paths`` and
    # returns immediately on the first caught
    # ``(OSError, ValueError, yaml.YAMLError)``. The corrupt YAML sits
    # at position [1] so ``good-one`` runs, ``corrupt`` raises, and
    # ``good-two`` is never tried. The bulk-mode equivalent
    # (``regenerate_all``) would log+continue with exit 0; this test
    # targets the ``main`` branch instead. The invariants that
    # matter regardless of branch:
    assert result.returncode == 2, result.stderr
    assert "Traceback" not in result.stderr, result.stderr
    assert (
        "corrupt.yaml" in result.stderr
        or "ERROR generating deck" in result.stderr
    ), result.stderr


def test_regenerate_outputs_renders_html_before_pptx_regardless_of_arg_order(
    tmp_path: Path,
) -> None:
    """Even when the caller types ``--formats=pptx,html``, HTML must be rendered
    first. We verify by giving the fake ``marp`` an exit code on ``--html``
    but not ``--pptx``: if the script respected the user-supplied order,
    the run would exit 2 (pptx attempt) and the HTML artefact would not
    exist. Pinning the canonical render order means HTML still produces
    the artefact before any pptx attempt."""
    fake_bin, deck_yaml, marp_path, calls_path = _setup_fake_marp(tmp_path)
    html_path = tmp_path / "deck.html"
    pptx_path = tmp_path / "deck.pptx"

    # Replace the standard fake with one that fails ``--html`` (non-flag
    # style, status 2 with descriptive stderr) so we can pin-point the
    # render order: a "render-pptx-first" script would either still
    # try html and surface the html error (good, our behaviour) or
    # short-circuit (bad, our regression). The complementary assertion
    # is that the call log records the html invocation first.
    (fake_bin / "marp").write_text(
        """#!/usr/bin/env python3
import pathlib
import sys

args = sys.argv[1:]
calls = pathlib.Path(__file__).parents[1] / "marp-calls.txt"
with open(calls, "a", encoding="utf-8") as handle:
    handle.write(" ".join(args) + "\\n")

# Ordered log entries: we want to prove the html call is recorded before
# the pptx call regardless of arg order.
ordered = pathlib.Path(__file__).parents[1] / "marp-order.txt"
with open(ordered, "a", encoding="utf-8") as handle:
    if "--html" in args:
        handle.write("html\\n")
    elif "--pptx" in args:
        handle.write("pptx\\n")

if "--html" in args:
    sys.stderr.write("Error: simulated HTML failure\\n")
    raise SystemExit(2)

pathlib.Path(args[-1]).write_text("<html>Rendered</html>", encoding="utf-8")
""",
        encoding="utf-8",
    )
    (fake_bin / "marp").chmod(0o755)

    env = os.environ.copy()
    env["PATH"] = f"{fake_bin}:{env['PATH']}"
    result = subprocess.run(
        [
            sys.executable,
            str(SKILL_DIR / "scripts/regenerate_outputs.py"),
            str(deck_yaml),
            "--formats=pptx,html",
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )

    # HTML failed first (canonical order), so the script exits 2 with
    # the format-tagged log message. PPTX was never attempted.
    assert result.returncode == 2
    assert "ERROR rendering html" in result.stderr
    assert marp_path.exists()
    # Order log captured both invocations as 'html' first (canonical).
    order_log = (tmp_path / "marp-order.txt").read_text(encoding="utf-8").splitlines()
    assert order_log == ["html"], order_log
    # PPTX was never invoked because the HTML attempt surfaced first.
    assert "pptx" not in order_log
    assert f"Wrote {pptx_path}" not in result.stdout

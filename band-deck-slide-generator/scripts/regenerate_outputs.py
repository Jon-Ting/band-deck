#!/usr/bin/env python3
"""Regenerate marp.md, HTML, and PPTX files from canonical YAML deck files.

Usage (from project root):
    uv run python band-deck-slide-generator/scripts/regenerate_outputs.py
    uv run python band-deck-slide-generator/scripts/regenerate_outputs.py data/songs/goodness-of-god/goodness-of-god.yaml
    uv run python band-deck-slide-generator/scripts/regenerate_outputs.py --formats=html data/songs/goodness-of-god/goodness-of-god.yaml
    uv run python band-deck-slide-generator/scripts/regenerate_outputs.py --formats=html,pptx data/songs/**/*.yaml

The Marp markdown source is always written as the intermediate; the
``--formats`` flag picks which derived outputs to render from it
(``html`` is the legacy default; ``pptx`` is opt-in but enabled by
default here because the script's raison d'être is to refresh every
deliverable from a canonical YAML).
"""

import argparse
import glob
import subprocess
import sys
from pathlib import Path

import yaml

from band_deck_helpers import generate_practice_marp, load_yaml, write_text


RENDER_TIMEOUT_SECONDS = 30
SUPPORTED_DERIVED_FORMATS: tuple[str, ...] = ("html", "pptx")
DEFAULT_DERIVED_FORMATS: tuple[str, ...] = SUPPORTED_DERIVED_FORMATS
# Canonical render order: always attempt ``html`` first because it is the
# most-portable format (the pre-existing baseline). Fixing the order
# regardless of how the caller typed ``--formats=pptx,html`` keeps a
# non-flag PPTX failure from short-circuiting the HTML attempt.
_CANONICAL_RENDER_ORDER: tuple[str, ...] = ("html", "pptx")


class MarpUnsupportedFlagError(Exception):
    """Raised when the installed Marp CLI rejects a flag we asked for.

    Older Marp CLI builds (pre v3) reject ``--pptx`` with stderr like
    ``unknown option --pptx``. The script catches this sentinel so
    PowerPoint export downgrades to a one-shot warning rather than
    failing the whole run; the Marp markdown source and HTML output
    still succeed.
    """


class RenderFormatError(Exception):
    """Raised from :func:`regenerate_one` when a non-flag rendering failure occurs.

    Carries the originating ``fmt`` token and a human-readable detail
    string so callers (the bulk + single-file error paths in
    :mod:`regenerate_outputs`) can log ``ERROR rendering {fmt} for
    {yaml_path}: ...`` rather than a generic message. Wraps the
    original :class:`subprocess.CalledProcessError` via ``from exc`` so
    the underlying exit code is still inspectable.
    """

    def __init__(self, fmt: str, detail: str) -> None:
        super().__init__(f"rendering {fmt}: {detail}")
        self.fmt = fmt
        self.detail = detail


def _looks_like_unknown_flag(stderr_text: str) -> bool:
    """Return whether ``stderr_text`` smells like a Marp-CLI flag rejection."""
    lowered = stderr_text.lower()
    return (
        "unknown option" in lowered
        or "unrecognized" in lowered
        or ("unsupported" in lowered and "option" in lowered)
    )


def _render_with_marp(
    marp_path: Path,
    *,
    flag: str,
    suffix: str,
    timeout: int = RENDER_TIMEOUT_SECONDS,
    marp_command: str = "marp",
) -> Path:
    """Shell out to ``marp <marp_path> <flag> ... -o <output>`` and return the output path.

    Translates a flag-rejection stderr (``unknown option --pptx`` etc.)
    into :class:`MarpUnsupportedFlagError` so callers can downgrade the
    missing format to a warning instead of failing the whole run.
    Other stderr (genuine rendering failures) re-raises the original
    ``CalledProcessError``; :func:`regenerate_one` then wraps that as
    :class:`RenderFormatError` so the bulk + single-file error paths
    can log the originating format token.
    """
    output_path = marp_path.with_suffix("").with_suffix(suffix)
    cmd = [
        marp_command,
        str(marp_path),
        flag,
        "--no-config-file",
        "-o",
        str(output_path),
    ]
    try:
        subprocess.run(
            cmd,
            check=True,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            text=True,
            timeout=timeout,
        )
    except subprocess.CalledProcessError as exc:
        stderr = (exc.stderr or exc.stdout or str(exc)).strip()
        if _looks_like_unknown_flag(stderr):
            raise MarpUnsupportedFlagError(
                f"Marp CLI rejected {flag}: {stderr}"
            ) from exc
        raise
    return output_path


def render_html(
    marp_path: Path,
    *,
    timeout: int = RENDER_TIMEOUT_SECONDS,
    marp_command: str = "marp",
) -> Path:
    """Render a Marp markdown file to HTML using the Marp CLI."""
    return _render_with_marp(
        marp_path,
        flag="--html",
        suffix=".html",
        timeout=timeout,
        marp_command=marp_command,
    )


def render_pptx(
    marp_path: Path,
    *,
    timeout: int = RENDER_TIMEOUT_SECONDS,
    marp_command: str = "marp",
) -> Path:
    """Render a Marp markdown file to PowerPoint using the Marp CLI.

    Requires Marp CLI v3+ which accepts the ``--pptx`` flag. Older
    builds raise :class:`MarpUnsupportedFlagError` so callers can
    downgrade this output to a one-shot warning instead of crashing the
    whole script.
    """
    return _render_with_marp(
        marp_path,
        flag="--pptx",
        suffix=".pptx",
        timeout=timeout,
        marp_command=marp_command,
    )


# Track whether we have already printed the upgrade hint for an older
# Marp CLI so a bulk ``regenerate_all`` invocation doesn't spam the
# warning once per YAML file.
_PPTX_UNSUPPORTED_HINT_EMITTED = False


def _maybe_warn_pptx_unsupported(flag_error: MarpUnsupportedFlagError) -> None:
    """Print the PPTX upgrade hint at most once per process."""
    global _PPTX_UNSUPPORTED_HINT_EMITTED
    if _PPTX_UNSUPPORTED_HINT_EMITTED:
        return
    _PPTX_UNSUPPORTED_HINT_EMITTED = True
    print(
        "WARN: PPTX export skipped — Marp CLI does not support --pptx. "
        "Install Marp Core v3+ to enable PowerPoint output. "
        f"Original error: {flag_error}",
        file=sys.stderr,
    )


# Renderer dispatch keyed by ``--formats`` token. New derived outputs
# only need to be added here and to :data:`SUPPORTED_DERIVED_FORMATS`.
_RENDERERS = {
    "html": render_html,
    "pptx": render_pptx,
}


def regenerate_one(
    yaml_path: Path,
    formats: tuple[str, ...] = DEFAULT_DERIVED_FORMATS,
    *,
    marp_command: str = "marp",
) -> dict[str, Path]:
    """Regenerate the Marp markdown source and any requested derived outputs.

    ``formats`` lists the derived outputs to render from the Marp
    markdown source (the source itself is always written). Returns a
    dict keyed by format name -> :class:`Path`. A format whose render
    raised :class:`MarpUnsupportedFlagError` is omitted from the dict
    (and a one-shot warning is logged) so the caller can treat the run
    as successful; any other rendering failure — non-flag CLI errors
    *and* subprocess timeouts — is re-raised as
    :class:`RenderFormatError` (with ``from exc``) so callers can
    pin-point which deliverable failed.

    Note: stateful side-effects (the once-per-process PPTX upgrade
    hint) make this function non-pure; importing the module and
    calling this in a long-running worker will only print the warning
    once across all subsequent invocations.

    Renders are attempted in :data:`_CANONICAL_RENDER_ORDER` (HTML
    first, then PPTX) regardless of how the caller typed the
    ``--formats`` argument; this prevents a non-flag PPTX failure
    from blocking the HTML attempt.
    """
    marp_path = yaml_path.with_suffix(".marp.md")
    deck = load_yaml(yaml_path)
    marp = generate_practice_marp(deck)
    write_text(marp_path, marp)

    results: dict[str, Path] = {"marp": marp_path}

    requested = set(formats)
    for fmt in _CANONICAL_RENDER_ORDER:
        if fmt not in requested:
            continue
        renderer = _RENDERERS.get(fmt)
        if renderer is None:
            continue
        try:
            results[fmt] = renderer(marp_path, marp_command=marp_command)
        except MarpUnsupportedFlagError as exc:
            # Older Marp CLI: omit the format rather than writing a
            # half-broken placeholder that downstream tools will reject.
            _maybe_warn_pptx_unsupported(exc)
        except subprocess.CalledProcessError as exc:
            detail = (exc.stderr or exc.stdout or str(exc)).strip()
            raise RenderFormatError(fmt, detail) from exc
        except subprocess.TimeoutExpired as exc:
            # Wrap so the operator sees which format hung; a real timeout
            # on ``html`` vs ``pptx`` tends to point at very different
            # upstream problems (theme asset hangs vs PowerPoint
            # conversion hangs).
            raise RenderFormatError(
                fmt, f"Marp CLI timed out after {exc.timeout} seconds"
            ) from exc

    return results


def _report_written(results: dict[str, Path]) -> None:
    """Print a one-line summary per written file."""
    for path in results.values():
        print(f"Wrote {path}")


def regenerate_all(
    songs_glob: str = "data/songs/**/*.yaml",
    formats: tuple[str, ...] = DEFAULT_DERIVED_FORMATS,
) -> list[Path]:
    """Regenerate deliverables for every YAML path matched by ``songs_glob``.

    Catches the same exception broadside
    (:class:`RenderFormatError`, :class:`OSError`, :class:`ValueError`,
    :class:`yaml.YAMLError`) so a single corrupt YAML file in a bulk
    run downgrades to a logged error instead of crashing the loop.
    """
    paths: list[Path] = []
    for path in sorted(glob.glob(songs_glob, recursive=True)):
        src = Path(path)
        yaml_path = src.resolve()

        try:
            results = regenerate_one(yaml_path, formats=formats)
        except (OSError, ValueError, yaml.YAMLError) as exc:
            print(f"ERROR generating deck for {yaml_path}: {exc}", file=sys.stderr)
            continue
        except RenderFormatError as exc:
            # Re-raised from ``regenerate_one`` after a non-flag rendering
            # failure (including timeouts) was mapped to the originating
            # format token, so the operator can see which deliverable
            # needs investigating.
            print(
                f"ERROR rendering {exc.fmt} for {yaml_path}: {exc.detail}",
                file=sys.stderr,
            )
            continue

        _report_written(results)
        paths.append(results["marp"])

    return paths


def _parse_formats(raw: str) -> tuple[str, ...]:
    """Parse and validate the ``--formats`` argument.

    Returns the requested tokens in their original order, deduplicated.
    Raises :class:`ValueError` if any token is unknown or if ``marp``
    appears in the list (the Marp source is always written and cannot
    be disabled, so listing it silently here would mask user confusion).
    """
    supported = set(SUPPORTED_DERIVED_FORMATS)
    requested = [token.strip() for token in raw.split(",") if token.strip()]
    rejected = [token for token in requested if token == "marp"]
    invalid = [token for token in requested if token not in supported]
    if rejected or invalid:
        parts: list[str] = []
        if rejected:
            parts.append(
                "'marp' is the source and is always written; it cannot "
                "be added to --formats (remove it from the list)."
            )
        if invalid:
            parts.append(
                f"Invalid formats: {invalid}. "
                f"Supported derived formats: {sorted(supported)}."
            )
        raise ValueError(" ".join(parts))
    # Deduplicate while preserving caller-supplied order so the printed
    # output is stable and predictable.
    seen: set[str] = set()
    unique: list[str] = []
    for token in requested:
        if token in seen:
            continue
        seen.add(token)
        unique.append(token)
    return tuple(unique)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments for bulk or targeted regeneration."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "yaml_paths",
        nargs="*",
        metavar="YAML",
        type=Path,
        help="One or more canonical YAML deck files (default: all data/songs/**/*.yaml)",
    )
    parser.add_argument(
        "--formats",
        default=",".join(DEFAULT_DERIVED_FORMATS),
        metavar="FMT",
        help=(
            "Comma-separated derived output formats: "
            f"{', '.join(SUPPORTED_DERIVED_FORMATS)} "
            f"(default: {','.join(DEFAULT_DERIVED_FORMATS)}). "
            "The Marp markdown source is always written and is not "
            "controlable via this flag."
        ),
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Regenerate requested files and return a process exit code."""
    args = parse_args(argv)

    try:
        formats = _parse_formats(args.formats)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.yaml_paths:
        for yaml_path in args.yaml_paths:
            if not yaml_path.exists():
                print(f"ERROR: not found: {yaml_path}", file=sys.stderr)
                return 2
            try:
                results = regenerate_one(yaml_path, formats=formats)
            except (OSError, ValueError, yaml.YAMLError) as exc:
                print(f"ERROR {yaml_path}: {exc}", file=sys.stderr)
                return 2
            except RenderFormatError as exc:
                print(
                    f"ERROR rendering {exc.fmt} for {yaml_path}: {exc.detail}",
                    file=sys.stderr,
                )
                return 2
            _report_written(results)
    else:
        regenerate_all(formats=formats)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Render Marp markdown into Marp-CLI-supported output formats.

The module exposes two render helpers today:

* :func:`render_html` — produces a standalone HTML slide deck
  (always supported by Marp CLI).
* :func:`render_pptx` — produces a PowerPoint (``.pptx``) file via the
  ``--pptx`` flag, which requires a Marp CLI build that supports it
  (Marp Core v3+). Older CLIs reject the flag with an
  ``unrecognised/unknown option`` diagnostic.
* :func:`render_pdf` — produces a PDF file via the ``--pdf`` flag, which
  requires Marp CLI with a compatible browser available.

Both helpers share :func:`_render_with_format`, which centralises the
``mktemp`` + ``subprocess.run`` dance, the safety guard
(:func:`_validate_markdown`), and the RenderError mapping so PPTX and
HTML behave identically when the CLI is missing or the markdown is unsafe.
"""

import logging
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Callable

logger = logging.getLogger(__name__)

DEFAULT_RENDER_TIMEOUT_SECONDS = 30
DEFAULT_HEALTHCHECK_TIMEOUT_SECONDS = 5
MAX_MARKDOWN_BYTES = 2 * 1024 * 1024
MIN_MARP_NODE_MAJOR = 18

UNSAFE_MARKDOWN_PATTERNS = (
    re.compile(r"<\s*/?\s*script\b", re.IGNORECASE),
    re.compile(r"<\s*/?\s*(?:iframe|object|embed)\b", re.IGNORECASE),
    re.compile(r"\s+on[a-z]+\s*=", re.IGNORECASE),
    re.compile(r"javascript\s*:", re.IGNORECASE),
)


class RenderError(RuntimeError):
    """Raised when Marp CLI rendering fails."""


def _validate_markdown(marp_markdown: str) -> None:
    """Reject empty or unsafe markdown before invoking Marp."""
    if not isinstance(marp_markdown, str):
        raise TypeError("marp_markdown must be a string")

    if not marp_markdown.strip():
        raise ValueError("Marp markdown must not be empty")

    if len(marp_markdown.encode("utf-8")) > MAX_MARKDOWN_BYTES:
        raise ValueError("Marp markdown is too large to render safely")

    for pattern in UNSAFE_MARKDOWN_PATTERNS:
        if pattern.search(marp_markdown):
            raise ValueError("Marp markdown contains unsafe HTML or JavaScript")


def _node_major_from_path(node_path: Path) -> int | None:
    """Read a Node.js major version from a versioned path such as v24.18.1."""
    for part in reversed(node_path.parts):
        match = re.fullmatch(r"v?(\d+)(?:\.\d+){1,2}", part)
        if match:
            return int(match.group(1))
    return None


def _find_compatible_node_dir(marp_command: str) -> str | None:
    """Find a Node.js 18+ bin directory when Marp lives in a versioned install."""
    candidates: list[Path] = []
    marp_path = shutil.which(marp_command)
    if marp_path:
        candidates.append(Path(marp_path).parent / "node")
    nvm_bin = os.environ.get("NVM_BIN")
    if nvm_bin:
        candidates.append(Path(nvm_bin) / "node")
    nvm_versions = Path.home() / ".nvm" / "versions" / "node"
    if nvm_versions.is_dir():
        versioned_nodes = sorted(
            nvm_versions.glob("v*/bin/node"),
            key=lambda path: _node_major_from_path(path) or 0,
            reverse=True,
        )
        candidates.extend(versioned_nodes)

    seen: set[str] = set()
    for candidate in candidates:
        key = str(candidate)
        if key in seen:
            continue
        seen.add(key)
        if not candidate.is_file() or not os.access(candidate, os.X_OK):
            continue
        major = _node_major_from_path(candidate)
        if major is not None and major >= MIN_MARP_NODE_MAJOR:
            return str(candidate.parent)
    return None


def _marp_subprocess_env(marp_command: str) -> dict[str, str] | None:
    """Prepend a compatible Node.js bin directory when the default is too old."""
    node_dir = _find_compatible_node_dir(marp_command)
    if node_dir is None:
        return None
    env = os.environ.copy()
    current_path = env.get("PATH", "")
    env["PATH"] = f"{node_dir}{os.pathsep}{current_path}" if current_path else node_dir
    return env


def verify_marp_cli(
    *,
    marp_command: str = "marp",
    timeout: int = DEFAULT_HEALTHCHECK_TIMEOUT_SECONDS,
) -> bool:
    """Return whether the Marp CLI is installed and executable."""
    run_kwargs = {
        "capture_output": True,
        "text": True,
        "stdin": subprocess.DEVNULL,
        "timeout": timeout,
    }
    env = _marp_subprocess_env(marp_command)
    if env is not None:
        run_kwargs["env"] = env
    try:
        result = subprocess.run([marp_command, "--version"], **run_kwargs)
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired) as exc:
        logger.warning("Marp CLI health check failed: %s", exc)
        return False

    return result.returncode == 0


def _looks_like_unknown_flag(stderr_text: str) -> bool:
    """Return whether a Marp CLI error suggests an unrecognised CLI flag.

    Older Marp CLI builds error with phrases like ``unknown option`` or
    ``unrecognized argument`` when ``--html`` / ``--pptx`` is supplied
    but unsupported. We use the heuristic only to upgrade the error
    message so users get an actionable hint instead of a raw stderr dump.
    """
    lowered = stderr_text.lower()
    return (
        "unknown option" in lowered
        or "unrecognized" in lowered
        or "unsupported" in lowered and "option" in lowered
    )


def _render_with_format(
    marp_markdown: str,
    *,
    output_path: str | os.PathLike[str] | None,
    flag: str,
    suffix: str,
    timeout: int,
    marp_command: str,
    on_unknown_flag: Callable[[str], RenderError],
) -> str:
    """Render ``marp_markdown`` to ``output_path`` via ``marp <markdown> <flag> -o``.

    ``flag`` is the Marp-CLI output format flag (e.g. ``--html`` or
    ``--pptx``); ``suffix`` is the file extension applied to the
    tempfile when ``output_path`` is ``None``. ``on_unknown_flag`` turns
    a stderr that looks like ``unknown option`` into the canonical
    error message for the calling format.
    """
    _validate_markdown(marp_markdown)

    if timeout <= 0:
        raise ValueError("timeout must be greater than zero")

    if output_path is None:
        output_fd, resolved_output_path = tempfile.mkstemp(suffix=suffix)
        os.close(output_fd)
    else:
        resolved_output_path = str(Path(output_path))
        Path(resolved_output_path).parent.mkdir(parents=True, exist_ok=True)

    input_fd, input_path = tempfile.mkstemp(suffix=".md")
    try:
        with os.fdopen(input_fd, "w", encoding="utf-8") as markdown_file:
            markdown_file.write(marp_markdown)

        cmd = [
            marp_command,
            input_path,
            flag,
            "--no-config-file",
            "-o",
            resolved_output_path,
        ]

        run_kwargs = {
            "capture_output": True,
            "text": True,
            "stdin": subprocess.DEVNULL,
            "timeout": timeout,
        }
        env = _marp_subprocess_env(marp_command)
        if env is not None:
            run_kwargs["env"] = env
        result = subprocess.run(cmd, **run_kwargs)
    except subprocess.TimeoutExpired as exc:
        raise RenderError(f"Marp CLI timed out after {timeout} seconds") from exc
    except OSError as exc:
        raise RenderError(f"Marp CLI could not be executed: {exc}") from exc
    finally:
        try:
            os.unlink(input_path)
        except FileNotFoundError:
            pass

    if result.returncode != 0:
        error_output = (result.stderr or result.stdout or "unknown error").strip()
        if _looks_like_unknown_flag(error_output):
            raise on_unknown_flag(error_output)
        raise RenderError(f"Marp CLI failed: {error_output}")

    if not Path(resolved_output_path).exists():
        raise RenderError(
            f"Marp CLI completed without creating a {suffix.lstrip('.')} file"
        )

    return resolved_output_path


def render_html(
    marp_markdown: str,
    output_path: str | os.PathLike[str] | None = None,
    *,
    timeout: int = DEFAULT_RENDER_TIMEOUT_SECONDS,
    marp_command: str = "marp",
) -> str:
    """Render Marp markdown to a standalone HTML file and return its path."""
    return _render_with_format(
        marp_markdown,
        output_path=output_path,
        flag="--html",
        suffix=".html",
        timeout=timeout,
        marp_command=marp_command,
        on_unknown_flag=lambda stderr: RenderError(
            f"Marp CLI does not appear to support --html: {stderr}"
        ),
    )


def render_pptx(
    marp_markdown: str,
    output_path: str | os.PathLike[str] | None = None,
    *,
    timeout: int = DEFAULT_RENDER_TIMEOUT_SECONDS,
    marp_command: str = "marp",
) -> str:
    """Render Marp markdown to a PowerPoint (``.pptx``) file and return its path.

    Requires a Marp CLI build that supports the ``--pptx`` flag (Marp
    Core v3+). Older builds exit with an ``unknown option``-style error
    which :func:`_render_with_format` upgrades into an actionable
    message that names the flag and points the operator at a newer CLI.
    All other markdown-safety rules are identical to :func:`render_html`.
    """
    return _render_with_format(
        marp_markdown,
        output_path=output_path,
        flag="--pptx",
        suffix=".pptx",
        timeout=timeout,
        marp_command=marp_command,
        on_unknown_flag=lambda stderr: RenderError(
            "Marp CLI does not support --pptx; install Marp Core v3+ "
            f"to enable PowerPoint export. Original error: {stderr}"
        ),
    )


def render_pdf(
    marp_markdown: str,
    output_path: str | os.PathLike[str] | None = None,
    *,
    timeout: int = DEFAULT_RENDER_TIMEOUT_SECONDS,
    marp_command: str = "marp",
) -> str:
    """Render Marp markdown to a PDF file and return its path.

    PDF export requires a Marp CLI install with a compatible Chromium
    browser available; when that is missing, Marp exits non-zero and the
    error is surfaced as a :class:`RenderError`.
    """
    return _render_with_format(
        marp_markdown,
        output_path=output_path,
        flag="--pdf",
        suffix=".pdf",
        timeout=timeout,
        marp_command=marp_command,
        on_unknown_flag=lambda stderr: RenderError(
            f"Marp CLI does not appear to support --pdf: {stderr}"
        ),
    )

"""Shared contracts for the Band-Deck agent skill layer."""

from dataclasses import asdict, dataclass, field
import re
from typing import Any


DETERMINISTIC = "deterministic"
DETERMINISTIC_FALLBACK = "deterministic-fallback"
AI_ASSIST = "ai-assist"
PROMPT_VERSION = "v1"
ALLOWED_SIDE_EFFECTS = ("none", "approval-required")
SKILL_NAME_RE = re.compile(r"^[a-z][a-z0-9-]*$")


@dataclass(frozen=True)
class SkillManifest:
    """Declarative contract for one agent skill."""

    name: str
    version: int
    goal: str
    inputs: dict[str, str]
    outputs: dict[str, str]
    tools: list[str]
    ai_role: str
    ai_allowed: bool
    checks: list[str]
    fallback: str
    stop_if: list[str]
    side_effects: str = "none"

    def validate(self) -> None:
        """Raise ``ValueError`` when the manifest is incomplete or malformed."""
        if not SKILL_NAME_RE.fullmatch(self.name):
            raise ValueError(f"Invalid skill name: {self.name!r}")
        if not isinstance(self.version, int) or self.version < 1:
            raise ValueError(f"{self.name}: version must be a positive integer")
        if not str(self.goal).strip():
            raise ValueError(f"{self.name}: goal is required")
        if not isinstance(self.inputs, dict) or not self.inputs:
            raise ValueError(f"{self.name}: inputs must be a non-empty mapping")
        if not isinstance(self.outputs, dict) or not self.outputs:
            raise ValueError(f"{self.name}: outputs must be a non-empty mapping")
        if not isinstance(self.tools, list) or not self.tools:
            raise ValueError(f"{self.name}: tools must be a non-empty list")
        if not isinstance(self.ai_role, str):
            raise ValueError(f"{self.name}: ai_role must be text")
        if not isinstance(self.ai_allowed, bool):
            raise ValueError(f"{self.name}: ai_allowed must be a boolean")
        if not isinstance(self.checks, list) or not self.checks:
            raise ValueError(f"{self.name}: checks must be a non-empty list")
        if not str(self.fallback).strip():
            raise ValueError(f"{self.name}: fallback is required")
        if not isinstance(self.stop_if, list):
            raise ValueError(f"{self.name}: stop_if must be a list")
        if self.side_effects not in ALLOWED_SIDE_EFFECTS:
            raise ValueError(
                f"{self.name}: side_effects must be one of {ALLOWED_SIDE_EFFECTS}"
            )

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable dictionary for the manifest."""
        return asdict(self)


@dataclass
class SkillResult:
    """Typed result returned by one skill execution."""

    skill: str
    ok: bool
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    source: str = DETERMINISTIC
    fallback_reason: str | None = None
    checks: list[dict[str, Any]] = field(default_factory=list)
    model: str | None = None
    prompt_version: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable dictionary for the result."""
        return asdict(self)


@dataclass
class PlanStep:
    """One ordered step in a deterministic agent plan."""

    step_id: int
    skill: str
    goal: str
    mode: str = "deterministic"
    source: str = DETERMINISTIC
    reason: str = ""
    requires_approval: bool = False
    status: str = "planned"
    inputs: dict[str, Any] = field(default_factory=dict)
    result: dict[str, Any] | None = None
    model: str | None = None
    prompt_version: str | None = None
    duration_ms: float | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable dictionary for the step."""
        return asdict(self)


def check(name: str, passed: bool, detail: str = "") -> dict[str, Any]:
    """Build one check result entry."""
    entry: dict[str, Any] = {"name": name, "passed": bool(passed)}
    if detail:
        entry["detail"] = detail
    return entry

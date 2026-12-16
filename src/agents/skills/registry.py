"""Skill registry for the Band-Deck agent layer."""

from src.agents.contracts import SkillManifest


class SkillNotFoundError(LookupError):
    """Raised when a skill name is not registered."""


class SkillRegistry:
    """In-memory registry of validated skill manifests."""

    def __init__(self) -> None:
        self._manifests: dict[str, SkillManifest] = {}

    def register(self, manifest: SkillManifest) -> SkillManifest:
        """Validate and add one manifest. Reject duplicate names."""
        if not isinstance(manifest, SkillManifest):
            raise TypeError("register() expects a SkillManifest")
        manifest.validate()
        if manifest.name in self._manifests:
            raise ValueError(f"Skill already registered: {manifest.name}")
        self._manifests[manifest.name] = manifest
        return manifest

    def get(self, name: str) -> SkillManifest:
        """Return one manifest or raise :class:`SkillNotFoundError`."""
        try:
            return self._manifests[name]
        except KeyError as exc:
            raise SkillNotFoundError(f"Unknown skill: {name}") from exc

    def names(self) -> list[str]:
        """Return registered skill names in registration order."""
        return list(self._manifests)

    def all(self) -> list[SkillManifest]:
        """Return all registered manifests in registration order."""
        return list(self._manifests.values())

    def describe(self) -> list[dict]:
        """Return JSON-serializable descriptions for every skill."""
        return [manifest.to_dict() for manifest in self.all()]

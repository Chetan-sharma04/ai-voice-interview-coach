"""Security utilities: key masking, path confinement, and validation."""

from __future__ import annotations

from pathlib import Path


def mask_api_key(api_key: str | None) -> str | None:
    """Return a masked preview of an OpenAI API key; never expose full key."""
    if not api_key:
        return None
    stripped = api_key.strip()
    if len(stripped) <= 8:
        return "****"
    return f"{stripped[:5]}...{stripped[-4:]}"


def safe_resolve_within(base_dir: Path, filename: str) -> Path:
    """Resolve a user-provided filename strictly inside base_dir (prevents path traversal)."""
    cleaned_name = Path(filename).name
    if not cleaned_name or cleaned_name in {".", ".."}:
        raise ValueError("Invalid filename")
    base_resolved = base_dir.resolve()
    target = (base_resolved / cleaned_name).resolve()
    if base_resolved not in target.parents:
        raise ValueError("Path escapes target directory")
    return target

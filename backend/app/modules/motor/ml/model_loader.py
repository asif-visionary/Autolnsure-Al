"""Trusted, cached model artifact loader with path-traversal and SHA-256 integrity checks."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from app.core.logging import get_logger

logger = get_logger(__name__)

_BUNDLE_CACHE: dict[str, tuple[str, dict[str, Any]]] = {}


def resolve_models_dir(configured_dir: str) -> Path:
    p = Path(configured_dir)
    if not p.is_absolute():
        p = Path(__file__).resolve().parents[4] / p
    return p.resolve()


def resolve_trusted_artifact_path(models_dir: Path, artifact_reference: str) -> Path | None:
    base = models_dir.resolve()
    if not artifact_reference or "/" in artifact_reference or "\\" in artifact_reference:
        # Must be a flat filename inside ml_models_dir (prevents path traversal)
        if not artifact_reference:
            return None
        candidate = (base / artifact_reference).resolve()
    else:
        candidate = (base / artifact_reference).resolve()
    if candidate.parent != base or not candidate.is_file():
        logger.warning("motor_ml_untrusted_or_missing_artifact", ref=artifact_reference)
        return None
    return candidate


def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_trusted_bundle(
    *,
    models_dir: Path,
    artifact_reference: str,
    expected_checksum: str | None = None,
) -> dict[str, Any]:
    path = resolve_trusted_artifact_path(models_dir, artifact_reference)
    if path is None:
        raise FileNotFoundError(f"Trusted model artifact '{artifact_reference}' not found.")

    actual_checksum = compute_sha256(path)
    if expected_checksum and actual_checksum != expected_checksum:
        raise ValueError("Model artifact SHA-256 checksum mismatch.")

    cache_key = str(path)
    cached = _BUNDLE_CACHE.get(cache_key)
    if cached is not None and cached[0] == actual_checksum:
        return cached[1]

    import joblib

    bundle: dict[str, Any] = joblib.load(path)
    _BUNDLE_CACHE[cache_key] = (actual_checksum, bundle)
    return bundle

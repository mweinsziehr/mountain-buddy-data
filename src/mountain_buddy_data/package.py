"""Describes a finished data set in a manifest, the app's entry point."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .config import RegionConfig

MANIFEST = "manifest.json"
SCHEMA_VERSION = 1


def write_manifest(
    directory: Path, config: RegionConfig, dataset: str, sources: list[dict], details: dict
) -> Path:
    now = datetime.now(UTC)
    version = now.strftime("%Y%m%dT%H%M%SZ")
    files = sorted(path for path in directory.iterdir() if path.name != MANIFEST)
    manifest = {
        "schema": SCHEMA_VERSION,
        "region": config.region,
        "dataset": dataset,
        "version": version,
        "created": now.isoformat(timespec="seconds"),
        "bbox": config.bbox,
        "files": [_describe(path, version) for path in files],
        "sources": sources,
        "details": details,
    }
    target = directory / MANIFEST
    target.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def _describe(path: Path, version: str) -> dict[str, Any]:
    with path.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    return {
        "name": path.name,
        "path": f"{version}/{path.name}",  # relative to the manifest
        "bytes": path.stat().st_size,
        "sha256": digest,
    }

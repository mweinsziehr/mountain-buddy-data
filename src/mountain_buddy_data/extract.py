"""Cuts the region out of a larger OpenStreetMap extract."""

import subprocess
from datetime import datetime
from pathlib import Path

import osmium

from .config import BoundingBox


def cut_region(source: Path, bbox: BoundingBox, target: Path) -> None:
    """Keeps whole ways, and whole areas and routes, that touch the region."""
    subprocess.run(
        [
            "osmium",
            "extract",
            "--bbox=" + ",".join(map(str, bbox)),
            "--strategy=smart",
            "--option=types=multipolygon,route",
            "--overwrite",
            f"--output={target}",
            str(source),
        ],
        check=True,
    )


def data_timestamp(pbf: Path) -> str | None:
    """When the extract was taken from OpenStreetMap, if the file says so."""
    with osmium.io.Reader(str(pbf)) as reader:
        value = reader.header().get("osmosis_replication_timestamp")
    return datetime.fromisoformat(value).isoformat() if value else None

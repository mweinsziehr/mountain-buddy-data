"""Builds the vector map file."""

import subprocess
from pathlib import Path

from .config import BoundingBox
from .sources import OPENSTREETMAP

MIN_ZOOM = 8
MAX_ZOOM = 14


def build_vector_tiles(layers: dict[str, Path], bbox: BoundingBox, target: Path) -> None:
    layer_options = [
        f"--named-layer={name}:{path}" for name, path in layers.items() if path.stat().st_size
    ]
    subprocess.run(
        [
            "tippecanoe",
            f"--output={target}",
            "--force",
            "--quiet",
            "--name=Mountain Buddy",
            f"--attribution={OPENSTREETMAP['attribution']}",
            f"--minimum-zoom={MIN_ZOOM}",
            f"--maximum-zoom={MAX_ZOOM}",
            "--drop-densest-as-needed",
            "--drop-rate=1",
            "--clip-bounding-box=" + ",".join(map(str, bbox)),
            *layer_options,
        ],
        check=True,
    )

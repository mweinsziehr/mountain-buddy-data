"""Builds the routing data that Valhalla Mobile reads on the phone."""

import json
import subprocess
import sys
import tarfile
from pathlib import Path

import osmium
from valhalla import Actor, get_config

from .config import SmokeRoute
from .skitours import is_skitour_way, read_skitour_relations, skitour_way_ids

# SAC scale T6. Valhalla otherwise avoids everything above T1.
HARDEST_SAC_SCALE = 6


def write_routable_extract(source: Path, target: Path) -> int:
    """Copies the extract and makes ski tour lines away from paths routable.

    Valhalla ignores ways without a `highway` tag. Returns how many ways were changed.
    """
    tour_way_ids = skitour_way_ids(read_skitour_relations(source))
    changed = 0
    with osmium.SimpleWriter(str(target), overwrite=True) as writer:
        for item in osmium.FileProcessor(str(source)):
            if item.is_way() and _is_off_path_tour(item, tour_way_ids):
                tags = {**dict(item.tags), "highway": "path", "foot": "yes"}
                writer.add_way(item.replace(tags=tags))
                changed += 1
            else:
                writer.add(item)
    return changed


def _is_off_path_tour(way: osmium.osm.Way, tour_way_ids: set[int]) -> bool:
    if "highway" in way.tags or way.tags.get("area") == "yes":
        return False
    return way.id in tour_way_ids or is_skitour_way(way.tags)


def build_routing_tiles(extract: Path, work_directory: Path, target: Path) -> None:
    tile_directory = work_directory / "valhalla_tiles"
    tile_directory.mkdir(parents=True, exist_ok=True)
    config_path = work_directory / "valhalla.json"
    config = get_config(tile_extract="", tile_dir=str(tile_directory))
    config_path.write_text(json.dumps(config), encoding="utf-8")
    _valhalla("valhalla_build_tiles", "-c", str(config_path), str(extract))

    config["mjolnir"]["tile_extract"] = str(target)
    config_path.write_text(json.dumps(config), encoding="utf-8")
    subprocess.run(
        [
            sys.executable,
            "-m",
            "valhalla.valhalla_build_extract",
            "-c",
            str(config_path),
            "--overwrite",
        ],
        check=True,
    )


def _valhalla(*arguments: str) -> None:
    subprocess.run([sys.executable, "-m", "valhalla", *arguments], check=True)


def walking_distance_km(tiles: Path, route: SmokeRoute) -> float:
    """Plans a route on the finished file, as the app will do."""
    with tarfile.open(tiles) as archive:
        if not any(name.endswith(".gph") for name in archive.getnames()):
            raise ValueError(f"{tiles} holds no routing tiles")
    config = get_config(tile_extract=str(tiles), tile_dir="")
    request = {
        "locations": [{"lon": lon, "lat": lat} for lon, lat in (route.start, route.end)],
        "costing": "pedestrian",
        "costing_options": {"pedestrian": {"max_hiking_difficulty": HARDEST_SAC_SCALE}},
    }
    return Actor(config).route(request)["trip"]["summary"]["length"]

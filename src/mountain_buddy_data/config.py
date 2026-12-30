"""Loads the settings of one region."""

import tomllib
from dataclasses import dataclass
from pathlib import Path

BoundingBox = tuple[float, float, float, float]  # west, south, east, north
LonLat = tuple[float, float]


@dataclass(frozen=True)
class SmokeRoute:
    start: LonLat
    end: LonLat
    max_km: float


@dataclass(frozen=True)
class TerrainConfig:
    resolution_m: int
    dgm1_tile_url: str
    copernicus_tile_url: str


@dataclass(frozen=True)
class RegionConfig:
    region: str
    bbox: BoundingBox
    osm_extract_url: str
    minimum_features: dict[str, int]
    smoke_route: SmokeRoute
    terrain: TerrainConfig


def load_config(path: Path) -> RegionConfig:
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    route = raw["smoke_route"]
    return RegionConfig(
        region=raw["region"],
        bbox=tuple(raw["bbox"]),
        osm_extract_url=raw["osm"]["extract_url"],
        minimum_features=raw["minimum_features"],
        smoke_route=SmokeRoute(tuple(route["start"]), tuple(route["end"]), route["max_km"]),
        terrain=TerrainConfig(**raw["terrain"]),
    )

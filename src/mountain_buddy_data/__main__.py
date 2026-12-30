"""Command line: `python -m mountain_buddy_data {map,terrain,publish}`."""

import argparse
import os
import shutil
from pathlib import Path

from .config import RegionConfig, load_config
from .download import require_download
from .extract import cut_region, data_timestamp
from .features import write_layers
from .package import write_manifest
from .publish import client_from_environment, publish
from .raster_tiles import write_slope_classes, write_terrain_data
from .routing import build_routing_tiles, walking_distance_km, write_routable_extract
from .sources import BAVARIA_DGM1, COPERNICUS_GLO30, OPENSTREETMAP
from .terrain import build_terrain, write_elevation_tiles
from .tiles import build_vector_tiles


def build_map(config: RegionConfig, work: Path, output: Path) -> None:
    source = work / "source.osm.pbf"
    if not source.exists():
        require_download(config.osm_extract_url, source)
    region = work / "region.osm.pbf"
    cut_region(source, config.bbox, region)

    layers = write_layers(region, config.bbox, work)
    check_feature_counts(layers.counts, config.minimum_features)
    build_vector_tiles(layers.paths, config.bbox, output / "map.pmtiles")
    shutil.copy(work / "skitours.geojson", output)

    routable = work / "routable.osm.pbf"
    added_ways = write_routable_extract(region, routable)
    routing_tiles = output / "routing.tar"
    build_routing_tiles(routable, work, routing_tiles)
    distance = walking_distance_km(routing_tiles, config.smoke_route)
    if not 0 < distance <= config.smoke_route.max_km:
        raise ValueError(f"The test route is {distance} km long, which is not plausible")

    details = {
        "features": dict(layers.counts),
        "off_path_tour_ways": added_ways,
        "test_route_km": distance,
    }
    source_info = {**OPENSTREETMAP, "data_timestamp": data_timestamp(source)}
    write_manifest(output, config, "map", [source_info], details)


def build_terrain_files(config: RegionConfig, work: Path, output: Path) -> None:
    terrain = build_terrain(config.bbox, config.terrain, work)
    sources = [BAVARIA_DGM1, COPERNICUS_GLO30] if terrain.dgm1_share else [COPERNICUS_GLO30]
    attribution = " | ".join(source["attribution"] for source in sources)
    write_terrain_data(terrain, config.bbox, attribution, output / "terrain-data.pmtiles")
    write_slope_classes(terrain, config.bbox, attribution, output / "slope-classes.pmtiles")
    write_elevation_tiles(terrain, config.bbox, output)
    details = {
        "resolution_m": terrain.grid.resolution,
        "dgm1_share": round(terrain.dgm1_share, 3),
    }
    write_manifest(output, config, "terrain", sources, details)


def check_feature_counts(counts: dict[str, int], minimum: dict[str, int]) -> None:
    missing = [
        f"{layer}: {counts[layer]} of at least {expected}"
        for layer, expected in minimum.items()
        if counts[layer] < expected
    ]
    if missing:
        raise ValueError("Too few features, nothing is published. " + "; ".join(missing))


def main() -> None:
    parser = argparse.ArgumentParser(prog="mountain_buddy_data", description=__doc__)
    parser.add_argument("command", choices=["map", "terrain", "publish"])
    parser.add_argument("--config", type=Path, default=Path("config/pilot.toml"))
    parser.add_argument("--build", type=Path, default=Path("build"))
    parser.add_argument("--dataset", choices=["map", "terrain"], help="what to publish")
    arguments = parser.parse_args()

    if arguments.command == "publish":
        if not arguments.dataset:
            parser.error("publish needs --dataset")
        directory = arguments.build / arguments.dataset / "output"
        print("Published", publish(directory, client_from_environment(), os.environ["R2_BUCKET"]))
        return

    config = load_config(arguments.config)
    work = arguments.build / arguments.command / "work"
    output = arguments.build / arguments.command / "output"
    work.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(output, ignore_errors=True)
    output.mkdir(parents=True)
    build = {"map": build_map, "terrain": build_terrain_files}[arguments.command]
    build(config, work, output)


if __name__ == "__main__":
    main()

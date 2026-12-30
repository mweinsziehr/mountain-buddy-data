"""Writes slope and aspect as map tiles.

`terrain-data` holds the numbers for the app's own calculations:
    red = slope in degrees, green = aspect in steps of 2 degrees, alpha 0 = unknown.
`slope-classes` is a picture that the map can show as it is.
"""

import io
import math
from collections.abc import Callable
from pathlib import Path

import numpy as np
from PIL import Image
from pmtiles.tile import Compression, TileType, zxy_to_tileid
from pmtiles.writer import write as open_pmtiles
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.warp import reproject

from .config import BoundingBox
from .terrain import GRID_CRS, Terrain

TILE_SIZE = 256
MERCATOR_LIMIT = 20037508.342789244
DATA_ZOOMS = range(14, 15)  # about 6 m per pixel, so no 10 m cell is lost
PICTURE_ZOOMS = range(9, 15)
ASPECT_STEP = 2
SLOPE_CLASSES = (  # lower limit in degrees, colour
    (30, (246, 221, 78)),
    (35, (240, 143, 50)),
    (40, (209, 56, 63)),
    (45, (128, 70, 150)),
)

Painter = Callable[[np.ndarray, np.ndarray], np.ndarray]


def write_terrain_data(terrain: Terrain, bbox: BoundingBox, attribution: str, target: Path) -> None:
    metadata = {
        "name": "Mountain Buddy terrain data",
        "attribution": attribution,
        "encoding": {"red": "slope_degrees", "green": f"aspect_degrees/{ASPECT_STEP}"},
    }
    _write(terrain, bbox, DATA_ZOOMS, _paint_data, metadata, target)


def write_slope_classes(
    terrain: Terrain, bbox: BoundingBox, attribution: str, target: Path
) -> None:
    metadata = {"name": "Mountain Buddy slope classes", "attribution": attribution}
    _write(terrain, bbox, PICTURE_ZOOMS, _paint_classes, metadata, target)


def _paint_data(slope: np.ndarray, aspect: np.ndarray) -> np.ndarray:
    known = ~np.isnan(slope)
    pixels = np.zeros((*slope.shape, 4), dtype="uint8")
    pixels[known, 0] = np.round(slope[known])
    pixels[known, 1] = np.round(aspect[known] / ASPECT_STEP) % (360 // ASPECT_STEP)
    pixels[known, 3] = 255
    return pixels


def _paint_classes(slope: np.ndarray, _aspect: np.ndarray) -> np.ndarray:
    pixels = np.zeros((*slope.shape, 4), dtype="uint8")
    for lower_limit, colour in SLOPE_CLASSES:
        pixels[slope >= lower_limit] = (*colour, 255)
    return pixels


def _write(
    terrain: Terrain,
    bbox: BoundingBox,
    zooms: range,
    paint: Painter,
    metadata: dict,
    target: Path,
) -> None:
    west, south, east, north = bbox
    header = {
        "tile_type": TileType.PNG,
        "tile_compression": Compression.NONE,
        "min_lon_e7": round(west * 1e7),
        "min_lat_e7": round(south * 1e7),
        "max_lon_e7": round(east * 1e7),
        "max_lat_e7": round(north * 1e7),
        "center_zoom": zooms[0],
        "center_lon_e7": round((west + east) / 2 * 1e7),
        "center_lat_e7": round((south + north) / 2 * 1e7),
    }
    with open_pmtiles(str(target)) as writer:
        for zoom in zooms:
            images = _paint_zoom_level(terrain, bbox, zoom, paint)
            for tile_id, pixels in sorted(images.items(), key=lambda image: image[0]):
                writer.write_tile(tile_id, _png(pixels))
        writer.finalize(header, metadata)


def _paint_zoom_level(
    terrain: Terrain, bbox: BoundingBox, zoom: int, paint: Painter
) -> dict[int, np.ndarray]:
    """Paints one large picture and cuts it into tiles, by tile id."""
    tiles = tiles_covering(bbox, zoom)
    (left, top), (right, bottom) = tiles[0], tiles[-1]
    picture = paint(
        *(
            _sample(values, terrain, zoom, (left, top), (right, bottom))
            for values in (terrain.slope, terrain.aspect)
        )
    )
    images = {}
    for x, y in tiles:
        rows = slice((y - top) * TILE_SIZE, (y - top + 1) * TILE_SIZE)
        columns = slice((x - left) * TILE_SIZE, (x - left + 1) * TILE_SIZE)
        images[zxy_to_tileid(zoom, x, y)] = picture[rows, columns]
    return images


def tiles_covering(bbox: BoundingBox, zoom: int) -> list[tuple[int, int]]:
    west, south, east, north = bbox
    left, top = _tile_at(west, north, zoom)
    right, bottom = _tile_at(east, south, zoom)
    return [(x, y) for x in range(left, right + 1) for y in range(top, bottom + 1)]


def _tile_at(longitude: float, latitude: float, zoom: int) -> tuple[int, int]:
    count = 2**zoom
    mercator = math.asinh(math.tan(math.radians(latitude)))
    return (
        int((longitude + 180) / 360 * count),
        int((1 - mercator / math.pi) / 2 * count),
    )


def _sample(
    values: np.ndarray,
    terrain: Terrain,
    zoom: int,
    first_tile: tuple[int, int],
    last_tile: tuple[int, int],
) -> np.ndarray:
    """Nearest cell: averaging would soften steep slopes and break aspect at north."""
    size = 2 * MERCATOR_LIMIT / 2**zoom
    columns = last_tile[0] - first_tile[0] + 1
    rows = last_tile[1] - first_tile[1] + 1
    left = first_tile[0] * size - MERCATOR_LIMIT
    top = MERCATOR_LIMIT - first_tile[1] * size
    pixel = size / TILE_SIZE
    sampled = np.full((rows * TILE_SIZE, columns * TILE_SIZE), np.nan, dtype="float32")
    reproject(
        values,
        sampled,
        src_transform=terrain.grid.transform,
        src_crs=GRID_CRS,
        src_nodata=np.nan,
        dst_transform=from_origin(left, top, pixel, pixel),
        dst_crs="EPSG:3857",
        dst_nodata=np.nan,
        resampling=Resampling.nearest,
    )
    return sampled


def _png(pixels: np.ndarray) -> bytes:
    buffer = io.BytesIO()
    Image.fromarray(pixels).save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()

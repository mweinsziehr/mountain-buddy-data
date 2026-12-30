"""Derives slope, aspect and elevation files from public elevation models.

Bavaria's 1 m model is used where it exists, Copernicus GLO-30 elsewhere. Slope is
computed per model and merged afterwards: the models differ by the height of the
trees, and a merged model would show a false cliff along the seam.
"""

import gzip
import math
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import Affine, from_origin
from rasterio.warp import reproject, transform_bounds

from .config import BoundingBox, TerrainConfig
from .download import download, require_download

GRID_CRS = "EPSG:25832"
KILOMETRE = 1000
DOWNLOAD_THREADS = 8
HGT_SIZE = 3601
HGT_VOID = -32768


@dataclass(frozen=True)
class Grid:
    transform: Affine
    shape: tuple[int, int]
    resolution: int


@dataclass(frozen=True)
class Terrain:
    """Metres and degrees on one grid. Unknown cells are NaN."""

    grid: Grid
    elevation: np.ndarray
    slope: np.ndarray
    aspect: np.ndarray
    dgm1_share: float


def grid_for(bbox: BoundingBox, resolution: int) -> Grid:
    west, south, east, north = transform_bounds("EPSG:4326", GRID_CRS, *bbox)
    west, south = (math.floor(value / KILOMETRE) * KILOMETRE for value in (west, south))
    east, north = (math.ceil(value / KILOMETRE) * KILOMETRE for value in (east, north))
    shape = ((north - south) // resolution, (east - west) // resolution)
    return Grid(from_origin(west, north, resolution, resolution), shape, resolution)


def build_terrain(bbox: BoundingBox, config: TerrainConfig, cache: Path) -> Terrain:
    grid = grid_for(bbox, config.resolution_m)
    fine = _load_dgm1(grid, config.dgm1_tile_url, cache)
    coarse = _load_copernicus(grid, bbox, config.copernicus_tile_url, cache)
    fine_slope, fine_aspect = slope_and_aspect(fine, grid.resolution)
    coarse_slope, coarse_aspect = slope_and_aspect(coarse, grid.resolution)
    use_fine = ~np.isnan(fine_slope)
    return Terrain(
        grid=grid,
        elevation=np.where(np.isnan(fine), coarse, fine),
        slope=np.where(use_fine, fine_slope, coarse_slope),
        aspect=np.where(use_fine, fine_aspect, coarse_aspect),
        dgm1_share=float(use_fine.mean()),
    )


def slope_and_aspect(elevation: np.ndarray, resolution: float) -> tuple[np.ndarray, np.ndarray]:
    """Horn's method. Aspect is the downhill direction, clockwise from north."""
    padded = np.pad(elevation, 1, constant_values=np.nan)
    north_west, north, north_east = padded[:-2, :-2], padded[:-2, 1:-1], padded[:-2, 2:]
    west, east = padded[1:-1, :-2], padded[1:-1, 2:]
    south_west, south, south_east = padded[2:, :-2], padded[2:, 1:-1], padded[2:, 2:]

    to_east = (north_east + 2 * east + south_east - north_west - 2 * west - south_west) / (
        8 * resolution
    )
    to_north = (north_west + 2 * north + north_east - south_west - 2 * south - south_east) / (
        8 * resolution
    )
    slope = np.degrees(np.arctan(np.hypot(to_east, to_north)))
    aspect = np.degrees(np.arctan2(-to_east, -to_north)) % 360
    return slope, aspect


def _load_dgm1(grid: Grid, url_template: str, cache: Path) -> np.ndarray:
    elevation = np.full(grid.shape, np.nan, dtype="float32")
    cells = KILOMETRE // grid.resolution
    west, north = grid.transform.c, grid.transform.f

    def load(tile: tuple[int, int]) -> None:
        row, column = tile
        easting_km = int(west) // KILOMETRE + column
        northing_km = int(north) // KILOMETRE - row - 1
        block = _dgm1_block(url_template, easting_km, northing_km, cells, cache)
        if block is not None:
            rows = slice(row * cells, (row + 1) * cells)
            columns = slice(column * cells, (column + 1) * cells)
            elevation[rows, columns] = block

    with ThreadPoolExecutor(DOWNLOAD_THREADS) as pool:
        list(pool.map(load, _kilometre_tiles(grid, cells)))
    return elevation


def _kilometre_tiles(grid: Grid, cells: int) -> Iterator[tuple[int, int]]:
    for row in range(grid.shape[0] // cells):
        for column in range(grid.shape[1] // cells):
            yield row, column


def _dgm1_block(
    url_template: str, easting_km: int, northing_km: int, cells: int, cache: Path
) -> np.ndarray | None:
    """One square kilometre, averaged to the grid. None outside Bavaria."""
    averaged = cache / f"dgm1_{easting_km}_{northing_km}_{cells}.npy"
    if averaged.exists():
        return np.load(averaged)
    raw = cache / f"dgm1_{easting_km}_{northing_km}.tif"
    if not download(url_template.format(easting_km=easting_km, northing_km=northing_km), raw):
        return None
    result = average_tile(raw, easting_km, northing_km, cells)
    raw.unlink()
    np.save(averaged, result)
    return result


def average_tile(path: Path, easting_km: int, northing_km: int, cells: int) -> np.ndarray:
    """Averages a 1 m tile. Tiles are cropped at the border of Bavaria, so cells
    that are not fully covered stay NaN."""
    square = np.full((KILOMETRE, KILOMETRE), np.nan, dtype="float32")
    with rasterio.open(path) as tile:
        row = (northing_km + 1) * KILOMETRE - round(tile.bounds.top)
        column = round(tile.bounds.left) - easting_km * KILOMETRE
        fits = (
            tile.res == (1, 1)
            and min(row, column) >= 0
            and max(row + tile.height, column + tile.width) <= KILOMETRE
        )
        if not fits:
            raise ValueError(f"{path.name} covers {tile.bounds}, not its square kilometre")
        heights = tile.read(1, masked=True).astype("float32").filled(np.nan)
    square[row : row + heights.shape[0], column : column + heights.shape[1]] = heights
    size = KILOMETRE // cells
    return square.reshape(cells, size, cells, size).mean(axis=(1, 3))


def _load_copernicus(grid: Grid, bbox: BoundingBox, url_template: str, cache: Path) -> np.ndarray:
    elevation = np.full(grid.shape, np.nan, dtype="float32")
    for latitude, longitude in degree_cells(bbox):
        name = f"Copernicus_DSM_COG_10_N{latitude:02d}_00_E{longitude:03d}_00_DEM"
        path = cache / f"{name}.tif"
        if not path.exists():
            require_download(url_template.format(name=name), path)
        with rasterio.open(path) as tile:
            reproject(
                rasterio.band(tile, 1),
                elevation,
                dst_transform=grid.transform,
                dst_crs=GRID_CRS,
                dst_nodata=np.nan,
                resampling=Resampling.cubic,
                init_dest_nodata=False,
            )
    return elevation


def degree_cells(bbox: BoundingBox) -> list[tuple[int, int]]:
    west, south, east, north = bbox
    return [
        (latitude, longitude)
        for latitude in range(math.floor(south), math.ceil(north))
        for longitude in range(math.floor(west), math.ceil(east))
    ]


def write_elevation_tiles(terrain: Terrain, bbox: BoundingBox, directory: Path) -> list[Path]:
    """Writes the .hgt files from which Valhalla computes elevation profiles."""
    return [
        _write_elevation_tile(terrain, latitude, longitude, directory)
        for latitude, longitude in degree_cells(bbox)
    ]


def _write_elevation_tile(terrain: Terrain, latitude: int, longitude: int, directory: Path) -> Path:
    step = 1 / (HGT_SIZE - 1)
    heights = np.full((HGT_SIZE, HGT_SIZE), np.nan, dtype="float32")
    reproject(
        terrain.elevation,
        heights,
        src_transform=terrain.grid.transform,
        src_crs=GRID_CRS,
        src_nodata=np.nan,
        dst_transform=from_origin(longitude - step / 2, latitude + 1 + step / 2, step, step),
        dst_crs="EPSG:4326",
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    values = np.where(np.isnan(heights), HGT_VOID, np.round(heights)).astype(">i2")
    target = directory / f"N{latitude:02d}E{longitude:03d}.hgt.gz"
    target.write_bytes(gzip.compress(values.tobytes(), mtime=0))
    return target

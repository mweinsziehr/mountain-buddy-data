import gzip

import numpy as np
import pytest
import rasterio
from pmtiles.reader import MmapSource, Reader
from rasterio.transform import from_origin

from mountain_buddy_data.raster_tiles import (
    _paint_classes,
    _paint_data,
    tiles_covering,
    write_terrain_data,
)
from mountain_buddy_data.terrain import (
    Terrain,
    average_tile,
    grid_for,
    slope_and_aspect,
    write_elevation_tiles,
)

BBOX = (11.98, 47.60, 12.01, 47.62)


@pytest.fixture
def flat_terrain() -> Terrain:
    grid = grid_for(BBOX, 10)
    height = np.full(grid.shape, 1234.0, dtype="float32")
    return Terrain(grid, height, height * 0 + 33, height * 0 + 90, dgm1_share=1)


@pytest.mark.parametrize(
    ("rise_east", "rise_north", "aspect"), [(0, 1, 180), (0, -1, 0), (1, 0, 270), (-1, 0, 90)]
)
def test_aspect_points_downhill(rise_east, rise_north, aspect):
    rows, columns = np.mgrid[0:5, 0:5]
    elevation = 10.0 * (columns * rise_east - rows * rise_north)

    slope, direction = slope_and_aspect(elevation, resolution=10)

    assert slope[2, 2] == pytest.approx(45)
    assert direction[2, 2] == pytest.approx(aspect)
    assert np.isnan(slope[0, 0])


def test_data_pixels_hold_slope_and_aspect():
    pixels = _paint_data(np.array([[35.4, np.nan]]), np.array([[359.6, np.nan]]))

    assert pixels.tolist() == [[[35, 0, 0, 255], [0, 0, 0, 0]]]


def test_slope_below_30_degrees_is_transparent():
    alpha = _paint_classes(np.array([[29.9, 30.0, np.nan]]), None)[..., 3]

    assert alpha.tolist() == [[0, 255, 0]]


def test_terrain_tiles_are_readable(flat_terrain, tmp_path):
    target = tmp_path / "terrain-data.pmtiles"

    write_terrain_data(flat_terrain, BBOX, "credit", target)

    with target.open("rb") as file:
        reader = Reader(MmapSource(file))
        assert reader.metadata()["attribution"] == "credit"
        assert all(reader.get(14, x, y) for x, y in tiles_covering(BBOX, 14))


def test_elevation_tiles_split_at_the_degree_line(flat_terrain, tmp_path):
    files = write_elevation_tiles(flat_terrain, BBOX, tmp_path)

    assert [file.name for file in files] == ["N47E011.hgt.gz", "N47E012.hgt.gz"]
    heights = np.frombuffer(gzip.decompress(files[0].read_bytes()), ">i2").reshape(3601, 3601)
    row = round((48 - 47.61) * 3600)
    assert heights[row, round(0.99 * 3600)] == 1234
    assert heights[0, 0] == -32768


def test_cropped_border_tile_lands_in_the_right_place(tmp_path):
    path = tmp_path / "tile.tif"
    options = {"driver": "GTiff", "count": 1, "dtype": "float32", "crs": "EPSG:25832"}
    transform = from_origin(710_000, 5_274_000, 1, 1)
    with rasterio.open(path, "w", width=1000, height=905, transform=transform, **options) as tile:
        tile.write(np.full((1, 905, 1000), 800.0, dtype="float32"))

    block = average_tile(path, 710, 5273, cells=100)

    assert (block[:90] == 800).all()
    assert np.isnan(block[90:]).all()

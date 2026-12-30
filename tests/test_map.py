import json

import osmium
import pytest
from conftest import BBOX, NODES, ROAD, TOUR_LINE

from mountain_buddy_data.__main__ import check_feature_counts
from mountain_buddy_data.config import SmokeRoute
from mountain_buddy_data.features import write_layers
from mountain_buddy_data.layers import line_layers, point_layer
from mountain_buddy_data.routing import (
    build_routing_tiles,
    walking_distance_km,
    write_routable_extract,
)
from mountain_buddy_data.tiles import build_vector_tiles


def test_layers_hold_each_feature_once(extract, tmp_path):
    counts = write_layers(extract, BBOX, tmp_path).counts

    present = {layer: count for layer, count in counts.items() if count}
    assert present == {"paths": 1, "huts": 1, "forest": 1, "summits": 1, "skitours": 1}


def test_tour_comes_from_the_relation_with_all_its_ways(extract, tmp_path):
    write_layers(extract, BBOX, tmp_path)

    [tour] = json.loads((tmp_path / "skitours.geojson").read_text())["features"]
    assert tour["properties"] == {"osm_id": "r1", "name": "Testspitz", "complete": True}
    assert [len(line) for line in tour["geometry"]["coordinates"]] == [2, 3]


def test_vector_tiles_are_written(extract, tmp_path):
    layers = write_layers(extract, BBOX, tmp_path)
    target = tmp_path / "map.pmtiles"

    build_vector_tiles(layers.paths, BBOX, target)

    assert target.read_bytes().startswith(b"PMTiles")


def test_only_the_pathless_tour_line_gets_a_highway_tag(extract, tmp_path):
    routable = tmp_path / "routable.osm.pbf"

    assert write_routable_extract(extract, routable) == 1

    highways = {
        way.id: way.tags.get("highway")
        for way in osmium.FileProcessor(str(routable), osmium.osm.WAY)
    }
    assert highways[ROAD] == "track"
    assert highways[TOUR_LINE] == "path"


def test_route_follows_the_tour_away_from_paths(extract, tmp_path):
    routable = tmp_path / "routable.osm.pbf"
    write_routable_extract(extract, routable)
    tiles = tmp_path / "routing.tar"

    build_routing_tiles(routable, tmp_path, tiles)

    distance = walking_distance_km(tiles, SmokeRoute(NODES[1], NODES[4], max_km=5))
    assert distance == pytest.approx(1.0, abs=0.1)


def test_build_stops_when_a_layer_is_too_small():
    with pytest.raises(ValueError, match="paths: 3 of at least 5"):
        check_feature_counts({"paths": 3, "huts": 9}, {"paths": 5, "huts": 1})


@pytest.mark.parametrize(
    ("tags", "expected"),
    [
        ({"amenity": "parking"}, "parking"),
        ({"amenity": "parking", "access": "private"}, None),
        ({"natural": "spring"}, "water"),
        ({"building": "yes"}, None),
    ],
)
def test_point_layer(tags, expected):
    assert point_layer(tags) == expected


def test_a_track_can_also_be_a_piste():
    assert line_layers({"highway": "track", "piste:type": "downhill"}) == ["paths", "pistes"]

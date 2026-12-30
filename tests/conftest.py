"""A tiny made-up map: a forest road, a pathless ski tour line, a hut and a forest."""

from pathlib import Path

import osmium
import pytest
from osmium.osm.mutable import Node, Relation, Way

BBOX = (11.80, 47.60, 11.90, 47.70)
ROAD, TOUR_LINE, HUT_OUTLINE, FOREST_OUTLINE = 1, 2, 3, 4
NODES = {
    1: (11.850, 47.650),
    2: (11.852, 47.652),
    3: (11.854, 47.655),
    4: (11.856, 47.658),
    11: (11.860, 47.660),
    12: (11.861, 47.660),
    13: (11.861, 47.661),
    21: (11.870, 47.660),
    22: (11.880, 47.660),
    23: (11.880, 47.670),
}


@pytest.fixture(scope="session")
def extract(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("osm") / "region.osm.pbf"
    with osmium.SimpleWriter(str(path)) as writer:
        for node_id, location in NODES.items():
            tags = {"natural": "peak", "name": "Testspitz"} if node_id == 4 else {}
            writer.add_node(Node(id=node_id, version=1, location=location, tags=tags))
        ways = {
            ROAD: ([1, 2], {"highway": "track"}),
            TOUR_LINE: ([2, 3, 4], {}),
            HUT_OUTLINE: ([11, 12, 13, 11], {"tourism": "alpine_hut", "building": "yes"}),
            FOREST_OUTLINE: ([21, 22, 23, 21], {"landuse": "forest"}),
        }
        for way_id, (nodes, tags) in ways.items():
            writer.add_way(Way(id=way_id, version=1, nodes=nodes, tags=tags))
        writer.add_relation(
            Relation(
                id=1,
                version=1,
                members=[("w", ROAD, ""), ("w", TOUR_LINE, "")],
                tags={
                    "type": "route",
                    "route": "piste",
                    "piste:type": "skitour",
                    "name": "Testspitz",
                },
            )
        )
        writer.add_relation(
            Relation(
                id=2,
                version=1,
                members=[("w", ROAD, "")],
                tags={"type": "route", "route": "hiking", "name": "Not a ski tour"},
            )
        )
    return path

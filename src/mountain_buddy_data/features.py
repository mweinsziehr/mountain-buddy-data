"""Turns the regional extract into one GeoJSON file per map layer."""

import json
from collections import Counter
from pathlib import Path
from typing import Any

import osmium
from osmium.geom import GeoJSONFactory

from .config import BoundingBox
from .layers import LAYERS, layer_properties, line_layers, point_layer, polygon_layer
from .skitours import SkitourRelation, read_skitour_relations, skitour_way_ids

Coordinates = list[list[float]]


class LayerWriter:
    """Writes line-delimited GeoJSON and counts the features per layer."""

    def __init__(self, directory: Path):
        self.paths = {layer: directory / f"{layer}.geojsonl" for layer in LAYERS}
        self.counts: Counter[str] = Counter({layer: 0 for layer in LAYERS})
        self._files = {}

    def __enter__(self) -> "LayerWriter":
        self._files = {
            layer: path.open("w", encoding="utf-8") for layer, path in self.paths.items()
        }
        return self

    def __exit__(self, *_: object) -> None:
        for file in self._files.values():
            file.close()

    def write(self, layer: str, geometry: dict[str, Any], properties: dict[str, Any]) -> None:
        feature = {"type": "Feature", "properties": properties, "geometry": geometry}
        self._files[layer].write(json.dumps(feature, ensure_ascii=False) + "\n")
        self.counts[layer] += 1


def write_layers(pbf: Path, bbox: BoundingBox, directory: Path) -> LayerWriter:
    """Writes all layers. Also saves the tours as `skitours.geojson` for the tour list."""
    relations = read_skitour_relations(pbf)
    tour_way_ids = skitour_way_ids(relations)
    tour_lines: dict[int, Coordinates] = {}
    geometry_factory = GeoJSONFactory()

    with LayerWriter(directory) as writer:
        for item in osmium.FileProcessor(str(pbf)).with_locations().with_areas():
            tags = item.tags
            if item.is_node():
                if len(tags) and (layer := point_layer(tags)):
                    position = [item.lon, item.lat]
                    if _contains(bbox, position):
                        _write_point(writer, layer, position, f"n{item.id}", tags)
            elif item.is_way():
                line = _coordinates(item)
                if len(line) < 2:
                    continue
                if item.id in tour_way_ids:
                    tour_lines[item.id] = line
                for layer in line_layers(tags):
                    properties = {"osm_id": f"w{item.id}", **layer_properties(layer, tags)}
                    writer.write(layer, {"type": "LineString", "coordinates": line}, properties)
            elif item.is_area():
                _write_area(writer, item, geometry_factory, bbox)

        tours = [_tour_feature(relation, tour_lines) for relation in relations]
        tours = [tour for tour in tours if tour and _touches(bbox, tour["geometry"])]
        for tour in tours:
            writer.write("skitours", tour["geometry"], tour["properties"])

    collection = {"type": "FeatureCollection", "features": tours}
    (directory / "skitours.geojson").write_text(
        json.dumps(collection, ensure_ascii=False), encoding="utf-8"
    )
    return writer


def _write_area(
    writer: LayerWriter, area: osmium.osm.Area, factory: GeoJSONFactory, bbox: BoundingBox
) -> None:
    tags = area.tags
    osm_id = f"{'w' if area.from_way() else 'r'}{area.orig_id()}"
    if layer := polygon_layer(tags):
        geometry = json.loads(factory.create_multipolygon(area))
        writer.write(layer, geometry, {"osm_id": osm_id, **layer_properties(layer, tags)})
    if layer := point_layer(tags):
        ring = next(iter(area.outer_rings()))
        corners = _coordinates_of(ring)
        center = [sum(axis) / len(corners) for axis in zip(*corners, strict=True)]
        if _contains(bbox, center):
            _write_point(writer, layer, center, osm_id, tags)


def _write_point(
    writer: LayerWriter, layer: str, position: list[float], osm_id: str, tags: osmium.osm.TagList
) -> None:
    properties = {"osm_id": osm_id, **layer_properties(layer, tags)}
    writer.write(layer, {"type": "Point", "coordinates": position}, properties)


def _tour_feature(
    relation: SkitourRelation, lines: dict[int, Coordinates]
) -> dict[str, Any] | None:
    found = [lines[way_id] for way_id in relation.way_ids if way_id in lines]
    if not found:
        return None
    properties = {
        "osm_id": f"r{relation.osm_id}",
        "name": relation.tags.get("name", ""),
        # False when a part of the tour lies outside the source extract.
        "complete": len(found) == len(relation.way_ids),
    }
    if difficulty := relation.tags.get("piste:difficulty"):
        properties["piste_difficulty"] = difficulty
    geometry = {"type": "MultiLineString", "coordinates": found}
    return {"type": "Feature", "properties": properties, "geometry": geometry}


def _coordinates(way: osmium.osm.Way) -> Coordinates:
    return _coordinates_of(way.nodes)


def _coordinates_of(nodes: osmium.osm.NodeRefList) -> Coordinates:
    return [[node.lon, node.lat] for node in nodes if node.location.valid()]


def _contains(bbox: BoundingBox, position: list[float]) -> bool:
    west, south, east, north = bbox
    return west <= position[0] <= east and south <= position[1] <= north


def _touches(bbox: BoundingBox, geometry: dict[str, Any]) -> bool:
    return any(_contains(bbox, point) for line in geometry["coordinates"] for point in line)

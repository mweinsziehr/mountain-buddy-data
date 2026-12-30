"""Finds ski tours in OpenStreetMap data.

Most tours are route relations. Their member ways often carry no piste tag, and
some lie off any path, so tags on the ways alone would miss them.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import osmium

SKITOUR = "skitour"
ROUTE_VALUES = {"piste", "ski"}


@dataclass(frozen=True)
class SkitourRelation:
    osm_id: int
    tags: dict[str, str]
    way_ids: tuple[int, ...]


def is_skitour_way(tags: Mapping[str, str]) -> bool:
    return SKITOUR in tags.get("piste:type", "").split(";")


def is_skitour_relation(tags: Mapping[str, str]) -> bool:
    return (
        tags.get("type") == "route"
        and tags.get("route") in ROUTE_VALUES
        and SKITOUR in tags.get("piste:type", "").split(";")
    )


def read_skitour_relations(pbf: Path) -> list[SkitourRelation]:
    relations = []
    for relation in osmium.FileProcessor(str(pbf), osmium.osm.RELATION):
        tags = dict(relation.tags)
        if is_skitour_relation(tags):
            way_ids = tuple(member.ref for member in relation.members if member.type == "w")
            relations.append(SkitourRelation(relation.id, tags, way_ids))
    return relations


def skitour_way_ids(relations: list[SkitourRelation]) -> set[int]:
    return {way_id for relation in relations for way_id in relation.way_ids}

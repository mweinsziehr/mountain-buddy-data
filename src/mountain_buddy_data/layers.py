"""Decides which map layer an OpenStreetMap object belongs to."""

from collections.abc import Mapping

from .skitours import is_skitour_way

Tags = Mapping[str, str]

PATH_HIGHWAYS = {"path", "footway", "track", "steps", "bridleway", "via_ferrata"}
HUT_TYPES = {"alpine_hut", "wilderness_hut"}
WATERWAYS = {"river", "stream", "waterfall"}
SUMMITS = {"peak", "saddle"}
PROTECTED_BOUNDARIES = {"protected_area", "national_park"}
PRIVATE_ACCESS = {"private", "no"}

ATTRIBUTES = {
    "paths": (
        "highway",
        "sac_scale",
        "cai_scale",
        "via_ferrata_scale",
        "trail_visibility",
        "tracktype",
        "surface",
    ),
    "skitour_lines": ("piste:difficulty",),
    "pistes": ("piste:difficulty", "piste:grooming"),
    "lifts": ("aerialway",),
    "water": ("natural", "waterway", "amenity", "drinking_water", "intermittent"),
    "huts": ("tourism", "ele", "website"),
    "parking": ("fee", "access", "capacity"),
    "summits": ("natural", "ele"),
    "forest": ("leaf_type",),
    "protected_areas": ("boundary", "leisure", "protect_class", "access"),
}
LAYERS = (*ATTRIBUTES, "skitours")


def point_layer(tags: Tags) -> str | None:
    """Layer for a place, whether it is mapped as a node or as an outline."""
    if tags.get("tourism") in HUT_TYPES:
        return "huts"
    if tags.get("amenity") == "parking" and tags.get("access") not in PRIVATE_ACCESS:
        return "parking"
    if tags.get("natural") in SUMMITS:
        return "summits"
    if tags.get("natural") == "spring" or tags.get("amenity") == "drinking_water":
        return "water"
    return None


def line_layers(tags: Tags) -> list[str]:
    """Layers for a line. One way can be a path and a piste at the same time."""
    layers = []
    if tags.get("highway") in PATH_HIGHWAYS:
        layers.append("paths")
    if is_skitour_way(tags):
        layers.append("skitour_lines")
    if tags.get("piste:type") == "downhill":
        layers.append("pistes")
    if "aerialway" in tags:
        layers.append("lifts")
    if tags.get("waterway") in WATERWAYS:
        layers.append("water")
    return layers


def polygon_layer(tags: Tags) -> str | None:
    if tags.get("natural") == "wood" or tags.get("landuse") == "forest":
        return "forest"
    if tags.get("natural") == "water":
        return "water"
    if tags.get("boundary") in PROTECTED_BOUNDARIES or tags.get("leisure") == "nature_reserve":
        return "protected_areas"
    return None


def layer_properties(layer: str, tags: Tags) -> dict[str, str]:
    """The tags the app needs, with names that are valid in map styles."""
    keys = ("name", *ATTRIBUTES[layer])
    return {key.replace(":", "_"): tags[key] for key in keys if key in tags}

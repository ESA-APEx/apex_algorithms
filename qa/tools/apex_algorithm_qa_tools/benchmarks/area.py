"""
Determine the size of the input area that a benchmark scenario processes.
"""

from __future__ import annotations

import logging
from typing import Any, Iterator

import pyproj

from apex_algorithm_qa_tools.pytest.pytest_track_metrics import MetricsTracker
from apex_algorithm_qa_tools.scenarios import BenchmarkScenario

_log = logging.getLogger(__name__)

# Argument names under which scenarios define the area to process.
_AREA_ARGUMENTS = ("spatial_extent", "geometry", "geometries", "bbox", "bounding_box", "aoi")

# Name is kept for compatibility with existing metrics and their consumers.
_AREA_METRIC = "results:proj:bbox:area:utm:km2"

_GEOD = pyproj.Geod(ellps="WGS84")


def _parse_crs(crs: Any) -> pyproj.CRS:
    """Parse CRS from an EPSG code, CRS string or GeoJSON `crs` object (default: WGS84)."""
    if isinstance(crs, dict):
        crs = crs["properties"]["name"]
    return pyproj.CRS.from_user_input(crs or "OGC:CRS84")


def _ring_area_m2(ring: list, crs: pyproj.CRS, segments: int = 100) -> float:
    """Geodesic area of a ring of coordinates, given in the CRS."""
    # Densify the edges (in the source CRS) so that they keep their shape after reprojection.
    xs, ys = [], []
    for start, end in zip(ring, ring[1:] + ring[:1]):
        for i in range(segments):
            xs.append(start[0] + (end[0] - start[0]) * i / segments)
            ys.append(start[1] + (end[1] - start[1]) * i / segments)
    transformer = pyproj.Transformer.from_crs(crs, "OGC:CRS84", always_xy=True)
    lons, lats = transformer.transform(xs, ys, errcheck=True)
    area, _ = _GEOD.polygon_area_perimeter(lons, lats)
    return abs(area)


def _iter_polygons(geojson: dict) -> Iterator[list]:
    """Iterate over the polygons (list of rings) in a GeoJSON object."""
    kind = geojson.get("type")
    if kind == "FeatureCollection":
        for feature in geojson["features"]:
            yield from _iter_polygons(feature)
    elif kind == "Feature":
        yield from _iter_polygons(geojson["geometry"])
    elif kind == "GeometryCollection":
        for geometry in geojson["geometries"]:
            yield from _iter_polygons(geometry)
    elif kind == "MultiPolygon":
        yield from geojson["coordinates"]
    # GeoJSON geometries without `type` are interpreted as Polygon.
    elif kind == "Polygon" or (kind is None and "coordinates" in geojson):
        yield geojson["coordinates"]


def _area_km2(value: Any) -> float | None:
    """Area of a bounding box or GeoJSON object, or None if it has no area."""
    if not isinstance(value, dict):
        return None
    crs = _parse_crs(value.get("crs"))
    if all(k in value for k in ("west", "south", "east", "north")):
        w, s, e, n = (value[k] for k in ("west", "south", "east", "north"))
        polygons = [[[[w, s], [e, s], [e, n], [w, n]]]]
    else:
        polygons = _iter_polygons(value)

    area = 0.0
    for exterior, *holes in polygons:
        area += _ring_area_m2(exterior, crs) - sum(_ring_area_m2(hole, crs) for hole in holes)
    return area / 1e6 if area > 0 else None


def get_input_area_km2(scenario: BenchmarkScenario) -> float | None:
    """
    Area (in km²) of the input extent of a benchmark scenario,
    or None if the scenario does not define it explicitly.
    """
    process_graph = getattr(scenario, "process_graph", None)
    if process_graph:
        argument_sets = [node.get("arguments", {}) for node in process_graph.values()]
    else:
        argument_sets = [getattr(scenario, "parameters", {})]

    areas = []
    for arguments in argument_sets:
        for name in _AREA_ARGUMENTS:
            try:
                area = _area_km2(arguments.get(name))
            except Exception:
                # A failure to determine the area should not fail the benchmark.
                _log.warning(f"Failed to get area from {name!r} of scenario {scenario.id!r}", exc_info=True)
                continue
            if area is not None:
                areas.append(area)

    # When there are multiple extents, just report maximum.
    return max(areas) if areas else None


def collect_metrics_from_scenario_inputs(scenario: BenchmarkScenario, track_metric: MetricsTracker):
    try:
        area = get_input_area_km2(scenario)
    except Exception:
        # A failure to determine the area should not fail the benchmark.
        _log.warning(f"Failed to get input area of scenario {scenario.id!r}", exc_info=True)
        return
    if area is not None:
        track_metric(_AREA_METRIC, area)

import pytest
from apex_algorithm_qa_tools.benchmarks.area import (
    collect_metrics_from_scenario_inputs,
    get_input_area_km2,
)
from apex_algorithm_qa_tools.scenarios.openeo import openEOBenchmarkScenario


def _scenario(**arguments) -> openEOBenchmarkScenario:
    return openEOBenchmarkScenario(
        id="dummy",
        type="openeo",
        backend="openeo.test",
        process_graph={"p1": {"process_id": "dummy", "arguments": arguments}},
    )


def _square(west, south, size):
    east, north = west + size, south + size
    return [[west, south], [east, south], [east, north], [west, north], [west, south]]


@pytest.mark.parametrize(
    ["arguments", "expected"],
    [
        ({"spatial_extent": {"west": 500000, "south": 5645000, "east": 508000, "north": 5657000, "crs": 32631}}, 96),
        ({"spatial_extent": {"west": 4876000, "south": 2896000, "east": 4880000, "north": 2900000, "crs": 3035}}, 16),
        ({"spatial_extent": {"west": -120.1, "south": 35.38, "east": -120.0, "north": 35.45}}, 70.6),
        ({"bounding_box": {"west": 11.1, "south": 48.1, "east": 11.2, "north": 48.2, "crs": "EPSG:4326"}}, 82.8),
        ({"geometry": {"type": "Polygon", "coordinates": [_square(5, 51, 0.1)]}}, 78.0),
        ({"spatial_extent": {"coordinates": [_square(5, 51, 0.1)]}}, 78.0),
        ({"geometries": {"type": "MultiPolygon", "coordinates": [[_square(5, 51, 0.1)], [_square(6, 51, 0.1)]]}}, 156),
        (
            {
                "aoi": {
                    "type": "FeatureCollection",
                    "features": [
                        {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [_square(5, 51, 0.1)]}}
                    ],
                }
            },
            78.0,
        ),
    ],
)
def test_get_input_area_km2(arguments, expected):
    assert get_input_area_km2(_scenario(**arguments)) == pytest.approx(expected, rel=0.01)


@pytest.mark.parametrize(
    "arguments",
    [
        {"burst_id": 329488},
        {"spatial_extent": None},
        {"geometry": "https://example.test/area.geojson"},
        {"geometry": {"type": "Point", "coordinates": [5, 51]}},
        {"spatial_extent": {"west": 1, "south": 2, "east": 3, "north": 4, "crs": "nope"}},
    ],
)
def test_get_input_area_km2_unavailable(arguments, dummy_tracker):
    collect_metrics_from_scenario_inputs(_scenario(**arguments), track_metric=dummy_tracker)
    assert dummy_tracker.data == []


def test_collect_metrics_from_scenario_inputs(dummy_tracker):
    scenario = _scenario(spatial_extent={"west": 500000, "south": 5645000, "east": 508000, "north": 5657000, "crs": 32631})
    collect_metrics_from_scenario_inputs(scenario, track_metric=dummy_tracker)
    assert dummy_tracker.data == [("results:proj:bbox:area:utm:km2", pytest.approx(96, rel=0.01))]


def test_collect_metrics_from_scenario_inputs_malformed(dummy_tracker):
    scenario = _scenario()
    scenario.process_graph = {"p1": None}
    collect_metrics_from_scenario_inputs(scenario, track_metric=dummy_tracker)
    assert dummy_tracker.data == []


class _DummyTracker:
    def __init__(self):
        self.data = []

    def __call__(self, name, value) -> None:
        self.data.append((name, value))


@pytest.fixture
def dummy_tracker() -> _DummyTracker:
    return _DummyTracker()

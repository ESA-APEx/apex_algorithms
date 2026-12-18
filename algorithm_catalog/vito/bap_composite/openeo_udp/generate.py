"""Generate the BAP UDP using the openEO community rank-composites example.

https://github.com/Open-EO/openeo-community-examples/tree/main/python/30_openeo-processing/rank-composites
"""

import json
from pathlib import Path

import numpy as np
from scipy.signal.windows import gaussian

from openeo.api.process import Parameter
from openeo.processes import if_, is_nan
from openeo.rest.connection import Connection
from openeo.rest.udp import build_process_dict


def day_of_month(data):
    label = Parameter("label")
    return data.array_apply(
        lambda value: 15 + value.process(
            "date_difference",
            date1=value.process("date_replace_component", date=label, value=15, component="day"),
            date2=label,
            unit="day",
        )
    )


def date_score(day):
    offset = day.subtract(15).multiply(0.2)
    return offset.multiply(offset).multiply(-0.5).exp()


def max_score_selection(score):
    maximum = score.max()
    return score.array_apply(lambda value: value != maximum)


def generate() -> dict:
    connection = Connection("https://openeofed.dataspace.copernicus.eu", auto_validate=False)
    geometry = Parameter(
        name="geometry",
        description="Geometries specified as GeoJSON object.",
        schema={"type": "object", "subtype": "geojson"},
    )
    temporal_extent = Parameter(
        name="temporal_extent",
        description="Temporal extent specified as two-element array with start and end date/date-time.",
        schema={
            "type": "array",
            "subtype": "temporal-interval",
            "uniqueItems": True,
            "minItems": 2,
            "maxItems": 2,
            "items": {"anyOf": [
                {"type": "string", "subtype": "date-time", "format": "date-time"},
                {"type": "string", "subtype": "date", "format": "date"},
                {"type": "null"},
            ]},
        },
    )
    bands = Parameter(
        name="bands",
        description="Sentinel-2 L2A bands to include in the composite.",
        schema={
            "type": "array",
            "items": {"type": "string", "enum": [
                "B02", "B03", "B04", "B05", "B06", "B07", "B08", "B8A", "B11", "B12",
            ]},
            "minItems": 1,
        },
        optional=True,
        default=["B04", "B03", "B02"],
    )
    max_cloud_cover = Parameter(
        name="max_cloud_cover",
        description="Maximum cloud cover percentage allowed.",
        schema={"type": "integer", "minimum": 0, "maximum": 100},
        optional=True,
        default=75,
    )

    scl = connection.load_collection(
        "SENTINEL2_L2A", temporal_extent=temporal_extent, bands=["SCL"],
        max_cloud_cover=max_cloud_cover,
    ).resample_spatial(20).filter_spatial(geometry)
    scl = scl.apply(lambda value: if_(is_nan(value), 0, value))
    classification = scl.band("SCL")
    cloud_mask = ((classification == 3) | (classification == 8) | (classification == 9) |
                  (classification == 10)).add_dimension(name="bands", label="score", type="bands")

    coverage_score = (1 - cloud_mask).aggregate_spatial(geometries=geometry, reducer="mean")
    coverage_score = coverage_score.vector_to_raster(scl).rename_labels("bands", ["score"])
    neighborhood = [
        {"dimension": "x", "unit": "px", "value": 1},
        {"dimension": "y", "unit": "px", "value": 1},
        {"dimension": "t", "value": "month"},
    ]
    days = scl.apply_neighborhood(day_of_month, size=neighborhood, overlap=[])
    date = (1.0 * days).apply(date_score).rename_labels("bands", ["score"])

    kernel_size = int(np.ceil(150 * 20 / 20) // 2 * 2 + 1)
    gaussian_1d = gaussian(M=kernel_size, std=kernel_size / 6)
    kernel = np.outer(gaussian_1d, gaussian_1d)
    kernel /= kernel.sum()
    distance = 1 - cloud_mask.apply_kernel(kernel)

    weights = [1, 0.1, 0.5]
    score = (weights[0] * distance + weights[1] * date + weights[2] * coverage_score) / sum(weights)
    score = score.mask(scl.band("SCL") == 0)
    rank_mask = score.apply_neighborhood(max_score_selection, size=neighborhood, overlap=[]).band("score")
    spectral = connection.load_collection(
        "SENTINEL2_L2A", temporal_extent=temporal_extent, bands=bands,
        max_cloud_cover=max_cloud_cover, fetch_metadata=False,
    ).filter_spatial(geometry)
    composite = spectral.mask(rank_mask).mask(cloud_mask).aggregate_temporal_period("month", "first")

    return build_process_dict(
        process_graph=composite,
        process_id="bap_composite",
        summary="Best Available Pixel (BAP) composite from Sentinel-2 L2A data at 20m resolution.",
        description=(Path(__file__).parent / "bap_composite_description.md").read_text(),
        parameters=[geometry, temporal_extent, bands, max_cloud_cover],
        default_job_options={"executor-memory": "2500m", "executor-memoryOverhead": "3g", "python-memory": "disable"},
    )


if __name__ == "__main__":
    process = generate()
    (Path(__file__).parent / "bap_composite.json").write_text(json.dumps(process, indent=2))
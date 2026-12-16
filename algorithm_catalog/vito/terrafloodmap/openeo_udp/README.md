# TerraFloodMap

TerraFloodMap creates a flood map for a selected area and a post-event
Sentinel-1 acquisition. It uses VV and VH backscatter thresholds and combines
the flood and reference imagery with permanent-water, vegetation, flood-risk,
flood-depth, and elevation layers.

The reference acquisition and the year of each ancillary layer are selected
automatically. The UDP loads the Sentinel-1 collection and ancillary STAC
catalogues available on Terrascope, so it must be run on a backend that has
access to those resources.

## Parameters

| Parameter | Description | Default |
| --- | --- | --- |
| `spatial_extent` | Bounding box with a CRS; used for mapping and reference-image search. | `{ "west": 591507.84, "south": 710094.42, "east": 593448.74, "north": 732420.32, "crs": 3812 }` |
| `flood_date` | Date of the post-event Sentinel-1 acquisition. | `2023-11-24` |
| `orbit_direction` | Sentinel-1 orbit direction. | `descending` |
| `threshold_vv` | VV backscatter threshold in dB. | `-15.69424340706585` |
| `threshold_vh` | VH backscatter threshold in dB. | `-22.873641947919275` |

Keep the requested extent within the coverage of the Sentinel-1 and ancillary
data.

## Example

```python
import openeo

connection = openeo.connect("openeo.terrascope.be").authenticate_oidc()
cube = connection.datacube_from_process(
    "TerraFloodMap",
    namespace=(
        "https://raw.githubusercontent.com/ESA-APEx/apex_algorithms/refs/heads/main/"
        "algorithm_catalog/vito/terrafloodmap/openeo_udp/TerraFloodMap.json"
    ),
    spatial_extent={
        "west": 591507.84,
        "south": 710094.42,
        "east": 593448.74,
        "north": 732420.32,
        "crs": 3812,
    },
    flood_date="2023-11-24",
    orbit_direction="descending",
    threshold_vv=-15.69424340706585,
    threshold_vh=-22.873641947919275,
)
cube.execute_batch("terrafloodmap.tif", out_format="GTiff")
```

The UDP declares the required `scikit-image` and `scikit-learn` dependency
archive in its default job options.

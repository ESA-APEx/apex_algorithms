# agb_spain v0.1.2

Above-ground biomass (AGB) on the 10 m Sentinel-2 grid, from Sentinel-1 and Sentinel-2.

## Description

For the area given in `spatial_extent` and the year given in `year`, the service builds 10 m above-ground biomass
(AGB) maps from:

- Sentinel-2 L2A
- Sentinel-1
- Copernicus DEM
- CLMS soil moisture
- ESA WorldCover and CLMS CLC+ LULUCF

The model is our own and is used through GitHub: https://github.com/jcortesr/eocm. The result is a data cube with one band, `agb`, on the
Sentinel-2 10 m grid.

**Parameters**
- `spatial_extent`: bounding box, EPSG:4326.
- `year`: integer, the map year. Valid from **2021** onwards.

**Output**: a raster data cube (band `agb`). The process does not end with `save_result`, so you choose the format.

## Performance characteristics

Cost: about 0.5 credits per km2, plus about 14 credits fixed per job. A 0.2 km2 area takes about 8 minutes and a 4.5 km2 area about 9 minutes on the CDSE federation (December 2026): most of the time is fixed start-up and data reading. Larger areas have not been timed yet.

## Examples

```python
import openeo

conn = openeo.connect("https://openeofed.dataspace.copernicus.eu").authenticate_oidc()
cube = conn.datacube_from_process(
    "agb_spain",
    namespace="https://raw.githubusercontent.com/jcortesr/eocm/v0.1.2/apex_service/openeo_udp/agb_spain.json",
    spatial_extent={"west": -2.60, "south": 41.80, "east": -2.55, "north": 41.84, "crs": "EPSG:4326"},
    year=2026,
)
cube.execute_batch(outputfile="agb.tif")
```

## Literature

- Breiman, L. (2001). Random Forests. Machine Learning, 45, 5-32.

## Known limitations

- The model was trained on measured tiles of one region. Applying it to other regions or other forest types is an
  extrapolation.
- At the edge of the requested area the values are less reliable. Request an area slightly larger than you need if the
  edge matters.
- Pixels where input data are missing (for example persistent cloud) are empty (no data).
- Tested on areas up to about 5 km2; very large extents have not been tested.

## Known artifacts

A few pixels along the western edge of the requested area can be empty (no data); request an area slightly wider than needed.

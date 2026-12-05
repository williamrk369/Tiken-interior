"""Download the small raster clips this terrain model is built from (run once, needs internet).

- Copernicus GLO-30 DSM (30 m)      (c) DLR e.V. 2010-2014 and (c) Airbus 2014-2018, provided under COPERNICUS by the
                                    European Union and ESA; all rights reserved. Free licence.
- ESA WorldCover 2021 v200 (10 m)  (c) ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021),
                                    CC BY 4.0.
Roads and river come from ../thoubal-map/data/osm-thoubal.json ((c) OpenStreetMap contributors, ODbL).
"""
import os
import numpy as np
import rasterio
from rasterio.merge import merge
from rasterio.windows import from_bounds

os.environ.setdefault("CURL_CA_BUNDLE", "/etc/ssl/certs/ca-certificates.crt")
HERE = os.path.dirname(os.path.abspath(__file__))
BOUNDS = (93.975, 24.620, 94.020, 24.668)  # W, S, E, N with margin around the screenshot area
COP = "/vsicurl/https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_{t}_DEM/Copernicus_DSM_COG_10_{t}_DEM.tif"
WC = "/vsicurl/https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N24E093_Map.tif"


def save(path, arr, transform, crs, dtype):
    with rasterio.open(path, "w", driver="GTiff", width=arr.shape[1], height=arr.shape[0], count=1,
                       dtype=dtype, crs=crs, transform=transform, compress="deflate") as o:
        o.write(arr.astype(dtype), 1)


srcs = [rasterio.open(COP.format(t=t)) for t in ("N24_00_E093_00", "N24_00_E094_00")]
dem, tr = merge(srcs, bounds=BOUNDS)
save(os.path.join(HERE, "data", "dem_copernicus30.tif"), dem[0], tr, srcs[0].crs, "float32")
print("DEM", dem.shape, float(dem.min()), float(dem.max()))

with rasterio.open(WC) as s:
    w = from_bounds(*BOUNDS, s.transform)
    a = s.read(1, window=w)
    save(os.path.join(HERE, "data", "worldcover10.tif"), a, s.window_transform(w), s.crs, "uint8")
    print("WorldCover", a.shape, np.unique(a))

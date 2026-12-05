# Thoubal Bazar, Manipur — 3D terrain model

A semi-realistic terrain model of the area in the Apple Maps screenshot: about 1.5 × 2.3 km around the NH-102 bridge over the Thoubal River. It is built for real-time use on a website.

![Terrain preview](preview.png)

| Default | Zone colours (set at runtime) |
|---|---|
| ![](preview.png) | ![](preview-zones.png) |

**Open `index.html`** to explore it. Drag to pan, right-drag or use two fingers to rotate and tilt, and scroll or pinch to zoom. Hover over a zone to highlight its boundary. Click a zone to fly to it.

## What is real

| Layer | Source | Notes |
|---|---|---|
| Elevation | Copernicus GLO-30 DSM | Ground surface estimated by removing tree canopy and roofs (grey opening with a 210 m window, then smoothing). The real range is **774–781 m**: this is the flat Manipur valley floor, with no hills in this area. |
| Land cover | ESA WorldCover 2021 v200, 10 m (CC BY 4.0) | Trees, cropland, built-up and grass become muted surface tones. |
| River, roads | OpenStreetMap (ODbL) | River path, NH-102, MI Road, Thoubal–Khunou Road and side lanes. |
| Zones | Derived | No administrative boundary crosses this area; the Thoubal/Lilong subdivision line is several km away. The selectable zones are the four pieces of land the Thoubal River and NH-102 divide it into, plus the river corridor. They are named after the landmarks in the screenshots. |

**Estimates and styling, not measured:**
- **Relief:** shown ×6 by default. The slider goes from ×1, true scale, to ×12.
- **River channel:** a 3 m bank height. A 30 m elevation grid cannot resolve the real channel.
- **Block:** the soil-band base block is presentation only.

## Files

- `terrain.glb` is the reusable model (validated with the Khronos glTF validator: 0 errors, 0 warnings). It is 4.1 MB, with 100k vertices, 133k triangles and 13 draw calls, and no textures: colours, including baked ambient occlusion, are vertex colours.
  - `ThoubalTerrain` is the root node. `scale.y` is the vertical exaggeration. `extras` hold the origin (24.6437 N, 93.9968 E, 770 m) and the axes: x east, y up, z south, in metres.
  - `Zones/Zone_<id>` is one mesh and material per zone. Node `extras` hold the name, description, area, real elevation range, land-cover shares, landmarks and bounding box.
  - `ZoneBoundaries/Boundary_<id>` holds a line per zone, ready for hover highlighting.
  - `River`, `Roads` and `Base` are the remaining parts of the model.
- `terrain.glb.js` holds the same bytes as base64, so `index.html` works when opened from disk.
- `preview.png` and `preview-zones.png` are 3200 × 2000 renders.

## Using it on a website

`index.html` exposes `window.thoubalTerrain`:

```js
thoubalTerrain.zones                         // [{id, name, area_ha, elev_m, cover_pct, places, ...}]
thoubalTerrain.setZoneColor('bazar', '#c07a5a', 0.6)   // tint a zone (amount 0–1)
thoubalTerrain.clearZoneColor('bazar')
thoubalTerrain.highlightZone('mi-road')      // hover state + boundary
thoubalTerrain.selectZone('wangmataba')      // camera transition to the zone
thoubalTerrain.setExaggeration(4)
thoubalTerrain.resetView()
addEventListener('zonehover', e => e.detail) // also 'zoneselect', 'terrainready'
```

Zone ids are `north-bank`, `wangmataba`, `bazar`, `mi-road` and `river`.

## Rebuild

```
python3 thoubal-terrain/fetch_data.py     # once: downloads the small DEM and land-cover clips
npm run build:terrain                     # terrain.glb, terrain.glb.js, viewer.bundle.js
node thoubal-terrain/render_preview.js    # preview PNGs
```

Python needs `numpy`, `scipy`, `rasterio` and `scikit-image`.

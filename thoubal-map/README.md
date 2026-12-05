# Thoubal Bazar, Manipur — 2.5D colour map

An interactive, tilted 2.5D map of Thoubal Bazar and Wangmataba, centred on the NH-102 bridge over the Thoubal River.

**Open `index.html` in a browser.** It runs offline after the first load. The font loads from Google Fonts when online.

![Preview](preview.png)

## Moving around

| Action | Mouse | Touch | Keys |
|---|---|---|---|
| Move | drag | one finger | W A S D / arrows |
| Rotate / tilt | right-drag | two fingers | Q E (rotate), R F (tilt) |
| Zoom | scroll | pinch | + / − |

The buttons on the right are: face north, zoom, rotate, 2D/2.5D switch, and back to the bazar. Search finds any place. Tap a pin to see details and open the spot in Google Maps.

## Where the data comes from

- **Roads, NH-102 and the Thoubal River:** real OpenStreetMap data, © OpenStreetMap contributors (ODbL). It's saved in `data/osm-thoubal.json`.
- **Houses:** OpenStreetMap has almost no building outlines here, so `build_data.py` generates houses along the real streets. They match the density, tin-roof colours and RCC shop rows seen in the satellite view. They are illustrative, not surveyed footprints.
- **Landmarks** (Thoubal Bazar hall, Keithel, Indian Oil, Mela Ground, Central Bank, New Era HSS, Nuja Mart and others) are placed from the Apple Maps and Google Maps screenshots and snapped to NH-102. Positions are approximate.

## Rebuild

```
npm install
npm run build:map    # regenerates src/mapdata.json and map.bundle.js
```

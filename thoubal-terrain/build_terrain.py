"""Build a web-ready 3D terrain model (GLB) of the Thoubal Bazar screenshot area.

Inputs  (see fetch_data.py)
  data/dem_copernicus30.tif   Copernicus GLO-30 surface model, 30 m
  data/worldcover10.tif       ESA WorldCover 2021 land cover, 10 m
  ../thoubal-map/data/osm-thoubal.json   OpenStreetMap roads + Thoubal River
Outputs
  terrain.glb      reusable model: one mesh per zone, river, roads, zone boundaries, base
  terrain.glb.js   the same bytes as base64, so index.html also works when opened from disk

Geometry is in true metres: x = east, y = up (metres above 770 m MSL), z = south, origin at the
NH-102 bridge (24.6437 N, 93.9968 E). The root node carries the vertical exaggeration as scale.y.
"""
import base64, json, math, os, struct
import numpy as np
import rasterio
from scipy import ndimage as ndi
from skimage import measure

HERE = os.path.dirname(os.path.abspath(__file__))
LAT0, LON0 = 24.6437, 93.9968
KX, KZ = math.cos(math.radians(LAT0)) * 111320, 110574
# North-up box around the Apple Maps screenshot (the larger of the two), in metres
X0, X1, Z0, Z1 = -704.0, 832.0, -1200.0, 1104.0
STEP = 8.0
H0 = 770.0           # y = 0 is 770 m above sea level
EXAG = 6.0           # default vertical exaggeration (stored as root scale)
BASE_Y = -12.0       # bottom of the map block (true metres)
RIVER_HW, BANK = 17.0, 16.0

xs = np.arange(X0, X1 + 0.1, STEP)
zs = np.arange(Z0, Z1 + 0.1, STEP)
NX, NZ = len(xs), len(zs)
GX, GZ = np.meshgrid(xs, zs)            # [iz, ix]
LON = LON0 + GX / KX
LAT = LAT0 - GZ / KZ


def sample(path, order, prefilter=None):
    with rasterio.open(path) as s:
        a = s.read(1).astype(np.float64)
        inv = ~s.transform
    if prefilter is not None:
        a = prefilter(a)
    col, row = inv * (LON, LAT)
    return ndi.map_coordinates(a, [row - 0.5, col - 0.5], order=order, mode="nearest"), a


# ------------------------------------------------------------------ elevation
def ground_from_dsm(a):
    bad = a < 500                                   # merge padding / voids
    if bad.any():
        idx = ndi.distance_transform_edt(bad, return_distances=False, return_indices=True)
        a = a[tuple(idx)]
    # The DSM includes tree canopy and roofs. A grey opening with a ~210 m window removes objects narrower
    # than that (trees, groves, buildings) and keeps the ground surface; a light blur then softens it.
    g = ndi.grey_opening(a, size=(7, 7))
    return ndi.gaussian_filter(g, 1.0)


dsm, _ = sample(os.path.join(HERE, "data", "dem_copernicus30.tif"), 1,
                prefilter=lambda a: np.where(a < 500, np.nan, a))
ground, _ = sample(os.path.join(HERE, "data", "dem_copernicus30.tif"), 3, prefilter=ground_from_dsm)
ground = ndi.gaussian_filter(ground, 2.0)
dsm = np.where(np.isnan(dsm), ground, dsm)
canopy = np.clip(ndi.gaussian_filter(dsm, 1.0) - ground, 0, None)   # trees + buildings height (m)
print(f"ground {ground.min():.1f}-{ground.max():.1f} m  (p5 {np.percentile(ground,5):.1f}, p95 {np.percentile(ground,95):.1f})")

# ------------------------------------------------------------------ OSM lines
osm = json.load(open(os.path.join(HERE, "..", "thoubal-map", "data", "osm-thoubal.json")))


def proj(lat, lon):
    return ((lon - LON0) * KX, -(lat - LAT0) * KZ)


river, roads = [], []
for e in osm["elements"]:
    t, g = e.get("tags", {}), e.get("geometry")
    if not g:
        continue
    pts = np.array([proj(p["lat"], p["lon"]) for p in g])
    if t.get("waterway") == "river":
        river.append(pts)
    elif t.get("highway") in ("trunk", "trunk_link", "secondary", "tertiary", "unclassified", "residential", "service"):
        roads.append((t["highway"], t.get("bridge") == "yes", pts))


def dist_to_lines(lines, pad=60):
    """Distance (m) from every grid vertex to a set of polylines."""
    d = np.full(GX.shape, 1e9)
    for pts in lines:
        for a, b in zip(pts[:-1], pts[1:]):
            lo, hi = np.minimum(a, b) - pad, np.maximum(a, b) + pad
            ix0, ix1 = np.searchsorted(xs, [lo[0], hi[0]])
            iz0, iz1 = np.searchsorted(zs, [lo[1], hi[1]])
            if ix0 >= ix1 or iz0 >= iz1:
                continue
            px, pz = GX[iz0:iz1, ix0:ix1], GZ[iz0:iz1, ix0:ix1]
            dx, dz = b - a
            L = dx * dx + dz * dz or 1
            t = np.clip(((px - a[0]) * dx + (pz - a[1]) * dz) / L, 0, 1)
            dd = np.hypot(px - a[0] - t * dx, pz - a[1] - t * dz)
            d[iz0:iz1, ix0:ix1] = np.minimum(d[iz0:iz1, ix0:ix1], dd)
    return d


d_river = dist_to_lines(river, pad=RIVER_HW + BANK + 20)
nh = [p for c, b, p in roads if c in ("trunk", "trunk_link")]
d_nh = dist_to_lines(nh, pad=30)

# ------------------------------------------------------------------ river channel
# Water level: the surrounding valley floor (heavily smoothed) minus a 3 m bank.
# Copernicus at 30 m cannot resolve a 35 m channel, so the bank height is an estimate.
valley = ndi.gaussian_filter(ground, 14)
water_level = valley - 3.0
s = np.clip((d_river - RIVER_HW) / BANK, 0, 1)
s = s * s * (3 - 2 * s)
bed = water_level - 1.6
carved = np.where(d_river < RIVER_HW, bed + (water_level - bed) * np.clip(d_river / RIVER_HW, 0, 1) ** 2,
                  water_level + (ground - water_level) * s)
height = np.minimum(ground, carved) - H0
wl_fn = lambda x, z: float(ndi.map_coordinates(water_level, [[(z - Z0) / STEP], [(x - X0) / STEP]], order=1, mode="nearest")[0]) - H0
h_fn = lambda x, z: float(ndi.map_coordinates(height, [[(z - Z0) / STEP], [(x - X0) / STEP]], order=1, mode="nearest")[0])

# ------------------------------------------------------------------ land cover colours
wc, _ = sample(os.path.join(HERE, "data", "worldcover10.tif"), 0)
wc = wc.astype(int)


def srgb(h):
    return np.array([int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)])


PAL = {10: "#7f8d67", 20: "#8c9670", 30: "#adae8a", 40: "#a6ad83", 50: "#bdb7a3", 60: "#c2b495", 80: "#86977f", 90: "#93a07f"}
LOW, HIGH = srgb("#9ea67b"), srgb("#b7a27f")    # olive plain -> earthy rise
rgb = np.zeros(GX.shape + (3,))
for k, h in PAL.items():
    rgb[wc == k] = srgb(h)
rgb[~np.isin(wc, list(PAL))] = srgb(PAL[40])
# elevation gradient (real relief, very gentle here)
e = np.clip((ground - np.percentile(ground, 3)) / max(1e-3, np.percentile(ground, 99.5) - np.percentile(ground, 3)), 0, 1)
tint = LOW[None, None, :] * (1 - e[..., None]) + HIGH[None, None, :] * e[..., None]
rgb = rgb * 0.78 + tint * 0.22
# subtle surface texture: low-amplitude noise that follows the 10 m land-cover grain (no invented features)
rng = np.random.default_rng(1409)
noise = ndi.gaussian_filter(rng.normal(0, 1, GX.shape), 0.8)
rgb *= (1 + 0.035 * noise / noise.std())[..., None]
# river banks: damp earth
bank = np.clip(1 - (d_river - RIVER_HW) / BANK, 0, 1)[..., None]
rgb = rgb * (1 - 0.55 * bank) + srgb("#8a8366")[None, None, :] * 0.55 * bank
rgb = np.stack([ndi.gaussian_filter(rgb[..., i], 1.5) for i in range(3)], -1)
# pull everything gently toward one olive so the classes read as tone, not as satellite patches
rgb = rgb * 0.8 + srgb("#a3a881")[None, None, :] * 0.2

# baked ambient occlusion on the exaggerated surface (horizon based, 8 directions, 64 m)
H = height * EXAG
occ = np.zeros_like(H)
for ang in np.linspace(0, 2 * np.pi, 8, endpoint=False):
    best = np.zeros_like(H)
    for r in (1, 2, 4, 8):
        dx, dz = int(round(math.cos(ang) * r)), int(round(math.sin(ang) * r))
        sh = np.roll(np.roll(H, dz, 0), dx, 1)
        best = np.maximum(best, np.arctan2(sh - H, r * STEP))
    occ += np.clip(best, 0, None)
ao = np.clip(1 - 1.25 * occ / 8, 0.55, 1)
rgb *= (0.72 + 0.28 * ao)[..., None]
rgb = np.clip(rgb, 0, 1)
lin = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)    # glTF colours are linear

# normals from the true-scale heightfield (three.js renormalises after the root scale)
gz_, gx_ = np.gradient(height, STEP)
nrm = np.stack([-gx_, np.ones_like(height), -gz_], -1)
nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)

# ------------------------------------------------------------------ zones (bounded by the river and NH-102)
cells_x, cells_z = (xs[:-1] + xs[1:]) / 2, (zs[:-1] + zs[1:]) / 2
CX, CZ = np.meshgrid(cells_x, cells_z)
cell = lambda f: (f[:-1, :-1] + f[1:, :-1] + f[:-1, 1:] + f[1:, 1:]) / 4
c_river, c_nh = cell(d_river), cell(d_nh)
corridor = c_river < RIVER_HW + BANK * 0.6
barrier = corridor | (c_nh < 9)
lab, n = ndi.label(~barrier)
sizes = ndi.sum(np.ones_like(lab), lab, index=np.arange(1, n + 1))
min_cells = 0.015 * lab.size
keep = [i + 1 for i, sz in enumerate(sizes) if sz >= min_cells]
# small meander pockets join the nearest large zone; NH-102 cells join the zone on their side
big = np.isin(lab, keep)
idx = ndi.distance_transform_edt(~big, return_distances=False, return_indices=True)
lab_full = lab[tuple(idx)]
lab_full[corridor] = 0                            # 0 = river corridor

places = json.load(open(os.path.join(HERE, "..", "thoubal-map", "src", "mapdata.json")))["places"]


def zone_at(p):
    j, i = int((p[1] - Z0) / STEP), int((p[0] - X0) / STEP)
    j, i = min(max(j, 0), lab_full.shape[0] - 1), min(max(i, 0), lab_full.shape[1] - 1)
    return int(lab_full[j, i])


def name_for(k):
    """Name a zone after the landmarks (read from the screenshots) that fall inside it."""
    ids = {p["id"] for p in places if zone_at((p["x"], p["z"])) == k}
    if ids & {"bazar", "keithel", "xpress"}:
        return ("bazar", "Thoubal Bazar & Keithel", "South bank, east of NH-102: the market hall and Keithel sheds.")
    if ids & {"wangmataba", "makha", "nuja"}:
        return ("wangmataba", "Wangmataba", "North bank, west of NH-102.")
    if "newera" in ids or zone_at((38, -700)) == k:
        return ("north-bank", "North bank, Thoubal–Khunou Road", "North bank, east of NH-102, inside the river's northern loop.")
    if ids & {"mela", "d2d"} or zone_at((-205, 150)) == k:
        return ("mi-road", "MI Road side", "South bank, west of NH-102, around MI Road.")
    return (f"zone-{k}", f"Zone {k}", "Land between the Thoubal River and NH-102.")


zones = []
for k in sorted(set(np.unique(lab_full)) - {0}):
    zid, zname, zdesc = name_for(k)
    if any(z["id"] == zid for z in zones):
        zid, zname = f"{zid}-{k}", f"{zname} ({k})"
    zones.append({"k": int(k), "id": zid, "name": zname, "desc": zdesc,
                  "places": [p["name"] for p in places if p["cat"] != "area" and zone_at((p["x"], p["z"])) == k]})
zones.append({"k": 0, "id": "river", "name": "Thoubal River", "desc": "The river channel and its tree-lined banks. NH-102 crosses it at Thoubal Bazar.", "places": []})

# per-zone statistics from real data
cwc = wc[:-1, :-1]
for z in zones:
    m = lab_full == z["k"]
    z["area_ha"] = round(float(m.sum()) * STEP * STEP / 1e4, 1)
    g = cell(ground)[m]
    z["elev_m"] = [round(float(g.min()), 1), round(float(np.median(g)), 1), round(float(g.max()), 1)]
    cover = {"built-up": 50, "cropland": 40, "trees": 10, "grass": 30}
    tot = max(1, m.sum())
    z["cover_pct"] = {name: round(100 * float(((cwc == code) & m).sum()) / tot) for name, code in cover.items()}
    cz_, cx_ = np.argwhere(m).mean(0)
    z["center"] = [round(float(X0 + (cx_ + 0.5) * STEP), 1), round(float(Z0 + (cz_ + 0.5) * STEP), 1)]
    ys, xs_ = np.argwhere(m).T
    z["bbox"] = [round(float(X0 + xs_.min() * STEP), 1), round(float(Z0 + ys.min() * STEP), 1),
                 round(float(X0 + (xs_.max() + 1) * STEP), 1), round(float(Z0 + (ys.max() + 1) * STEP), 1)]
    print(f"  {z['id']:14s} {z['name']:34s} {z['area_ha']:7.1f} ha  elev {z['elev_m']}  cover {z['cover_pct']}")

# ------------------------------------------------------------------ geometry
VID = np.arange(NX * NZ).reshape(NZ, NX)
P = np.stack([GX, height, GZ], -1).reshape(-1, 3).astype(np.float32)
N = nrm.reshape(-1, 3).astype(np.float32)
C = lin.reshape(-1, 3).astype(np.float32)


def zone_mesh(k):
    jj, ii = np.nonzero(lab_full == k)
    a, b, c, d = VID[jj, ii], VID[jj, ii + 1], VID[jj + 1, ii + 1], VID[jj + 1, ii]
    tri = np.stack([np.stack([a, d, b], 1), np.stack([b, d, c], 1)], 1).reshape(-1, 3)   # CCW seen from +y
    used, inv = np.unique(tri, return_inverse=True)
    return P[used], N[used], C[used], inv.reshape(-1).astype(np.uint32)


def smooth_contour(c, it=2):
    for _ in range(it):    # Chaikin
        q = 0.75 * c[:-1] + 0.25 * c[1:]
        r = 0.25 * c[:-1] + 0.75 * c[1:]
        c = np.empty((len(q) * 2, 2)); c[0::2], c[1::2] = q, r
        c = np.vstack([c, c[:1]])
    return c


def boundary_lines(k):
    m = np.pad((lab_full == k).astype(float), 1)
    segs = []
    for cont in measure.find_contours(m, 0.5):
        if len(cont) < 12:
            continue
        cz_, cx_ = cont[:, 0] - 1, cont[:, 1] - 1
        pts = np.stack([X0 + (cx_ + 0.5) * STEP, Z0 + (cz_ + 0.5) * STEP], 1)
        pts[:, 0] = np.clip(pts[:, 0], X0, X1); pts[:, 1] = np.clip(pts[:, 1], Z0, Z1)
        pts = smooth_contour(pts[::2] if len(pts) > 40 else pts)
        y = np.array([h_fn(x, z) for x, z in pts]) + 0.25
        segs.append(np.column_stack([pts[:, 0], y, pts[:, 1]]).astype(np.float32))
    return segs


def ribbon(pts, width, yfun, step=6.0, lift=0.12, round_caps=True):
    """Draped ribbon (positions, indices) following a polyline."""
    dense = [pts[0]]
    for a, b in zip(pts[:-1], pts[1:]):
        L = np.hypot(*(b - a)); n = max(1, int(L / step))
        dense += [a + (b - a) * t for t in np.linspace(0, 1, n + 1)[1:]]
    dense = np.array(dense)
    if len(dense) < 2:
        return None
    tang = np.gradient(dense, axis=0); tang /= np.linalg.norm(tang, axis=1, keepdims=True) + 1e-9
    nor = np.stack([-tang[:, 1], tang[:, 0]], 1) * width / 2
    left, right = dense + nor, dense - nor
    pos, idx = [], []
    for i in range(len(dense)):
        for p in (left[i], right[i]):
            pos.append([p[0], yfun(p[0], p[1]) + lift, p[1]])
    for i in range(len(dense) - 1):
        a, b, c, d = 2 * i, 2 * i + 1, 2 * i + 2, 2 * i + 3
        idx += [a, c, b, b, c, d]
    if round_caps:
        for i in (0, len(dense) - 1):
            ctr = len(pos); x, z = dense[i]; pos.append([x, yfun(x, z) + lift, z])
            for k in range(13):
                ang = k / 12 * 2 * math.pi
                pos.append([x + math.cos(ang) * width / 2, yfun(x, z) + lift, z + math.sin(ang) * width / 2])
            for k in range(12):
                idx += [ctr, ctr + 2 + k, ctr + 1 + k]
    return np.array(pos, np.float32), np.array(idx, np.uint32)


def inside(pts, pad=0):
    return (pts[:, 0] > X0 - pad) & (pts[:, 0] < X1 + pad) & (pts[:, 1] > Z0 - pad) & (pts[:, 1] < Z1 + pad)


def clip_lines(pts):
    """Clip a polyline to the map box (simple per-vertex clamp of the parts inside)."""
    m = inside(pts, 0)
    out, cur = [], []
    for p, ok in zip(pts, m):
        if ok:
            cur.append(p)
        elif cur:
            out.append(np.array(cur)); cur = []
    if len(cur) > 1:
        out.append(np.array(cur))
    return [o for o in out if len(o) > 1]


def merge_parts(parts, color_fn):
    P_, I_, C_ = [], [], []
    off = 0
    for (pos, idx), colr in parts:
        P_.append(pos); I_.append(idx + off); C_.append(np.tile(colr, (len(pos), 1))); off += len(pos)
    P_, I_, C_ = np.vstack(P_), np.concatenate(I_), np.vstack(C_).astype(np.float32)
    N_ = np.tile(np.array([0, 1, 0], np.float32), (len(P_), 1))
    return P_, N_, C_, I_


def lin_rgb(h):
    c = srgb(h)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).astype(np.float32)


# river surface
river_parts = []
for pts in river:
    for part in clip_lines(pts):
        # extend ends slightly beyond the box edge so the water reaches the cut face
        r = ribbon(part, RIVER_HW * 2 + 6, wl_fn, step=5, lift=0.0, round_caps=False)
        if r: river_parts.append((r, lin_rgb("#7f9cb0")))
# roads
RW = {"trunk": (13, "#e7e1d3"), "trunk_link": (8, "#e7e1d3"), "secondary": (7, "#ddd6c6"), "tertiary": (7, "#ddd6c6"),
      "unclassified": (5.5, "#d8d1c1"), "residential": (4.2, "#d3cbbb"), "service": (3, "#cdc6b6")}
road_parts = []
for cls, br, pts in sorted(roads, key=lambda r: RW[r[0]][0]):
    w, colr = RW[cls]
    lift = 0.10 + w * 0.004
    for part in clip_lines(pts):
        if br:
            y = max(h_fn(*part[0]), h_fn(*part[-1])) + 0.35
            r = ribbon(part, w + 1.5, lambda x, z: y, step=6, lift=0, round_caps=False)
        else:
            r = ribbon(part, w, h_fn, step=6, lift=lift)
        if r: road_parts.append((r, lin_rgb(colr)))

# base block: side walls + bottom, soil bands
def base_mesh():
    ring = ([(x, Z0) for x in xs] + [(X1, z) for z in zs[1:]] + [(x, Z1) for x in xs[::-1][1:]] + [(X0, z) for z in zs[::-1][1:]])
    pos, col, nor, idx = [], [], [], []
    bands = [(0.0, "#7d6d55"), (0.18, "#9a8a6f"), (0.55, "#b4a68b"), (1.0, "#c9bea6")]
    def bandcol(t):
        for (t0, c0), (t1, c1) in zip(bands, bands[1:]):
            if t <= t1:
                u = (t - t0) / (t1 - t0); return lin_rgb(c0) * (1 - u) + lin_rgb(c1) * u
        return lin_rgb(bands[-1][1])
    levels = [None, 0.18, 0.55, 1.0]   # fraction from surface to base
    for i in range(len(ring) - 1):
        (xa, za), (xb, zb) = ring[i], ring[i + 1]
        ya, yb = h_fn(xa, za), h_fn(xb, zb)
        dx, dz = xb - xa, zb - za; L = math.hypot(dx, dz) or 1
        nx_, nz_ = dz / L, -dx / L
        cxm, czm = (X0 + X1) / 2, (Z0 + Z1) / 2
        if (xa - cxm) * nx_ + (za - czm) * nz_ < 0: nx_, nz_ = -nx_, -nz_
        col_pts = []
        for t in [0.0, 0.18, 0.55, 1.0]:
            col_pts.append(([xa, ya + (BASE_Y - ya) * t, za], [xb, yb + (BASE_Y - yb) * t, zb], bandcol(t)))
        for (a0, b0, c0), (a1, b1, c1) in zip(col_pts, col_pts[1:]):
            s0 = len(pos)
            pos += [a0, b0, b1, a1]; col += [c0, c0, c1, c1]; nor += [[nx_, 0, nz_]] * 4
            # outward-facing winding
            tri = [s0, s0 + 1, s0 + 2, s0, s0 + 2, s0 + 3]
            v1 = np.subtract(b0, a0); v2 = np.subtract(b1, a0); n_ = np.cross(v1, v2)
            if n_[0] * nx_ + n_[2] * nz_ < 0: tri = [s0, s0 + 2, s0 + 1, s0, s0 + 3, s0 + 2]
            idx += tri
    s0 = len(pos)
    bc = lin_rgb("#c9bea6")
    pos += [[X0, BASE_Y, Z0], [X1, BASE_Y, Z0], [X1, BASE_Y, Z1], [X0, BASE_Y, Z1]]
    col += [bc] * 4; nor += [[0, -1, 0]] * 4
    idx += [s0, s0 + 1, s0 + 2, s0, s0 + 2, s0 + 3]
    return (np.array(pos, np.float32), np.array(nor, np.float32), np.array(col, np.float32), np.array(idx, np.uint32))


# ------------------------------------------------------------------ GLB writer
class GLB:
    def __init__(self):
        self.bin = bytearray(); self.views = []; self.acc = []; self.meshes = []; self.nodes = []; self.mats = []

    def _view(self, data, target=None):
        while len(self.bin) % 4: self.bin.append(0)
        off = len(self.bin); self.bin += data
        v = {"buffer": 0, "byteOffset": off, "byteLength": len(data)}
        if target: v["target"] = target
        self.views.append(v); return len(self.views) - 1

    def accessor(self, arr, kind):
        arr = np.ascontiguousarray(arr)
        if kind == "idx":
            big = arr.max() >= 65535
            arr = arr.astype(np.uint32 if big else np.uint16)
            v = self._view(arr.tobytes(), 34963)
            self.acc.append({"bufferView": v, "componentType": 5125 if big else 5123, "count": int(arr.size), "type": "SCALAR"})
        else:
            arr = arr.astype(np.float32)
            v = self._view(arr.tobytes(), 34962)
            a = {"bufferView": v, "componentType": 5126, "count": int(arr.shape[0]), "type": "VEC3"}
            if kind == "pos": a["min"] = arr.min(0).tolist(); a["max"] = arr.max(0).tolist()
            self.acc.append(a)
        return len(self.acc) - 1

    def material(self, name, rough=0.95, color=(1, 1, 1, 1), extras=None):
        m = {"name": name, "pbrMetallicRoughness": {"baseColorFactor": list(color), "metallicFactor": 0.0, "roughnessFactor": rough}}
        if extras: m["extras"] = extras
        self.mats.append(m); return len(self.mats) - 1

    def mesh(self, name, P_, N_, C_, I_, mat, mode=4, extras=None):
        attrs = {"POSITION": self.accessor(P_, "pos")}
        if N_ is not None: attrs["NORMAL"] = self.accessor(N_, "nrm")
        if C_ is not None: attrs["COLOR_0"] = self.accessor(C_, "col")
        prim = {"attributes": attrs, "material": mat, "mode": mode}
        if I_ is not None: prim["indices"] = self.accessor(I_, "idx")
        self.meshes.append({"name": name, "primitives": [prim]})
        node = {"name": name, "mesh": len(self.meshes) - 1}
        if extras: node["extras"] = extras
        self.nodes.append(node); return len(self.nodes) - 1

    def group(self, name, children, extras=None, scale=None):
        n = {"name": name, "children": children}
        if extras: n["extras"] = extras
        if scale: n["scale"] = scale
        self.nodes.append(n); return len(self.nodes) - 1

    def write(self, path, root, extras):
        while len(self.bin) % 4: self.bin.append(0)
        gltf = {"asset": {"version": "2.0", "generator": "thoubal-terrain/build_terrain.py"},
                "scene": 0, "scenes": [{"name": "Thoubal Bazar terrain", "nodes": [root], "extras": extras}],
                "nodes": self.nodes, "meshes": self.meshes, "materials": self.mats,
                "accessors": self.acc, "bufferViews": self.views, "buffers": [{"byteLength": len(self.bin)}]}
        js = json.dumps(gltf, separators=(",", ":")).encode()
        js += b" " * ((4 - len(js) % 4) % 4)
        out = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(self.bin))
        out += struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(self.bin), 0x004E4942) + bytes(self.bin)
        open(path, "wb").write(out); return out


glb = GLB()
zone_nodes, line_nodes = [], []
for z in zones:
    mat = glb.material("Zone_" + z["id"], extras={"zone": z["id"]})
    P_, N_, C_, I_ = zone_mesh(z["k"])
    info = {k: z[k] for k in ("id", "name", "desc", "places", "area_ha", "elev_m", "cover_pct", "center", "bbox")}
    zone_nodes.append(glb.mesh("Zone_" + z["id"], P_, N_, C_, I_, mat, extras=info))
    segs = boundary_lines(z["k"])
    if segs:
        lp = np.vstack([np.vstack([s[:-1], s[1:]]).reshape(2, -1, 3).transpose(1, 0, 2).reshape(-1, 3) for s in segs])
        lmat = glb.material("Boundary_" + z["id"], rough=1.0, color=(0.97, 0.96, 0.93, 1))
        line_nodes.append(glb.mesh("Boundary_" + z["id"], lp, None, None, None, lmat, mode=1, extras={"zone": z["id"]}))

water_mat = glb.material("Water", rough=0.42)
river_node = glb.mesh("River", *merge_parts(river_parts, None), water_mat)
road_mat = glb.material("Roads", rough=0.9)
road_node = glb.mesh("Roads", *merge_parts(road_parts, None), road_mat)
base_mat = glb.material("Base", rough=1.0)
base_node = glb.mesh("Base", *base_mesh(), base_mat)

zones_grp = glb.group("Zones", zone_nodes)
lines_grp = glb.group("ZoneBoundaries", line_nodes)
root = glb.group("ThoubalTerrain", [zones_grp, river_node, road_node, lines_grp, base_node], scale=[1, EXAG, 1],
                 extras={"exaggeration": EXAG, "origin": {"lat": LAT0, "lon": LON0, "elev_m": H0},
                         "axes": "x east, y up (m above 770 m MSL), z south; metres",
                         "extent_m": [X0, X1, Z0, Z1], "base_y": BASE_Y})
meta = {
    "title": "Thoubal Bazar, Manipur — terrain model",
    "zones": [{k: z[k] for k in ("id", "name", "desc", "places", "area_ha", "elev_m", "cover_pct", "center", "bbox")} for z in zones],
    "sources": ["Elevation: Copernicus GLO-30 DSM (ground surface estimated by removing canopy and roofs)",
                "Land cover: ESA WorldCover 2021 v200, CC BY 4.0",
                "Roads, river: © OpenStreetMap contributors, ODbL"],
    "ground_elev_m": [round(float(ground.min()), 1), round(float(ground.max()), 1)],
}
data = glb.write(os.path.join(HERE, "terrain.glb"), root, meta)
with open(os.path.join(HERE, "terrain.glb.js"), "w") as f:
    f.write("window.TERRAIN_GLB=\"" + base64.b64encode(data).decode() + "\";\n")
print(f"terrain.glb {len(data)/1e6:.2f} MB  grid {NX}x{NZ}  zones {len(zones)}")

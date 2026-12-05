"""Build the scene data for the Thoubal Bazar 2.5D map.

Input : data/osm-thoubal.json  (OpenStreetMap extract, (c) OpenStreetMap contributors, ODbL)
Output: src/mapdata.json      (roads, river, landmarks, generated houses and trees)

Coordinates are local metres centred on the NH-102 bridge over the Thoubal River:
x = east, z = south (so north is "up" on screen when the camera looks north).

OSM has the real roads and river here but almost no building outlines, so the
ordinary houses are *generated* along the real streets to show the density seen
in the satellite view. Landmark positions are taken from the user's Apple Maps
and Google Maps screenshots and snapped to the real roads.
"""
import json, math, os, random

HERE = os.path.dirname(os.path.abspath(__file__))
LAT0, LON0 = 24.6437, 93.9968           # NH-102 bridge over the Thoubal River
KX = math.cos(math.radians(LAT0)) * 111320
KZ = 110574
XMIN, XMAX, ZMIN, ZMAX = -1000, 1200, -1200, 1300   # ground extent
BX0, BX1, BZ0, BZ1 = -960, 1160, -1160, 1260        # where houses may be placed

rnd = random.Random(1407)


def proj(lat, lon):
    return ((lon - LON0) * KX, -(lat - LAT0) * KZ)


osm = json.load(open(os.path.join(HERE, "data", "osm-thoubal.json")))

ROAD_W = {"trunk": 13, "trunk_link": 8, "primary": 11, "secondary": 9, "tertiary": 8,
          "unclassified": 6.5, "residential": 4.6, "living_street": 4, "service": 3.4,
          "track": 3, "footway": 1.6, "path": 1.6}

roads, rivers = [], []
for e in osm["elements"]:
    t, g = e.get("tags", {}), e.get("geometry")
    if not g:
        continue
    pts = [proj(p["lat"], p["lon"]) for p in g]
    if t.get("highway") in ROAD_W:
        roads.append({"cls": t["highway"], "w": ROAD_W[t["highway"]], "bridge": t.get("bridge") == "yes",
                      "ref": t.get("ref", ""), "pts": pts})
    elif t.get("waterway") in ("river", "stream", "canal", "drain"):
        rivers.append({"cls": t["waterway"], "w": 34 if t["waterway"] == "river" else 5, "pts": pts})


def clip_poly(pts, pad=150):
    """Keep only the parts of a polyline that are near the ground extent."""
    out, cur = [], []
    for p in pts:
        inside = XMIN - pad <= p[0] <= XMAX + pad and ZMIN - pad <= p[1] <= ZMAX + pad
        if inside:
            cur.append(p)
        elif cur:
            cur.append(p); out.append(cur); cur = []
    if len(cur) > 1:
        out.append(cur)
    return [c for c in out if len(c) > 1]


def clipped(items):
    res = []
    for it in items:
        for part in clip_poly(it["pts"]):
            n = dict(it); n["pts"] = part; res.append(n)
    return res


roads, rivers = clipped(roads), clipped(rivers)

# ---------------------------------------------------------------- spatial index of segments
CELL = 40
seg_grid = {}


def add_seg(a, b, hw, kind):
    x0, x1 = sorted((a[0], b[0])); z0, z1 = sorted((a[1], b[1]))
    r = hw + 2
    for i in range(int((x0 - r) // CELL), int((x1 + r) // CELL) + 1):
        for j in range(int((z0 - r) // CELL), int((z1 + r) // CELL) + 1):
            seg_grid.setdefault((i, j), []).append((a, b, hw, kind))


for r in roads:
    for a, b in zip(r["pts"], r["pts"][1:]):
        add_seg(a, b, r["w"] / 2, "road")
for r in rivers:
    for a, b in zip(r["pts"], r["pts"][1:]):
        add_seg(a, b, r["w"] / 2 + (6 if r["cls"] == "river" else 2), "water")


def seg_dist(p, a, b):
    ax, az = a; bx, bz = b; px, pz = p
    dx, dz = bx - ax, bz - az
    L = dx * dx + dz * dz
    t = 0 if L == 0 else max(0, min(1, ((px - ax) * dx + (pz - az) * dz) / L))
    return math.hypot(px - ax - t * dx, pz - az - t * dz)


def clear_of_lines(p, margin=0.6):
    for (a, b, hw, kind) in seg_grid.get((int(p[0] // CELL), int(p[1] // CELL)), ()):
        if seg_dist(p, a, b) < hw + margin:
            return False
    return True


def dist_to(kind_filter, p, maxd=80):
    best = maxd
    for (a, b, hw, kind) in seg_grid.get((int(p[0] // CELL), int(p[1] // CELL)), ()):
        if kind == kind_filter:
            best = min(best, seg_dist(p, a, b) - hw)
    return best


# ---------------------------------------------------------------- occupancy grid (1 m)
GW, GH = XMAX - XMIN, ZMAX - ZMIN
occ = bytearray(GW * GH)


def box_corners(cx, cz, w, d, ang):
    c, s = math.cos(ang), math.sin(ang)
    hw, hd = w / 2, d / 2
    return [(cx + c * x - s * z, cz + s * x + c * z) for x, z in ((-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd))]


def box_cells(cx, cz, w, d, ang, grow=0.0):
    c, s = math.cos(ang), math.sin(ang)
    hw, hd = w / 2 + grow, d / 2 + grow
    nx, nz = max(2, int(w + 2 * grow) + 1), max(2, int(d + 2 * grow) + 1)
    for i in range(nx + 1):
        x = -hw + 2 * hw * i / nx
        for j in range(nz + 1):
            z = -hd + 2 * hd * j / nz
            gx, gz = int(cx + c * x - s * z - XMIN), int(cz + s * x + c * z - ZMIN)
            if 0 <= gx < GW and 0 <= gz < GH:
                yield gz * GW + gx
            else:
                yield -1


def box_free(cx, cz, w, d, ang, grow=0.8):
    for k in box_cells(cx, cz, w, d, ang, grow):
        if k < 0 or occ[k]:
            return False
    for p in box_corners(cx, cz, w + 0.4, d + 0.4, ang) + [(cx, cz)]:
        if not clear_of_lines(p):
            return False
    return True


def mark(cx, cz, w, d, ang, val=1):
    for k in box_cells(cx, cz, w, d, ang):
        if k >= 0:
            occ[k] = val


# ---------------------------------------------------------------- landmarks from the screenshots
nh = [r for r in roads if r["ref"] == "NH102" or r["cls"] in ("trunk", "trunk_link")]
nh_segs = [(a, b) for r in nh for a, b in zip(r["pts"], r["pts"][1:])]


def apple(px, py):
    """Apple Maps screenshot pixel -> local metres (map was ~16 deg rotated, ~1.05 m/px)."""
    s, th = 1.05, math.radians(16.4)
    dx, dy = px - 385, -(py - 1030)
    X = s * (dx * math.cos(th) - dy * math.sin(th))
    Y = s * (dx * math.sin(th) + dy * math.cos(th))
    return (X, -Y)


def google(px, py):
    """Google Maps screenshot pixel -> local metres (north-up, ~1.6 px/m)."""
    return ((px - 480) / 1.6, (py - 925) / 1.6)


def snap_nh(p, off):
    """Snap a point to the side of NH-102 it is on, `off` metres from the centre line."""
    best = None
    for a, b in nh_segs:
        d = seg_dist(p, a, b)
        if best is None or d < best[0]:
            best = (d, a, b)
    _, a, b = best
    dx, dz = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dz)
    t = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / (L * L)))
    q = (a[0] + t * dx, a[1] + t * dz)
    nx, nz = -dz / L, dx / L
    side = 1 if (p[0] - q[0]) * nx + (p[1] - q[1]) * nz >= 0 else -1
    return (q[0] + nx * off * side, q[1] + nz * off * side), math.atan2(dz, dx)


places = []      # labels / info cards
landmarks = []   # special buildings [x,z,w,d,ang,h,roof,wall,kind]
zones = []       # special ground areas  [x,z,w,d,ang,kind]


def place(id_, name, cat, pos, desc, src):
    places.append({"id": id_, "name": name, "cat": cat, "x": round(pos[0], 1), "z": round(pos[1], 1),
                   "desc": desc, "src": src})


# Thoubal Bazar: big blue-roofed market hall east of the bridge (Google satellite)
p, ang = snap_nh(google(600, 935), 30)
landmarks += [[p[0], p[1], 62, 24, ang, 8.5, "#2f6fd0", "#e8edf3", "market"]]
place("bazar", "Thoubal Bazar", "market", (p[0], p[1]),
      "The town's main market, on the bank of the Thoubal River where NH-102 crosses it. "
      "The big blue-roofed hall is the one you see in the satellite view. Traders come here from the "
      "surrounding villages; handloom and handicraft goods are sold alongside daily produce.", "Apple + Google")

# Keithel: market sheds south-east of the bridge
p, ang = snap_nh(apple(537, 1280), 34)
for k in range(3):
    o = (k - 1) * 17
    landmarks.append([p[0] + math.cos(ang) * o, p[1] + math.sin(ang) * o, 14, 30, ang, 5.5,
                      ["#e2574c", "#f2a93b", "#2fa58c"][k], "#fbf3e4", "shed"])
place("keithel", "Keithel", "market", p,
      "Open market sheds (keithel). In Manipur, keithel stalls are traditionally run by women vendors "
      "selling fish, vegetables, textiles and household goods.", "Apple")

p, ang = snap_nh(apple(605, 1390), 24)
landmarks += [[p[0], p[1], 20, 13, ang, 5.2, "#ff7a1a", "#ffffff", "canopy"]]
place("ioc", "Indian Oil Petrol Pump", "fuel", p, "Fuel station on NH-102.", "Apple")

p, ang = snap_nh(apple(607, 1607), 78)
zones.append([p[0], p[1], 120, 82, ang, "ground"])
landmarks += [[p[0] + math.sin(ang) * 46, p[1] - math.cos(ang) * 46, 18, 7, ang, 4, "#3aa55d", "#fff7e6", "stage"]]
place("mela", "Thoubal Mela Ground", "park", p,
      "Open ground used for fairs (mela), exhibitions and public events.", "Apple")

p, ang = snap_nh(apple(640, 1712), 20)
landmarks += [[p[0], p[1], 18, 14, ang, 10.5, "#3b5ba9", "#f4e7c8", "bank"]]
place("cbi", "Central Bank of India", "bank", p, "Bank branch on NH-102.", "Apple")

p, ang = snap_nh(apple(375, 1070), 19)
landmarks += [[p[0], p[1], 13, 11, ang, 9.8, "#e5b63b", "#fdf7ea", "shop"]]
place("oks", "OKS Digital Studio", "shop", p, "Photo and digital studio near the bridge.", "Apple")

p, ang = snap_nh(apple(272, 565), 18)
landmarks += [[p[0], p[1], 16, 12, ang, 9.8, "#f0b429", "#fff8ea", "shop"]]
place("nuja", "Nuja Mart", "shop", p, "Shop on NH-102, north of the river in Wangmataba.", "Apple")

p, ang = snap_nh(apple(258, 390), 46)
zones.append([p[0] + math.sin(ang) * -8, p[1] + math.cos(ang) * 8, 80, 58, ang, "school"])
landmarks += [[p[0] - math.sin(ang) * 18, p[1] + math.cos(ang) * 18, 52, 12, ang, 10.5, "#c0392b", "#fbe8c7", "school"],
              [p[0] + math.cos(ang) * 22, p[1] + math.sin(ang) * 22, 12, 30, ang, 7.2, "#c0392b", "#fbe8c7", "school"]]
place("newera", "New Era Higher Secondary School", "school", p, "Higher secondary school beside NH-102.", "Apple")

p = apple(110, 578)
zones.append([p[0], p[1], 56, 40, 0.15, "school"])
landmarks += [[p[0], p[1] - 10, 40, 11, 0.15, 7.2, "#7b4bb3", "#f6eddc", "school"]]
place("creative", "Creative School of Science", "school", p, "School west of NH-102, north of the river.", "Apple")

p = apple(660, 1125)
landmarks += [[p[0], p[1], 14, 10, 0.5, 6.6, "#2b8fd6", "#ffffff", "shop"]]
place("xpress", "Xpressbees Thoubal", "courier", p, "Courier and parcel delivery office.", "Apple")

p = google(722, 1270)
landmarks += [[p[0], p[1], 12, 10, 0.0, 6.6, "#13a89e", "#ffffff", "shop"]]
place("d2d", "Door 2 Door Career Consultants", "office", p, "Career and education consultancy.", "Google")

place("wangmataba", "Wangmataba", "area", apple(330, 760), "Locality on the north bank, along NH-102.", "Apple + Google")
place("makha", "Wangmataba Makha", "area", google(125, 565), "Neighbourhood west of NH-102.", "Google")

# make sure no landmark sits on a road: push it away from NH if needed, then reserve its footprint
for L in landmarks:
    for _ in range(40):
        if all(clear_of_lines(q, 1.0) for q in box_corners(L[0], L[1], L[2], L[3], L[4]) + [(L[0], L[1])]):
            break
        # move away from nearest road a little
        best = None
        for (a, b, hw, kind) in seg_grid.get((int(L[0] // CELL), int(L[1] // CELL)), ()):
            d = seg_dist((L[0], L[1]), a, b)
            if best is None or d < best[0]:
                best = (d, a, b)
        if not best:
            break
        _, a, b = best
        dx, dz = b[0] - a[0], b[1] - a[1]; Ln = math.hypot(dx, dz) or 1
        nx, nz = -dz / Ln, dx / Ln
        ax, az = a
        side = 1 if (L[0] - ax) * nx + (L[1] - az) * nz >= 0 else -1
        L[0] += nx * side * 1.5; L[1] += nz * side * 1.5
    mark(L[0], L[1], L[2] + 3, L[3] + 3, L[4])
for Z in zones:
    mark(Z[0], Z[1], Z[2], Z[3], Z[4])

# ---------------------------------------------------------------- houses along the real streets
WALLS = ["#fbf3e2", "#f6d9c9", "#dcefe4", "#dbe7f5", "#f8e3a8", "#efd9ee", "#ffffff", "#f3e6d3", "#d8ecd0", "#fde2cf"]
ROOFS = ["#3a6fc4", "#3a6fc4", "#c8483b", "#c8483b", "#2f9e8f", "#8f9ba3", "#8f9ba3", "#a0522d", "#4c8fd8", "#d9822b"]
SHOP_WALL = ["#ffffff", "#fff1c9", "#ffd9d2", "#d4f1ff", "#e3f7d6", "#ffe7b5"]
SHOP_ROOF = ["#e9e5dc", "#d9d4ca", "#f0ece4"]

bridge = (0.0, 0.0)
houses = []


def town_core(p):
    return math.hypot(p[0] - 60, p[1] - 80) < 420 and dist_to("road", p) < 70


def try_house(cx, cz, w, d, ang, core, near_nh):
    if not (BX0 <= cx <= BX1 and BZ0 <= cz <= BZ1):
        return False
    if not box_free(cx, cz, w, d, ang):
        return False
    mark(cx, cz, w, d, ang)
    if core and near_nh:
        floors = rnd.choice([2, 2, 3, 3, 3, 4, 4])
        roof = 0
        wall, rc = rnd.choice(SHOP_WALL), rnd.choice(SHOP_ROOF)
    elif core:
        floors = rnd.choice([1, 2, 2, 2, 3])
        roof = 0 if floors > 1 and rnd.random() < 0.7 else 1
        wall, rc = rnd.choice(WALLS), rnd.choice(ROOFS if roof else SHOP_ROOF)
    else:
        floors = rnd.choices([1, 2, 3], [70, 25, 5])[0]
        roof = 1 if floors == 1 or rnd.random() < 0.35 else 0
        wall, rc = rnd.choice(WALLS), rnd.choice(ROOFS if roof else SHOP_ROOF)
    h = floors * 3.2 + rnd.uniform(-0.2, 0.3)
    houses.append([round(cx, 1), round(cz, 1), round(w, 1), round(d, 1), round(ang, 3), round(h, 1),
                   roof, WALLS.index(wall) if wall in WALLS else 100 + SHOP_WALL.index(wall),
                   (ROOFS.index(rc) if rc in ROOFS else 100 + SHOP_ROOF.index(rc))])
    return True


order = sorted(roads, key=lambda r: -r["w"])   # big roads get their frontage first
for r in order:
    if r["cls"] in ("footway", "path"):
        continue
    is_nh = r["cls"] in ("trunk", "trunk_link")
    hw = r["w"] / 2
    for a, b in zip(r["pts"], r["pts"][1:]):
        dx, dz = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dz)
        if L < 4:
            continue
        ux, uz = dx / L, dz / L
        nx, nz = -uz, ux
        ang = math.atan2(dz, dx)
        for side in (-1, 1):
            t = rnd.uniform(0, 4)
            while t < L - 3:
                px, pz = a[0] + ux * t, a[1] + uz * t
                core = town_core((px, pz))
                if not core and r["cls"] == "track" and rnd.random() < 0.6:
                    t += 18; continue
                w = rnd.uniform(9, 16) if core else rnd.uniform(7, 12)
                d = rnd.uniform(9, 14) if core else rnd.uniform(6.5, 10)
                setback = rnd.uniform(0.8, 2) if core else rnd.uniform(2, 6)
                off = hw + setback + d / 2
                cx, cz = px + ux * w / 2 + nx * off * side, pz + uz * w / 2 + nz * off * side
                placed = try_house(cx, cz, w, d, ang, core, is_nh or r["cls"] in ("secondary", "tertiary"))
                if placed:
                    # sometimes a second house behind the first (compounds / back lanes)
                    if rnd.random() < (0.55 if core else 0.45):
                        d2 = rnd.uniform(6, 10); w2 = rnd.uniform(6, 11)
                        off2 = off + d / 2 + rnd.uniform(3, 8) + d2 / 2
                        try_house(px + ux * w2 / 2 + nx * off2 * side, pz + uz * w2 / 2 + nz * off2 * side,
                                  w2, d2, ang + rnd.uniform(-0.08, 0.08), core, False)
                    t += w + (rnd.uniform(0.6, 2.5) if core else rnd.uniform(3, 9))
                else:
                    t += 3

# ---------------------------------------------------------------- trees (river banks, yards, field edges)
trees = []


def free_spot(x, z, r):
    gx, gz = int(x - XMIN), int(z - ZMIN)
    if not (1 <= gx < GW - 1 and 1 <= gz < GH - 1):
        return False
    for ddx in (-1, 0, 1):
        for ddz in (-1, 0, 1):
            if occ[(gz + ddz) * GW + gx + ddx]:
                return False
    return clear_of_lines((x, z), r)


for r in rivers:
    band = (r["w"] / 2 + 3, r["w"] / 2 + 38) if r["cls"] == "river" else (4, 14)
    for a, b in zip(r["pts"], r["pts"][1:]):
        dx, dz = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dz)
        if L < 1:
            continue
        for _ in range(int(L / (4 if r["cls"] == "river" else 7))):
            t = rnd.random(); side = rnd.choice((-1, 1)); o = rnd.uniform(*band)
            x = a[0] + dx * t - dz / L * o * side
            z = a[1] + dz * t + dx / L * o * side
            if XMIN < x < XMAX and ZMIN < z < ZMAX and free_spot(x, z, 2.5):
                trees.append([round(x, 1), round(z, 1), round(rnd.uniform(3.2, 6.5), 1)])
                occ[int(z - ZMIN) * GW + int(x - XMIN)] = 2

# yard trees: anywhere close to houses but not on them
for hsx in houses[::2]:
    for _ in range(2):
        x, z = hsx[0] + rnd.uniform(-16, 16), hsx[1] + rnd.uniform(-16, 16)
        if free_spot(x, z, 2) and dist_to("road", (x, z)) < 45:
            trees.append([round(x, 1), round(z, 1), round(rnd.uniform(2.6, 5.2), 1)])
            occ[int(z - ZMIN) * GW + int(x - XMIN)] = 2

# a few clumps in the fields
for _ in range(220):
    x, z = rnd.uniform(XMIN + 20, XMAX - 20), rnd.uniform(ZMIN + 20, ZMAX - 20)
    if dist_to("road", (x, z)) < 60:
        continue
    for _ in range(rnd.randint(3, 9)):
        tx, tz = x + rnd.gauss(0, 7), z + rnd.gauss(0, 7)
        if free_spot(tx, tz, 2):
            trees.append([round(tx, 1), round(tz, 1), round(rnd.uniform(3, 6), 1)])


def rnd_pts(pts):
    return [[round(x, 1), round(z, 1)] for x, z in pts]


labels = [
    {"name": "NH-102 · Indo-Myanmar Road", "x": -240, "z": -560, "cat": "road"},
    {"name": "NH-102 · Indo-Myanmar Road", "x": 420, "z": 470, "cat": "road"},
    {"name": "MI Road", "x": -205, "z": 150, "cat": "road"},
    {"name": "MI Road", "x": -95, "z": 470, "cat": "road"},
    {"name": "Thoubal–Khunou Road", "x": 38, "z": -700, "cat": "road"},
    {"name": "Thoubal River", "x": 320, "z": -330, "cat": "river"},
    {"name": "Thoubal River", "x": -330, "z": 120, "cat": "river"},
]

out = {
    "origin": {"lat": LAT0, "lon": LON0},
    "extent": [XMIN, XMAX, ZMIN, ZMAX],
    "roads": [{"c": r["cls"], "w": r["w"], "b": 1 if r["bridge"] else 0, "p": rnd_pts(r["pts"])} for r in roads],
    "water": [{"c": r["cls"], "w": r["w"], "p": rnd_pts(r["pts"])} for r in rivers],
    "landmarks": [[round(v, 2) if isinstance(v, float) else v for v in L] for L in landmarks],
    "zones": [[round(v, 2) if isinstance(v, float) else v for v in Z] for Z in zones],
    "houses": houses,
    "palette": {"walls": WALLS, "roofs": ROOFS, "shopWalls": SHOP_WALL, "shopRoofs": SHOP_ROOF},
    "trees": trees,
    "places": places,
    "labels": labels,
}
os.makedirs(os.path.join(HERE, "src"), exist_ok=True)
with open(os.path.join(HERE, "src", "mapdata.json"), "w") as f:
    json.dump(out, f, separators=(",", ":"))
print(f"roads {len(roads)}  water {len(rivers)}  houses {len(houses)}  trees {len(trees)}  places {len(places)}")
for p in places:
    print(f"  {p['name']:34s} {p['x']:8.1f} {p['z']:8.1f}")

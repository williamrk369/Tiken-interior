"""Stage 4 – jersey textures in MakeHuman UV space, computed from the real jersey surface (bust cm).

Writes jersey_albedo.png / jersey_rough.png / jersey_height.png (8192², 16-bit height).
Red performance fabric with tone-on-tone wavy stripes, sweat-darkened patches, teal V-neck trim
with a thin red inner edge, and the projected graphics from decals.py.

usage: python3 -I jersey_tex.py jersey_mesh.npz decal_dir out_dir
"""
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import texgen as T  # noqa: E402

NPZ, DEC, OUT = sys.argv[1:4]
S = 8192
PPC = 60.0

RED = T.srgb_to_lin(np.array([156, 19, 33]) / 255.0)
TEAL = T.srgb_to_lin(np.array([22, 128, 116]) / 255.0)
TRIM_RED = T.srgb_to_lin(np.array([150, 18, 30]) / 255.0)

V_BOTTOM_Y, COLLAR_SIDE_Y, V_HALF_W, BACK_COLLAR_Y = 24.5, 32.0, 9.0, 30.6
TRIM_W, RED_EDGE = 1.5, 0.30


def neckline_h(x, z, z0):
    ax = np.abs(x)
    rise = np.maximum(ax - V_HALF_W, 0) * 4.0
    hf = V_BOTTOM_Y + (COLLAR_SIDE_Y - V_BOTTOM_Y) * np.minimum(ax / V_HALF_W, 1) + rise
    hb = BACK_COLLAR_Y + (COLLAR_SIDE_Y - BACK_COLLAR_Y) * (np.minimum(ax, V_HALF_W) / V_HALF_W) ** 2 + rise
    t = np.clip((z - (z0 - 2.5)) / 5.0, 0, 1)
    w = t * t * (3 - 2 * t)
    return w * hf + (1 - w) * hb, w


d = np.load(NPZ)
V, N, tri, tri_uv = d["V"], d["N"], d["tri"], d["tri_uv"]
z0 = float(d["neck_z0"])
print("rasterising", len(tri), "jersey triangles at", S)
mask, (P, Nn), _ = T.raster_uv(tri_uv, [V[tri], N[tri]], S)
Nn /= np.linalg.norm(Nn, axis=2, keepdims=True) + 1e-9
p = P[mask]
n = Nn[mask]
x, y, z = p[:, 0], p[:, 1], p[:, 2]
print("texels", len(p))

# ---------------------------------------------------------------- fabric base + wavy stripes
col = np.tile(RED, (len(p), 1)).astype(np.float32)
mott = T.fbm(p, 0.25, 3, seed=3)
col *= (0.93 + 0.12 * mott)[:, None]
s_coord = x + 0.55 * z * np.sign(x + 1e-6)
phase = (y + 0.45 * np.sin(2 * np.pi * s_coord / 7.0) + 0.12 * np.sin(2 * np.pi * s_coord / 2.9)) / 2.3
fr = np.abs(phase - np.round(phase))
line = 1 - T.smoothstep(0.035, 0.075, fr)          # ~2.5 mm glossy line
halo = 1 - T.smoothstep(0.075, 0.20, fr)
col *= (1 + 0.16 * line - 0.05 * (halo - line))[:, None]

# sweat-darkened patches
def blob(cx, cy, front, sx, sy):
    side = (n[:, 2] > -0.1) if front else (n[:, 2] < 0.1)
    return np.exp(-(((x - cx) / sx) ** 2 + ((y - cy) / sy) ** 2)) * side


sweat = (blob(0, 19.5, True, 5.5, 6.5) + 0.8 * blob(0, 26.5, False, 7.5, 4.5) + 0.7 * blob(0, 12, False, 4.5, 10)
         + 0.6 * blob(16.5, 15, True, 3.5, 4) + 0.6 * blob(-16.5, 15, True, 3.5, 4)
         + 0.5 * blob(9, 9, True, 5, 4) + 0.4 * blob(-9, 9, True, 5, 4))
edge_noise = T.fbm(p, 0.35, 4, seed=9)
sweat = np.clip(sweat * (0.55 + 0.9 * edge_noise) - 0.25, 0, 1)
sweat = T.smoothstep(0.0, 0.5, sweat)
col *= (1 - 0.30 * sweat)[:, None]

# ---------------------------------------------------------------- collar trim
h, wfront = neckline_h(x, z, z0)
slope_fac = wfront * (np.abs(x) < V_HALF_W) * (np.cos(np.arctan((COLLAR_SIDE_Y - V_BOTTOM_Y) / V_HALF_W)) - 1) + 1
dperp = (h - y) * slope_fac
trim = (dperp > -0.5) & (dperp < TRIM_W)
red_edge = trim & (dperp < RED_EDGE)
rib = np.sin(2 * np.pi * (x + z) / 0.22)
tcol = TEAL[None] * (0.95 + 0.06 * rib[:, None])
col = np.where(trim[:, None], tcol, col)
col = np.where(red_edge[:, None], TRIM_RED[None], col)

# ---------------------------------------------------------------- decals
def load_decal(name):
    im = np.asarray(Image.open(os.path.join(DEC, name + ".png")).convert("RGBA"), np.float32) / 255.0
    return im


def project(name, center, direction, up=(0, 1, 0), facing=0.30, depth=(-5.0, 6.0), flip_u=False):
    """Orthographic projection of an RGBA decal; returns (rgb_lin, alpha) per texel."""
    im = load_decal(name)
    H, W = im.shape[:2]
    dvec = np.asarray(direction, float)
    dvec /= np.linalg.norm(dvec)
    upv = np.asarray(up, float)
    upv = upv - dvec * (upv @ dvec)
    upv /= np.linalg.norm(upv)
    right = np.cross(upv, dvec)  # image +u (viewer's right when looking against dvec)
    rel = p - np.asarray(center, float)
    u = rel @ right
    v = rel @ upv
    dd = rel @ dvec
    if flip_u:
        u = -u
    px = u * PPC + W / 2
    py = -v * PPC + H / 2
    ok = (px >= 0) & (px < W - 1) & (py >= 0) & (py < H - 1) & ((n @ dvec) > facing) & (dd > depth[0]) & (dd < depth[1])
    rgb = np.zeros((len(p), 3), np.float32)
    a = np.zeros(len(p), np.float32)
    if ok.any():
        X, Y = px[ok], py[ok]
        x0, y0 = np.floor(X).astype(int), np.floor(Y).astype(int)
        fx, fy = (X - x0)[:, None], (Y - y0)[:, None]
        smp = (im[y0, x0] * (1 - fx) * (1 - fy) + im[y0, x0 + 1] * fx * (1 - fy) +
               im[y0 + 1, x0] * (1 - fx) * fy + im[y0 + 1, x0 + 1] * fx * fy)
        rgb[ok] = T.srgb_to_lin(smp[:, :3])
        a[ok] = smp[:, 3]
    return rgb, a


def surface_point(cx, cy, front=True):
    m = (np.abs(x - cx) < 0.6) & (np.abs(y - cy) < 0.6) & ((n[:, 2] > 0.2) if front else (n[:, 2] < -0.2))
    zz = z[m].max() if front else z[m].min()
    nn = n[m].mean(0)
    return np.array([cx, cy, zz]), nn / np.linalg.norm(nn)


decal_mask = np.zeros(len(p), np.float32)
layers = []
cC, nC = surface_point(12.5, 17.0)
dirC = nC * np.array([1, 0.35, 1])
layers.append(project("crest", cC, dirC))
cT, nT = surface_point(12.5, 12.2)
layers.append(project("match_text", cT, nT * np.array([1, 0.35, 1])))
cL, nL = surface_point(-8.5, 17.0)
layers.append(project("sport_mark", cL, nL * np.array([1, 0.35, 1])))
c7, _ = surface_point(0.0, 2.5)
layers.append(project("num7_front", c7, (0, 0, 1), facing=0.15))
# back
name_h = Image.open(os.path.join(DEC, "name_back.png")).height / PPC
cN, _ = surface_point(0.0, 24.0, front=False)
cN[1] = 24.0 - (0.5 - 0.36) * name_h
layers.append(project("name_back", cN, (0, 0, -1), facing=0.15))
cB, _ = surface_point(0.0, 3.0, front=False)
layers.append(project("num7_back", cB, (0, 0, -1), facing=0.15))
# right sleeve patch (figure's right = -X), outer-front of the upper arm
arm_m = (x < -18) & (np.abs(y - 14.0) < 0.6)
xo = x[arm_m].min()
cP = np.array([xo + 0.8, 14.0, z[arm_m][np.argmin(x[arm_m])] + 1.0])
layers.append(project("sleeve_patch", cP, (-1, 0, 0.45), facing=0.25, depth=(-3, 4)))
for rgb, a in layers:
    col = col * (1 - a[:, None]) + rgb * a[:, None]
    decal_mask = np.maximum(decal_mask, a)
print("decal texels", (decal_mask > 0.5).sum())

# ---------------------------------------------------------------- roughness / height
rough = 0.66 - 0.16 * line - 0.12 * sweat + 0.04 * (mott - 0.5)
rough = np.where(trim, 0.70, rough)
rough = rough * (1 - decal_mask) + 0.42 * decal_mask
knit = np.sin(2 * np.pi * (x + 0.7 * z) / 0.105) * np.sin(2 * np.pi * y / 0.085)
pores = T.vnoise(p, 9.0, seed=13)
hgt = 0.5 + 0.10 * knit + 0.06 * (pores - 0.5) + 0.10 * line
hgt = np.where(trim, 0.5 + 0.16 * rib + 0.08 * (dperp > RED_EDGE), hgt)
hgt = hgt * (1 - decal_mask) + (0.62 + 0.02 * knit) * decal_mask

A = np.zeros((S, S, 3), np.float32)
R = np.full((S, S), 0.66, np.float32)
Hh = np.full((S, S), 0.5, np.float32)
A[mask], R[mask], Hh[mask] = np.clip(col, 0, 1), np.clip(rough, 0.05, 1), np.clip(hgt, 0, 1)
os.makedirs(OUT, exist_ok=True)
T.save_rgb(os.path.join(OUT, "jersey_albedo.png"), T.dilate(A, mask))
T.save_gray(os.path.join(OUT, "jersey_rough.png"), T.dilate(R, mask))
T.save_gray(os.path.join(OUT, "jersey_height.png"), T.dilate(Hh, mask), 16)
print("done")

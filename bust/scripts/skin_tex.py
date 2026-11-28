"""Stage 2 – skin / hair textures in MakeHuman UV space (procedural, numpy).

Writes (all 4096², MakeHuman body UV layout):
  skin_albedo.png   olive-tan skin (recoloured CC0 MakeHuman skin), stubble, brows, lash line,
                    skin fade on the sides, dark wet hair on top, darkened mouth interior
  skin_rough.png    roughness (sweat sheen on forehead / nose / neck / chest, wet hair)
  skin_height.png   16-bit micro height for bump (pores, stubble, hair strands, droplets, smile lines)
  hair_disp.png     16-bit hair volume displacement, 0..HAIR_DISP_MAX cm along the normal

Feature placement uses the rest-pose (expression applied, unposed) head frame:
MakeHuman cm, origin at the midpoint of the eyeball centres, Y up, +Z forward, +X figure's left.

usage: python3 -I skin_tex.py body.npz mh_skin_diffuse.png out_dir
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import texgen as T  # noqa: E402

NPZ, SKIN_SRC, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
S = 4096
HAIR_DISP_MAX = 3.6  # cm (rest/MakeHuman scale)

# target skin albedo (sRGB) – olive / tanned Mediterranean
SKIN_TARGET = np.array([150, 104, 80]) / 255.0
HAIR_COL = T.srgb_to_lin(np.array([24, 17, 13]) / 255.0)
HAIR_HI = T.srgb_to_lin(np.array([52, 38, 28]) / 255.0)
STUBBLE_COL = T.srgb_to_lin(np.array([40, 33, 30]) / 255.0)

d = np.load(NPZ)
R, F, FT, VT = d["V_rest"], d["F"], d["FT"], d["VT"]
J = dict(zip(d["joint_names"], d["joint_rest"]))
E = (J["eye.L"] + J["eye.R"]) / 2
EX = abs(J["eye.L"][0] - E[0])

tris, ttris = T.triangulate(F, FT)
N = T.vertex_normals(R, tris)
print("rasterising", len(tris), "triangles at", S)
mask, (Pq, Nq), _ = T.raster_uv(VT[ttris], [(R - E)[tris], N[tris]], S)
Nq /= np.linalg.norm(Nq, axis=2, keepdims=True) + 1e-9
print("covered texels", mask.sum())

# work only on texels of the upper body (everything else keeps the recoloured base)
sel = mask & (Pq[:, :, 1] > -48)
q = Pq[sel]
n = Nq[sel]
x, y, z = q[:, 0], q[:, 1], q[:, 2]
ax = np.abs(x)
print("upper-body texels", len(q))

# ---------------------------------------------------------------- base skin colour
src = T.load_rgb_lin(SKIN_SRC, S)
fill = T.dilate(src, src.sum(2) > 0.02)
lum_mask = mask & (Pq[:, :, 1] > -40) & (Pq[:, :, 1] < 6) & (Pq[:, :, 2] > -2)
mean = fill[lum_mask].mean(0)
tgt = T.srgb_to_lin(SKIN_TARGET)
gain = tgt / mean
albedo = np.clip(fill * gain, 0, 1)
print("skin gain", gain.round(3))
A = albedo[sel]

# ---------------------------------------------------------------- regions (head frame)
theta = np.degrees(np.arctan2(x, z + 7.5))  # azimuth around head axis, 0 = front
at = np.abs(theta)
head = y > -9.5  # above the jaw line-ish (used with other tests)

# front hairline with a slight recession at the temples
hl = 7.5 + 0.55 * T.smoothstep(1.2, 4.2, ax)
# lower limit of the scalp (sideburn -> behind ear -> nape)
y_bottom = np.interp(at, [0, 50, 62, 80, 100, 135, 180], [hl.max(), 7.0, -1.2, -1.8, -3.2, -5.0, -5.6])
ear = (ax > 7.0) & (y > -4.9) & (y < 2.9) & (z > -12.3) & (z < -4.3)
ear_zone = (ax > 6.6) & (y > -5.6) & (y < 3.6) & (z > -13.0) & (z < -3.6)
front_scalp = (at < 52) & (y > hl)
side_scalp = (at >= 52) & (y > y_bottom)
scalp = (front_scalp | side_scalp) & ~ear & (y > -6.5)

# thick hair on top: |x| < ~5 strip from the hairline back to the crown
fs = 1 - T.smoothstep(5.8, 7.0, ax)
ff = np.where(z > -3.0, T.smoothstep(hl - 0.05, hl + 0.55, y), 1.0)
wb = T.smoothstep(-8.0, -11.5, z)
fb = 1 - wb * (1 - T.smoothstep(4.5, 7.8, y))
thick = np.clip(fs * ff * fb, 0, 1) * scalp
Tprof = np.interp(z, [-16, -11, -6, -1, 2], [1.2, 1.6, 2.3, 2.5, 2.9])
# clumps: elongated front-to-back, wet and spiky
cl1 = T.vnoise(np.c_[x * 1.25, y * 0.55, z * 0.42], 1.0, seed=3)
cl2 = T.vnoise(np.c_[x * 2.6, y * 1.1, z * 0.9], 1.0, seed=7)
clump = 0.62 + 0.38 * cl1 + 0.22 * (cl2 - 0.5)
hair_disp = Tprof * thick * clump
# soften the very edge of the cap so it blends into the fade
hair_disp *= T.smoothstep(0.0, 0.35, thick)
print("hair disp max", hair_disp.max())

# skin fade 0-3 mm: density rises from the scalp's lower edge upwards
g = T.smoothstep(y_bottom + 0.1, y_bottom + 5.0, y)
g = np.where(front_scalp, T.smoothstep(hl, hl + 0.12, y), g)
fade = np.clip(np.maximum(g * scalp, thick), 0, 1)
ear_soft = (T.smoothstep(6.4, 7.1, ax) * T.smoothstep(-5.8, -4.6, y) * (1 - T.smoothstep(2.3, 3.5, y))
            * T.smoothstep(-13.2, -11.8, z) * (1 - T.smoothstep(-4.9, -3.7, z)))
fade *= 1 - ear_soft

# beard stubble
beard_top = np.where(at < 50, -2.9 - 0.7 * T.smoothstep(0.5, 3.5, ax), np.interp(at, [50, 62, 80], [-2.4, -1.6, -1.9]))
beard = (1 - T.smoothstep(beard_top - 0.9, beard_top + 0.3, y)) * (at < 92)
beard *= T.smoothstep(-19.5, -15.0, y)  # fade down the neck
lips = ((x / 3.55) ** 2 + ((y + 7.25) / 1.35) ** 2 < 1.0) & (z > 0.2)
nose = (ax < 1.9) & (y > -4.9) & (z > 1.0)
mc = np.array([0.0, -7.2, -1.0])
mouth_in = (ax < 3.8) & (y < -5.0) & (y > -9.8) & (z < 2.6) & (z > -6.5) & (((q - mc) * n).sum(1) < -0.15)
beard = beard * ~lips * ~nose * ~mouth_in * ~ear_zone
beard = np.clip(beard, 0, 1)

# brows (arched), inner part thicker
u = np.clip((ax - 1.0) / 4.4, 0, 1)
brow_y = 2.05 + 0.55 * np.sin(np.pi * u ** 0.85) - 0.25 * u
brow_h = 1.10 - 0.55 * u
brow = (np.abs(y - brow_y) < brow_h / 2) & (ax > 0.9) & (ax < 5.5) & (z > -1.6) & (n[:, 2] > 0.1)
brow_soft = T.smoothstep(brow_h / 2 + 0.1, brow_h / 2 - 0.15, np.abs(y - brow_y)) * T.smoothstep(0.8, 1.3, ax) * \
    (1 - T.smoothstep(5.0, 5.6, ax)) * (z > -1.6) * (n[:, 2] > 0.1)

# closed-eye lash line
ue = (ax - EX) / 1.55
lash_y = -0.30 - 0.22 * ue ** 2
lash = (np.abs(ue) < 1.0) & (np.abs(y - lash_y) < 0.075) & (z > 0.3)
lash_soft = T.smoothstep(0.16, 0.05, np.abs(y - lash_y - 0.04)) * T.smoothstep(1.05, 0.85, np.abs(ue)) * (z > 0.3)

# sweat zones
forehead = (at < 55) & (y > 1.2) & (y < hl) & (z > -2.5)
neckchest = (y < -10.5) & (n[:, 2] > -0.2) & (at < 100)
cheeks = (at < 60) & (y < 0.5) & (y > -6) & (ax > 2.0)
sweat = np.clip(1.0 * forehead + 1.0 * nose + 0.8 * neckchest + 0.45 * cheeks, 0, 1)

# ---------------------------------------------------------------- micro detail
pores_d, _ = T.worley(q, 9.0, seed=11)           # ~1.1 mm cells
pores = 1 - T.smoothstep(0.0, 0.35, pores_d)       # pits
fine = T.fbm(q, 6.0, 3, seed=5)
stub_d, stub_r = T.worley(q, 16.0, seed=21)        # ~0.6 mm hair follicles
stub_dot = (1 - T.smoothstep(0.08, 0.28, stub_d)) * (stub_r > 0.25)
strand = T.vnoise(np.c_[x * 14.0, y * 3.0, z * 1.4], 1.0, seed=31)
strand2 = T.vnoise(np.c_[x * 30.0, y * 6.0, z * 3.0], 1.0, seed=37)
brow_str = T.vnoise(np.c_[x * 2.5, y * 16.0, z * 4.0], 1.0, seed=41)
drop_d, drop_r = T.worley(q, 2.3, seed=51)         # sweat droplets
drop_rad = 0.08 + 0.17 * drop_r
droplet = (1 - T.smoothstep(drop_rad * 0.5, drop_rad, drop_d)) * (drop_r > 0.55) * sweat

# smile lines / crow's feet: fan of creases at the outer eye corners
cf = np.zeros(len(q), np.float32)
for sgn in (-1, 1):
    cx = sgn * (EX + 1.75)
    dx, dy = x - cx, y + 0.35
    r = np.sqrt(dx ** 2 + dy ** 2)
    ang = np.arctan2(dy, dx * sgn)
    crease = np.abs(np.sin(ang * 4.5 + 0.6)) ** 6
    cf += crease * T.smoothstep(0.3, 0.8, r) * (1 - T.smoothstep(2.0, 3.0, r)) * (dx * sgn > -0.4) * (z > -4)

# ---------------------------------------------------------------- compose albedo
col = A.copy()
# closed lids: replace the source texture's painted eye detail with plain lid skin
eye_r = np.sqrt(((ax - EX) / 1.9) ** 2 + ((y + 0.25) / 1.05) ** 2)
lid = (1 - T.smoothstep(0.75, 1.0, eye_r)) * (z > -1.0)
lid_col = tgt * np.array([0.93, 0.86, 0.84])
col = col * (1 - lid[:, None]) + lid_col[None] * lid[:, None]
# clamp saturated red spots (nostril / lip-corner paint in the source) outside the lips and mouth
sat = (col[:, 0] - col[:, 1]) / (col[:, 0] + 1e-4)
redfix = T.smoothstep(0.62, 0.80, sat) * (~lips) * (~mouth_in)
col = col * (1 - redfix[:, None]) + (tgt * 0.8)[None] * redfix[:, None]
# subtle mottling and warmth
mott = T.fbm(q, 0.9, 3, seed=61)
col *= (0.92 + 0.16 * mott)[:, None]
red = np.clip(0.6 * nose + 0.35 * cheeks * T.smoothstep(-4.5, -1, y) + 0.4 * ear_zone, 0, 1)
col = col * (1 - 0.10 * red[:, None]) + red[:, None] * 0.10 * np.array([0.55, 0.18, 0.13])
# beard shadow
bstr = beard * (0.30 + 0.45 * stub_dot)
col = col * (1 - 0.55 * bstr[:, None]) + STUBBLE_COL * (0.55 * bstr[:, None])
# side fade (short hair over skin)
fd = fade * (1 - thick)
fstr = np.clip(fd * (0.55 + 0.6 * stub_dot), 0, 1)
col = col * (1 - 0.85 * fstr[:, None]) + STUBBLE_COL * 0.6 * (0.85 * fstr[:, None])
# top hair
hcol = HAIR_COL[None] * (1 - strand[:, None] * 0.6) + HAIR_HI[None] * (strand2[:, None] * 0.45)
hmix = T.smoothstep(0.02, 0.25, thick)
col = col * (1 - hmix[:, None]) + hcol * hmix[:, None]
# brows
bb = np.clip(brow_soft * (0.55 + 0.5 * brow_str), 0, 1)
col = col * (1 - 0.95 * bb[:, None]) + HAIR_COL * (0.95 * bb[:, None])
# lash line
col = col * (1 - 0.92 * lash_soft[:, None]) + HAIR_COL * (0.92 * lash_soft[:, None])
# mouth interior: darker, deep red
col[mouth_in] = col[mouth_in] * np.array([0.55, 0.32, 0.32])
albedo[sel] = np.clip(col, 0, 1)

# ---------------------------------------------------------------- roughness
rough = np.full((S, S), 0.48, np.float32)
rr = 0.56 + 0.08 * (fine - 0.5) - 0.17 * sweat
rr = rr * (1 - hmix) + (0.34 + 0.12 * strand) * hmix
rr = np.where(lips, 0.36, rr)
rr = np.where(mouth_in, 0.22, rr)
rr = rr * (1 - droplet) + 0.14 * droplet
rough[sel] = np.clip(rr, 0.04, 1)

# ---------------------------------------------------------------- micro height
hgt = np.full((S, S), 0.5, np.float32)
hh = 0.5 - 0.10 * pores * (1 - hmix) * (0.6 + 0.6 * sweat) + 0.04 * (fine - 0.5)
hh += 0.10 * stub_dot * np.clip(beard + fd, 0, 1)
hh += (0.22 * (strand - 0.5) + 0.12 * (strand2 - 0.5)) * hmix
hh += 0.10 * (brow_str - 0.5) * bb
hh -= 0.16 * cf
hh += 0.18 * droplet
hgt[sel] = np.clip(hh, 0, 1)

disp = np.zeros((S, S), np.float32)
disp[sel] = np.clip(hair_disp / HAIR_DISP_MAX, 0, 1)

# ---------------------------------------------------------------- pad + save
os.makedirs(OUT, exist_ok=True)
albedo = T.dilate(albedo, mask)
rough = T.dilate(rough, mask)
hgt = T.dilate(hgt, mask)
disp = T.dilate(disp, mask)
T.save_rgb(os.path.join(OUT, "skin_albedo.png"), albedo)
T.save_gray(os.path.join(OUT, "skin_rough.png"), rough)
T.save_gray(os.path.join(OUT, "skin_height.png"), hgt, 16)
T.save_gray(os.path.join(OUT, "hair_disp.png"), disp, 16)
np.savez_compressed(os.path.join(OUT, "skin_meta.npz"), hair_disp_max=HAIR_DISP_MAX, eye_rest=E)
print("done")

"""numpy helpers for texture generation: UV-space rasterisation, 3D noise, dilation, image io."""
import numpy as np
from PIL import Image
from scipy import ndimage


# --------------------------------------------------------------------------- rasterisation
def triangulate(F, FT):
    """(N,k) padded faces -> (M,3) triangles (fan), same for uv indices."""
    tris, ttris = [], []
    for f, t in zip(F, FT):
        f = [i for i in f if i >= 0]
        t = [i for i in t if i >= 0]
        for k in range(1, len(f) - 1):
            tris.append((f[0], f[k], f[k + 1]))
            ttris.append((t[0], t[k], t[k + 1]))
    return np.array(tris, np.int64), np.array(ttris, np.int64)


def raster_uv(tri_uv, tri_attrs, size):
    """Rasterise triangles in UV space.

    tri_uv:    (M,3,2) uv corners (0..1, v up)
    tri_attrs: list of (M,3,k) per-corner attributes
    returns mask (S,S) bool, list of (S,S,k) float32 arrays, tri id (S,S) int32 (row 0 = top, v=1)
    """
    S = size
    mask = np.zeros((S, S), bool)
    tid = -np.ones((S, S), np.int32)
    outs = [np.zeros((S, S, a.shape[2]), np.float32) for a in tri_attrs]
    # pixel centres: x = (i+.5)/S , v = 1-(j+.5)/S
    P = tri_uv.copy()
    P[:, :, 0] = P[:, :, 0] * S - 0.5
    P[:, :, 1] = (1.0 - P[:, :, 1]) * S - 0.5
    for m in range(len(P)):
        p = P[m]
        x0, y0 = np.floor(p.min(0)).astype(int)
        x1, y1 = np.ceil(p.max(0)).astype(int)
        x0, y0 = max(x0, 0), max(y0, 0)
        x1, y1 = min(x1, S - 1), min(y1, S - 1)
        if x1 < x0 or y1 < y0:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
        a, b, c = p
        den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(den) < 1e-12:
            continue
        w0 = ((b[1] - c[1]) * (xs - c[0]) + (c[0] - b[0]) * (ys - c[1])) / den
        w1 = ((c[1] - a[1]) * (xs - c[0]) + (a[0] - c[0]) * (ys - c[1])) / den
        w2 = 1 - w0 - w1
        e = -1e-4
        ins = (w0 >= e) & (w1 >= e) & (w2 >= e)
        if not ins.any():
            continue
        yy, xx = ys[ins], xs[ins]
        W = np.stack([w0[ins], w1[ins], w2[ins]], 1)
        mask[yy, xx] = True
        tid[yy, xx] = m
        for o, at in zip(outs, tri_attrs):
            o[yy, xx] = W @ at[m]
    return mask, outs, tid


def dilate(img, mask):
    """Fill pixels outside mask with the nearest inside value (seam padding)."""
    if mask.all():
        return img
    _, (iy, ix) = ndimage.distance_transform_edt(~mask, return_indices=True)
    return img[iy, ix]


def vertex_normals(V, tris):
    n = np.zeros_like(V)
    fn = np.cross(V[tris[:, 1]] - V[tris[:, 0]], V[tris[:, 2]] - V[tris[:, 0]])
    for k in range(3):
        np.add.at(n, tris[:, k], fn)
    return n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-12)


# --------------------------------------------------------------------------- noise
def _hash(ix, iy, iz, seed):
    h = (ix.astype(np.int64) * 73856093) ^ (iy.astype(np.int64) * 19349663) ^ (iz.astype(np.int64) * 83492791) ^ (seed * 2654435761)
    h = (h ^ (h >> 13)) * 1274126177
    h = h ^ (h >> 16)
    return (h & 0xFFFFFF).astype(np.float32) / float(0xFFFFFF)


def vnoise(P, freq, seed=0):
    """Smooth value noise in [0,1] at points P (N,3) with lattice frequency freq (cycles per unit)."""
    Q = P.astype(np.float64) * freq
    i = np.floor(Q).astype(np.int64)
    f = (Q - i).astype(np.float32)
    u = f * f * (3 - 2 * f)
    out = np.zeros(len(P), np.float32)
    for dx in (0, 1):
        wx = u[:, 0] if dx else 1 - u[:, 0]
        for dy in (0, 1):
            wy = u[:, 1] if dy else 1 - u[:, 1]
            for dz in (0, 1):
                wz = u[:, 2] if dz else 1 - u[:, 2]
                out += wx * wy * wz * _hash(i[:, 0] + dx, i[:, 1] + dy, i[:, 2] + dz, seed)
    return out


def fbm(P, freq, octaves=4, seed=0, gain=0.5, lac=2.0):
    s, a, tot = np.zeros(len(P), np.float32), 1.0, 0.0
    for o in range(octaves):
        s += a * vnoise(P, freq * lac ** o, seed + 17 * o)
        tot += a
        a *= gain
    return s / tot


def worley(P, freq, seed=0):
    """Distance to nearest jittered feature point (in cell units) + that point's random id."""
    Q = P.astype(np.float64) * freq
    i = np.floor(Q).astype(np.int64)
    best = np.full(len(P), 9.0, np.float32)
    rid = np.zeros(len(P), np.float32)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                cx, cy, cz = i[:, 0] + dx, i[:, 1] + dy, i[:, 2] + dz
                fx = cx + _hash(cx, cy, cz, seed)
                fy = cy + _hash(cx, cy, cz, seed + 1)
                fz = cz + _hash(cx, cy, cz, seed + 2)
                d = np.sqrt((Q[:, 0] - fx) ** 2 + (Q[:, 1] - fy) ** 2 + (Q[:, 2] - fz) ** 2).astype(np.float32)
                m = d < best
                best[m] = d[m]
                rid[m] = _hash(cx, cy, cz, seed + 3)[m]
    return best, rid


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# --------------------------------------------------------------------------- colour / io
def srgb_to_lin(c):
    c = np.asarray(c, np.float32)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lin_to_srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def save_rgb(path, lin_rgb):
    Image.fromarray((lin_to_srgb(lin_rgb) * 255 + 0.5).astype(np.uint8), "RGB").save(path)


def save_gray(path, g, bits=8):
    g = np.clip(g, 0, 1)
    if bits == 16:
        Image.fromarray((g * 65535 + 0.5).astype(np.uint16)).save(path)
    else:
        Image.fromarray((g * 255 + 0.5).astype(np.uint8), "L").save(path)


def load_rgb_lin(path, size=None):
    im = Image.open(path).convert("RGB")
    if size and im.size != (size, size):
        im = im.resize((size, size), Image.LANCZOS)
    return srgb_to_lin(np.asarray(im, np.float32) / 255.0)

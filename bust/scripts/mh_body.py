"""Stage 1 – build the posed, expressive body from the CC0 MakeHuman base mesh.

Pure numpy: reads the MakeHuman hm08 base mesh, shape targets, the default
skeleton and its skin weights (all CC0 data shipped with MPFB), then

  * mixes the macro targets (adult athletic male),
  * applies face / body shape targets (slim angular face, strong jaw, neck),
  * applies the facial expression units (eyes closed, wide open smile),
  * poses the skeleton with linear-blend skinning (head 40 deg back, arms down),
  * fits the teeth and eyeball proxies (MHCLO) to the deformed mesh.

Output: an .npz consumed by the Blender stage (build_bust.py).
Units: centimetres, MakeHuman axes (Y up, +Z = facing direction, +X = figure's left).

usage: python3 mh_body.py <mpfb_data_dir> <system_assets_dir> <out.npz>
"""
import gzip
import json
import os
import sys

import numpy as np

DATA, ASSETS, OUT = sys.argv[1], sys.argv[2], sys.argv[3]

# --------------------------------------------------------------------------- params
MACRO = dict(gender=1.0, age=0.60, muscle=0.88, weight=0.42, proportions=1.0)
RACE = dict(caucasian=0.80, african=0.08, asian=0.12)

SHAPE = {  # target path (relative to targets/) : weight
    "head/head-oval.target.gz": 0.35,
    "head/head-fat-decr.target.gz": 0.55,
    "head/head-scale-horiz-decr.target.gz": 0.15,
    "head/head-age-incr.target.gz": 0.15,
    "cheek/l-cheek-bones-incr.target.gz": 0.70,
    "cheek/r-cheek-bones-incr.target.gz": 0.70,
    "cheek/l-cheek-volume-decr.target.gz": 0.55,
    "cheek/r-cheek-volume-decr.target.gz": 0.55,
    "cheek/l-cheek-inner-decr.target.gz": 0.30,
    "cheek/r-cheek-inner-decr.target.gz": 0.30,
    "chin/chin-prominent-incr.target.gz": 0.35,
    "chin/chin-bones-incr.target.gz": 0.45,
    "chin/chin-width-incr.target.gz": 0.15,
    "chin/chin-height-incr.target.gz": 0.15,
    "nose/nose-hump-decr.target.gz": 0.40,
    "nose/nose-width1-decr.target.gz": 0.20,
    "nose/nose-point-width-decr.target.gz": 0.25,
    "nose/nose-scale-vert-incr.target.gz": 0.15,
    "eyebrows/eyebrows-trans-down.target.gz": 0.25,
    "neck/measure-neck-circ-incr.target.gz": 0.55,
    "neck/neck-scale-horiz-incr.target.gz": 0.25,
    "neck/measure-neck-height-incr.target.gz": 0.35,
    "torso/torso-muscle-pectoral-incr.target.gz": 0.55,
    "torso/torso-muscle-dorsi-incr.target.gz": 0.45,
    "torso/measure-shoulder-dist-decr.target.gz": 0.45,
    "mouth/mouth-scale-horiz-incr.target.gz": 0.25,
    "mouth/mouth-laugh-lines-in.target.gz": 0.4,
    "ears/l-ear-flap-incr.target.gz": 0.45,
    "ears/r-ear-flap-incr.target.gz": 0.45,
    "arms/l-upperarm-muscle-incr.target.gz": 0.4,
    "arms/r-upperarm-muscle-incr.target.gz": 0.4,
    "arms/l-upperarm-shoulder-muscle-incr.target.gz": 0.35,
    "arms/r-upperarm-shoulder-muscle-incr.target.gz": 0.35,
}

# bust frame: uniform scale so the head is 23.5 cm chin->skull, eye line at Y=50.5 cm
BUST_SCALE = 0.95
EYE_LINE_Y = 50.5

EXPRESSION = {  # expression unit : weight  (units/caucasian/<name>.target.gz)
    "eye-left-closure": 1.0,
    "eye-right-closure": 1.0,
    "eye-left-slit": 0.35,
    "eye-right-slit": 0.35,
    "mouth-open": 0.22,
    "mouth-corner-puller": 1.0,
    "mouth-upward-retraction": 0.90,
    "mouth-part-later": 0.20,
    "mouth-retraction": 0.25,
    "nose-left-elevation": 0.25,
    "nose-right-elevation": 0.25,
    "eyebrows-left-inner-up": 0.25,
    "eyebrows-right-inner-up": 0.25,
    "neck-platysma": 0.25,
}

# pose: bone -> (axis, degrees), rotation about rest-space world axes at the bone head.
# Tilting the face up is a negative rotation about +X.
POSE = {
    "neck01": ("x", -9.0),
    "neck02": ("x", -10.0),
    "neck03": ("x", -10.0),
    "head": ("x", -11.0),
    "clavicle.L": ("z", -6.0),
    "clavicle.R": ("z", 6.0),
    "upperarm01.L": ("z", -17.0),
    "upperarm01.R": ("z", 17.0),
}


# --------------------------------------------------------------------------- io
def load_obj(path):
    v, vt, faces, ftex, fgroup, groups = [], [], [], [], [], []
    g = None
    with open(path) as fh:
        for line in fh:
            if line.startswith("v "):
                v.append([float(x) for x in line.split()[1:4]])
            elif line.startswith("vt "):
                vt.append([float(x) for x in line.split()[1:3]])
            elif line.startswith("g "):
                g = line.split(None, 1)[1].strip()
                if g not in groups:
                    groups.append(g)
            elif line.startswith("f "):
                fi, ti = [], []
                for tok in line.split()[1:]:
                    parts = tok.split("/")
                    fi.append(int(parts[0]) - 1)
                    ti.append(int(parts[1]) - 1 if len(parts) > 1 and parts[1] else -1)
                faces.append(fi)
                ftex.append(ti)
                fgroup.append(groups.index(g) if g else -1)
    return np.array(v), np.array(vt) if vt else None, faces, ftex, np.array(fgroup), groups


def load_target(path):
    idx, d = [], []
    with gzip.open(path, "rt") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            p = line.split()
            idx.append(int(p[0]))
            d.append([float(p[1]), float(p[2]), float(p[3])])
    return np.array(idx, dtype=np.int64), np.array(d)


def apply_target(V, rel, w):
    if abs(w) < 1e-6:
        return
    path = os.path.join(DATA, "targets", rel)
    if not os.path.exists(path):
        print("  ! missing target", rel)
        return
    idx, d = load_target(path)
    if len(idx):
        V[idx] += w * d


# --------------------------------------------------------------------------- macros
def part_weights(name, value):
    """Return {label: weight} for one macro variable (MakeHuman's piecewise-linear mixing)."""
    out = {}
    if name == "gender":
        return {"female": 1.0 - value, "male": value}
    if name == "age":
        if value < 0.1875:
            t = value / 0.1875
            return {"baby": 1 - t, "child": t}
        if value < 0.5:
            t = (value - 0.1875) / (0.5 - 0.1875)
            return {"child": 1 - t, "young": t}
        t = (value - 0.5) / 0.5
        return {"young": 1 - t, "old": t}
    if name in ("muscle", "weight"):
        lo, mid, hi = ("minmuscle", "averagemuscle", "maxmuscle") if name == "muscle" else (
            "minweight", "averageweight", "maxweight")
        if value < 0.5:
            t = value / 0.5
            return {lo: 1 - t, mid: t}
        t = (value - 0.5) / 0.5
        return {mid: 1 - t, hi: t}
    if name == "proportions":
        if value < 0.5:
            return {"uncommonproportions": 1 - value / 0.5}
        return {"idealproportions": (value - 0.5) / 0.5}
    return out


def apply_macros(V):
    g = part_weights("gender", MACRO["gender"])
    a = part_weights("age", MACRO["age"])
    m = part_weights("muscle", MACRO["muscle"])
    w = part_weights("weight", MACRO["weight"])
    p = part_weights("proportions", MACRO["proportions"])
    tot = sum(RACE.values())
    for race, rw in RACE.items():
        for gk, gw in g.items():
            for ak, aw in a.items():
                apply_target(V, f"macrodetails/{race}-{gk}-{ak}.target.gz", rw / tot * gw * aw)
    for gk, gw in g.items():
        for ak, aw in a.items():
            for mk, mw in m.items():
                for wk, ww in w.items():
                    base = gw * aw * mw * ww
                    apply_target(V, f"macrodetails/universal-{gk}-{ak}-{mk}-{wk}.target.gz", base)
                    for pk, pw in p.items():
                        apply_target(V, f"macrodetails/proportions/{gk}-{ak}-{mk}-{wk}-{pk}.target.gz", base * pw)


# --------------------------------------------------------------------------- skeleton
def joint_pos(spec, V, groups_v):
    s = spec.get("strategy")
    if s == "CUBE":
        return V[groups_v["joint-" + spec["cube_name"].replace("joint-", "")]].mean(0)
    if s == "VERTEX":
        return V[spec["vertex_index"]]
    if s == "MEAN":
        return V[np.array(spec["vertex_indices"])].mean(0)
    dp = spec["default_position"]  # blender coords (x, -z, y)*0.1 -> MH dm
    return np.array([dp[0], dp[2], -dp[1]]) * 10.0


def rot(axis, deg):
    t = np.radians(deg)
    c, s = np.cos(t), np.sin(t)
    if axis == "x":
        return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    if axis == "y":
        return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def pose_mesh(V, groups_v):
    rig = json.load(open(os.path.join(DATA, "rigs/standard/rig.default.json")))
    wts = json.load(open(os.path.join(DATA, "rigs/standard/weights.default.json")))["weights"]
    heads = {b: joint_pos(rig[b]["head"], V, groups_v) for b in rig}
    world = {}

    def get(b):
        if b in world:
            return world[b]
        par = rig[b].get("parent")
        Mp = get(par) if par else np.eye(4)
        L = np.eye(4)
        if b in POSE:
            R = rot(*POSE[b])
            h = heads[b]
            L[:3, :3] = R
            L[:3, 3] = h - R @ h
        world[b] = Mp @ L
        return world[b]

    for b in rig:
        get(b)
    n = len(V)
    acc = np.zeros((n, 3))
    wsum = np.zeros(n)
    Vh = np.c_[V, np.ones(n)]
    for b, lst in wts.items():
        if b not in world or not lst:
            continue
        arr = np.array(lst)
        idx = arr[:, 0].astype(np.int64)
        w = arr[:, 1]
        M = world[b]
        acc[idx] += w[:, None] * (Vh[idx] @ M.T)[:, :3]
        wsum[idx] += w
    out = V.copy()
    m = wsum > 1e-8
    out[m] = acc[m] / wsum[m, None]
    return out, heads, world


# --------------------------------------------------------------------------- proxies
def fit_mhclo(mhclo_path, Vb):
    """MakeHuman clothes-proxy fitting: each proxy vertex = barycentric(base tri) + scaled offset."""
    refs, scales = [], {}
    obj_file = None
    reading = False
    with open(mhclo_path) as fh:
        for line in fh:
            t = line.split()
            if not t or line.startswith("#"):
                continue
            if t[0] in ("x_scale", "y_scale", "z_scale"):
                scales[t[0][0]] = (int(t[1]), int(t[2]), float(t[3]))
            elif t[0] == "obj_file":
                obj_file = t[1]
            elif t[0] == "verts":
                reading = True
            elif reading:
                if len(t) == 9 and t[0].lstrip("-").isdigit():
                    refs.append([float(x) for x in t])
                elif len(t) == 1 and t[0].isdigit():  # exact vertex
                    refs.append([float(t[0]), 0, 0, 1, 0, 0, 0, 0, 0])
                else:
                    reading = False
    refs = np.array(refs)
    i = refs[:, :3].astype(np.int64)
    w = refs[:, 3:6]
    o = refs[:, 6:9]
    sc = np.ones(3)
    for k, ax in (("x", 0), ("y", 1), ("z", 2)):
        if k in scales:
            a, b, d = scales[k]
            sc[ax] = abs(Vb[a, ax] - Vb[b, ax]) / d
    P = (w[:, 0:1] * Vb[i[:, 0]] + w[:, 1:2] * Vb[i[:, 1]] + w[:, 2:3] * Vb[i[:, 2]]) + o * sc
    pv, pvt, pf, pft, _, _ = load_obj(os.path.join(os.path.dirname(mhclo_path), obj_file))
    assert len(pv) == len(P), (len(pv), len(P))
    return P, pf, pft, pvt


# --------------------------------------------------------------------------- main
def main():
    V0, VT, F, FT, FG, groups = load_obj(os.path.join(DATA, "3dobjs/base.obj"))
    print("base verts", len(V0), "faces", len(F), "groups", len(groups))
    groups_v = {}
    for gi, gname in enumerate(groups):
        fidx = np.nonzero(FG == gi)[0]
        groups_v[gname] = np.unique(np.concatenate([np.array(F[k]) for k in fidx]))

    V = V0.copy()
    apply_macros(V)
    for rel, w in SHAPE.items():
        apply_target(V, rel, w)
    for unit, w in EXPRESSION.items():
        apply_target(V, f"expression/units/caucasian/{unit}.target.gz", w)

    # proxies are fitted in rest pose (MakeHuman does the same), then skinned with the body
    # by binding every proxy vertex to its nearest body vertices.
    teeth_P, teeth_F, teeth_FT, teeth_VT = fit_mhclo(os.path.join(ASSETS, "teeth/teeth_base/teeth_base.mhclo"), V)
    eyes_P, eyes_F, eyes_FT, eyes_VT = fit_mhclo(os.path.join(ASSETS, "eyes/high-poly/high-poly.mhclo"), V)

    Vp, heads, world = pose_mesh(V, groups_v)

    # carry proxies along with the head bone transform (teeth: upper ones ride the head, which
    # is what MakeHuman does when the jaw is unposed; mouth opening comes from the targets)
    Mh = world["head"]
    teeth_Pp = (np.c_[teeth_P, np.ones(len(teeth_P))] @ Mh.T)[:, :3]
    eyes_Pp = (np.c_[eyes_P, np.ones(len(eyes_P))] @ Mh.T)[:, :3]

    body_idx = groups.index("body")
    bf = [F[k] for k in np.nonzero(FG == body_idx)[0]]
    bft = [FT[k] for k in np.nonzero(FG == body_idx)[0]]

    def pack(faces):
        n = max(len(f) for f in faces)
        a = -np.ones((len(faces), n), dtype=np.int64)
        for k, f in enumerate(faces):
            a[k, :len(f)] = f
        return a

    S = 10.0  # MakeHuman decimetres -> centimetres
    posed_heads = {b: (world[b] @ np.r_[heads[b], 1.0])[:3] * S for b in heads}
    # bust transform (cm, origin = bottom-centre of the bust cut)
    eye = (posed_heads["eye.L"] + posed_heads["eye.R"]) / 2
    cut_y = eye[1] - EYE_LINE_Y / BUST_SCALE
    Vc = Vp * S
    sl = Vc[np.unique(np.concatenate([np.array(f) for f in bf]))]
    band = sl[(np.abs(sl[:, 1] - cut_y) < 1.0) & (np.abs(sl[:, 0]) < 14.0)]
    zc = 0.5 * (band[:, 2].min() + band[:, 2].max())
    offset = np.array([0.0, -cut_y * BUST_SCALE, -zc * BUST_SCALE])
    print("cut_y(MH cm)", round(cut_y, 2), "z centre", round(zc, 2))
    np.savez_compressed(
        OUT,
        V=Vp * S, V_rest=V * S, F=pack(bf), FT=pack(bft), VT=VT,
        teeth_V=teeth_Pp * S, teeth_F=pack(teeth_F), teeth_FT=pack(teeth_FT), teeth_VT=teeth_VT,
        eyes_V=eyes_Pp * S, eyes_F=pack(eyes_F),
        joint_names=np.array(list(posed_heads)), joint_pos=np.array(list(posed_heads.values())),
        joint_rest=np.array([heads[b] * S for b in posed_heads]),
        head_matrix=world["head"], bust_scale=BUST_SCALE, bust_offset=offset,
    )
    print("saved", OUT)


if __name__ == "__main__":
    main()

"""Landmark measurement of the stage-1 body against the bust spec.

Finds landmark vertices in the rest mesh, reads them in the posed mesh, and reports
heights relative to the eye line plus the transform that maps the body into bust space
(origin = bottom-centre of the bust, cm).

usage: python3 -I measure.py body.npz [eye_y_target=52]
"""
import json
import sys

import numpy as np

d = np.load(sys.argv[1])
V, R = d["V"], d["V_rest"]
J = dict(zip(d["joint_names"], d["joint_pos"]))
F = d["F"]
used = np.unique(F[F >= 0])
mask = np.zeros(len(V), bool)
mask[used] = True

eyeR = (J["eye.L"] + J["eye.R"]) / 2  # posed eye centre (joint ~ eyeball centre)
# rest-pose eye centre from the eyeball proxy is not stored; use rest landmarks relative to face
def pick(cond):
    idx = np.nonzero(cond & mask)[0]
    return idx


# rest frame helpers
er_rest_y = R[used, 1].max() - 13.0  # rough eye height in rest (cm below top of skull)
face = mask & (np.abs(R[:, 0]) < 0.6)
# nose tip: most forward midline vertex in the upper face
cand = np.nonzero(face & (R[:, 1] > er_rest_y - 9) & (R[:, 1] < er_rest_y + 1))[0]
nose = cand[np.argmax(R[cand, 2])]
# skull top
top = np.nonzero(mask)[0][np.argmax(np.where(mask, R[:, 1], -1e9))]
# chin (menton): lowest midline point of the jaw front
cand = np.nonzero(face & (R[:, 2] > R[nose, 2] - 5.5) & (R[:, 1] < R[nose, 1] - 5) & (R[:, 1] > R[nose, 1] - 15))[0]
chin = cand[np.argmin(R[cand, 1])]
# ears: outermost vertices around ear height, behind the face
cand = np.nonzero(mask & (R[:, 1] > R[nose, 1] - 6) & (R[:, 1] < R[nose, 1] + 6) & (R[:, 2] < R[nose, 2] - 8))[0]
earL = cand[np.argmax(R[cand, 0])]
earR = cand[np.argmin(R[cand, 0])]
# mouth centre: midline vertices between nose and chin closest to the opening (front-most gap)
cand = np.nonzero(face & (R[:, 1] < R[nose, 1] - 2.5) & (R[:, 1] > R[chin, 1] + 2))[0]

out = {}
def rep(name, p):
    out[name] = p.tolist()
    print(f"{name:14s} x={p[0]:7.2f}  y={p[1]:7.2f}  z={p[2]:7.2f}   dy_eye={p[1]-eyeR[1]:6.2f}")

rep("eyes", eyeR)
rep("nose_tip", V[nose])
rep("chin", V[chin])
rep("skull_top", V[top])
headv = np.nonzero(mask & (R[:, 1] > R[chin, 1]) & (R[:, 2] > R[earL, 2] - 12))[0]
rep("head_highest", V[headv[np.argmax(V[headv, 1])]])
rep("ear_L", V[earL])
rep("ear_R", V[earR])
for b in ("neck01", "head", "clavicle.L", "shoulder01.L", "upperarm01.L", "upperarm02.L", "lowerarm01.L"):
    rep(b, J[b])

# head angle: chin->skull_top in rest vs posed
def ang(a, b):
    v = b - a
    return np.degrees(np.arctan2(v[2], v[1]))
print("head axis tilt (deg from vertical, +=forward):  rest %.1f  posed %.1f" % (ang(R[chin], R[top]), ang(V[chin], V[top])))
print("head height chin->top (rest) %.2f cm" % np.linalg.norm(R[top] - R[chin]))
print("head width (rest, max |x| above chin) %.2f" % (2 * np.abs(R[mask & (R[:, 1] > R[chin, 1] + 4) & (R[:, 1] < R[top, 1]) & (R[:, 2] > R[earL, 2] - 6)][:, 0]).max()))

# cross sections of the posed mesh
for dy in (-20, -28, -30, -32, -40, -52):
    y = eyeR[1] + dy
    sl = V[mask & (np.abs(V[:, 1] - y) < 0.6)]
    if len(sl):
        print(f"slice dy={dy:4d}: width {sl[:,0].max()-sl[:,0].min():6.2f}  depth {sl[:,2].max()-sl[:,2].min():6.2f}  zmin {sl[:,2].min():6.2f} zmax {sl[:,2].max():6.2f}")
json.dump(dict(out, idx=dict(nose=int(nose), chin=int(chin), top=int(top), earL=int(earL), earR=int(earR))),
          open(sys.argv[1].replace(".npz", "_landmarks.json"), "w"), indent=1)

# ---- bust-space report
s, off = float(d["bust_scale"]), d["bust_offset"]
B = V * s + off
print("\nBUST SPACE (cm)")
for k in ("eyes", "nose_tip", "chin", "head_highest", "ear_L"):
    p = np.array(out[k]) * s + off
    print(f"  {k:12s} y={p[1]:6.2f} x={p[0]:6.2f} z={p[2]:6.2f}")
for y in (32, 24.5, 22, 21, 17, 12, 6, 0.5):
    sl = B[mask & (np.abs(B[:, 1] - y) < 0.4)]
    print(f"  Y={y:5.1f}: width {sl[:,0].max()-sl[:,0].min():6.2f}  z {sl[:,2].min():6.2f}..{sl[:,2].max():6.2f}")
up = B[mask & (B[:, 1] > 0)]
print("  overall above cut: x %.1f..%.1f  y %.1f..%.1f  z %.1f..%.1f" % (up[:,0].min(), up[:,0].max(), up[:,1].min(), up[:,1].max(), up[:,2].min(), up[:,2].max()))

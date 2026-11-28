"""Quick clay renders of the stage-1 body (for tuning shape / expression / pose).

usage: python3 preview_body.py body.npz out_prefix [head|bust]
"""
import sys

import bpy  # noqa: F401
import numpy as np

sys.path.insert(0, __import__("os").path.dirname(__file__))
import bl_util as U  # noqa: E402

npz, prefix = sys.argv[1], sys.argv[2]
mode = sys.argv[3] if len(sys.argv) > 3 else "head"
d = np.load(npz)
sc = U.reset_scene()
clay = U.simple_material("clay", (0.62, 0.48, 0.40), 0.55)
teeth_m = U.simple_material("teeth", (0.9, 0.9, 0.86), 0.25)
body = U.make_mesh("body", U.mh_to_bl(d["V"]), d["F"])
body.data.materials.append(clay)
sub = body.modifiers.new("sub", "SUBSURF")
sub.levels = sub.render_levels = 1
for p in body.data.polygons:
    p.use_smooth = True
t = U.make_mesh("teeth", U.mh_to_bl(d["teeth_V"]), d["teeth_F"])
t.data.materials.append(teeth_m)
e = U.make_mesh("eyes", U.mh_to_bl(d["eyes_V"]), d["eyes_F"])
e.data.materials.append(teeth_m)
J = dict(zip(d["joint_names"], d["joint_pos"]))
if mode == "head":
    c = U.mh_to_bl([J["head"] * 0.5 + (J["eye.L"] + J["eye.R"]) * 0.25])[0]
    U.setup_studio(sc, center=tuple(c))
    U.setup_cycles(sc, samples=24)
    U.render_views(sc, prefix, tuple(c), dist=0.9, views=("front", "left", "threequarter", "face"),
                   res=(520, 520))
else:
    c = U.mh_to_bl([J["neck01"]])[0]
    U.setup_studio(sc, center=tuple(c))
    U.setup_cycles(sc, samples=24)
    U.render_views(sc, prefix, tuple(c), dist=2.4, views=("front", "left", "back"), res=(520, 520))

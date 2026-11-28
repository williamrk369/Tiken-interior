"""Render the exported GLB (what users actually get) from the standard views.

usage: python3 render_glb.py model.glb out_prefix [views] [res] [samples]
"""
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bl_util as U  # noqa: E402

glb, prefix = sys.argv[1:3]
views = sys.argv[3].split(",") if len(sys.argv) > 3 else ["front", "left", "right", "back", "threequarter", "facecu"]
res = int(sys.argv[4]) if len(sys.argv) > 4 else 800
samples = int(sys.argv[5]) if len(sys.argv) > 5 else 64

sc = U.reset_scene()
bpy.ops.import_scene.gltf(filepath=glb)
ob = [o for o in sc.objects if o.type == "MESH"][0]
# restore skin SSS / jersey sheen that glTF cannot carry (render-only nicety)
for m in ob.data.materials:
    b = m.node_tree.nodes.get("Principled BSDF")
    if not b:
        continue
    if m.name.startswith("Skin"):
        b.inputs["Subsurface Weight"].default_value = 0.2
        b.inputs["Subsurface Radius"].default_value = (1.0, 0.38, 0.22)
        b.inputs["Subsurface Scale"].default_value = 0.004

U.setup_studio(sc, center=(0, 0, 0.30), world=0.10)
U.setup_cycles(sc, samples=samples)
sc.view_settings.view_transform = "Standard"
sc.view_settings.look = "None"
sc.view_settings.exposure = -0.35
# backdrop
bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, 0))
floor = bpy.context.active_object
floor.data.materials.append(U.simple_material("floor", (0.05, 0.05, 0.055), 0.6))

U.VIEWS["facecu"] = (0.0, -0.70, 0.71)
U.VIEWS["sidecu"] = (0.97, -0.25, 0.05)
outs = []
for v in views:
    if v == "facecu":
        outs += U.render_views(sc, prefix, (0, -0.045, 0.485), dist=0.62, views=(v,), res=(res, res))
    elif v == "sidecu":
        outs += U.render_views(sc, prefix, (0, -0.0, 0.47), dist=0.78, views=(v,), res=(res, res))
    else:
        outs += U.render_views(sc, prefix, (0, 0, 0.295), dist=2.15, views=(v,), res=(res, res))
from PIL import Image  # noqa: E402

ims = [Image.open(o) for o in outs]
W = Image.new("RGB", (res * len(ims), res))
for i, im in enumerate(ims):
    W.paste(im, (res * i, 0))
W.save(prefix + "_sheet.png")
print("sheet", prefix + "_sheet.png")

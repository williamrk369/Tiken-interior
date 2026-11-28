"""Preview renders of an intermediate .blend (quick materials per object name).

usage: python3 preview_blend.py file.blend out_prefix tex_dir [views,...] [res]
"""
import os
import sys

import bpy
import numpy as np  # noqa: F401

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bl_util as U  # noqa: E402

blend, prefix, tex = sys.argv[1:4]
views = sys.argv[4].split(",") if len(sys.argv) > 4 else ["front", "left", "back", "threequarter"]
res = int(sys.argv[5]) if len(sys.argv) > 5 else 560
bpy.ops.wm.open_mainfile(filepath=blend)
sc = bpy.context.scene


def img_mat(name, path, rough=0.45):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = bpy.data.images.load(path)
    nt.links.new(t.outputs[0], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough
    return m


for ob in sc.objects:
    if ob.type != "MESH" or ob.hide_render:
        continue
    ob.data.materials.clear()
    if ob.name == "Body":
        ob.data.materials.append(img_mat("skin", os.path.join(tex, "skin_albedo.png")))
    elif ob.name == "Jersey":
        p = os.path.join(tex, "jersey_albedo.png")
        ob.data.materials.append(img_mat("jer", p, 0.6) if os.path.exists(p) else U.simple_material("jer", (0.45, 0.02, 0.04), 0.6))
    elif ob.name == "Armband":
        ob.data.materials.append(U.simple_material("arm", (0.85, 0.85, 0.85), 0.6))
    else:
        ob.data.materials.append(U.simple_material("w", (0.85, 0.84, 0.8), 0.3))
    for p in ob.data.polygons:
        p.use_smooth = True

U.setup_studio(sc, center=(0, 0, 0.30))
U.setup_cycles(sc, samples=32)
center = (0, 0, 0.30)
dist = 2.1
outs = []
for v in views:
    if v == "facecu":
        U.VIEWS["facecu"] = (0.0, -0.75, 0.66)
        outs += U.render_views(sc, prefix, (0, -0.03, 0.47), dist=0.55, views=("facecu",), res=(res, res))
    elif v == "sidecu":
        U.VIEWS["sidecu"] = (0.95, -0.3, 0.1)
        outs += U.render_views(sc, prefix, (0.0, -0.0, 0.47), dist=0.75, views=("sidecu",), res=(res, res))
    else:
        outs += U.render_views(sc, prefix, center, dist=dist, views=(v,), res=(res, res))
from PIL import Image  # noqa: E402

ims = [Image.open(o) for o in outs]
W = Image.new("RGB", (res * len(ims), res))
for i, im in enumerate(ims):
    W.paste(im, (res * i, 0))
W.save(prefix + "_sheet.png")
print("sheet", prefix + "_sheet.png")

"""Shared Blender helpers (scene setup, mesh creation, preview renders)."""
import math

import bpy
import numpy as np
from mathutils import Vector


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.length_unit = "CENTIMETERS"
    return sc


def mh_to_bl(P_cm):
    """MakeHuman/cm (Y up, +Z front) -> Blender metres (Z up, -Y front)."""
    P = np.asarray(P_cm, dtype=np.float64) * 0.01
    return np.c_[P[:, 0], -P[:, 2], P[:, 1]]


def make_mesh(name, verts, faces, uvs=None, face_uv_idx=None, collection=None):
    """faces: (N, k) int array padded with -1 (tris + quads)."""
    me = bpy.data.meshes.new(name)
    flist = [[int(i) for i in f if i >= 0] for f in faces]
    me.from_pydata([tuple(v) for v in verts], [], flist)
    if uvs is not None and face_uv_idx is not None:
        uvl = me.uv_layers.new(name="UVMap")
        loop_uv = []
        for f in face_uv_idx:
            for i in f:
                if i >= 0:
                    loop_uv.append(uvs[i])
        uvl.data.foreach_set("uv", np.asarray(loop_uv, dtype=np.float32).ravel())
    me.validate()
    me.update()
    ob = bpy.data.objects.new(name, me)
    (collection or bpy.context.scene.collection).objects.link(ob)
    return ob


def simple_material(name, color, rough=0.5, metallic=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metallic
    return m


def look_at(ob, target):
    d = Vector(target) - ob.location
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def setup_studio(sc, center=(0, 0, 0.3), world=0.18):
    w = bpy.data.worlds.new("W")
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (world, world, world * 1.05, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 1.0
    sc.world = w
    cx, cy, cz = center
    for nm, loc, energy, size in (
        ("Key", (0.9, -1.1, 1.2), 110, 0.9),
        ("Fill", (-1.2, -0.7, 0.6), 35, 1.2),
        ("Rim", (-0.4, 1.3, 1.1), 120, 0.8),
        ("Top", (0.0, 0.0, 1.8), 35, 1.0),
    ):
        ld = bpy.data.lights.new(nm, "AREA")
        ld.energy = energy
        ld.size = size
        lo = bpy.data.objects.new(nm, ld)
        lo.location = (cx + loc[0], cy + loc[1], cz + loc[2])
        sc.collection.objects.link(lo)
        look_at(lo, center)


def setup_cycles(sc, res=(640, 640), samples=48):
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    try:
        sc.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = False
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"


VIEWS = {  # name: (camera offset direction, up-tilt)
    "front": (0.0, -1.0, 0.0),
    "left": (1.0, 0.0, 0.0),     # figure's left side -> camera on +X
    "right": (-1.0, 0.0, 0.0),
    "back": (0.0, 1.0, 0.0),
    "threequarter": (0.62, -0.78, 0.12),
    "face": (0.0, -0.55, 0.83),
}


def render_views(sc, out_prefix, center, dist=1.9, ortho_scale=None, views=("front", "left", "back"),
                 lens=85, res=(640, 640)):
    cam_d = bpy.data.cameras.new("Cam")
    cam_d.lens = lens
    if ortho_scale:
        cam_d.type = "ORTHO"
        cam_d.ortho_scale = ortho_scale
    cam = bpy.data.objects.new("Cam", cam_d)
    sc.collection.objects.link(cam)
    sc.camera = cam
    sc.render.resolution_x, sc.render.resolution_y = res
    outs = []
    for v in views:
        d = Vector(VIEWS[v]).normalized()
        cam.location = Vector(center) + d * dist
        look_at(cam, center)
        sc.render.filepath = f"{out_prefix}_{v}.png"
        bpy.ops.render.render(write_still=True)
        outs.append(sc.render.filepath)
    return outs

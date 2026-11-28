"""Stage 5 – union, remesh, unwrap, bake 4K PBR maps, export GLB / FBX / OBJ.

usage: python3 bake_export.py geo.blend tex_dir out_dir [voxel_mm=1.6] [tex_size=4096]
"""
import os
import sys
import time

import bpy  # noqa: I001
import bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

BLEND, TEX, OUT = sys.argv[1:4]
VOXEL = float(sys.argv[4]) * 0.001 if len(sys.argv) > 4 else 0.0016
TS = int(sys.argv[5]) if len(sys.argv) > 5 else 4096
NAME = "footballer_bust"
os.makedirs(OUT, exist_ok=True)
TEXOUT = os.path.join(OUT, "textures")
os.makedirs(TEXOUT, exist_ok=True)
t0 = time.time()


def log(*a):
    print(f"[{time.time() - t0:7.1f}s]", *a, flush=True)


bpy.ops.wm.open_mainfile(filepath=BLEND)
sc = bpy.context.scene
src_names = ["Body", "Jersey", "Armband", "Teeth"]
srcs = [sc.objects[n] for n in src_names]


def select_only(obs, active=None):
    bpy.ops.object.select_all(action="DESELECT")
    for o in obs:
        o.hide_set(False)
        o.select_set(True)
    bpy.context.view_layer.objects.active = active or obs[0]


# ---------------------------------------------------------------- source materials (for baking)
def img_node(nt, path, non_color=False):
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = bpy.data.images.load(path, check_existing=True)
    if non_color:
        t.image.colorspace_settings.name = "Non-Color"
    t.interpolation = "Cubic"
    return t


def textured_source(name, prefix, bump_dist, sss=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    a = img_node(nt, os.path.join(TEX, prefix + "_albedo.png"))
    r = img_node(nt, os.path.join(TEX, prefix + "_rough.png"), True)
    h = img_node(nt, os.path.join(TEX, prefix + "_height.png"), True)
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Distance"].default_value = bump_dist
    bump.inputs["Strength"].default_value = 1.0
    nt.links.new(a.outputs[0], b.inputs["Base Color"])
    nt.links.new(r.outputs[0], b.inputs["Roughness"])
    nt.links.new(h.outputs[0], bump.inputs["Height"])
    nt.links.new(bump.outputs[0], b.inputs["Normal"])
    return m


def flat_source(name, rgb, rough, bump_scale=0.0, bump_dist=0.0002):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    if bump_scale:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        wv = nt.nodes.new("ShaderNodeTexWave")
        wv.inputs["Scale"].default_value = bump_scale
        wv.inputs["Distortion"].default_value = 2.0
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Distance"].default_value = bump_dist
        nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
        nt.links.new(wv.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs[0], b.inputs["Normal"])
    return m


body, jersey, armband, teeth = srcs
for o in srcs:
    o.data.materials.clear()
body.data.materials.append(textured_source("src_skin", "skin", 0.00035))
jersey.data.materials.append(textured_source("src_jersey", "jersey", 0.00025))
jersey.data.materials.append(flat_source("src_jersey_edge", (0.30, 0.012, 0.02), 0.7))
# boolean-cut neck edge faces carry no UVs -> give them the trim edge colour
uvs = jersey.data.uv_layers[0].data
for p in jersey.data.polygons:
    if all(uvs[li].uv.length < 1e-6 for li in p.loop_indices):
        p.material_index = 1
armband.data.materials.append(flat_source("src_armband", (0.80, 0.80, 0.78), 0.58, bump_scale=900, bump_dist=0.00015))
teeth.data.materials.append(flat_source("src_teeth", (0.82, 0.80, 0.73), 0.32))
for o in srcs:
    for p in o.data.polygons:
        p.use_smooth = True

# ---------------------------------------------------------------- union -> voxel remesh -> flat base -> remesh
dups = []
for o in srcs:
    d = o.copy()
    d.data = o.data.copy()
    sc.collection.objects.link(d)
    dups.append(d)
select_only(dups)
bpy.ops.object.join()
uni = bpy.context.active_object
uni.name = NAME
uni.data.materials.clear()
uni.vertex_groups.clear()  # leftover "jersey" group from the body (weights of 1.0000001 fail mesh.validate)
for a in list(uni.data.uv_layers):
    uni.data.uv_layers.remove(a)
log("joined faces", len(uni.data.polygons))


def voxel(ob, size):
    ob.data.remesh_voxel_size = size
    ob.data.remesh_voxel_adaptivity = 0.0
    ob.data.use_remesh_fix_poles = True
    select_only([ob])
    bpy.ops.object.voxel_remesh()


voxel(uni, VOXEL)
log("remesh 1 faces", len(uni.data.polygons))
bm = bmesh.new()
bm.from_mesh(uni.data)
geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, 0), plane_no=(0, 0, 1), clear_inner=True)
bnd = [e for e in bm.edges if e.is_boundary]
bmesh.ops.holes_fill(bm, edges=bnd, sides=0)
bm.to_mesh(uni.data)
bm.free()
voxel(uni, VOXEL)
log("remesh 2 faces", len(uni.data.polygons))
FINAL_VOXEL = float(os.environ.get("BUST_FINAL_VOXEL_MM", "2.35")) * 0.001
voxel(uni, FINAL_VOXEL)
log("final remesh faces", len(uni.data.polygons))
# flatten the base: vertices on the bottom face snap to z = 0
uni.data.update()
V = np.zeros(len(uni.data.vertices) * 3)
uni.data.vertices.foreach_get("co", V)
V = V.reshape(-1, 3)
Nv = np.zeros(len(uni.data.vertices) * 3)
uni.data.vertices.foreach_get("normal", Nv)
Nv = Nv.reshape(-1, 3)
base_v = (V[:, 2] < 0.0025) & (Nv[:, 2] < -0.6)
V[base_v, 2] = 0.0
V[:, 2] = np.maximum(V[:, 2], 0.0)
uni.data.vertices.foreach_set("co", V.ravel())
uni.data.update()

# drop tiny floating shells (keep anything bigger than 200 faces)
bm = bmesh.new()
bm.from_mesh(uni.data)
bm.faces.ensure_lookup_table()
seen, shells = set(), []
for f in bm.faces:
    if f.index in seen:
        continue
    stack, comp = [f], []
    seen.add(f.index)
    while stack:
        g = stack.pop()
        comp.append(g)
        for e in g.edges:
            for h in e.link_faces:
                if h.index not in seen:
                    seen.add(h.index)
                    stack.append(h)
    shells.append(comp)
def shell_volume(c):
    vol = 0.0
    for f in c:
        vs = [v.co for v in f.verts]
        for k in range(1, len(vs) - 1):
            vol += vs[0].dot(vs[k].cross(vs[k + 1])) / 6.0
    return vol


vols = [shell_volume(c) for c in shells]
small = []
for c, vv in zip(shells, vols):
    cc = sum((f.calc_center_median() for f in c), Vector()) / len(c)
    if len(c) < 200 or vv < 0:
        small += c
    if len(c) > 200:
        log("  shell", len(c), "vol cm3 %.0f" % (vv * 1e6), "centre cm", [round(v * 100, 1) for v in cc])
log("shells", [len(c) for c in sorted(shells, key=len, reverse=True)][:6], "dropping", len(small))
if small:
    bmesh.ops.delete(bm, geom=small, context="FACES")
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
bm.to_mesh(uni.data)
bm.free()
for p in uni.data.polygons:
    p.use_smooth = True

# ---------------------------------------------------------------- material regions on the final mesh
dg = bpy.context.evaluated_depsgraph_get()
bvhs = [BVHTree.FromObject(o.evaluated_get(dg), dg) for o in srcs]
region = np.zeros(len(uni.data.polygons), np.int8)
for p in uni.data.polygons:
    c = p.center
    best, bi = 1e9, 0
    for k, b in enumerate(bvhs):
        r = b.find_nearest(c, 0.01)
        if r[0] is not None and r[3] < best:
            best, bi = r[3], k
    region[p.index] = bi
    if p.normal.z < -0.95 and p.center.z < 0.002:
        region[p.index] = 4
log("regions", np.bincount(region, minlength=5))

# ---------------------------------------------------------------- UV unwrap
# Smart-project a smoothed twin (the voxel surface's normals are noisy -> confetti islands) and copy its
# UVs loop-for-loop. Projection UVs cannot fold over themselves the way an angle-based unwrap can in deep
# areas such as the mouth.
twin = uni.copy()
twin.data = uni.data.copy()
sc.collection.objects.link(twin)
m = twin.modifiers.new("relax", "SMOOTH")
m.factor = 1.0
m.iterations = 30
select_only([twin])
bpy.ops.object.modifier_apply(modifier="relax")
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.003, area_weight=0.0, correct_aspect=True)
bpy.ops.object.mode_set(mode="OBJECT")
uvbuf = np.zeros(len(twin.data.loops) * 2, np.float32)
twin.data.uv_layers[0].data.foreach_get("uv", uvbuf)
bpy.data.objects.remove(twin, do_unlink=True)
uvl = uni.data.uv_layers.new(name="UVMap")
uvl.data.foreach_set("uv", uvbuf)
select_only([uni])
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="DESELECT")
bpy.ops.uv.select_all(action="DESELECT")
bpy.ops.uv.select_overlap()
bpy.ops.object.mode_set(mode="OBJECT")
n_over = sum(1 for p in uni.data.polygons if p.select)
log("unwrapped; faces in overlapping UV regions:", n_over)

# ---------------------------------------------------------------- bake
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.render.bake.use_selected_to_active = True
sc.render.bake.use_cage = False
sc.render.bake.cage_extrusion = 0.0018
sc.render.bake.max_ray_distance = 0.010
sc.render.bake.margin = 24
sc.render.bake.margin_type = "EXTEND"

bake_mat = bpy.data.materials.new("bake_target")
bake_mat.use_nodes = True
uni.data.materials.append(bake_mat)
bnodes = bake_mat.node_tree.nodes


def new_image(name, size, non_color, float_buf=False):
    im = bpy.data.images.new(name, size, size, alpha=False, float_buffer=float_buf)
    if non_color:
        im.colorspace_settings.name = "Non-Color"
    return im


def bake(kind, img, selected=True, samples=1, pass_filter=None):
    for n in bnodes:
        n.select = False
    tn = bnodes.get("bake_img") or bnodes.new("ShaderNodeTexImage")
    tn.name = "bake_img"
    tn.image = img
    tn.select = True
    bnodes.active = tn
    sc.cycles.samples = samples
    sc.render.bake.use_selected_to_active = selected
    if selected:
        select_only(srcs + [uni], active=uni)
    else:
        select_only([uni])
    kw = {"type": kind}
    if pass_filter:
        kw["pass_filter"] = pass_filter
    bpy.ops.object.bake(**kw)
    log("baked", kind, img.name)


img_col = new_image(NAME + "_basecolor", TS, False)
bake("DIFFUSE", img_col, pass_filter={"COLOR"})
img_rough = new_image(NAME + "_roughness", TS, True)
bake("ROUGHNESS", img_rough)
img_nrm = new_image(NAME + "_normal", TS, True, float_buf=True)
sc.render.bake.normal_space = "TANGENT"
bake("NORMAL", img_nrm)
# AO from the final mesh itself (lower res, upsampled)
AO_TS = TS // 2
img_ao = new_image(NAME + "_ao", AO_TS, True)
sc.world = sc.world or bpy.data.worlds.new("W")
for o in srcs:
    o.hide_render = True
bake("AO", img_ao, selected=False, samples=96)
for o in srcs:
    o.hide_render = False


def to_np(img):
    a = np.zeros(img.size[0] * img.size[1] * 4, np.float32)
    img.pixels.foreach_get(a)
    return a.reshape(img.size[1], img.size[0], 4)[::-1]  # top row first


from PIL import Image  # noqa: E402
from scipy import ndimage  # noqa: E402

col = to_np(img_col)[:, :, :3]          # already display-referred (sRGB image)
rough = to_np(img_rough)[:, :, 0]
nrm = to_np(img_nrm)[:, :, :3]
ao = to_np(img_ao)[:, :, 0]
ao = ndimage.gaussian_filter(ao, 1.0)
ao = np.asarray(Image.fromarray((np.clip(ao, 0, 1) * 255).astype(np.uint8)).resize((TS, TS), Image.BICUBIC), np.float32) / 255
ao = 0.35 + 0.65 * ao  # keep AO gentle (the renderer adds its own occlusion)
Image.fromarray((np.clip(col, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(TEXOUT, NAME + "_basecolor.jpg"), quality=94)
Image.fromarray((np.clip(nrm, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(TEXOUT, NAME + "_normal.png"), optimize=True)
orm = np.stack([ao, rough, np.zeros_like(rough)], 2)
Image.fromarray((np.clip(orm, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(TEXOUT, NAME + "_orm.jpg"), quality=94)
Image.fromarray((np.clip(rough, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(TEXOUT, NAME + "_roughness.jpg"), quality=94)
Image.fromarray((np.clip(ao, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(TEXOUT, NAME + "_ao.jpg"), quality=94)
log("textures written")

# ---------------------------------------------------------------- final materials (3 slots share one texture set)
for o in srcs:
    o.hide_set(False)
uni.data.materials.clear()


def gltf_settings_group():
    g = bpy.data.node_groups.get("glTF Material Output")
    if g:
        return g
    g = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
    g.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    g.interface.new_socket("Thickness", in_out="INPUT", socket_type="NodeSocketFloat")
    return g


def final_material(name, sss=0.0, sheen=0.0, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexImage")
    tc.image = bpy.data.images.load(os.path.join(TEXOUT, NAME + "_basecolor.jpg"), check_existing=True)
    to = nt.nodes.new("ShaderNodeTexImage")
    to.image = bpy.data.images.load(os.path.join(TEXOUT, NAME + "_orm.jpg"), check_existing=True)
    to.image.colorspace_settings.name = "Non-Color"
    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.image = bpy.data.images.load(os.path.join(TEXOUT, NAME + "_normal.png"), check_existing=True)
    tn.image.colorspace_settings.name = "Non-Color"
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(tc.outputs[0], b.inputs["Base Color"])
    nt.links.new(to.outputs[0], sep.inputs[0])
    nt.links.new(sep.outputs[1], b.inputs["Roughness"])
    nt.links.new(sep.outputs[2], b.inputs["Metallic"])
    nt.links.new(tn.outputs[0], nm.inputs["Color"])
    nt.links.new(nm.outputs[0], b.inputs["Normal"])
    grp = nt.nodes.new("ShaderNodeGroup")
    grp.node_tree = gltf_settings_group()
    nt.links.new(sep.outputs[0], grp.inputs["Occlusion"])
    if sss:
        b.inputs["Subsurface Weight"].default_value = sss
        b.inputs["Subsurface Radius"].default_value = (1.0, 0.38, 0.22)
        b.inputs["Subsurface Scale"].default_value = 0.004
    if sheen:
        b.inputs["Sheen Weight"].default_value = sheen
        b.inputs["Sheen Roughness"].default_value = 0.4
    if coat:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.1
    return m


uni.data.materials.append(final_material("Skin", sss=0.22))
uni.data.materials.append(final_material("Jersey", sheen=0.15))
uni.data.materials.append(final_material("Teeth"))
base_m = bpy.data.materials.new("Base")
base_m.use_nodes = True
base_m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.03, 0.03, 0.032, 1)
base_m.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.8
uni.data.materials.append(base_m)
slot = {0: 0, 1: 1, 2: 1, 3: 2, 4: 3}
mi = np.array([slot[int(r)] for r in region], np.int32)
uni.data.polygons.foreach_set("material_index", mi)
uni.data.update()

# ---------------------------------------------------------------- stats
bm = bmesh.new()
bm.from_mesh(uni.data)
nonman = sum(1 for e in bm.edges if not e.is_manifold)
bnd = sum(1 for e in bm.edges if e.is_boundary)
quads = sum(1 for f in bm.faces if len(f.verts) == 4)
bm.free()
V = np.zeros(len(uni.data.vertices) * 3)
uni.data.vertices.foreach_get("co", V)
V = V.reshape(-1, 3) * 100
log(f"FINAL faces={len(uni.data.polygons)} quads={quads} verts={len(uni.data.vertices)} non-manifold edges={nonman} boundary={bnd}")
log("bbox cm  x %.2f..%.2f  y(depth) %.2f..%.2f  z(up) %.2f..%.2f" % (V[:, 0].min(), V[:, 0].max(), V[:, 1].min(), V[:, 1].max(), V[:, 2].min(), V[:, 2].max()))

# ---------------------------------------------------------------- export
for o in list(sc.objects):
    if o is not uni:
        bpy.data.objects.remove(o, do_unlink=True)
uni.location = (0, 0, 0)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, NAME + ".blend"))
select_only([uni])
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, NAME + ".glb"), export_format="GLB", use_selection=True,
                          export_image_format="AUTO", export_tangents=True, export_yup=True)
log("glb")
bpy.ops.export_scene.fbx(filepath=os.path.join(OUT, NAME + ".fbx"), use_selection=True, path_mode="RELATIVE",
                         embed_textures=False, axis_forward="-Z", axis_up="Y", apply_unit_scale=True,
                         apply_scale_options="FBX_SCALE_UNITS", mesh_smooth_type="OFF", use_tspace=True)
log("fbx")
bpy.ops.wm.obj_export(filepath=os.path.join(OUT, NAME + ".obj"), export_selected_objects=True, global_scale=100.0,
                      forward_axis="NEGATIVE_Z", up_axis="Y", export_materials=True, export_pbr_extensions=True,
                      path_mode="RELATIVE", export_normals=True, export_uv=True, export_triangulated_mesh=False)
# Blender's MTL writer cannot see the roughness inside the packed ORM map: add explicit PBR lines
mtl = os.path.join(OUT, NAME + ".mtl")
lines = open(mtl).read().split("\n")
outl = []
for ln in lines:
    outl.append(ln)
    if ln.startswith("map_Bump"):
        outl.append("norm textures/" + NAME + "_normal.png")
        outl.append("map_Pr textures/" + NAME + "_roughness.jpg")
        outl.append("map_Ka textures/" + NAME + "_ao.jpg")
open(mtl, "w").write("\n".join(outl))
log("obj done")

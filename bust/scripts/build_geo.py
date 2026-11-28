"""Stage 3 – Blender geometry: body (subdivided, hair volume), teeth, jersey (V-neck), armband.

Everything is placed in bust space: origin = bottom-centre of the bust, Blender metres,
Z up, -Y = front (glTF/OBJ exports convert to +Y up / +Z front).

usage: python3 build_geo.py body.npz tex_dir out.blend jersey_mesh.npz
"""
import os
import sys

import bpy  # noqa: I001  (bpy must be imported before bmesh/mathutils)
import bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bl_util as U  # noqa: E402

NPZ, TEX, OUT_BLEND, OUT_JERSEY = sys.argv[1:5]
d = np.load(NPZ)
S_ = float(d["bust_scale"])
OFF = d["bust_offset"]
meta = np.load(os.path.join(TEX, "skin_meta.npz"))
E_rest = meta["eye_rest"]

# ---------------------------------------------------------------- spec constants (bust cm)
V_BOTTOM_Y, COLLAR_SIDE_Y, V_HALF_W = 24.5, 32.0, 9.0
BACK_COLLAR_Y = 30.6
NECK_Z0 = 0.8
TRIM_W = 1.5
JERSEY_OFFSET = 0.30      # cm air gap / fabric offset from skin
JERSEY_THICK = 0.55       # cm solid thickness (inward)
ARMBAND_W = 6.0
ARMBAND_CENTER_Y = 7.2


def to_bust(Pmh_cm):
    return Pmh_cm * S_ + OFF


def bust_to_bl(P):
    P = np.asarray(P, np.float64)
    return np.c_[P[:, 0], -P[:, 2], P[:, 1]] * 0.01


def bl_to_bust(P):
    P = np.asarray(P, np.float64) * 100.0
    return np.c_[P[:, 0], P[:, 2], -P[:, 1]]


def neckline_h(x, z):
    """Height (bust cm) of the shirt's neck edge at plan position (x, z)."""
    ax = np.abs(x)
    rise = np.maximum(ax - V_HALF_W, 0) * 4.0
    hf = V_BOTTOM_Y + (COLLAR_SIDE_Y - V_BOTTOM_Y) * np.minimum(ax / V_HALF_W, 1) + rise
    hb = BACK_COLLAR_Y + (COLLAR_SIDE_Y - BACK_COLLAR_Y) * (np.minimum(ax, V_HALF_W) / V_HALF_W) ** 2 + rise
    t = np.clip((z - (NECK_Z0 - 2.5)) / 5.0, 0, 1)
    w = t * t * (3 - 2 * t)
    return w * hf + (1 - w) * hb


def mesh_arrays(ob):
    me = ob.data
    V = np.zeros(len(me.vertices) * 3)
    me.vertices.foreach_get("co", V)
    return V.reshape(-1, 3)


def set_verts(ob, V):
    ob.data.vertices.foreach_set("co", np.asarray(V, np.float64).ravel())
    ob.data.update()


def apply_all(ob):
    bpy.context.view_layer.objects.active = ob
    for m in list(ob.modifiers):
        bpy.ops.object.modifier_apply(modifier=m.name)


sc = U.reset_scene()

# ---------------------------------------------------------------- body
Vb = to_bust(d["V"])
Vr = d["V_rest"]
F = d["F"]
keep = np.array([(Vb[[i for i in f if i >= 0], 1] > -10).any() for f in F])
Fk = F[keep]
FTk = d["FT"][keep]
body = U.make_mesh("Body", bust_to_bl(Vb), Fk, d["VT"], FTk)
# drop loose vertices (rest of the full body)
bm = bmesh.new()
bm.from_mesh(body.data)
loose = [v for v in bm.verts if not v.link_faces]
bmesh.ops.delete(bm, geom=loose, context="VERTS")
# close the openings left below the bust (the voxel union needs closed volumes)
bnd = [e for e in bm.edges if e.is_boundary]
bmesh.ops.holes_fill(bm, edges=bnd, sides=0)
print("body boundary edges filled:", len(bnd), "remaining:", sum(1 for e in bm.edges if e.is_boundary))
bm.to_mesh(body.data)
bm.free()
# vertex group for the jersey region: below Y=36 in the pose and not part of the head in rest
old_index = np.nonzero(np.isin(np.arange(len(Vb)), np.unique(Fk[Fk >= 0])))[0]
jw = ((Vb[old_index, 1] < 36.0) & ((Vr[old_index, 1] - E_rest[1]) < -13.0)).astype(float)
vg = body.vertex_groups.new(name="jersey")
for i, w in enumerate(jw):
    if w > 0:
        vg.add([i], 1.0, "REPLACE")
for p in body.data.polygons:
    p.use_smooth = True
sub = body.modifiers.new("sub", "SUBSURF")
sub.levels = sub.render_levels = 3
sub.uv_smooth = "NONE"
apply_all(body)
print("body faces after subdiv", len(body.data.polygons))

# keep an un-haired copy as the jersey base / BVH reference for skin
skin_ref = body.copy()
skin_ref.data = body.data.copy()
skin_ref.name = "SkinRef"
sc.collection.objects.link(skin_ref)

# hair volume
img = bpy.data.images.load(os.path.join(TEX, "hair_disp.png"))
img.colorspace_settings.name = "Non-Color"
tx = bpy.data.textures.new("hair_disp", "IMAGE")
tx.image = img
tx.extension = "EXTEND"
dm = body.modifiers.new("hair", "DISPLACE")
dm.texture = tx
dm.texture_coords = "UV"
dm.direction = "NORMAL"
dm.mid_level = 0.0
dm.strength = float(meta["hair_disp_max"]) * S_ * 0.01
apply_all(body)

# ---------------------------------------------------------------- teeth
Vt = to_bust(d["teeth_V"])
teeth = U.make_mesh("Teeth", bust_to_bl(Vt), d["teeth_F"])
for p in teeth.data.polygons:
    p.use_smooth = True
s1 = teeth.modifiers.new("sub", "SUBSURF")
s1.levels = 1
sol = teeth.modifiers.new("sol", "SOLIDIFY")
sol.thickness = 0.0012
sol.offset = -1
sol.use_rim = True
apply_all(teeth)

# ---------------------------------------------------------------- jersey shell
jer = skin_ref.copy()
jer.data = skin_ref.data.copy()
jer.name = "Jersey"
sc.collection.objects.link(jer)
gi = jer.vertex_groups["jersey"].index
inside = np.zeros(len(jer.data.vertices), bool)
for v in jer.data.vertices:
    for g in v.groups:
        if g.group == gi and g.weight > 0.5:
            inside[v.index] = True
bm = bmesh.new()
bm.from_mesh(jer.data)
bm.verts.ensure_lookup_table()
kill = [f for f in bm.faces if not all(inside[v.index] for v in f.verts)]
bmesh.ops.delete(bm, geom=kill, context="FACES")
loose = [v for v in bm.verts if not v.link_faces]
bmesh.ops.delete(bm, geom=loose, context="VERTS")
bm.to_mesh(jer.data)
bm.free()
jer.vertex_groups.clear()
# bridge concavities: smooth, then push back out to >= offset from the skin
sm = jer.modifiers.new("sm", "SMOOTH")
sm.factor = 0.7
sm.iterations = 14
apply_all(jer)

skin_eval = skin_ref.evaluated_get(bpy.context.evaluated_depsgraph_get())
bvh = BVHTree.FromObject(skin_eval, bpy.context.evaluated_depsgraph_get())
P = mesh_arrays(jer)
Pn = P.copy()
off_m = JERSEY_OFFSET * S_ * 0.01
for k in range(len(P)):
    loc, nrm, _, _ = bvh.find_nearest(Vector(P[k]))
    if loc is None:
        continue
    sd = (Vector(P[k]) - loc).dot(nrm)
    if sd < off_m:
        Pn[k] = np.array(loc + nrm * off_m)
set_verts(jer, Pn)

# fabric folds (ridges along short segments, bust cm), collar trim rib, armband seat
B = bl_to_bust(mesh_arrays(jer))
jer.data.update()
nrm = np.zeros(len(B) * 3)
jer.data.vertices.foreach_get("normal", nrm)
nrm = nrm.reshape(-1, 3)
J = dict(zip(d["joint_names"], d["joint_pos"]))
uaL, laL = to_bust(J["upperarm01.L"][None])[0], to_bust(J["lowerarm01.L"][None])[0]
uaR = to_bust(J["upperarm01.R"][None])[0]


def seg_dist(P, a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    ab = b - a
    t = np.clip(((P - a) @ ab) / (ab @ ab), 0, 1)
    return np.linalg.norm(P - (a + t[:, None] * ab), axis=1), t


folds = np.zeros(len(B))
segs = []
for sgn, ua in ((1, uaL), (-1, uaR)):
    ax_ = ua[0]
    # front armpit -> chest diagonals
    segs += [((sgn * (ax_ - 4.5), 15.5, 7.5), (sgn * (ax_ - 9.5), 9.0, 10.5), 0.22),
             ((sgn * (ax_ - 4.0), 13.0, 6.5), (sgn * (ax_ - 8.0), 5.0, 9.0), 0.18),
             ((sgn * (ax_ - 3.5), 17.5, 7.0), (sgn * (ax_ - 10.5), 14.0, 10.0), 0.15),
             # back armpit
             ((sgn * (ax_ - 4.5), 15.0, -8.5), (sgn * (ax_ - 9.5), 8.0, -10.0), 0.18),
             ((sgn * (ax_ - 4.0), 12.0, -8.0), (sgn * (ax_ - 8.5), 4.0, -9.0), 0.14),
             # shoulder drape
             ((sgn * 11.0, 27.0, 0.5), (sgn * (ax_ + 1.5), 22.0, 1.0), 0.12),
             # inner sleeve rings
             ((sgn * (ax_ - 2.5), 14.5, 4.0), (sgn * (ax_ - 2.0), 14.0, -4.0), 0.16),
             ((sgn * (ax_ - 2.0), 11.0, 4.5), (sgn * (ax_ - 1.5), 10.5, -4.5), 0.12)]
for a, b, amp in segs:
    dist, t = seg_dist(B, a, b)
    taper = np.sin(np.pi * t) ** 0.7
    folds += amp * np.exp(-(dist / 0.55) ** 2) * taper
# overall subtle cloth undulation
und = 0.05 * np.sin(B[:, 0] * 0.9 + B[:, 1] * 0.4) * np.sin(B[:, 1] * 0.7 - B[:, 2] * 0.3)
# collar trim rib (raised 0.9 mm) within the 1.5 cm band below the neckline
dh = neckline_h(B[:, 0], B[:, 2]) - B[:, 1]
rib = 0.09 * np.clip(dh / 0.2, 0, 1) * np.clip((TRIM_W + 0.15 - dh) / 0.2, 0, 1)
total = folds + und + rib
P = mesh_arrays(jer) + nrm * (total[:, None] * S_ * 0.01)
set_verts(jer, P)

# armband seat: copy of the sleeve slab before solidifying the jersey
axis = (laL - uaL) / np.linalg.norm(laL - uaL)
# centre on the arm axis at the requested height
tC = (ARMBAND_CENTER_Y - uaL[1]) / axis[1]
cA = uaL + axis * tC
arm = jer.copy()
arm.data = jer.data.copy()
arm.name = "Armband"
sc.collection.objects.link(arm)
Ba = bl_to_bust(mesh_arrays(arm))
s_ax = (Ba - cA) @ axis
radial = np.linalg.norm((Ba - cA) - s_ax[:, None] * axis, axis=1)
bm = bmesh.new()
bm.from_mesh(arm.data)
bm.verts.ensure_lookup_table()
okv = (np.abs(s_ax) < ARMBAND_W / 2 + 1.0) & (radial < 9.0) & (Ba[:, 0] > 10)
kill = [f for f in bm.faces if not all(okv[v.index] for v in f.verts)]
bmesh.ops.delete(bm, geom=kill, context="FACES")
loose = [v for v in bm.verts if not v.link_faces]
bmesh.ops.delete(bm, geom=loose, context="VERTS")
bm.to_mesh(arm.data)
bm.free()
dsp = arm.modifiers.new("lift", "DISPLACE")
dsp.direction = "NORMAL"
dsp.mid_level = 0.0
dsp.strength = 0.0022
sol = arm.modifiers.new("sol", "SOLIDIFY")
sol.thickness = 0.005
sol.offset = -1
apply_all(arm)
# slab cutter (oriented box) -> exact band edges
bpy.ops.mesh.primitive_cube_add(size=1.0)
slab = bpy.context.active_object
slab.name = "ArmbandSlab"
slab.scale = (0.30, 0.30, ARMBAND_W * S_ * 0.01)
slab.location = Vector(bust_to_bl(cA[None])[0])
slab.rotation_mode = "QUATERNION"
slab.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(Vector(bust_to_bl(axis[None])[0]).normalized())
bo = arm.modifiers.new("band", "BOOLEAN")
bo.operation = "INTERSECT"
bo.object = slab
bo.solver = "EXACT"
apply_all(arm)
slab.hide_render = True
slab.hide_set(True)

# ---------------------------------------------------------------- export jersey triangles (for its textures)
me = jer.data
me.update()
jn = np.zeros(len(me.vertices) * 3)
me.vertices.foreach_get("normal", jn)
jn = jn.reshape(-1, 3)[:, [0, 2, 1]] * np.array([1, 1, -1])
me.calc_loop_triangles()
tri = np.zeros(len(me.loop_triangles) * 3, np.int64)
me.loop_triangles.foreach_get("vertices", tri)
ltri = np.zeros(len(me.loop_triangles) * 3, np.int64)
me.loop_triangles.foreach_get("loops", ltri)
uv = np.zeros(len(me.loops) * 2, np.float32)
me.uv_layers[0].data.foreach_get("uv", uv)
np.savez_compressed(OUT_JERSEY, V=bl_to_bust(mesh_arrays(jer)), tri=tri.reshape(-1, 3), N=jn,
                    tri_uv=uv.reshape(-1, 2)[ltri].reshape(-1, 3, 2),
                    arm_center=cA, arm_axis=axis, neck_z0=NECK_Z0)
# solid jersey
sol = jer.modifiers.new("sol", "SOLIDIFY")
sol.thickness = JERSEY_THICK * S_ * 0.01
sol.offset = -1
sol.use_rim = True
apply_all(jer)

# V-neck cutter: box whose underside follows neckline_h(x, z)
xs = np.round(np.arange(-14.0, 14.0001, 0.2), 4)
zs = np.arange(-22.0, 26.0001, 0.4)
bm = bmesh.new()
grid_b, grid_t = {}, {}
for i, xv in enumerate(xs):
    for j, zv in enumerate(zs):
        hb = float(neckline_h(np.array([xv]), np.array([zv]))[0])
        grid_b[i, j] = bm.verts.new(Vector(bust_to_bl(np.array([[xv, hb, zv]]))[0]))
        grid_t[i, j] = bm.verts.new(Vector(bust_to_bl(np.array([[xv, 80.0, zv]]))[0]))
nx, nz = len(xs), len(zs)
for i in range(nx - 1):
    for j in range(nz - 1):
        bm.faces.new((grid_b[i, j], grid_b[i, j + 1], grid_b[i + 1, j + 1], grid_b[i + 1, j]))
        bm.faces.new((grid_t[i, j], grid_t[i + 1, j], grid_t[i + 1, j + 1], grid_t[i, j + 1]))
ring = [(i, 0) for i in range(nx)] + [(nx - 1, j) for j in range(1, nz)] + \
       [(i, nz - 1) for i in range(nx - 2, -1, -1)] + [(0, j) for j in range(nz - 2, 0, -1)]
for k in range(len(ring)):
    a, b = ring[k], ring[(k + 1) % len(ring)]
    bm.faces.new((grid_b[a], grid_b[b], grid_t[b], grid_t[a]))
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
cut_me = bpy.data.meshes.new("NeckCutter")
bm.to_mesh(cut_me)
bm.free()
cutter = bpy.data.objects.new("NeckCutter", cut_me)
sc.collection.objects.link(cutter)
bo = jer.modifiers.new("vneck", "BOOLEAN")
bo.operation = "DIFFERENCE"
bo.object = cutter
bo.solver = "EXACT"
apply_all(jer)
cutter.hide_render = True
cutter.hide_set(True)
print("jersey faces", len(jer.data.polygons), "armband faces", len(arm.data.polygons))

skin_ref.hide_render = True
skin_ref.hide_set(True)

bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
print("saved", OUT_BLEND)

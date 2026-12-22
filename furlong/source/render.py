"""Renders the product images with Blender's Cycles (pip package `bpy`).
Usage: python render.py <textures-dir> <output-dir> <shot|all> [scale] [samples]
Units: 1 Blender unit = 10 mm."""
import math, os, random, sys
import bpy, bmesh
from mathutils import Vector

TEX, OUT, SHOT = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), sys.argv[3]
SCALE = float(sys.argv[4]) if len(sys.argv) > 4 else 1.0
SAMPLES = int(sys.argv[5]) if len(sys.argv) > 5 else 40
os.makedirs(OUT, exist_ok=True)
W, D = 5.5, 2.25
PACKS = {70: (7.4, '#d79a24', '#3a1a38'), 84: (8.8, '#174634', '#f3b3b4'), 100: (10.3, '#671a29', '#a8cce2')}
R = 0.385  # cigarette radius
FRAMES = 28  # stills in the lid sequence


def rgb(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c) + (1,)


def reset(w, h, transparent=True):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.engine = 'CYCLES'
    s.cycles.samples, s.cycles.use_denoising = SAMPLES, True
    s.cycles.max_bounces = 4
    s.cycles.use_adaptive_sampling, s.cycles.adaptive_threshold = True, .03  # the denoiser cleans up the rest
    s.render.resolution_x, s.render.resolution_y = int(w * SCALE), int(h * SCALE)
    s.render.film_transparent = transparent
    s.view_settings.view_transform = 'Standard'
    s.render.image_settings.file_format = 'PNG'
    s.render.image_settings.color_mode = 'RGBA'
    s.world = bpy.data.worlds.new('w')
    s.world.use_nodes = True
    bg = s.world.node_tree.nodes.get('Background') or s.world.node_tree.nodes.new('ShaderNodeBackground')
    bg.inputs[0].default_value, bg.inputs[1].default_value = (1, 1, 1, 1), .35
    return s


def mat(name, color=(.8, .8, .8, 1), rough=.5, coat=0, image=None, bump=0, bump_scale=40, spec=.5):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    b = n['Principled BSDF']
    b.inputs['Base Color'].default_value = color
    b.inputs['Roughness'].default_value = rough
    b.inputs['Coat Weight'].default_value = coat
    b.inputs['Specular IOR Level'].default_value = spec
    b.inputs['Coat Roughness'].default_value = .18
    if image:
        t = n.new('ShaderNodeTexImage')
        t.image = bpy.data.images.load(os.path.join(TEX, image), check_existing=True)
        l.new(t.outputs[0], b.inputs['Base Color'])
    if bump:
        tc, no, bu = n.new('ShaderNodeTexCoord'), n.new('ShaderNodeTexNoise'), n.new('ShaderNodeBump')
        no.inputs['Scale'].default_value, no.inputs['Detail'].default_value = bump_scale, 6
        bu.inputs['Strength'].default_value, bu.inputs['Distance'].default_value = bump, .01
        l.new(tc.outputs['Object'], no.inputs['Vector'])
        l.new(no.outputs[0], bu.inputs['Height'])
        l.new(bu.outputs[0], b.inputs['Normal'])
    return m


def link(o):
    bpy.context.collection.objects.link(o)
    return o


def aim(o, target):
    o.rotation_euler = (Vector(target) - o.location).to_track_quat('-Z', 'Y').to_euler()


def light(loc, target, size, power, size_y=None, color=(1, 1, 1)):
    d = bpy.data.lights.new('l', 'AREA')
    d.energy, d.size, d.color = power, size, color
    if size_y:
        d.shape, d.size_y = 'RECTANGLE', size_y
    o = link(bpy.data.objects.new('l', d))
    o.location = loc
    aim(o, target)
    return o


def camera(loc, target, lens=85, ortho=None, dof=None):
    c = bpy.data.cameras.new('c')
    c.lens = lens
    if ortho:
        c.type, c.ortho_scale = 'ORTHO', ortho
    if dof:
        c.dof.use_dof, c.dof.focus_distance, c.dof.aperture_fstop = True, dof[0], dof[1]
    o = link(bpy.data.objects.new('c', c))
    o.location = loc
    aim(o, target)
    bpy.context.scene.camera = o
    return o


def catcher():
    bpy.ops.mesh.primitive_plane_add(size=200)
    p = bpy.context.object
    p.is_shadow_catcher = True
    return p


def pack_mats(mm):
    _, ground, _ = PACKS[mm]
    k = dict(rough=.5, coat=.06, bump=.04, bump_scale=9, spec=.22)
    return [mat('front', image=f'{mm}-front.png', **k), mat('side', image=f'{mm}-side.png', **k),
            mat('top', image=f'{mm}-top.png', **k), mat('plain', rgb(ground), **k), mat('board', (.86, .85, .83, 1), .8)]


def box_mesh(h):
    """A pack-sized box standing on z=0 with its front facing -Y and one UV rectangle per face."""
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new()
    x, y = W / 2, D / 2
    quads = [([(-x, -y, 0), (x, -y, 0), (x, -y, h), (-x, -y, h)], 0), ([(x, y, 0), (-x, y, 0), (-x, y, h), (x, y, h)], 3),
             ([(x, -y, 0), (x, y, 0), (x, y, h), (x, -y, h)], 1), ([(-x, y, 0), (-x, -y, 0), (-x, -y, h), (-x, y, h)], 1),
             ([(-x, -y, h), (x, -y, h), (x, y, h), (-x, y, h)], 2), ([(-x, y, 0), (x, y, 0), (x, -y, 0), (-x, -y, 0)], 3)]
    for pts, mi in quads:
        f = bm.faces.new([bm.verts.new(p) for p in pts])
        f.material_index = mi
        for lp, c in zip(f.loops, [(0, 0), (1, 0), (1, 1), (0, 1)]):
            lp[uv].uv = c
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    return bm


def seam(h):
    """Flip-top cut: low on the front, rising to the hinge at the back."""
    a, b = Vector((0, -D / 2, h - 2.93)), Vector((0, D / 2, h - 1.6))
    d = (b - a).normalized()
    return a, Vector((0, -d.z, d.y))


def finish(bm, mats, name, parent=None, bevel=.045, shell=0):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    o = link(bpy.data.objects.new(name, me))
    if shell:
        s = o.modifiers.new('s', 'SOLIDIFY')
        s.thickness, s.offset, s.material_offset, s.material_offset_rim = shell, -1, 4, 4
    b = o.modifiers.new('b', 'BEVEL')
    b.width, b.segments, b.limit_method, b.angle_limit = bevel, 3, 'ANGLE', math.radians(40)
    for p in me.polygons:
        p.use_smooth = True
    b.harden_normals = True
    o.parent = parent
    return o


def pack(mm, loc=(0, 0, 0), rot=0, opened=False):
    h, mats = PACKS[mm][0], pack_mats(mm)
    root = link(bpy.data.objects.new(f'pack{mm}', None))
    root.location, root.rotation_euler = loc, (0, 0, math.radians(rot))
    co, no = seam(h)
    for name, keep_low in (('body', True), ('lid', False)):
        bm = box_mesh(h)
        off = no * (.012 if not keep_low else -.012)
        r = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=co + off, plane_no=no,
                                   clear_outer=keep_low, clear_inner=not keep_low)
        if not opened:
            edges = [e for e in r['geom_cut'] if isinstance(e, bmesh.types.BMEdge)]
            for f in bmesh.ops.contextual_create(bm, geom=edges)['faces']:
                f.material_index = 4
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        o = finish(bm, mats, name, root, .045 if not opened else .02, .05 if opened else 0)
        if opened and name == 'lid':
            hinge = Vector((0, D / 2, h - 1.6))
            for v in o.data.vertices:
                v.co -= hinge
            o.location, o.rotation_euler = hinge, (math.radians(-118), 0, 0)
    if opened:
        for i, (x, y) in enumerate(arrangement()):
            cigarette((x, y, h - .45), mm, root, up=True, seed=i)
    return root


def arrangement():
    p, row = 2 * R + .005, (2 * R + .005) * math.sqrt(3) / 2
    return [((i - (n - 1) / 2) * p, y) for n, y in ((7, -row), (6, 0), (7, row)) for i in range(n)]


def paper_mat():
    return mat('paper', (.9, .895, .88, 1), .75, bump=.12, bump_scale=30)


def cork_mat():
    m = mat('cork', (.62, .33, .12, 1), .6)
    n, l = m.node_tree.nodes, m.node_tree.links
    tc, mp, v, r = (n.new(t) for t in ('ShaderNodeTexCoord', 'ShaderNodeMapping', 'ShaderNodeTexNoise', 'ShaderNodeValToRGB'))
    mp.inputs['Scale'].default_value = (9, 9, 5)
    v.inputs['Scale'].default_value, v.inputs['Detail'].default_value = 3.2, 9
    e = r.color_ramp.elements
    e[0].position, e[0].color, e[1].position, e[1].color = .36, rgb('#b9752f'), .56, rgb('#dba35c')
    l.new(tc.outputs['Object'], mp.inputs[0]); l.new(mp.outputs[0], v.inputs['Vector'])
    l.new(v.outputs[0], r.inputs[0]); l.new(r.outputs[0], n['Principled BSDF'].inputs['Base Color'])
    return m


def fibre_mat():
    return mat('fibre', (.93, .925, .91, 1), .95, bump=1, bump_scale=16)


CACHE = {}


def shared(key, make):
    if key not in CACHE:
        CACHE[key] = make()
    return CACHE[key]


def tube(r, z0, z1, m, parent, wall=.012, seg=72):
    bm = bmesh.new()
    rings = [[bm.verts.new((rr * math.cos(a), rr * math.sin(a), z)) for a in (2 * math.pi * i / seg for i in range(seg))]
             for rr, z in ((r, z0), (r, z1), (r - wall, z1), (r - wall, z0))]
    for a, b in zip(rings, rings[1:] + rings[:1]):
        for i in range(seg):
            bm.faces.new((a[i], a[(i + 1) % seg], b[(i + 1) % seg], b[i])).smooth = True
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new('tube')
    bm.to_mesh(me); bm.free()
    me.materials.append(m)
    me.set_sharp_from_angle(angle=math.radians(40))
    o = link(bpy.data.objects.new('tube', me))
    o.parent = parent
    return o


def cigarette(loc, mm, parent=None, up=False, seed=0, shreds=0, rot=(0, 0, 0)):
    """Filter end at the local origin; the rod runs along -Z (so `up` shows the filter)."""
    root = link(bpy.data.objects.new('cig', None))
    root.location, root.parent = loc, parent
    root.rotation_mode = 'ZYX'  # spin about the cigarette's own axis first, so no two look alike
    root.rotation_euler = (rot[0], rot[1], rot[2] + seed * 1.7)
    L = mm / 10
    tube(R, -3.0, 0, shared('cork', cork_mat), root)
    tube(R - .008, -L, -2.9, shared('paper', paper_mat), root)
    bpy.ops.mesh.primitive_cylinder_add(radius=R - .014, depth=2.6, vertices=64, location=(0, 0, -1.315))
    f = bpy.context.object
    f.data.materials.append(shared('fibre', fibre_mat))
    f.parent = root
    if shreds:
        tobacco(root, L, shreds, seed)
    return root


def tobacco(root, L, count, seed):
    """Cut leaf: thin curled ribbons packed into the open end, in the colours of the three leaves."""
    rnd = random.Random(seed)
    tones = ['#c98a3a', '#b87428', '#d3a052', '#8a4a1f', '#6a3517', '#7d5a2a', '#a3672b']
    rr = R - .035
    for t, tone in enumerate(tones):
        cu = bpy.data.curves.new('shred', 'CURVE')
        cu.dimensions, cu.extrude, cu.bevel_depth, cu.resolution_u = '3D', .021, .0035, 5
        for _ in range(count // len(tones)):
            sp = cu.splines.new('BEZIER')
            sp.bezier_points.add(2)
            a, q = rnd.uniform(0, 6.283), rr * math.sqrt(rnd.random())
            c = Vector((q * math.cos(a), q * math.sin(a), -L + rnd.uniform(-.015, .22)))
            d = Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, .55))).normalized() * rnd.uniform(.06, .16)
            for i, bp in enumerate(sp.bezier_points):
                p = c + d * (i - 1) + Vector((rnd.gauss(0, .025), rnd.gauss(0, .025), rnd.gauss(0, .02)))
                lim = math.hypot(p.x, p.y)
                if lim > rr:
                    p.x, p.y = p.x * rr / lim, p.y * rr / lim
                p.z = max(p.z, -L - .012)
                bp.co, bp.tilt = p, rnd.uniform(0, 3.1)
                bp.handle_left_type = bp.handle_right_type = 'AUTO'
        cu.materials.append(shared('leaf' + tone, lambda: mat('leaf', rgb(tone), .7, bump=.4, bump_scale=60)))
        link(bpy.data.objects.new('shreds', cu)).parent = root
    bpy.ops.mesh.primitive_cylinder_add(radius=rr, depth=.1, vertices=48, location=(0, 0, -L + .3))
    b = bpy.context.object
    b.data.materials.append(shared('deep', lambda: mat('deep', rgb('#4a2612'), .9)))
    b.parent = root


def render(name):
    s = bpy.context.scene
    s.render.filepath = os.path.join(OUT, name + '.png')
    bpy.ops.render.render(write_still=True)
    CACHE.clear()


def studio(power=1.0):
    light((-9, -9, 15), (0, 0, 4), 9, 1500 * power)
    light((13, -8, 8), (0, 0, 4), 5, 420 * power, 12)
    light((0, 11, 12), (0, 0, 6), 10, 500 * power, 3)


def hero(mm, x, y):
    """One pack of the hero line-up, alone, so the page can move each at its own depth."""
    reset(2400, 1500)
    catcher()
    pack(mm, (x, y, 0), 20)
    studio(1.15)
    camera((0, -42, 9.5), (.1, 0, 4.7), 70)
    render(f'pack{mm}')


def shot_pack70(): hero(70, -6.1, .4)
def shot_pack84(): hero(84, 0, -1.4)
def shot_pack100(): hero(100, 6.0, 1.2)


def shot_lid(first=0, last=None):
    """The lid opening, one still per scroll step. `lid:0-9` renders a slice, so slices can run side by side."""
    last = FRAMES - 1 if last is None else last
    s = reset(1200, 1200)
    s.render.use_persistent_data = True
    pack(84, opened=True)
    studio(1.0)
    camera((0, -13.5, 30), (0, .9, 7.6), 123).data.shift_y = -.05
    lid = bpy.data.objects['lid']
    for i in range(first, last + 1):
        lid.rotation_euler.x = math.radians(-118 * i / (FRAMES - 1))
        s.render.filepath = os.path.join(OUT, f'lid-{i:02d}.png')
        bpy.ops.render.render(write_still=True)
    CACHE.clear()


def shot_cigarette():
    # 104 mm across, so 1 mm is the same number of pixels everywhere in the image.
    reset(2600, 260)
    cigarette((-5, 0, 0), 100, rot=(0, math.radians(-90), 0))
    light((-2, -8, 9), (0, 0, 0), 12, 900, 4)
    light((3, -10, -5), (0, 0, 0), 10, 160, 4)
    camera((0, -30, 0), (0, 0, 0), ortho=10.4)
    render('cigarette')


def shot_leaf():
    reset(2400, 1350, False)
    bg = bpy.context.scene.world.node_tree.nodes['Background']
    bg.inputs[0].default_value, bg.inputs[1].default_value = rgb('#2a2a2c'), 1
    p, i = 2 * R + .004, 0
    for row in range(-2, 3):
        for col in range(-4, 5):
            x = (col + (.5 if row % 2 else 0)) * p
            rnd = random.Random(i)
            cigarette((x, 8.4 + rnd.uniform(-.09, .09), row * p * .866), 84, seed=i, shreds=420, rot=(math.radians(-90), 0, 0))
            i += 1
    light((-5, -6, 6), (0, 0, 0), 3, 620)
    light((6, -5, 1), (0, 0, 0), 2, 130, 5)
    camera((2.6, -9, 1.5), (0, 0, 0), 92, dof=(9.4, 4))
    render('leaf')


for k in (['pack70', 'pack84', 'pack100', 'lid', 'cigarette', 'leaf'] if SHOT == 'all' else [SHOT]):
    k, _, span = k.partition(':')
    globals()['shot_' + k](*map(int, span.split('-'))) if span else globals()['shot_' + k]()

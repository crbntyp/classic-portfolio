"""
Real screenshots on 3D iPhones lying across black ribs, rendered with Cycles.
Sideways screenshots, from a game, get sideways phones instead, on desert sand or,
with `:turf` after the shot (first:turf), on a mown pitch under floodlights.
Runs in its own Blender with no window, so nothing open in Blender is touched.

  /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup -P scripts/phones3d.py -- \
      <shot> <out.png> <width> <samples> <one.png> <two.png> [...]

  shot   "banner"  5 phones across a wide strip; the middle one is all a phone shows
                   (sideways: 8, in two rows running off the edges)
         "first"   2 phones, close up, 3:2

One unit is one centimetre. The phones are modelled at an iPhone's real size.
"""
import math
import sys

import bpy
import numpy as np
from mathutils import Euler, Vector

shot, out, width, samples, *screens = sys.argv[sys.argv.index('--') + 1:]
shot, _, ground = shot.partition(':')
width, samples = int(width), int(samples)

W, H, D = 7.19, 15.0, 0.88          # body
CORNER = 1.13
BEZEL = 0.26                        # edge of the body to the picture
PINK, AMBER, COOL = (1.0, 0.03, 0.3), (1.0, 0.42, 0.08), (0.72, 0.84, 1.0)
SUN, DUSK = (1.0, 0.56, 0.24), (0.3, 0.42, 1.0)
FLOOD = (0.9, 0.97, 1.0)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def link(mesh, name, *mats):
    ob = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(ob)
    for m in mats:
        mesh.materials.append(m)
    return ob


def outline(w, h, r, steps=24):
    """A rounded rectangle, anticlockwise from the bottom right."""
    pts = []
    for cx, cy, start in ((w / 2 - r, -h / 2 + r, -90), (w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90), (-w / 2 + r, -h / 2 + r, 180)):
        for i in range(steps + 1):
            a = math.radians(start + 90 * i / steps)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def material(name, colour, rough, metal=0.0, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    b.inputs['Base Color'].default_value = (*colour, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    b.inputs['Coat Weight'].default_value = coat
    b.inputs['Coat Roughness'].default_value = 0.08
    return m


def screen_material(path):
    m = material('Screen', (0, 0, 0), 0.12)
    nodes, links = m.node_tree.nodes, m.node_tree.links
    b = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED')
    tex = nodes.new('ShaderNodeTexImage')
    tex.image = bpy.data.images.load(path)
    tex.interpolation = 'Cubic'
    links.new(tex.outputs['Color'], b.inputs['Emission Color'])
    b.inputs['Emission Strength'].default_value = 1.25
    # Barely shiny: a light mirrored in the picture washes the app out.
    # Floodlights are small and bright enough to show even at that.
    b.inputs['Specular IOR Level'].default_value = 0 if ground == 'turf' else 0.06
    return m


TITANIUM = material('Titanium', (0.42, 0.42, 0.44), 0.24, metal=1.0)
GLASS = material('Glass', (0.002, 0.002, 0.002), 0.06)
HOLE = material('Hole', (0, 0, 0), 0.6)
next(n for n in HOLE.node_tree.nodes if n.type == 'BSDF_PRINCIPLED').inputs['Specular IOR Level'].default_value = 0
RIB = material('Rib', (0.011, 0.011, 0.013), 0.3, coat=0.35)


def sand_material():
    """Sand, with a grain too fine to model."""
    m = material('Sand', (0.56, 0.29, 0.11), 0.95)
    nodes, links = m.node_tree.nodes, m.node_tree.links
    b = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED')
    b.inputs['Specular IOR Level'].default_value = 0.1
    where = nodes.new('ShaderNodeTexCoord')
    grain = nodes.new('ShaderNodeTexNoise')
    grain.inputs['Scale'].default_value = 16
    grain.inputs['Detail'].default_value = 4
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.35
    bump.inputs['Distance'].default_value = 0.05
    links.new(where.outputs['Object'], grain.inputs['Vector'])
    links.new(grain.outputs[0], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m


def slab(name, w, h, r, z0, z1, mat, bevel=0.0):
    """A rounded rectangle with thickness, its long edges softened."""
    pts = outline(w, h, r)
    n = len(pts)
    mesh = bpy.data.meshes.new(name)
    verts = [(x, y, z0) for x, y in pts] + [(x, y, z1) for x, y in pts]
    faces = [tuple(reversed(range(n))), tuple(range(n, 2 * n))] + [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    mesh.from_pydata(verts, [], faces)
    ob = link(mesh, name, mat)
    if bevel:
        mod = ob.modifiers.new('Soft', 'BEVEL')
        mod.width, mod.segments, mod.limit_method, mod.angle_limit = bevel, 5, 'ANGLE', math.radians(50)
    for p in mesh.polygons:
        p.use_smooth = len(p.vertices) == 4
    return ob


def phone(path, at, turn, tip=(0, 0), sideways=False):
    parts = [slab('Body', W, H, CORNER, 0, D, TITANIUM, bevel=0.13),
             slab('Glass', W - 0.17, H - 0.17, CORNER - 0.085, D - 0.02, D + 0.012, GLASS, bevel=0.01)]
    sw, sh = W - 2 * BEZEL, H - 2 * BEZEL
    pts = outline(sw, sh, CORNER - BEZEL)
    mesh = bpy.data.meshes.new('Screen')
    mesh.from_pydata([(x, y, D + 0.0145) for x, y in pts], [], [tuple(range(len(pts)))])
    uv = mesh.uv_layers.new()
    for loop in mesh.loops:
        x, y = pts[loop.vertex_index]
        u, v = x / sw + 0.5, y / sh + 0.5
        # Turned a quarter left, the top of the phone is the left of the picture.
        uv.data[loop.index].uv = (1 - v, u) if sideways else (u, v)
    parts.append(link(mesh, 'Screen', screen_material(path)))
    island = slab('Island', sw * 0.29, sh * 0.04, sh * 0.0199, D + 0.015, D + 0.018, HOLE)
    island.location.y = sh * (0.5 - 0.035)
    parts.append(island)
    # Buttons: side, where up the side, how long.
    for side, y, long in ((-1, 4.6, 0.55), (-1, 3.0, 1.05), (-1, 1.6, 1.05), (1, 2.5, 1.75)):
        b = slab('Button', 0.09, long, 0.044, D * 0.32, D * 0.68, TITANIUM, bevel=0.03)
        b.location = (side * (W / 2 + 0.01), y, 0)
        parts.append(b)
    # The socket and the speaker holes along the bottom edge.
    for x, w in [(0, 0.86)] + [(s * (1.35 + i * 0.27), 0.13) for s in (-1, 1) for i in range(5)]:
        hole = slab('Hole', w, 0.27 if w > 0.5 else 0.13, 0.13 if w > 0.5 else 0.064, 0, 0.01, HOLE)
        hole.rotation_euler = (math.pi / 2, 0, 0)
        hole.location = (x, -H / 2 + 0.004, D / 2)
        parts.append(hole)
    root = bpy.data.objects.new('Phone', None)
    scene.collection.objects.link(root)
    for p in parts:
        p.parent = root
    root.location = at
    root.rotation_euler = Euler((math.radians(tip[0]), math.radians(tip[1]), math.radians(turn + (90 if sideways else 0))))
    return root


def ribs(turn, reach=46, pitch=0.98, thick=0.58):
    """
    Upright ribbons side by side, each rising and falling a little out of step
    with the last, so the light runs across them in waves. No crest is above
    zero, which is where the phones lie.
    """
    root = bpy.data.objects.new('Ribs', None)
    scene.collection.objects.link(root)
    count, steps = int(2 * reach / pitch), 260
    for i in range(count):
        y0 = -reach + i * pitch
        verts, faces = [], []
        for s in range(steps + 1):
            x = -reach + 2 * reach * s / steps
            swell = math.sin(x * 0.42 + i * 0.36) * 0.75 + math.sin(x * 0.17 - i * 0.21) * 0.5
            top = -0.02 - (1.25 - swell) * 0.92
            verts += [(x, y0, top - 3), (x, y0, top), (x, y0 + thick, top), (x, y0 + thick, top - 3)]
            if s:
                a = (s - 1) * 4
                faces += [(a, a + 4, a + 5, a + 1), (a + 1, a + 5, a + 6, a + 2), (a + 2, a + 6, a + 7, a + 3)]
        mesh = bpy.data.meshes.new('Rib')
        mesh.from_pydata(verts, [], faces)
        ob = link(mesh, 'Rib', RIB)
        for p in mesh.polygons:
            p.use_smooth = True
        mod = ob.modifiers.new('Soft', 'BEVEL')
        mod.width, mod.segments, mod.limit_method, mod.angle_limit = 0.13, 4, 'ANGLE', math.radians(40)
        ob.parent = root
    root.rotation_euler.z = math.radians(turn)
    return root


def dunes(turn, reach=(58, 42), cell=0.16):
    """
    Wind ripples: a steep side and a gentle one, wandering, on a slow swell.
    No crest is above zero, which is where the phones lie.
    """
    nx, ny = int(2 * reach[0] / cell), int(2 * reach[1] / cell)
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    verts = []
    for j in range(ny + 1):
        y0 = -reach[1] + j * cell
        for i in range(nx + 1):
            x0 = -reach[0] + i * cell
            x, y = x0 * c + y0 * s, y0 * c - x0 * s
            wander = 1.5 * math.sin(x * 0.11 + 0.6) + 0.8 * math.sin(x * 0.27 + y * 0.09) + 0.35 * math.sin(x * 0.61 - y * 0.2 + 2)
            p = ((y + wander) / 1.75) % 1
            ridge = p / 0.7 if p < 0.7 else (1 - p) / 0.3
            ridge = ridge * ridge * (3 - 2 * ridge)
            deep = 0.62 + 0.2 * math.sin(x * 0.19 + y * 0.13) + 0.12 * math.sin(x * 0.43 - y * 0.31)
            swell = 0.55 * (math.sin(x0 * 0.09 + 1) * math.cos(y0 * 0.12) - 1)
            verts.append((x0, y0, -0.02 - (1 - ridge) * deep + swell))
    row = nx + 1
    faces = [(j * row + i, j * row + i + 1, (j + 1) * row + i + 1, (j + 1) * row + i) for j in range(ny) for i in range(nx)]
    mesh = bpy.data.meshes.new('Sand')
    mesh.from_pydata(verts, [], faces)
    mesh.polygons.foreach_set('use_smooth', [True] * len(faces))
    return link(mesh, 'Sand', sand_material())


def turf(turn, reach=(60, 46), seed=7):
    """
    A mown pitch: blades leaning one way in one stripe and back in the next, and
    a painted line. No tip is above zero, which is where the phones lie.
    """
    rng = np.random.default_rng(seed)
    n = 1_300_000
    x, y = rng.uniform(-reach[0], reach[0], n), rng.uniform(-reach[1], reach[1], n)
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    along = x * c + y * s
    across = -x * s + y * c
    lean = np.where(np.floor((across + 6) / 24) % 2 == 0, 1, -1)
    tall = rng.uniform(1.3, 2.0, n)
    swing = rng.normal(0, .5, n)
    lx, ly = (lean * .75 + rng.normal(0, .35, n)), swing
    tip = np.stack([lx * c - ly * s, lx * s + ly * c], 1) * tall[:, None] * .75
    a = rng.uniform(0, math.pi, n)
    side = np.stack([np.cos(a), np.sin(a)], 1) * rng.uniform(.05, .085, n)[:, None]
    root = np.stack([x, y], 1)
    top = -rng.uniform(.03, .55, n)
    low = np.full(n, -2.0)
    mid = root + tip * .35
    verts = np.concatenate([np.column_stack([root - side, low]), np.column_stack([root + side, low]),
                            np.column_stack([mid + side * .8, low * .4 + top * .6]), np.column_stack([mid - side * .8, low * .4 + top * .6]),
                            np.column_stack([root + tip, top])])
    k = np.arange(n)
    tris = np.concatenate([np.stack(t, 1) for t in ((k, k + n, k + 2 * n), (k, k + 2 * n, k + 3 * n), (k + 3 * n, k + 2 * n, k + 4 * n))])
    mesh = bpy.data.meshes.new('Turf')
    mesh.vertices.add(len(verts)); mesh.vertices.foreach_set('co', verts.astype('f4').ravel())
    mesh.loops.add(tris.size); mesh.loops.foreach_set('vertex_index', tris.astype('i4').ravel())
    mesh.polygons.add(len(tris)); mesh.polygons.foreach_set('loop_start', np.arange(0, tris.size, 3, dtype='i4'))
    mesh.update(calc_edges=True)
    # Every blade its own green, darker at the root; white where the line is.
    shade = rng.uniform(.6, 1.25, n)[:, None]
    green = np.array([.035, .17, .03]) * shade + np.array([.03, .02, 0]) * rng.uniform(0, 1, n)[:, None]
    green *= np.where(lean > 0, 1.25, .8)[:, None]
    line = np.abs(across - LINE) < 2.4 + rng.normal(0, .12, n)
    green[line] = np.array([.78, .8, .76]) * rng.uniform(.75, 1, line.sum())[:, None]
    rgba = np.ones((5 * n, 4), 'f4')
    for part, dark in enumerate((.25, .25, .75, .75, 1)):
        rgba[part * n:(part + 1) * n, :3] = green * dark
    mesh.color_attributes.new('Blade', 'FLOAT_COLOR', 'POINT').data.foreach_set('color', rgba.ravel())
    m = material('Turf', (0, .1, 0), .55)
    nodes, links = m.node_tree.nodes, m.node_tree.links
    b = next(q for q in nodes if q.type == 'BSDF_PRINCIPLED')
    b.inputs['Specular IOR Level'].default_value = .25
    colour = nodes.new('ShaderNodeVertexColor')
    colour.layer_name = 'Blade'
    links.new(colour.outputs['Color'], b.inputs['Base Color'])
    soil = bpy.data.meshes.new('Soil')
    X, Y = reach
    soil.from_pydata([(-X, -Y, -2), (X, -Y, -2), (X, Y, -2), (-X, Y, -2)], [], [(0, 1, 2, 3)])
    link(soil, 'Soil', material('Soil', (.012, .018, .008), 1))
    return link(mesh, 'Turf', m)


def light(at, aim, size, power, colour):
    data = bpy.data.lights.new('Light', 'AREA')
    data.shape, data.size, data.size_y, data.energy, data.color = 'RECTANGLE', size[0], size[1], power, colour
    ob = bpy.data.objects.new('Light', data)
    scene.collection.objects.link(ob)
    ob.location = at
    ob.rotation_euler = (Vector(aim) - Vector(at)).to_track_quat('-Z', 'Y').to_euler()
    return ob


def camera(at, aim, lens, roll=0.0):
    data = bpy.data.cameras.new('Camera')
    data.lens = lens
    ob = bpy.data.objects.new('Camera', data)
    scene.collection.objects.link(ob)
    ob.location = at
    q = (Vector(aim) - Vector(at)).to_track_quat('-Z', 'Y')
    ob.rotation_euler = (q.to_matrix() @ Euler((0, 0, math.radians(roll))).to_matrix()).to_euler()
    scene.camera = ob


sizes = [bpy.data.images.load(p).size for p in screens]
sideways = sizes[0][0] > sizes[0][1]
far = 1
if sideways:
    LINE = 0 if shot == 'first' else 0.2
    if ground == 'turf':
        turf(-24)
    else:
        dunes(16)
    if shot == 'first':
        ratio = 3 / 2
        phone(screens[0], (-2.6, 4.7, 0), 7, sideways=True)
        phone(screens[1], (2.9, -4.9, 0), -8, sideways=True)
        camera((0.6, -24, 38), (0.2, -0.3, 0), 62)
    else:
        ratio = 4096 / 1400
        for n, (path, turn) in enumerate(zip(screens, (6, -5, 7, -6, -7, 5, -6, 8))):
            back = n < 4
            phone(path, ((n % 4 - 1.5) * 17.6 + (-3.4 if back else 3.4), 4.9 if back else -5.1, 0), turn, sideways=True)
        camera((0, -32, 58), (0, 0, 0), 46)
        far = 1.35
elif shot == 'first':
    ribs(24)
    ratio = 3 / 2
    phone(screens[0], (-5.9, 0.5, 0), 11)
    phone(screens[1], (6.3, -0.5, 0), -31)
    camera((0.4, -25, 40), (0.3, -0.3, 0), 61)
else:
    ribs(24)
    ratio = 4096 / 1400
    for n, (path, turn) in enumerate(zip(screens, (13, -11, 9, -14, 12))):
        phone(path, ((n - 2) * 11.4, 0.9 if n % 2 else -0.9, 0), turn)
    camera((0, -34, 60), (0, 0.1, 0), 44)
    far = 1.35

if ground == 'turf':  # floodlights from two corners, low enough for the blades to show
    lights = (((-30, 26, 24), (9, 6), 22000, FLOOD), ((34, 20, 26), (9, 6), 17000, FLOOD), ((0, -14, 46), (34, 20), 1300, COOL))
elif sideways:      # a low sun across the ripples, and a blue sky filling the shadows
    lights = (((-34, 22, 11), (10, 6), 26000, SUN), ((34, 16, 26), (30, 16), 5200, DUSK), ((0, -14, 46), (34, 20), 1500, COOL))
else:
    lights = (((-26, 16, 20), (26, 5), 9000, PINK), ((30, 12, 16), (22, 5), 7000, AMBER),
              ((4, 34, 22), (50, 6), 11000, COOL), ((0, -10, 46), (34, 20), 2600, COOL))
# The banner is a wider scene, so its lights stand further off and burn brighter to match.
for at, size, power, colour in lights:
    light(tuple(far * v for v in at), (2, 0, 0), tuple(far * v for v in size), power * far * far, colour)

world = bpy.data.worlds.new('World')
world.use_nodes = True
next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND').inputs['Color'].default_value = (0.004, 0.004, 0.006, 1)
scene.world = world

scene.render.engine = 'CYCLES'
prefs = bpy.context.preferences.addons['cycles'].preferences
prefs.compute_device_type = 'METAL'
prefs.get_devices()
for device in prefs.devices:
    device.use = device.type == 'METAL'
scene.cycles.device = 'GPU'
scene.cycles.samples = samples
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 6
# The screenshots keep their own colours; a film look would grey them.
scene.view_settings.view_transform = 'Standard'
# The site lays a dark tint over every banner so the title can be read.
# A game's bright screens need less help, or they drown the link in the corner.
scene.view_settings.exposure = 0 if shot == 'first' else 0.1 if sideways else 1.15
scene.render.resolution_x = width
scene.render.resolution_y = round(width / ratio)
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.filepath = out
bpy.ops.render.render(write_still=True)
print('made', out)

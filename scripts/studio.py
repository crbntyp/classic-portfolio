"""
What the 3D pictures share: an iPhone at its real size, lights, a camera and the
render. One unit is one centimetre. Runs in Blender; phones3d.py and desks3d.py
are the scripts to call.
"""
import math

import bpy
from mathutils import Euler, Vector

W, H, D = 7.19, 15.0, 0.88          # body
CORNER = 1.13
BEZEL = 0.26                        # edge of the body to the picture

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


def screen_material(path, glow=1.25, shine=0.06):
    m = material('Screen', (0, 0, 0), 0.12)
    nodes, links = m.node_tree.nodes, m.node_tree.links
    b = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED')
    tex = nodes.new('ShaderNodeTexImage')
    tex.image = bpy.data.images.load(path)
    tex.interpolation = 'Cubic'
    links.new(tex.outputs['Color'], b.inputs['Emission Color'])
    b.inputs['Emission Strength'].default_value = glow
    # Barely shiny: a light mirrored in the picture washes the app out.
    b.inputs['Specular IOR Level'].default_value = shine
    return m


TITANIUM = material('Titanium', (0.42, 0.42, 0.44), 0.24, metal=1.0)
GLASS = material('Glass', (0.002, 0.002, 0.002), 0.06)
HOLE = material('Hole', (0, 0, 0), 0.6)
next(n for n in HOLE.node_tree.nodes if n.type == 'BSDF_PRINCIPLED').inputs['Specular IOR Level'].default_value = 0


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


def phone(path, at, turn, tip=(0, 0), sideways=False, **screen):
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
    parts.append(link(mesh, 'Screen', screen_material(path, **screen)))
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


def render(out, width, ratio, samples, exposure=0.0, air=(0.004, 0.004, 0.006), strength=1.0):
    """The picture itself. Air is the colour of the light that comes from nowhere in particular."""
    world = bpy.data.worlds.new('World')
    world.use_nodes = True
    sky = next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND')
    sky.inputs['Color'].default_value = (*air, 1)
    sky.inputs['Strength'].default_value = strength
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
    scene.view_settings.exposure = exposure
    scene.render.resolution_x = width
    scene.render.resolution_y = round(width / ratio)
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.filepath = out
    bpy.ops.render.render(write_still=True)
    print('made', out)

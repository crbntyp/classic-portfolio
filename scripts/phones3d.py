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
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from studio import camera, light, link, material, phone, render, scene  # noqa: E402

shot, out, width, samples, *screens = sys.argv[sys.argv.index('--') + 1:]
shot, _, ground = shot.partition(':')
width, samples = int(width), int(samples)
# Floodlights are small and bright enough to show in even a barely shiny screen.
SCREEN = {'shine': 0} if ground == 'turf' else {}

PINK, AMBER, COOL = (1.0, 0.03, 0.3), (1.0, 0.42, 0.08), (0.72, 0.84, 1.0)
SUN, DUSK = (1.0, 0.56, 0.24), (0.3, 0.42, 1.0)
FLOOD = (0.9, 0.97, 1.0)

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
        phone(screens[0], (-2.6, 4.7, 0), 7, sideways=True, **SCREEN)
        phone(screens[1], (2.9, -4.9, 0), -8, sideways=True, **SCREEN)
        camera((0.6, -24, 38), (0.2, -0.3, 0), 62)
    else:
        ratio = 4096 / 1400
        for n, (path, turn) in enumerate(zip(screens, (6, -5, 7, -6, -7, 5, -6, 8))):
            back = n < 4
            phone(path, ((n % 4 - 1.5) * 17.6 + (-3.4 if back else 3.4), 4.9 if back else -5.1, 0), turn, sideways=True, **SCREEN)
        camera((0, -32, 58), (0, 0, 0), 46)
        far = 1.35
elif shot == 'first':
    ribs(24)
    ratio = 3 / 2
    phone(screens[0], (-5.9, 0.5, 0), 11, **SCREEN)
    phone(screens[1], (6.3, -0.5, 0), -31, **SCREEN)
    camera((0.4, -25, 40), (0.3, -0.3, 0), 61)
else:
    ribs(24)
    ratio = 4096 / 1400
    for n, (path, turn) in enumerate(zip(screens, (13, -11, 9, -14, 12))):
        phone(path, ((n - 2) * 11.4, 0.9 if n % 2 else -0.9, 0), turn, **SCREEN)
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

# The site lays a dark tint over every banner so the title can be read.
# A game's bright screens need less help, or they drown the link in the corner.
render(out, width, ratio, samples, 0 if shot == 'first' else 0.1 if sideways else 1.15)

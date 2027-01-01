"""
A website on a 24 inch iMac with its phone version beside it, on a set in the
client's own colour with something from their world. Made for Time Traveller.
Runs in its own Blender with no window, so nothing open in Blender is touched.

  /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup -P scripts/desks3d.py -- \
      <set> <out.png> <width> <samples> <wide.png> <phone.png>

  set    "bus" "books" "plates" "keys" "houses"   16:10, one client each
         "row"   five colours side by side, for a banner. Five wide pictures
         "trio"  the middle three of the row, 3:2, for a card. The same five
         Both take which five, in order: row:bus,books,plates,keys,houses

scripts/redesigns.mjs photographs the live pages and calls this for every picture.

Wide pictures are 16:9 and phone ones a whole iPhone screen, clock and all.
To add a client, give it a colour in COLOURS and a function like the five below,
and list that in SETS.
"""
import math
import os
import sys

import bpy
from mathutils import Euler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from studio import H, HOLE, camera, light, link, material, outline, phone, render, scene, screen_material, slab  # noqa: E402

name, out, width, samples, *screens = sys.argv[sys.argv.index('--') + 1:]
width, samples = int(width), int(samples)
name, _, order = name.partition(':')
FONT = '/System/Library/Fonts/Supplemental/Arial Bold.ttf'


# ---------- shapes ----------

def paint(colour, rough=0.55, coat=0.0):
    """A hex colour, as the eye reads it rather than as light adds up."""
    parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return material('Paint', tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in parts), rough, coat=coat)


def soften(ob, by, angle=40):
    mod = ob.modifiers.new('Soft', 'BEVEL')
    mod.width, mod.segments, mod.limit_method, mod.angle_limit = by, 4, 'ANGLE', math.radians(angle)
    return ob


def box(x, y, z, w, d, h, mat, bevel=0.15, r=0.3):
    """w across, d deep and h high, standing on z."""
    ob = slab('Box', w, d, min(r, w / 2.01, d / 2.01), 0, h, mat, bevel=min(bevel, h / 3))
    ob.location = (x, y, z)
    return ob


def lathe(points, mat, at=(0, 0, 0), steps=128):
    """Something round, from the outline of one side as (radius, height)."""
    n, verts, faces = len(points), [], []
    for i in range(steps):
        a = 2 * math.pi * i / steps
        verts += [(r * math.cos(a), r * math.sin(a), z) for r, z in points]
        j = (i + 1) % steps
        faces += [(i * n + k, j * n + k, j * n + k + 1, i * n + k + 1) for k in range(n - 1)]
    mesh = bpy.data.meshes.new('Round')
    mesh.from_pydata(verts, [], faces)
    for p in mesh.polygons:
        p.use_smooth = True
    ob = link(mesh, 'Round', mat)
    ob.location = at
    return ob


def prism(points, depth, mat, y=0.0, bevel=0.1):
    """A flat shape seen from the front, as (across, up), given depth."""
    n = len(points)
    mesh = bpy.data.meshes.new('Prism')
    verts = [(x, 0, z) for x, z in points] + [(x, depth, z) for x, z in points]
    sides = [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
    mesh.from_pydata(verts, [], [tuple(range(n)), tuple(reversed(range(n, 2 * n))), *sides])
    ob = link(mesh, 'Prism', mat)
    ob.location.y = y
    return soften(ob, bevel) if bevel else ob


def oblong(x, z, w, h):
    return [(x, z), (x + w, z), (x + w, z + h), (x, z + h)]


def words(text, size, mat, at):
    curve = bpy.data.curves.new('Words', 'FONT')
    curve.body, curve.size, curve.extrude = text, size, 0.02
    curve.align_x, curve.align_y, curve.font = 'CENTER', 'CENTER', bpy.data.fonts.load(FONT, check_existing=True)
    curve.materials.append(mat)
    ob = bpy.data.objects.new('Words', curve)
    scene.collection.objects.link(ob)
    ob.location = at
    return ob


def group(parts, at=(0, 0, 0), turn=0, tilt=0, lean=0, size=1.0):
    root = bpy.data.objects.new('Group', None)
    scene.collection.objects.link(root)
    for p in parts:
        p.parent = root
    root.location, root.scale = at, (size,) * 3
    root.rotation_euler = Euler((math.radians(tilt), math.radians(lean), math.radians(turn)))
    return root


# ---------- what stands on the set ----------

def imac(path, at, turn, shell, chin):
    """At its real size: 54.7 wide and 46 high on its stand."""
    w, h, d = 54.7, 39.4, 1.15
    metal, front, pale = paint(shell, 0.38), paint(chin, 0.32, 0.3), paint('#f6f7f8', 0.3, 0.3)
    top = h / 2 - 0.07
    parts = [slab('Body', w, h, 1.5, 0, d, metal, bevel=0.16),
             slab('Chin', w - 0.14, h - 0.14, 1.43, d - 0.05, d + 0.02, front, bevel=0.01)]
    # The glass is round at the top and square where it meets the chin.
    side = w / 2 - 0.07
    edge = [(x, y) for x, y in outline(w - 0.14, 32, 1.43) if y > 0] + [(-side, -16), (side, -16)]
    glass = prism(edge, 0.05, pale, bevel=0)
    glass.rotation_euler.x, glass.location = math.radians(-90), (0, top - 16, d + 0.05)
    parts.append(glass)
    across, up = 52.0, 29.25
    points = outline(across, up, 0.12)
    mesh = bpy.data.meshes.new('Screen')
    mesh.from_pydata([(x, y, d + 0.056) for x, y in points], [], [tuple(range(len(points)))])
    uv = mesh.uv_layers.new()
    for loop in mesh.loops:
        x, y = points[loop.vertex_index]
        uv.data[loop.index].uv = (x / across + 0.5, y / up + 0.5)
    picture = link(mesh, 'Screen', screen_material(path, glow=1, shine=0))
    picture.location.y = top - 16
    eye = slab('Eye', 0.34, 0.34, 0.169, d + 0.05, d + 0.055, HOLE)
    eye.location.y = top - 0.68
    head = group(parts + [picture, eye], (0, 0, 7.2 + h / 2), tilt=86)

    # The foot and the neck are one plate, bent.
    line = [(-8.2, 0.25)] + [(4.6 + 2.2 * math.sin(a), 2.45 - 2.2 * math.cos(a)) for a in (math.radians(v) for v in range(0, 81, 8))] + [(5.2, 24)]
    verts, faces = [], []
    for i, (y, z) in enumerate(line):
        a, b = line[max(0, i - 1)], line[min(len(line) - 1, i + 1)]
        run, rise = b[0] - a[0], b[1] - a[1]
        long = math.hypot(run, rise)
        ny, nz = -rise / long * 0.25, run / long * 0.25
        verts += [(-6.5, y + ny, z + nz), (6.5, y + ny, z + nz), (6.5, y - ny, z - nz), (-6.5, y - ny, z - nz)]
        if i:
            q = i * 4 - 4
            faces += [(q + k, q + (k + 1) % 4, q + 4 + (k + 1) % 4, q + 4 + k) for k in range(4)]
    last = len(verts)
    mesh = bpy.data.meshes.new('Stand')
    mesh.from_pydata(verts, [], faces + [(3, 2, 1, 0), (last - 4, last - 3, last - 2, last - 1)])
    return group([head, soften(link(mesh, 'Stand', metal), 0.08, 50)], at, turn)


def handset(path, at, turn, size=1.7):
    """Bigger than life beside the iMac, or nobody could read it."""
    back = -12
    p = phone(path, (0, 0, 0), 0, glow=1, shine=0)
    p.rotation_euler = Euler((math.radians(90 + back), 0, 0))
    p.location = (0, 0, H / 2 * math.cos(math.radians(back)) + 0.05)
    return group([p], at, turn, size=size)


def room(colour, left=-320, right=320):
    """Floor and wall in one sheet, curved where they meet."""
    bend = [(48 + 34 * math.sin(a), 34 - 34 * math.cos(a)) for a in (math.radians(v) for v in range(3, 91, 3))]
    verts, faces = [], []
    for i, (y, z) in enumerate([(-260, 0), (48, 0), *bend, (82, 260)]):
        verts += [(left, y, z), (right, y, z)]
        if i:
            faces.append((2 * i - 2, 2 * i - 1, 2 * i + 1, 2 * i))
    mesh = bpy.data.meshes.new('Room')
    mesh.from_pydata(verts, [], faces)
    for p in mesh.polygons:
        p.use_smooth = True
    return link(mesh, 'Room', paint(colour, 0.8))


# ---------- the sets ----------

# The wall, the iMac and its paler chin, in the order the row stands in.
COLOURS = {
    'bus': ('#ffe100', '#ffd400', '#ffe873'),
    'books': ('#b4cc35', '#9dbb1f', '#d3e48a'),
    'plates': ('#b0007c', '#d3008f', '#f797d3'),
    'keys': ('#3eb39a', '#0f8a77', '#9adccd'),
    'houses': ('#fd672b', '#e9501a', '#ffbd9f'),
}


def bus():
    """A stop on a kerb."""
    black, yellow, white = paint('#101010', 0.5), paint('#ffe600', 0.5), paint('#f6f6f4', 0.5)
    box(3, 2, 0, 98, 34, 3.2, black, 0.5, r=1.2)
    for i in range(-5, 6):
        box(3 + i * 8.6, -14.2, 3.2, 4.6, 0.9, 0.08, yellow, 0.01)
    lathe([(0, 0), (0.9, 0), (0.9, 41), (0, 41)], black, (39, 9, 3.2))
    disc = slab('Disc', 10.4, 10.4, 5.19, 1, 1.12, yellow, bevel=0.03)
    disc.location.y = 1.4
    strip = slab('Strip', 11, 1.8, 0.5, 1, 1.12, white)
    strip.location.y = -6.1
    group([slab('Flag', 15, 17, 2.2, 0, 1, black, bevel=0.2), disc, strip, words('271', 5.2, black, (0, 1.3, 1.16))],
          (39, 7.6, 46), turn=-14, tilt=90)
    return (-10, 4, 3.2), (21, -12, 3.25)


def book(long, deep, thick, cover):
    """Lying down, with its spine along the left."""
    cloth, paper = paint(cover, 0.45), paint('#f4ecd8', 0.9)
    return [box(0, 0, 0, long, deep, 0.35, cloth, 0.06, r=0.12), box(0, 0, thick - 0.35, long, deep, 0.35, cloth, 0.06, r=0.12),
            box(0.2 - long / 2, 0, 0, 0.4, deep, thick, cloth, 0.08, r=0.12), box(0.1, 0, 0.3, long - 0.7, deep - 0.7, thick - 0.6, paper, 0.03, r=0.05)]


def books():
    """A pile to stand on and a few on the shelf."""
    z = 0
    for wide, deep, thick, cover, x, turn in ((68, 30, 3.8, '#0d6b62', -8, 2), (61, 28, 3.2, '#f2ead6', -10, -2), (65, 29, 3.6, '#e2604a', -8, 1)):
        group(book(deep, wide, thick, cover), (x, 3, z), turn + 90)
        z += thick + 0.02
    x = 31
    for thick, high, cover, band in ((4.2, 30, '#1f4f3a', '#b4cc35'), (3.4, 27, '#f2ead6', '#e2604a'), (5, 34, '#23305f', '#f0b92d'), (3.2, 26, '#f0b92d', '#1b2000'), (4.4, 31, '#c8452f', '#f2ead6')):
        # Stood on end, spine to the front, with a band round it where a title goes.
        stood = group(book(21, high, thick, cover), (-thick / 2, 0, high / 2), turn=90, tilt=90)
        label = prism(oblong(-thick / 2 + 0.25, high * 0.62, thick - 0.5, high * 0.22), 0.1, paint(band, 0.5), -10.56, 0)
        group([stood, label], (x + thick / 2, 15, 0))
        x += thick + 0.15
    return (-9, 3, z), (26, -13, 0)


def plates():
    """A stack, and the big one on its edge."""
    white, blue = paint('#fbfbf8', 0.22, 0.6), paint('#00a0e3', 0.25, 0.6)
    box(-9, 3, 0, 64, 32, 3, paint('#ffcc00', 0.5), 0.5, r=3)
    small = ([(0, 0.35), (7.8, 0.35), (8.6, 0.5), (13.2, 1.75), (13.4, 1.95), (13.2, 2.1), (8.4, 0.95), (7.6, 0.8), (0, 0.8)],
             [(12.5, 1.93), (13.25, 2.13), (13.45, 1.98), (13.25, 1.82)])
    for i in range(6):
        for shape, colour in zip(small, (white, blue)):
            lathe(shape, colour, (39, 10, i * 1.25))
    large = ([(0, 0.35), (9.5, 0.35), (10.5, 0.5), (16, 2.1), (16.3, 2.35), (16, 2.5), (10.3, 1), (9.3, 0.85), (0, 0.85)],
             [(15.1, 2.27), (16.05, 2.54), (16.35, 2.38), (16.05, 2.2)])
    group([lathe(shape, colour) for shape, colour in zip(large, (white, blue))], (43, 27, 16.2), turn=-8, tilt=80)
    return (-10, 4, 3), (23, -13, 0)


def keys():
    """The keypad from the page: 999, then 55 if you can't speak."""
    dark, mid, white = paint('#00302f'), paint('#0d5450', 0.4), paint('#ffffff', 0.4)
    prism([(-46, 0), (36, 0), (29, 4.2), (-39, 4.2)], 32, dark, -12, 0.4)
    prism([(38, 0), (48, 0), (78, 74), (68, 74)], 3, paint('#ffd400', 0.5), 34, 0.2)
    pad = [slab('Pad', 27, 35, 3, 0, 2.6, dark, bevel=0.5)]
    for i, c in enumerate('123456789*0#'):
        x, y, pressed = (i % 3 - 1) * 8, (1.5 - i // 3) * 8, c == '5'
        top = 3.3 if pressed else 3.9
        key = slab('Key', 7, 7, 1.6, 2.6, top, white if pressed else mid, bevel=0.4)
        key.location = (x, y, 0)
        pad += [key, words(c, 3.6, dark if pressed else white, (x, y - (0.6 if c == '*' else 0), top + 0.03))]
    group(pad, (41, 8, 17.4), turn=-15, tilt=74)
    return (-11, 4, 4.2), (21, -14, 0)


def houses():
    """Two that are joined: one paid for, and next door still pale."""
    navy, cream, slate, pale = paint('#1b2733'), paint('#fdebe0', 0.6), paint('#5d7183', 0.6), paint('#ffb694', 0.6)
    box(-10, 3, 0, 64, 30, 3, navy, 0.5, r=0.8)

    def half(wall, roof, door, pane):
        parts = [prism(oblong(0, 0, 17, 20), 15, wall, 0, 0.15), prism([(-1, 20), (17, 20), (17, 30), (6, 30)], 16, roof, -0.5, 0.15),
                 prism(oblong(2.6, 0, 4, 8.8), 0.6, door, -0.5, 0.08), prism(oblong(13.6, 30, 3.4, 4.5), 4, wall, 5)]
        for x, z, w, h in ((2.4, 12.4, 4.6, 5), (10, 12.4, 4.6, 5), (9, 2.6, 6, 6.6)):
            parts += [prism(oblong(x - 0.5, z - 0.5, w + 1, h + 1), 0.6, cream, -0.35, 0.05), prism(oblong(x, z, w, h), 0.5, pane, -0.5, 0.03),
                      prism(oblong(x + w / 2 - 0.15, z, 0.3, h), 0.4, cream, -0.6, 0)]
        return group(parts)

    ours, theirs = half(navy, slate, paint('#e9501a', 0.5), paint('#ffd48a', 0.4)), half(pale, cream, pale, cream)
    theirs.location.x, theirs.scale.x = 34, -1
    group([ours, theirs], (26, 20, 0), turn=-9, size=0.95)
    return (-12, 3, 3), (20, -14, 0)


SETS = {'bus': bus, 'books': books, 'plates': plates, 'keys': keys, 'houses': houses}


def row():
    """Five colours side by side, like stripes, with an iMac in each."""
    pitch = 58
    for i, (path, (wall, shell, chin)) in enumerate(zip(screens, five)):
        x = (i - 2) * pitch
        room(wall, x - pitch / 2 if i else -320, x + pitch / 2 if i < 4 else 320)
        imac(path, (x, 0 if i % 2 else -13, 0), (16, 10, 0, -10, -16)[i], shell, chin)


if name in ('row', 'trio'):
    five = [COLOURS[c] for c in (order.split(',') if order else list(COLOURS)[:5])]
    if len(screens) != 5 or len(five) != 5:
        sys.exit('five colours, and a wide picture for each')
    row()
    if name == 'row':
        ratio, exposure = 4096 / 1380, 0.3
        camera((0, -250, 44), (0, 0, 25), 37)
    else:
        ratio, exposure = 3 / 2, 0
        camera((0, -215, 44), (0, 0, 22), 60)
elif name in SETS and len(screens) == 2:
    wall, shell, chin = COLOURS[name]
    room(wall)
    desk, hand = SETS[name]()
    imac(screens[0], desk, 9, shell, chin)
    handset(screens[1], hand, -14)
    ratio, exposure = 16 / 10, 0
    camera((7, -200, 46), (7, 0, 24 + desk[2] * 0.3), 69)
else:
    sys.exit(__doc__)

# A big soft light from the front left, one to fill the right, and one from above.
light((-80, -110, 120), (0, 0, 18), (90, 80), 215000, (1, 0.98, 0.95))
light((120, -90, 70), (10, 0, 20), (70, 70), 66000, (0.95, 0.97, 1))
light((0, 30, 150), (0, 10, 0), (160, 50), 58000, (1, 1, 1))
render(out, width, ratio, samples, exposure, air=(1, 1, 1), strength=0.45)

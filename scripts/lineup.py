"""
One wide banner from a set of square paintings: the figures are lifted off their
backgrounds and stood together in two rows, at full size, so nothing is stretched.
Made for Realmkeeper Artwork, whose class paintings all share one ruined city.

Needs numpy, which Blender's Python has, and Pillow, which the Mac's Python has,
so it runs in the first and hands reading and saving to the second:

  /Applications/Blender.app/Contents/Resources/5.2/python/bin/python3.13 scripts/lineup.py \
      <folder of paintings> <work folder> <out.png>

Paintings start with a three figure number, as they do in _originals. The work
folder keeps the masks (made once, by cutout.swift) and the resized pictures.
To change who is in it, edit BACK, FRONT and HEAD.
"""
import glob
import json
import os
import subprocess
import sys

W, H = 4096, 1380
SIDE = 1254            # every painting is this square
MAC_PYTHON = '/usr/bin/python3'

# painting, where its face goes across the banner, top edge, size, then optionally
# flipped, and how much of its width to keep (to drop a stray arm or wing).
# Drawn in this order, so the last is nearest. On a phone only the middle 1520 shows,
# and the "All work" link sits at 170 to 420 or 730 to 890 across: keep faces off it.
BACK = [
    (168, 4000, 0, .84),               # rogue
    (180, 130, -45, .78),              # warlock
    (166, 3640, -10, .84),             # priest
    (178, 1490, -10, .84),             # shaman
    (124, 1195, 0, .8),                # druid
    (135, 2960, 0, .84, False, .74),   # evoker
    (151, 2330, -10, .8),              # monk
]
FRONT = [
    (115, 500, 190, .97),              # warrior
    (117, 3330, 200, .97, False, .86),  # demon hunter
    (138, 3880, 440, .86, True),       # hunter
    (144, 1040, 230, .95),             # mage
    (157, 2670, 200, .97, True),       # paladin
    (109, 1980, 140, 1.07),            # death knight
]
# paintings whose sky is used behind them all
SKY = [168, 140, 116, 171, 113, 138, 172, 141, 129, 169]
SKY_SIZE = int(SIDE * 1.3)

# where the face is across its own painting, 0 to 1
HEAD = {109: .69, 115: .5, 117: .54, 124: .56, 135: .52, 138: .46, 144: .53,
        151: .45, 157: .52, 166: .45, 168: .34, 178: .54, 180: .55}
# how much of the loose fire and light around a figure to keep, 1 if not listed.
# None where the whole sky is lit, because it would only smear.
LIGHT = {157: 0., 166: 0., 178: .8, 180: .25}
# how far a front figure glows onto what is behind it, .5 if not listed
GLOW = {157: .3}


# ---------- Pillow side, run by the Mac's Python ----------

def find(folder, number):
    return glob.glob(f'{folder}/{number:03d}-*')[0]


def resize(job):
    from PIL import Image
    paintings, work, number, size = job
    name = f'{work}/sized/{number:03d}-{size}'
    if os.path.exists(name + '.mask'):
        return
    picture = find(paintings, number)
    mask = f'{work}/masks/{os.path.splitext(os.path.basename(picture))[0]}.png'
    for path, mode, end in ((picture, 'RGB', '.rgb'), (mask, 'L', '.mask')):
        image = Image.open(path).convert(mode)
        if image.size != (size, size):
            image = image.resize((size, size), Image.LANCZOS)
        with open(name + end, 'wb') as f:
            f.write(image.tobytes())


def pillow(task, *args):
    if task == 'resize':
        from multiprocessing.pool import ThreadPool
        with ThreadPool(4) as pool:
            pool.map(resize, [(args[0], args[1], *pair) for pair in json.loads(args[2])])
    else:
        from PIL import Image
        raw, out = args
        with open(raw, 'rb') as f:
            Image.frombytes('RGB', (W, H), f.read()).save(out)
        os.remove(raw)


def call_pillow(*args):
    subprocess.run([MAC_PYTHON, os.path.abspath(__file__), '--pillow', *args], check=True)


if sys.argv[1:2] == ['--pillow']:
    pillow(*sys.argv[2:])
    sys.exit()

if len(sys.argv) != 4:
    sys.exit(__doc__)


# ---------- numpy side ----------

import numpy as np  # noqa: E402

paintings, work, out = (os.path.abspath(a) for a in sys.argv[1:])


def make_masks(numbers):
    """Cut out whichever figures have no mask yet."""
    os.makedirs(f'{work}/masks', exist_ok=True)
    os.makedirs(f'{work}/sized', exist_ok=True)
    pictures = [find(paintings, n) for n in numbers]
    missing = [p for p in pictures
               if not os.path.exists(f'{work}/masks/{os.path.splitext(os.path.basename(p))[0]}.png')]
    if missing:
        tool = f'{work}/cutout'
        source = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cutout.swift')
        subprocess.run(['xcrun', 'swiftc', '-O', source, '-o', tool], check=True)
        subprocess.run([tool, f'{work}/masks', *missing], check=True)


def painting(number, size):
    data = np.fromfile(f'{work}/sized/{number:03d}-{size}.rgb', np.uint8)
    return data.reshape(size, size, 3).astype(np.float32)


def mask(number, size):
    data = np.fromfile(f'{work}/sized/{number:03d}-{size}.mask', np.uint8)
    return data.reshape(size, size).astype(np.float32) / 255


def smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def blur(a, radius):
    """Three box blurs, which is close enough to a gaussian."""
    for axis in (0, 1):
        for _ in range(3):
            pad = [(0, 0)] * a.ndim
            pad[axis] = (radius + 1, radius)
            total = np.cumsum(np.pad(a, pad, mode='edge'), axis=axis, dtype=np.float64)
            n, span = a.shape[axis], 2 * radius + 1
            high = np.take(total, range(span, span + n), axis=axis)
            low = np.take(total, range(0, n), axis=axis)
            a = ((high - low) / span).astype(np.float32)
    return a


def sky():
    """The city behind everyone: many paintings averaged, leaving out figures and magic."""
    size, top = SKY_SIZE, 40
    total = np.zeros((H, W, 3), np.float32)
    weight = np.zeros((H, W, 1), np.float32)
    across = np.arange(size) / size
    fade = smooth(np.minimum(across, 1 - across) * 3)[None, :]
    for i, number in enumerate(SKY):
        x = int(i * (W - size) / (len(SKY) - 1))
        image = painting(number, size)[top:top + H]
        figure = np.clip(blur(mask(number, size), 20) * 3, 0, 1)[top:top + H]
        colour = blur(image.max(2) - image.min(2), 6)
        w = ((1 - figure) ** 2 * fade * np.clip(1.25 - colour / 40, .004, 1) + 1e-4 * fade)[..., None]
        total[:, x:x + size] += image * w
        weight[:, x:x + size] += w
    image = blur(total / np.maximum(weight, 1e-6), 3)
    grey = image.mean(2, keepdims=True)
    return (grey + (image - grey) * .55) * np.array([.86, .95, 1.12]) * 1.05


def stand(scene, number, face, top, scale, flip=False, keep=1., *, dim=1., haze=0., glow=.5, feet=0):
    size = int(SIDE * scale)
    image, shape = painting(number, size), mask(number, size)
    if flip:
        image, shape = image[:, ::-1], shape[:, ::-1]
    head = 1 - HEAD[number] if flip else HEAD[number]
    middle = face - (head - .5) * SIDE * scale

    # soften any edge where the painting itself cuts the figure off
    line = np.arange(size)
    shape = smooth((shape - .08) / .84)
    if keep < 1:
        shape = shape * smooth((keep * size - line) / 60)[None, :]
    whole = shape
    left = 90 if (whole[:, 3] > .4).sum() > 20 else 10
    right = 90 if (whole[:, -4] > .4).sum() > 20 else 10
    shape = shape * (smooth(line / left) * smooth((size - 1 - line) / right))[None, :]
    if top > 0:
        shape = shape * smooth((line + 14) / 60)[:, None]
    if feet:
        shape = shape * smooth((size - 1 - line) / feet)[:, None]

    # room around the figure for its shadow and glow
    room = 260
    inside = slice(room, room + size)
    figure = np.zeros((size + 2 * room, size + 2 * room, 3), np.float32)
    figure[inside, inside] = image * shape[..., None]
    solid = np.zeros(figure.shape[:2], np.float32)
    solid[inside, inside] = shape
    x, y = int(middle - size / 2) - room, int(top) - room
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(W, x + figure.shape[1]), min(H, y + figure.shape[0])
    here = (slice(y0, y1), slice(x0, x1))
    mine = (slice(y0 - y, y1 - y), slice(x0 - x, x1 - x))

    scene[here] *= (1 - .62 * blur(solid, 40)[mine])[..., None]

    bright = figure * np.clip((figure.max(2, keepdims=True) - 105) / 110, 0, 1)
    halo = blur(bright, 56) * 1.6 + blur(bright, 20) * .5
    scene[here] += halo[mine] * glow * (1 - scene[here] / 300)

    # fire and lightning the cut out left behind, added as light
    top_light = image.max(2)
    colour = top_light - image.min(2)
    edge = smooth(np.minimum(line, size - 1 - line) / 170)[None, :] \
        * smooth(np.minimum(line + 30, size - 1 - line) / 170)[:, None]
    loose = blur(smooth((top_light - 120) / 90)
                 * np.maximum(smooth((colour - 45) / 60), smooth((top_light - 185) / 40)), 2)
    loose = loose * (1 - whole) * edge * smooth(blur(whole, 45) * 3.2) * LIGHT.get(number, 1.)
    light = np.zeros_like(figure)
    light[inside, inside] = image * loose[..., None]
    scene[here] += light[mine] * dim * (1 - np.clip(scene[here], 0, 255) / 255)

    figure = figure * dim * (1 - haze) + np.array([58, 66, 82], np.float32) * haze * solid[..., None]
    scene[here] = scene[here] * (1 - solid[mine][..., None]) + figure[mine]


sizes = {(n, SKY_SIZE) for n in SKY} | {(f[0], int(SIDE * f[3])) for f in BACK + FRONT}
make_masks(sorted({n for n, _ in sizes}))
call_pillow('resize', paintings, work, json.dumps(sorted(sizes)))

scene = sky()
for figure in BACK:
    stand(scene, *figure, dim=.8, haze=.1, glow=.45, feet=260)
for figure in FRONT:
    stand(scene, *figure, glow=GLOW.get(figure[0], .5))

# the page lays 60% ink over every banner, so the picture goes in brighter than it should look
scene = 1 - (1 - np.clip(scene / 255, 0, 1)) ** 1.9
grey = scene.mean(2, keepdims=True)
scene = np.clip(grey + (scene - grey) * 1.1, 0, 1) * 255

scene.astype(np.uint8).tofile(f'{work}/out.raw')
call_pillow('save', f'{work}/out.raw', out)
print(f'{out} is {W} by {H}')

#!/usr/bin/env python3
"""
Turns a pet's frames into its pack (pets/<id>/pack/: pack.json + one sheet per animation).

    python3 tools/frames_to_pack.py pets/<id>

Reads pets/<id>/src/build.json (which frames make which animation, and how the pet behaves) and pets/<id>/store.json
(name, author, licence). Every frame is a PNG of the same size (the pet's canvas, transparent around the pet).
Identical frames are stored once. The idle picture's box becomes the body box (contentBox) and its bottom the feet line,
unless build.json says otherwise. Python 3.8+, nothing else (see tools/png.py).

build.json:
{
  "scale": 3,                 picture px per art px (art you drew at 3x: 3); default 1
  "pixel_art": false,         sharp whole pixels when shown; default: true when scale is 1
  "fps": 8,                   default frames per second
  "animations": {
    "idle":  {"frames": "frames/idle", "fps": 6},                  a folder (files in name order) ...
    "wave":  {"frames": ["frames/wave/0.png", "frames/wave/1.png"], "ms": [200, 120], "loop": false},   ... or a list
    "think": {"frames": "frames/think", "order": [0, 1, 2, 1]}     reuse frames in another order
  },
  "states": {...}, "reactions": {...}, "roam": {...}, "tiers": {...}, "bonus": {...}, "idlePool": {...},
  "timings": {...}, "hitBoxes": {...}, "sleep": {...}, "contentBox": {...}, "anchor": {...},
  "antigem": {...}            AntiGem extras: moves, lines, motion, events, looks, emoji, treat, special
}
Animations named like a state (thinking, working...), a reaction (tapLeft, tapRight, tickle, annoyed, drag), a move
(dance, eat, special...) or roam/walk are bound to it when build.json doesn't say.
"""
import glob
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import png  # noqa: E402

STATES = ['idle', 'thinking', 'working', 'juggling', 'sweeping', 'notification', 'attention', 'error', 'carrying',
          'sleeping', 'waking']
REACTIONS = ['tapLeft', 'tapRight', 'tickle', 'annoyed', 'drag']
MOVES = ['dance', 'special', 'eat', 'wave', 'hop', 'spin', 'yawn', 'look', 'love', 'happy', 'surprised', 'dizzy', 'angry']
ROAM = ['roam', 'walk', 'run', 'swim', 'fly', 'hop']
SIDE = 4096


def fail(msg):
    print('error: ' + msg)
    sys.exit(1)


def frame_files(src, spec, name):
    f = spec.get('frames')
    if isinstance(f, str):
        d = os.path.join(src, f)
        if not os.path.isdir(d):
            fail('%s: no folder %s' % (name, f))
        files = sorted(glob.glob(os.path.join(d, '*.png')))
    elif isinstance(f, list):
        files = [os.path.join(src, x) for x in f]
    else:
        fail('%s: "frames" must be a folder or a list of files' % name)
    if not files:
        fail('%s has no frames' % name)
    return files


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)
    pet = os.path.abspath(sys.argv[1])
    pid = os.path.basename(pet.rstrip('/'))
    src = os.path.join(pet, 'src')
    try:
        build = json.load(open(os.path.join(src, 'build.json'), encoding='utf-8'))
    except (OSError, ValueError) as e:
        fail('src/build.json: %s' % e)
    try:
        store = json.load(open(os.path.join(pet, 'store.json'), encoding='utf-8'))
    except (OSError, ValueError) as e:
        fail('store.json: %s' % e)

    scale = int(build.get('scale', 1))
    fps = float(build.get('fps', 8))
    anims_in = build.get('animations') or {}
    if 'idle' not in anims_in and not (build.get('states') or {}).get('idle'):
        fail('there must be an "idle" animation (or states.idle naming one)')

    out = os.path.join(pet, 'pack')
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    W = H = None
    animations = {}
    first = {}
    total = 0
    for name, spec in anims_in.items():
        files = frame_files(src, spec, name)
        cells = []
        keys = {}
        seq = []
        for f in files:
            w, h, px = png.read(f)
            if W is None:
                W, H = w, h
                if W % scale or H % scale:
                    fail('frames are %dx%d: not a whole number of art pixels at scale %d' % (W, H, scale))
            if (w, h) != (W, H):
                fail('%s is %dx%d, the other frames are %dx%d (every frame is the whole canvas)' % (f, w, h, W, H))
            k = bytes(px)
            if k not in keys:
                keys[k] = len(cells)
                cells.append(px)
            seq.append(keys[k])
        if name not in first:
            first[name] = cells[0]
        order = spec.get('order')
        if order:
            seq = [seq[min(max(int(i), 0), len(seq) - 1)] for i in order]
        f_fps = float(spec.get('fps', fps))
        ms = spec.get('ms')
        if isinstance(ms, list):
            times = [int(ms[min(i, len(ms) - 1)]) for i in range(len(seq))]
        elif ms:
            times = [int(ms)] * len(seq)
        else:
            times = [max(16, round(1000 / f_fps))] * len(seq)
        cols = max(1, min(len(cells), SIDE // W))
        rows = (len(cells) + cols - 1) // cols
        if rows * H > SIDE:
            fail('%s: %d different frames of %dx%d do not fit one 4096 px sheet (fewer frames or smaller art)' % (name, len(cells), W, H))
        sw, sh = cols * W, rows * H
        sheet = bytearray(sw * sh * 4)
        for i, c in enumerate(cells):
            ox, oy = (i % cols) * W, (i // cols) * H
            for y in range(H):
                sheet[((oy + y) * sw + ox) * 4:((oy + y) * sw + ox + W) * 4] = c[y * W * 4:(y + 1) * W * 4]
        png.write(os.path.join(out, name + '.png'), sw, sh, sheet)
        animations[name] = {
            'sheet': name + '.png', 'frameW': W, 'frameH': H, 'cols': cols,
            'box': {'x': 0, 'y': 0, 'w': W // scale, 'h': H // scale},
            'loop': bool(spec.get('loop', True)),
            'frames': [{'i': c, 'ms': t} for c, t in zip(seq, times)],
        }
        total += len(seq)
        print('  %-14s %3d frames, %3d different, %dx%d sheet' % (name, len(seq), len(cells), sw, sh))

    names = list(animations)
    states = dict(build.get('states') or {})
    if 'idle' not in states:
        states['idle'] = ['idle']
    for s in STATES:
        if s not in states and s in names:
            states[s] = [s]
    reactions = dict(build.get('reactions') or {})
    for r in REACTIONS:
        if r not in reactions and r in names:
            reactions[r] = r
    ext = dict(build.get('antigem') or {})
    ext['version'] = 1
    moves = dict(ext.get('moves') or {})
    for m in MOVES:
        if m not in moves and m in names:
            moves[m] = m
    if moves:
        ext['moves'] = moves

    idle_name = states['idle'][0]
    if idle_name not in first:
        fail('states.idle names "%s", which is not an animation' % idle_name)
    box = png.bounds(W, H, first[idle_name])
    if box is None:
        fail('the first idle frame is empty')
    l, t, r, b = box
    content = build.get('contentBox') or {'x': round(l / scale, 2), 'y': round(t / scale, 2),
                                          'w': round((r - l) / scale, 2), 'h': round((b - t) / scale, 2)}
    anchor = build.get('anchor') or {'x': round((l + r) / 2 / scale, 2), 'baseline': round(b / scale, 2)}

    pack = {
        'schema': 1,
        'id': pid,
        'name': store.get('name', pid),
        'author': ', '.join(a.get('name', '') for a in store.get('authors', [])) or store.get('author', ''),
        'license': store.get('license', ''),
        'source': store.get('source', 'https://github.com/SantoshKurmi/antigem_pets/tree/main/pets/' + pid),
        'description': store.get('description', ''),
        'pixelArt': bool(build.get('pixel_art', scale == 1)),
        'scale': scale,
        'canvas': {'w': W // scale, 'h': H // scale},
        'anchor': anchor,
        'contentBox': content,
        'animations': animations,
        'states': states,
    }
    if reactions:
        pack['reactions'] = reactions
    roam = build.get('roam')
    if roam is None:
        r = next((n for n in ROAM if n in names), None)
        if r:
            roam = {'anim': r, 'faces': 'right'}
    if roam:
        pack['roam'] = roam
    for k in ('tiers', 'bonus', 'idlePool', 'timings', 'hitBoxes', 'sleep'):
        if build.get(k):
            pack[k] = build[k]
    pack['antigem'] = ext
    with open(os.path.join(out, 'pack.json'), 'w', encoding='utf-8') as f:
        json.dump(pack, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print('%s: %d animations, %d frames -> %s' % (pid, len(animations), total, os.path.relpath(out)))


if __name__ == '__main__':
    main()

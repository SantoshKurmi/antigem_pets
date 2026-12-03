#!/usr/bin/env python3
"""
Sprout, a little seedling living in a terracotta pot: draws every frame as SVG (64x64 art units) and renders it to a
192x192 PNG.

    python3 make.py              every animation
    python3 make.py idle walk    only these

Writes src/svg/<anim>/NN.svg and src/frames/<anim>/NN.png (both rebuilt any time, not kept in git).
Needs Python 3 (standard library only) and rsvg-convert. Then: python3 tools/frames_to_pack.py pets/sprout
"""
import math
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
PX = 192

# ------------------------------------------------------------------ helpers


def n(v):
    s = ('%.2f' % v).rstrip('0').rstrip('.')
    return '0' if s in ('', '-0') else s


def clamp(v, a=0.0, b=1.0):
    return max(a, min(b, v))


def ease(t):
    return 0.5 - 0.5 * math.cos(math.pi * clamp(t))


def lerp(a, b, t):
    return a + (b - a) * t


def sn(t):
    return math.sin(2 * math.pi * t)


def cs(t):
    return math.cos(2 * math.pi * t)


def keys(t, pts):
    """Eased value at t through key points [(t0, v0), (t1, v1), ...]."""
    if t <= pts[0][0]:
        return pts[0][1]
    for (t0, v0), (t1, v1) in zip(pts, pts[1:]):
        if t <= t1:
            return lerp(v0, v1, ease((t - t0) / (t1 - t0)))
    return pts[-1][1]


_uid = [0]


def uid():
    _uid[0] += 1
    return 'c%d' % _uid[0]



# ------------------------------------------------------------------ palette

OL = '#4a2a20'       # outline
SW = 1.6             # outline width
PINK = '#ff8a80'
DEFS = '''<defs>
<radialGradient id="pot" cx="0.3" cy="0.2" r="0.95"><stop offset="0" stop-color="#f7a47a"/><stop offset="0.5" stop-color="#dc7348"/><stop offset="1" stop-color="#b0512f"/></radialGradient>
<linearGradient id="rim" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f8ad84"/><stop offset="1" stop-color="#cf6740"/></linearGradient>
<radialGradient id="soil" cx="0.5" cy="0.6" r="0.6"><stop offset="0" stop-color="#7c5038"/><stop offset="1" stop-color="#4b2e20"/></radialGradient>
<linearGradient id="leaf" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#4f9f37"/><stop offset="1" stop-color="#a9e46c"/></linearGradient>
<linearGradient id="leafd" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="#7a8a3a"/><stop offset="1" stop-color="#c3c46a"/></linearGradient>
<radialGradient id="eye" cx="0.5" cy="0.78" r="0.75"><stop offset="0" stop-color="#8f5d49"/><stop offset="0.55" stop-color="#33201a"/><stop offset="1" stop-color="#1d100c"/></radialGradient>
<radialGradient id="glow" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="#d6fbff" stop-opacity="0.75"/><stop offset="1" stop-color="#d6fbff" stop-opacity="0"/></radialGradient>
<linearGradient id="lid" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f4f1ec"/><stop offset="1" stop-color="#c9c0b4"/></linearGradient>
<linearGradient id="straw" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffd978"/><stop offset="1" stop-color="#e0a73c"/></linearGradient>
<radialGradient id="smoke" cx="0.4" cy="0.35" r="0.7"><stop offset="0" stop-color="#e8e6e3"/><stop offset="1" stop-color="#aaa59f"/></radialGradient>
<linearGradient id="water" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#bdf0ff"/><stop offset="1" stop-color="#4fb2ef"/></linearGradient>
<radialGradient id="petal" cx="0.5" cy="0.9" r="0.9"><stop offset="0" stop-color="#ffd2e6"/><stop offset="1" stop-color="#ff6fa8"/></radialGradient>
<radialGradient id="bloomc" cx="0.4" cy="0.35" r="0.7"><stop offset="0" stop-color="#fff1a6"/><stop offset="1" stop-color="#ffc233"/></radialGradient>
<linearGradient id="packet" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff3d1"/><stop offset="1" stop-color="#f1d79c"/></linearGradient>
</defs>'''


def doc(*parts):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="%d" height="%d">' % (PX, PX)
            + DEFS + ''.join(parts) + '</svg>')


def grp(content, t=None, op=None):
    a = ''
    if t:
        a += ' transform="%s"' % t
    if op is not None and op < 0.999:
        a += ' opacity="%s"' % n(max(0.0, op))
    return '<g%s>%s</g>' % (a, content)


def eye(x, y, kind, side, rx=3.1, ry=3.75, lx=0.0, ly=0.0):
    """One eye. side -1 = the eye on the left of the picture, +1 = right."""
    x += lx * 1.15
    y += ly * 0.95
    o = []
    if kind in ('open', 'wide', 'sparkle', 'half', 'angry', 'sad', 'sleepy'):
        if kind == 'wide':
            rx, ry = rx * 1.12, ry * 1.1
        ball = '<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="url(#eye)"/>' % (n(x), n(y), n(rx), n(ry))
        hx = x - 0.34 * rx + lx * 0.25
        hl = ('<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="#fff"/>' % (n(hx), n(y - 0.4 * ry), n(0.42 * rx), n(0.37 * ry))
              + '<circle cx="%s" cy="%s" r="%s" fill="#fff" opacity="0.85"/>' % (n(x + 0.36 * rx), n(y + 0.4 * ry), n(0.2 * rx)))
        if kind == 'sparkle':
            hl += star(x + 0.3 * rx, y - 0.55 * ry, 1.25, '#fff', None)
        if kind in ('half', 'angry', 'sad', 'sleepy'):
            if kind == 'half':
                yl = yr = y - ry + 2 * ry * 0.48
            elif kind == 'sleepy':
                yl = yr = y - ry + 2 * ry * 0.62
            elif kind == 'angry':      # inner corner low
                yo, yi = y - ry * 0.8, y - ry * 0.12
                yl, yr = (yo, yi) if side < 0 else (yi, yo)
            else:                      # sad: inner corner high, outer low
                yo, yi = y - ry * 0.25, y - ry * 0.95
                yl, yr = (yo, yi) if side < 0 else (yi, yo)
            cid = uid()
            o.append('<clipPath id="%s"><path d="M%s,%s L%s,%s L%s,%s L%s,%s Z"/></clipPath>' % (
                cid, n(x - rx - 1), n(yl), n(x + rx + 1), n(yr), n(x + rx + 1), n(y + ry + 1), n(x - rx - 1), n(y + ry + 1)))
            o.append('<g clip-path="url(#%s)">%s%s</g>' % (cid, ball, hl))

            def hw(yy):
                k = (yy - y) / ry
                return rx * math.sqrt(max(0.0, 1 - k * k)) + 0.35
            o.append('<path d="M%s,%s L%s,%s" stroke="%s" stroke-width="1.25" stroke-linecap="round"/>' % (
                n(x - hw(yl)), n(yl), n(x + hw(yr)), n(yr), OL))
        else:
            o.append(ball + hl)
    elif kind in ('blink', 'sleep'):
        dy = 0.4 if kind == 'blink' else 0.9
        o.append('<path d="M%s,%s Q%s,%s %s,%s" fill="none" stroke="%s" stroke-width="1.45" stroke-linecap="round"/>' % (
            n(x - rx), n(y + dy), n(x), n(y + dy + 2.0), n(x + rx), n(y + dy), OL))
        if kind == 'sleep':
            sx = -side
            o.append('<path d="M%s,%s l%s,%s" stroke="%s" stroke-width="1.1" stroke-linecap="round"/>' % (
                n(x + sx * rx * 0.95), n(y + dy + 0.3), n(sx * 1.0), n(0.7), OL))
    elif kind == 'happy':
        o.append('<path d="M%s,%s Q%s,%s %s,%s" fill="none" stroke="%s" stroke-width="1.6" stroke-linecap="round"/>' % (
            n(x - rx), n(y + 1.3), n(x), n(y - 3.0), n(x + rx), n(y + 1.3), OL))
    elif kind == 'squint':
        d = 1 if side < 0 else -1   # left eye ">" , right eye "<"
        o.append('<path d="M%s,%s L%s,%s L%s,%s" fill="none" stroke="%s" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>' % (
            n(x - d * 2.1), n(y - 2.3), n(x + d * 2.0), n(y), n(x - d * 2.1), n(y + 2.3), OL))
    elif kind == 'dizzy':
        pts = []
        for k in range(40):
            a = k / 39 * 2.6 * 2 * math.pi * (1 if side < 0 else -1)
            r = 0.3 + 2.8 * k / 39
            pts.append('%s,%s' % (n(x + r * math.cos(a)), n(y + r * math.sin(a) * 1.1)))
        o.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="1.15" stroke-linecap="round"/>' % (' '.join(pts), OL))
    return ''.join(o)


def brows(kind, xl, xr, y, w=1.0):
    if not kind:
        return ''
    segs = []
    if kind == 'angry':        # inner ends down
        segs = [(xl - 2.2, y - 1.2, xl + 1.8, y + 0.3), (xr + 2.2, y - 1.2, xr - 1.8, y + 0.3)]
    elif kind == 'worried':    # inner ends up
        segs = [(xl - 2.2, y + 0.2, xl + 1.8, y - 1.2), (xr + 2.2, y + 0.2, xr - 1.8, y - 1.2)]
    elif kind == 'raised':
        segs = [(xl - 2.0, y - 0.6, xl + 2.0, y - 1.1), (xr + 2.0, y - 0.6, xr - 2.0, y - 1.1)]
    elif kind == 'think':      # one up, one flat
        segs = [(xl - 2.0, y + 0.1, xl + 2.0, y + 0.1), (xr - 2.0, y - 1.4, xr + 2.0, y - 0.7)]
    return ''.join('<path d="M%s,%s L%s,%s" stroke="%s" stroke-width="%s" stroke-linecap="round"/>' % (
        n(a), n(b), n(c), n(d), OL, n(1.3 * w)) for a, b, c, d in segs)



# ------------------------------------------------------------------ the sprout in its pot

POT = 'M16.9,38.2 L47.1,38.2 L44.1,53.8 Q43.6,56.4 41,56.4 L23,56.4 Q20.4,56.4 19.9,53.8 Z'
RIM = (14.4, 32.6, 35.2, 6.2)
EYE_L, EYE_R, EYE_Y = 26.5, 37.5, 44.4
MOUTH_Y = 49.0
STEM_X, STEM_Y = 32.0, 34.4          # where the stem leaves the soil
LEAF = 'M0,0 C-3.9,-2.2 -4.6,-8.2 0,-12.6 C4.6,-8.2 3.9,-2.2 0,0 Z'
HAND = 'M0,0 C-2,-1 -2.3,-3.6 0,-5.4 C2.3,-3.6 2,-1 0,0 Z'
FOOT = 'M-3.4,0.4 C-3.4,-1.6 -1.8,-2.4 0,-2.4 C1.8,-2.4 3.4,-1.6 3.4,0.4 C3.4,1.6 2.2,2.1 0,2.1 C-2.2,2.1 -3.4,1.6 -3.4,0.4 Z'

BASE = dict(dx=0.0, hop=0.0, rot=0.0, pivot=(32, 58), sx=1.0, sy=1.0, origin=(32, 58),
            eyes='open', eyes_r=None, lx=0.0, ly=0.0, turn=0.0, fdx=0.0, fdy=0.0,
            mouth='smile', mo=0.0, brows=None, blush=0.6, puff=0.0, tear=0.0, sweat=0.0,
            ll=-52.0, lr=52.0, lscale=1.12, stem=0.0, stem_len=8.0, wilt=0.0, bud=0.0, bloom=0.0,
            arms=None, hold=None, front=None, glow=0.0,
            footl=(0, 0, 0), footr=(0, 0, 0), feetdx=0.0)

# vine arms: they grow out of the soil by the rim and drape over it, a leaf for a hand
ARM_L = dict(b=(19.6, 34.4), a=196, L=10.5, bend=-104, hand=0, w=1.3)


def arm_mirror(t):
    m = dict(t)
    m['b'] = (64 - t['b'][0], t['b'][1])
    m['a'] = 180 - t['a']
    m['bend'] = -t['bend']
    m['hand'] = -t.get('hand', 0)
    return m


def arms_rest(t=0.0, amp=1.0):
    l = dict(ARM_L)
    l['a'] += amp * 3 * sn(t - 0.1)
    l['bend'] += amp * 6 * sn(t - 0.2)
    r = arm_mirror(ARM_L)
    r['a'] -= amp * 3 * sn(t - 0.1)
    r['bend'] -= amp * 6 * sn(t - 0.2)
    return [l, r]


def aset(arms, k, **kw):
    """Set arm k (0 left, 1 right); angles are given as for the left arm and mirrored for the right."""
    if k == 1:
        if 'a' in kw:
            kw['a'] = 180 - kw['a']
        if 'bend' in kw:
            kw['bend'] = -kw['bend']
        if 'hand' in kw:
            kw['hand'] = -kw['hand']
        if 'b' in kw:
            kw['b'] = (64 - kw['b'][0], kw['b'][1])
    arms[k].update(kw)
    return arms


def vine_points(t, M=14):
    a0 = math.radians(t['a'])
    ds = t['L'] / M
    x, y = t['b']
    pts = [(x, y)]
    ang = a0
    for k in range(1, M + 1):
        sm = (k - 0.5) / M
        ang = a0 + math.radians(t['bend'] * sm)
        x += math.cos(ang) * ds
        y += math.sin(ang) * ds
        pts.append((x, y))
    return pts, math.degrees(a0 + math.radians(t['bend']))


def catmull(pts):
    d = 'M%s,%s' % (n(pts[0][0]), n(pts[0][1]))
    for k in range(len(pts) - 1):
        p0 = pts[max(0, k - 1)]
        p1, p2 = pts[k], pts[k + 1]
        p3 = pts[min(len(pts) - 1, k + 2)]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d += ' C%s,%s %s,%s %s,%s' % (n(c1[0]), n(c1[1]), n(c2[0]), n(c2[1]), n(p2[0]), n(p2[1]))
    return d


def vine_tip(t):
    pts, end = vine_points(t)
    return pts[-1]


def vine(t):
    pts, end = vine_points(t)
    d = catmull(pts)
    o = ['<path d="%s" fill="none" stroke="%s" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>' % (d, OL),
         '<path d="%s" fill="none" stroke="#62b043" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>' % d]
    x, y = pts[-1]
    # the leaf hand points along the vine (leaf shapes point up, so turn by end + 90)
    o.append('<g transform="translate(%s %s) rotate(%s) scale(%s)"><path d="%s" fill="url(#leaf)" stroke="%s" stroke-width="1.15" '
             'stroke-linejoin="round"/><path d="M0,-0.6 L0,-4" stroke="#d8f5aa" stroke-width="0.55" stroke-linecap="round"/></g>' % (
                 n(x), n(y), n(end + 90 + t.get('hand', 0)), n(t.get('w', 1.0)), HAND, OL))
    return ''.join(o)


def leaf(x, y, ang, s=1.0, wilt=0.0):
    fill = 'url(#leafd)' if wilt > 0.5 else 'url(#leaf)'
    return ('<g transform="translate(%s %s) rotate(%s) scale(%s)"><path d="%s" fill="%s" stroke="%s" stroke-width="%s" stroke-linejoin="round"/>'
            '<path d="M0,-1 C-0.4,-4.5 -0.3,-7.5 0.2,-10.4" fill="none" stroke="#e0f8b8" stroke-width="0.7" stroke-linecap="round"/>'
            '<path d="M-1.4,-5.6 C-2.2,-7 -2.1,-8.6 -1.2,-9.8" fill="none" stroke="#fff" stroke-opacity="0.45" stroke-width="0.7" stroke-linecap="round"/></g>') % (
        n(x), n(y), n(ang), n(s), LEAF, fill, OL, n(1.4 / s))


def flower(x, y, s, open_):
    """Bud (open_ 0) to full bloom (1)."""
    o = []
    if open_ <= 0.05:
        o.append('<path d="M0,0 C-2.4,-1 -2.6,-4.6 0,-6.4 C2.6,-4.6 2.4,-1 0,0 Z" fill="url(#petal)" stroke="%s" stroke-width="1.1"/>' % OL)
        o.append('<path d="M-1.6,-0.6 C-1.2,-2 -0.4,-2.4 0,-2 C0.4,-2.4 1.2,-2 1.6,-0.6 Z" fill="#62b043" stroke="%s" stroke-width="0.8"/>' % OL)
    else:
        r = 2.2 + 2.8 * open_
        for k in range(5):
            a = k * 72 + 36 * (1 - open_)
            o.append('<g transform="rotate(%s 0 -4.2)"><ellipse cx="0" cy="%s" rx="%s" ry="%s" fill="url(#petal)" stroke="%s" stroke-width="1"/></g>' % (
                n(a), n(-4.2 - r * 0.62), n(1.5 + 1.1 * open_), n(r * 0.62), OL))
        o.append('<circle cx="0" cy="-4.2" r="%s" fill="url(#bloomc)" stroke="%s" stroke-width="1"/>' % (n(1.2 + 0.9 * open_), OL))
        o.append('<circle cx="-0.5" cy="-4.8" r="0.5" fill="#fff" opacity="0.8"/>')
    return grp(''.join(o), 'translate(%s %s) scale(%s)' % (n(x), n(y), n(s)))


def mouth(x, y, kind, op=0.0):
    st = 'fill="none" stroke="%s" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"' % OL
    if kind == 'smile':
        return '<path d="M%s,%s Q%s,%s %s,%s" %s/>' % (n(x - 1.8), n(y - 0.4), n(x), n(y + 1.6), n(x + 1.8), n(y - 0.4), st)
    if kind == 'cat':
        return '<path d="M%s,%s Q%s,%s %s,%s Q%s,%s %s,%s" %s/>' % (
            n(x - 2.2), n(y - 0.4), n(x - 1.1), n(y + 1.3), n(x), n(y - 0.1), n(x + 1.1), n(y + 1.3), n(x + 2.2), n(y - 0.4), st)
    if kind == 'flat':
        return '<path d="M%s,%s L%s,%s" %s/>' % (n(x - 1.5), n(y + 0.3), n(x + 1.5), n(y + 0.3), st)
    if kind == 'frown':
        return '<path d="M%s,%s Q%s,%s %s,%s" %s/>' % (n(x - 1.7), n(y + 0.9), n(x), n(y - 0.7), n(x + 1.7), n(y + 0.9), st)
    if kind == 'pout':
        return '<path d="M%s,%s Q%s,%s %s,%s" %s/>' % (n(x - 1.0), n(y + 0.5), n(x), n(y - 0.3), n(x + 1.0), n(y + 0.5), st)
    if kind == 'wavy':
        return ('<path d="M%s,%s Q%s,%s %s,%s T%s,%s T%s,%s T%s,%s" %s/>') % (
            n(x - 2.4), n(y + 0.3), n(x - 1.8), n(y - 0.7), n(x - 1.2), n(y + 0.3), n(x), n(y + 0.3), n(x + 1.2), n(y + 0.3), n(x + 2.4), n(y + 0.3), st)
    if kind == 'o':
        rx, ry = 1.1 + 0.6 * op, 1.2 + 1.3 * op
        return ('<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="#6b2a22" stroke="%s" stroke-width="1.2"/>'
                '<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="#ff8f86"/>') % (
            n(x), n(y + 0.4 + ry * 0.4), n(rx), n(ry), OL, n(x), n(y + 0.4 + ry * 0.9), n(rx * 0.6), n(ry * 0.35))
    h = 2.2 + 1.6 * op
    return ('<path d="M%s,%s Q%s,%s %s,%s Q%s,%s %s,%s Q%s,%s %s,%s Z" fill="#6b2a22" stroke="%s" stroke-width="1.2" stroke-linejoin="round"/>'
            '<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="#ff8f86"/>') % (
        n(x - 2.3), n(y - 0.6), n(x), n(y - 0.1), n(x + 2.3), n(y - 0.6), n(x + 2.0), n(y - 0.4 + h), n(x), n(y - 0.3 + h),
        n(x - 2.0), n(y - 0.4 + h), n(x - 2.3), n(y - 0.6), OL, n(x), n(y - 0.6 + h * 0.8), n(1.2), n(h * 0.22))


def face(p):
    tn = p['turn']
    fdx = tn * 3.6 + p['fdx']
    fdy = p['fdy']
    k = 1 - 0.12 * abs(tn)
    cid = uid()
    o = ['<clipPath id="%s"><path d="%s"/></clipPath><g clip-path="url(#%s)">' % (cid, POT, cid)]
    if p['glow'] > 0:
        o.append('<ellipse cx="%s" cy="50" rx="13" ry="6" fill="url(#glow)" opacity="%s"/>' % (n(32 + fdx), n(p['glow'])))
    puff = p['puff']
    for cx, side in ((22.0, -1), (42.0, 1)):
        x = 32 + (cx - 32) * k + fdx
        y = 48.0 + fdy
        if puff > 0:
            r = 2.2 + 1.7 * puff
            x += side * 0.5 * puff
            o.append('<circle cx="%s" cy="%s" r="%s" fill="#ff9d8e" stroke="%s" stroke-width="%s"/>' % (n(x), n(y), n(r), OL, n(0.9 * puff)))
            o.append('<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="#fff" opacity="0.65"/>' % (n(x + side * 0.5 * r - 0.3), n(y - 0.9), n(0.45 * r), n(0.28 * r)))
        else:
            o.append('<ellipse cx="%s" cy="%s" rx="2.5" ry="1.5" fill="%s" opacity="%s"/>' % (n(x), n(y), PINK, n(p['blush'])))
    o.append('</g>')
    for ex, side in ((EYE_L, -1), (EYE_R, 1)):
        x = 32 + (ex - 32) * k + fdx
        rx = 2.9 * (1 - 0.22 * max(0.0, tn * side))
        kind = p['eyes'] if side < 0 or not p['eyes_r'] else p['eyes_r']
        o.append(eye(x, EYE_Y + fdy, kind, side, rx=rx, ry=3.45, lx=p['lx'] * 0.85, ly=p['ly'] * 0.85))
    o.append(brows(p['brows'], 32 + (EYE_L - 32) * k + fdx + p['lx'] * 0.5, 32 + (EYE_R - 32) * k + fdx + p['lx'] * 0.5, EYE_Y - 4.6 + fdy, 0.9))
    if p['tear'] > 0:
        o.append(drop(32 + (EYE_L - 32) * k + fdx - 1.8, EYE_Y + 3 + fdy + 2.4 * p['tear'], 0.85, '#8fd6ff', '#3d7fc1'))
    o.append(mouth(32 + fdx + 0.9 * tn, MOUTH_Y + fdy, p['mouth'], p['mo']))
    if p['sweat'] > 0:
        o.append(drop(45.4, 39.6 + 1.4 * p['sweat'], 0.95, '#bfeaff', '#4a8fd0'))
    return ''.join(o)


def sprout_top(p):
    """Stem, leaves and the bud/flower; the stem leans by p['stem'] degrees."""
    o = []
    L = p['stem_len']
    a = math.radians(p['stem'])
    tx, ty = STEM_X + L * math.sin(a), STEM_Y - L * math.cos(a)
    mx, my = STEM_X + 0.5 * L * math.sin(a * 0.4), STEM_Y - 0.5 * L
    d = 'M%s,%s Q%s,%s %s,%s' % (n(STEM_X), n(STEM_Y + 0.6), n(mx), n(my), n(tx), n(ty))
    o.append('<path d="%s" fill="none" stroke="%s" stroke-width="3.6" stroke-linecap="round"/>' % (d, OL))
    o.append('<path d="%s" fill="none" stroke="#5aa83a" stroke-width="2.0" stroke-linecap="round"/>' % d)
    s = p['lscale']
    if p['bud'] > 0 or p['bloom'] > 0:
        o.append(flower(tx, ty + 0.4, 0.45 + 0.85 * p['bud'], p['bloom']))
    o.append(leaf(tx - 0.3, ty + 0.6, p['ll'], s, p['wilt']))
    o.append(leaf(tx + 0.3, ty + 0.6, p['lr'], s, p['wilt']))
    o.append('<circle cx="%s" cy="%s" r="1.3" fill="#7cc653" stroke="%s" stroke-width="1"/>' % (n(tx), n(ty + 0.3), OL))
    return ''.join(o)


def P(**kw):
    d = dict(BASE)
    d.update(kw)
    if d['arms'] is None:
        d['arms'] = arms_rest()
    return d


def sprout(p):
    ox, oy = p['origin']
    sq = 'translate(%s %s) scale(%s %s) translate(%s %s)' % (n(ox), n(oy), n(p['sx']), n(p['sy']), n(-ox), n(-oy))
    s = []
    # feet
    for cx, (lift, ang, dx) in ((25.4, p['footl']), (38.6, p['footr'])):
        s.append('<g transform="translate(%s %s) rotate(%s)"><path d="%s" fill="url(#pot)" stroke="%s" stroke-width="1.4"/></g>' % (
            n(cx + dx + p['feetdx']), n(56.4 - lift), n(ang), FOOT, OL))
    for a in p['arms']:
        if a.get('layer') == 'back':
            s.append(vine(a))
    s.append('<path d="%s" fill="url(#pot)" stroke="%s" stroke-width="%s" stroke-linejoin="round"/>' % (POT, OL, SW))
    s.append('<path d="M18.2,39.6 L45.8,39.6 L45.5,41.2 L18.5,41.2 Z" fill="#8f3f22" opacity="0.28"/>')
    s.append('<path d="M20.6,42.4 C20.2,46.5 21,50.6 22.4,53.6" fill="none" stroke="#fff" stroke-opacity="0.3" stroke-width="1.3" stroke-linecap="round"/>')
    x, y, w, h = RIM
    s.append('<rect x="%s" y="%s" width="%s" height="%s" rx="2.6" fill="url(#rim)" stroke="%s" stroke-width="%s"/>' % (n(x), n(y), n(w), n(h), OL, SW))
    s.append('<ellipse cx="32" cy="%s" rx="14.6" ry="1.9" fill="url(#soil)" stroke="%s" stroke-width="0.9"/>' % (n(y + 1.9), OL))
    s.append('<path d="M17.4,36.8 L46.6,36.8" stroke="#fff" stroke-opacity="0.35" stroke-width="0.9" stroke-linecap="round"/>')
    s.append('<g fill="#9c6a4c"><circle cx="24" cy="34.4" r="0.45"/><circle cx="39.6" cy="34.2" r="0.5"/><circle cx="28" cy="35.1" r="0.35"/></g>')
    s.append(sprout_top(p))
    s.append(face(p))
    if p['hold']:
        s.append(p['hold'])
    for a in p['arms']:
        if a.get('layer', 'front') == 'front':
            s.append(vine(a))
    if p['front']:
        s.append(p['front'])
    px, py = p['pivot']
    outer = 'translate(%s %s) rotate(%s %s %s)' % (n(p['dx']), n(-p['hop']), n(p['rot']), n(px), n(py))
    return grp(grp(''.join(s), sq), outer)


# ------------------------------------------------------------------ Sprout's own props

def water_drop(x, y, s=1.0, op=1.0):
    return grp('<path d="M0,-4 C1.4,-2 2.8,-0.4 2.8,1.3 C2.8,3 1.6,4.1 0,4.1 C-1.6,4.1 -2.8,3 -2.8,1.3 C-2.8,-0.4 -1.4,-2 0,-4 Z" '
               'fill="url(#water)" stroke="#2f6f9e" stroke-width="1.1" stroke-linejoin="round"/>'
               '<ellipse cx="-1" cy="1" rx="0.6" ry="1.1" fill="#fff" opacity="0.85"/>',
               'translate(%s %s) scale(%s)' % (n(x), n(y), n(s)), op)


def seed_packet(x, y, ang=0.0, s=1.0):
    return grp('<rect x="-3.4" y="-4.2" width="6.8" height="8.4" rx="0.9" fill="url(#packet)" stroke="%s" stroke-width="1.1"/>'
               '<path d="M-3.4,-2.6 L3.4,-2.6" stroke="%s" stroke-width="0.6" stroke-dasharray="0.8 0.6"/>'
               '<circle cx="0" cy="1" r="1.6" fill="#ff8fb5" stroke="%s" stroke-width="0.6"/><circle cx="0" cy="1" r="0.6" fill="#ffd34d"/>' % (OL, OL, OL),
               'translate(%s %s) rotate(%s) scale(%s)' % (n(x), n(y), n(ang), n(s)))


# ------------------------------------------------------------------ props and effects

def star(x, y, r, fill, stroke=OL, sw=0.6, rot=0):
    pts = []
    for k in range(8):
        a = math.radians(rot + k * 45)
        rr = r if k % 2 == 0 else r * 0.34
        pts.append('%s,%s' % (n(x + rr * math.sin(a)), n(y - rr * math.cos(a))))
    st = ' stroke="%s" stroke-width="%s" stroke-linejoin="round"' % (stroke, n(sw)) if stroke else ''
    return '<polygon points="%s" fill="%s"%s/>' % (' '.join(pts), fill, st)


def drop(x, y, s, fill, stroke):
    return ('<path transform="translate(%s %s) scale(%s)" d="M0,-2.6 C0.9,-1.2 1.7,-0.2 1.7,0.8 C1.7,1.8 0.9,2.5 0,2.5 '
            'C-0.9,2.5 -1.7,1.8 -1.7,0.8 C-1.7,-0.2 -0.9,-1.2 0,-2.6 Z" fill="%s" stroke="%s" stroke-width="%s"/>'
            '<ellipse cx="%s" cy="%s" rx="0.35" ry="0.6" fill="#fff" opacity="0.8"/>') % (
        n(x), n(y), n(s), fill, stroke, n(0.8 / s), n(x - 0.6 * s), n(y + 0.5 * s))


def heart(x, y, s, fill='#ff6f91', op=1.0):
    return grp('<path d="M0,2 C-3.6,-0.4 -3,-3.6 -1.3,-3.6 C-0.5,-3.6 0,-3 0,-2.4 C0,-3 0.5,-3.6 1.3,-3.6 '
               'C3,-3.6 3.6,-0.4 0,2 Z" fill="%s" stroke="%s" stroke-width="%s" stroke-linejoin="round"/>' % (fill, OL, n(0.8 / s)),
               'translate(%s %s) scale(%s)' % (n(x), n(y), n(s)), op)


def cloud(circles, fill, stroke, sw, op=1.0):
    """Union of circles with one clean outline."""
    a = ''.join('<circle cx="%s" cy="%s" r="%s" stroke="%s" stroke-width="%s"/>' % (n(x), n(y), n(r), stroke, n(sw * 2)) for x, y, r in circles)
    b = ''.join('<circle cx="%s" cy="%s" r="%s"/>' % (n(x), n(y), n(r)) for x, y, r in circles)
    return grp('<g fill="%s">%s</g><g fill="%s">%s</g>' % (fill, a, fill, b), None, op)


def zee(x, y, s, op):
    d = 'M-1.6,-1.6 L1.6,-1.6 L-1.6,1.6 L1.6,1.6'
    return grp('<path d="%s" fill="none" stroke="%s" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>'
               '<path d="%s" fill="none" stroke="#a9b8ff" stroke-width="1.1" stroke-linecap="round" stroke-linejoin="round"/>' % (d, OL, d),
               'translate(%s %s) scale(%s)' % (n(x), n(y), n(s)), op)


def note(x, y, s, op, color='#7d8de0'):
    return grp('<path d="M1.5,1.2 L1.5,-5 C2.6,-4.4 3.6,-3.9 3.9,-2.6" fill="none" stroke="%s" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"/>'
               '<ellipse cx="0" cy="1.4" rx="1.8" ry="1.35" transform="rotate(-20)" fill="%s" stroke="%s" stroke-width="0.9"/>'
               '<path d="M1.5,1.2 L1.5,-5 C2.6,-4.4 3.6,-3.9 3.9,-2.6" fill="none" stroke="%s" stroke-width="1.1" stroke-linecap="round" stroke-linejoin="round"/>' % (OL, color, OL, color),
               'translate(%s %s) scale(%s)' % (n(x), n(y), n(s)), op)


def bang_bubble(x, y, s=1.0, tail=-1):
    """Round speech bubble with a red '!' (tail -1 points down-left, +1 down-right)."""
    t = 'M%s,5.4 L%s,9.4 L%s,3.6 Z' % (n(0.6 * tail), n(6.6 * tail), n(4.6 * tail))
    inner = ('<path d="%s" fill="#fff" stroke="%s" stroke-width="1.5" stroke-linejoin="round"/>'
             '<circle r="6" fill="#fff" stroke="%s" stroke-width="1.5"/>'
             '<path d="%s" fill="#fff"/><circle r="6" fill="#fff"/>'
             '<rect x="-1.15" y="-4.1" width="2.3" height="5.2" rx="1.15" fill="#ff5c6c"/>'
             '<circle cx="0" cy="2.9" r="1.2" fill="#ff5c6c"/>') % (t, OL, OL, t)
    return grp(inner, 'translate(%s %s) scale(%s)' % (n(x), n(y), n(s)))


def laptop(cx=32.0, top=44.0, w=25.0, h=11.0):
    x0 = cx - w / 2
    return ('<rect x="%s" y="%s" width="%s" height="%s" rx="2" fill="url(#lid)" stroke="%s" stroke-width="1.5"/>'
            '<rect x="%s" y="%s" width="%s" height="1.3" rx="0.6" fill="#fff" opacity="0.7"/>'
            '%s'
            '<rect x="%s" y="%s" width="%s" height="2.6" rx="1.2" fill="#8d96b2" stroke="%s" stroke-width="1.4"/>') % (
        n(x0), n(top), n(w), n(h), OL,
        n(x0 + 1.6), n(top + 1.2), n(w - 3.2),
        heart(cx, top + h * 0.55, 0.72, '#ff9fb6'),
        n(x0 - 2), n(top + h - 0.5), n(w + 4), OL)


def screen_glow(cx=32.0, top=44.0, op=1.0):
    return '<ellipse cx="%s" cy="%s" rx="11" ry="3.2" fill="url(#glow)" opacity="%s"/>' % (n(cx), n(top - 0.6), n(op))


def code_tag(x, y, op, s=1.0):
    return grp('<rect x="-4.6" y="-3" width="9.2" height="6" rx="2.2" fill="#fff" stroke="%s" stroke-width="1.1"/>'
               '<path d="M-1.8,-1.3 L-3.2,0 L-1.8,1.3 M1.8,-1.3 L3.2,0 L1.8,1.3 M0.7,-1.8 L-0.7,1.8" fill="none" stroke="#5b8def" '
               'stroke-width="0.95" stroke-linecap="round" stroke-linejoin="round"/>' % OL,
               'translate(%s %s) scale(%s)' % (n(x), n(y), n(s)), op)


def gear(x, y, r, teeth, ang, fill):
    w = 360.0 / teeth
    pts = []
    for k in range(teeth):
        b = ang + k * w
        for da, rr in ((-0.5, 0.74), (-0.2, 0.74), (-0.12, 1.0), (0.12, 1.0), (0.2, 0.74)):
            a = math.radians(b + da * w)
            pts.append('%s,%s' % (n(x + r * rr * math.cos(a)), n(y + r * rr * math.sin(a))))
    return ('<polygon points="%s" fill="%s" stroke="%s" stroke-width="1.1" stroke-linejoin="round"/>'
            '<circle cx="%s" cy="%s" r="%s" fill="#fff" stroke="%s" stroke-width="1"/>') % (
        ' '.join(pts), fill, OL, n(x), n(y), n(r * 0.3), OL)


def broom(x, y, ang):
    """Hand at (x, y); bristles below."""
    inner = ('<path d="M0,-15 L0,4" stroke="%s" stroke-width="2.7" stroke-linecap="round"/>'
             '<path d="M0,-15 L0,4" stroke="#b9774a" stroke-width="1.3" stroke-linecap="round"/>'
             '<path d="M-2.4,4.4 L2.4,4.4 L5.2,11.6 C2,12.6 -2,12.6 -5.2,11.6 Z" fill="url(#straw)" stroke="%s" stroke-width="1.3" stroke-linejoin="round"/>'
             '<path d="M-1.4,6 L-2.8,11.1 M0.6,6 L0.4,11.7 M2,6 L3.2,11.2" stroke="#c98d2c" stroke-width="0.6" stroke-linecap="round"/>'
             '<rect x="-2.9" y="3.6" width="5.8" height="2" rx="0.8" fill="#ff7a7a" stroke="%s" stroke-width="1"/>') % (OL, OL, OL)
    return grp(inner, 'translate(%s %s) rotate(%s)' % (n(x), n(y), n(ang)))


def dust(x, y, s, op):
    return cloud([(x, y, 1.6 * s), (x + 1.8 * s, y - 0.8 * s, 1.3 * s), (x - 1.7 * s, y - 0.4 * s, 1.1 * s)], '#e9e3d6', '#9c937f', 0.6, op)


def smoke(x, y, s, op):
    return cloud([(x, y, 2.3 * s), (x + 2.5 * s, y + 0.6 * s, 1.8 * s), (x - 2.4 * s, y + 0.7 * s, 1.7 * s), (x + 0.6 * s, y - 1.9 * s, 1.8 * s)],
                 'url(#smoke)', '#5d6176', 0.6, op)


def mini_screen(x, y, ang=0.0, s=1.0):
    return grp('<rect x="-4" y="-3" width="8" height="6" rx="1.2" fill="#2f3658" stroke="%s" stroke-width="1.1"/>'
               '<path d="M-2.4,-1.2 L0.6,-1.2 M-2.4,0.4 L2,0.4 M-1.4,1.8 L1.2,1.8" stroke-linecap="round" stroke-width="0.8" stroke="#7ff0b8"/>'
               '<path d="M1.4,-1.2 L2.4,-1.2" stroke="#ff9ec4" stroke-width="0.8" stroke-linecap="round"/>' % OL,
               'translate(%s %s) rotate(%s) scale(%s)' % (n(x), n(y), n(ang), n(s)))


def paper(x, y, ang=0.0, s=1.0):
    return grp('<path d="M-3,-3.8 L1.6,-3.8 L3,-2.4 L3,3.8 L-3,3.8 Z" fill="#fff" stroke="%s" stroke-width="1.1" stroke-linejoin="round"/>'
               '<path d="M-1.6,-1.6 L1.4,-1.6 M-1.6,0.2 L1.6,0.2 M-1.6,2 L0.6,2" stroke="#9aa4c0" stroke-width="0.7" stroke-linecap="round"/>' % OL,
               'translate(%s %s) rotate(%s) scale(%s)' % (n(x), n(y), n(ang), n(s)))


def confetti(t, seed_pts, op=1.0):
    o = []
    cols = ['#ff7a9a', '#ffd34d', '#7fd6ff', '#9cf08f', '#c69cff']
    for k, (x0, y0, sp, r0) in enumerate(seed_pts):
        y = y0 + sp * t
        x = x0 + 1.2 * math.sin(t * 6 + k)
        o.append('<rect x="-1" y="-0.55" width="2" height="1.1" rx="0.3" fill="%s" stroke="%s" stroke-width="0.4" '
                 'transform="translate(%s %s) rotate(%s)"/>' % (cols[k % len(cols)], OL, n(x), n(y), n(r0 + 300 * t)))
    return grp(''.join(o), None, op)


# ------------------------------------------------------------------ animations

ANIMS = {}


def anim(name, frames):
    def deco(fn):
        ANIMS[name] = (frames, fn)
        return fn
    return deco


def breathe(t, amp=1.0):
    s = sn(t)
    return dict(sy=1 + 0.018 * amp * s, sx=1 - 0.01 * amp * s, ll=-52 + 4 * sn(t - 0.2), lr=52 - 4 * sn(t - 0.25), stem=1.5 * sn(t - 0.1))


def typing(arms, i, fast=False):
    a = i % 2 == 0
    for k in (0, 1):
        up = a if k == 0 else not a
        aset(arms, k, layer='front', a=150, L=14.6 if up else 15.6, bend=-108 if up else -96, hand=-20 if up else 10)
    return arms


@anim('idle', 12)
def a_idle(i, N):
    t = i / N
    eyes = {8: 'half', 9: 'blink', 10: 'half'}.get(i, 'open')
    return [sprout(P(eyes=eyes, arms=arms_rest(t), **breathe(t)))]


@anim('look', 12)
def a_look(i, N):
    seq = [(0, 0, 'open', 0), (-0.55, -0.2, 'open', 0), (-1, -0.35, 'open', 0), (-1, -0.35, 'open', -3), (-0.4, -0.1, 'open', 0),
           (0, 0, 'blink', 0), (0.55, 0.2, 'open', 0), (1, 0.35, 'open', 0), (1, 0.35, 'open', 3), (0.4, 0.1, 'open', 0),
           (0, 0, 'open', 0), (0, 0, 'open', 0)]
    lx, tn, eyes, tilt = seq[i]
    lag = [0, 0.6, 1, 0.4, -0.3, 0, -0.6, -1, -0.4, 0.3, 0, 0][i]
    return [sprout(P(lx=lx, ly=-0.1 * abs(lx), turn=tn, eyes=eyes, rot=tilt, stem=-tilt * 1.5 + lag * 4,
                     ll=-52 + lag * 10, lr=52 + lag * 10, mouth='smile' if i not in (2, 3, 7, 8) else 'cat'))]


@anim('stretch', 10)
def a_stretch(i, N):
    up = [0, 0.15, 0.55, 1, 1, 0.6, 0.15, 0, 0, 0][i]
    st = [dict(), dict(sx=1.04, sy=0.96), dict(sy=1.02, sx=0.99, eyes='half'),
          dict(sx=0.96, sy=1.05, eyes='squint', mouth='o', mo=0.5),
          dict(sx=0.96, sy=1.055, eyes='squint', mouth='o', mo=0.6, rot=1.5),
          dict(sx=0.98, sy=1.02, eyes='happy', mouth='cat'),
          dict(sx=1.03, sy=0.97, eyes='happy', mouth='cat'), dict(eyes='happy', mouth='cat', sy=1.01),
          dict(eyes='happy', mouth='smile'), dict()][i]
    arms = arms_rest(i / N)
    for k in (0, 1):
        aset(arms, k, a=lerp(196, 240, up), L=lerp(10.5, 12, up), bend=lerp(-104, 30, up), hand=0)
    return [sprout(P(arms=arms, ll=lerp(-52, -22, up), lr=lerp(52, 22, up), stem_len=lerp(8, 10, up), **st))]


@anim('thinking', 10)
def a_thinking(i, N):
    t = i / N
    o = []
    o.append(cloud([(51.5, 9.6, 5.4), (46.4, 11.6, 3.8), (56.6, 11.6, 4), (51, 13.8, 4), (55.8, 7, 3.6), (47.6, 7.2, 3.4)], '#fff', OL, 0.8))
    for k in range(3):
        lit = (i * 3 // N) == k
        o.append('<circle cx="%s" cy="%s" r="%s" fill="%s"/>' % (n(47.6 + 3.9 * k), n(10.4 - (0.6 if lit else 0)), n(1.45 if lit else 1.15), '#5aa83a' if lit else '#c4cfb2'))
    o.append('<circle cx="44.6" cy="20" r="1.9" fill="#fff" stroke="%s" stroke-width="1"/>' % OL)
    o.append('<circle cx="43" cy="24.4" r="1.2" fill="#fff" stroke="%s" stroke-width="0.9"/>' % OL)
    arms = arms_rest(t)
    # left vine curls round to the chin
    aset(arms, 0, a=150, L=17.4, bend=-132, hand=-30)
    sway = sn(t)
    o.insert(0, sprout(P(arms=arms, lx=0.75, ly=-0.85, brows='think', rot=-1.5 + 1.0 * sway, mouth='pout', blush=0.5,
                         ll=-40 + 6 * sway, lr=64 + 8 * sn(t - 0.2), stem=3 + 2 * sway, eyes='blink' if i == 7 else 'open')))
    return o


@anim('working', 8)
def a_working(i, N):
    t = i / N
    arms = typing(arms_rest(t), i)
    bob = i % 2
    o = [sprout(P(arms=arms, ly=0.8, lx=0.1 * sn(t), hop=0.2 * bob, glow=0.55, blush=0.5, mouth='smile',
                  ll=-48 - 6 * bob, lr=48 + 6 * (1 - bob), stem=2 * sn(t * 2)))]
    o.append(screen_glow(32, 50.6))
    o.append(laptop(32, 50.6, 24, 8.4))
    side = -1 if i % 2 else 1
    o.append('<path d="M%s,48.2 l-0.7,-1.5 M%s,47.8 l0,-1.7 M%s,48.2 l0.7,-1.5" stroke="#5aa83a" stroke-width="0.8" stroke-linecap="round"/>' % (
        n(32 + side * 8.5 - 1.3), n(32 + side * 8.5), n(32 + side * 8.5 + 1.3)))
    ct = (i % 8) / 8
    o.append(code_tag(53, 34 - 10 * ct, keys(ct, [(0, 0), (0.2, 1), (0.75, 1), (1, 0)]), 0.9 + 0.1 * ct))
    return o


@anim('building', 8)
def a_building(i, N):
    t = i / N
    arms = typing(arms_rest(t), i, True)
    flap = [1, -1, 1, -1, 1, -1, 1, -1][i]
    o = [sprout(P(arms=arms, ly=0.85, hop=0.45 * (i % 2), glow=0.65, brows='angry', sweat=(i % 4) / 3, blush=0.65, mouth='flat',
                  ll=-40 - 22 * flap, lr=40 - 22 * flap, stem=3 * flap))]
    o.append(screen_glow(32, 50.6))
    o.append(laptop(32, 50.6, 24, 8.4))
    o.append(gear(52.5, 13.5, 5.8, 8, 360 / 8 * t * 2, '#9fdc7a'))
    o.append(gear(44.6, 7.4, 4.0, 6, -360 / 6 * t * 2 * 1.9 + 15, '#ffd34d'))
    for side in (-1, 1):
        o.append('<path d="M%s,%s l%s,-1.2 M%s,%s l%s,0.4" stroke="%s" stroke-width="0.9" stroke-linecap="round" opacity="0.8"/>' % (
            n(32 + side * 13), n(19 - 2 * (i % 2)), n(side * 2.4), n(32 + side * 13.6), n(22.5 - 2 * (i % 2)), n(side * 2.2), OL))
    for k in range(3):
        x = 32 + (k - 1) * 7 + (2 if i % 2 else -2)
        o.append('<path d="M%s,48.6 l%s,-2" stroke="#5aa83a" stroke-width="0.8" stroke-linecap="round"/>' % (n(x), n(-0.6 + 0.6 * k)))
    return o


@anim('juggling', 12)
def a_juggling(i, N):
    t = i / N
    items = [seed_packet, mini_screen, paper]
    back, front = [], []
    top_x = 0
    for k, fn in enumerate(items):
        th = 2 * math.pi * (t + k / 3)
        x = 32 + 21 * math.cos(th)
        y = 21.5 - 15 * math.sin(th)
        g = fn(x, y, 15 * math.cos(th), 1.25)
        (front if math.sin(th) > -0.3 else back).append(g)
        if y < 11:
            top_x = (x - 32) / 21
    arms = arms_rest(t)
    for k, ph in ((0, 0.25), (1, 0.75)):
        u = max(0.0, sn(t * 3 + ph))
        aset(arms, k, a=lerp(215, 245, u), L=12, bend=lerp(20, 50, u), hand=0)
    body = sprout(P(arms=arms, lx=top_x * 0.9, ly=-0.9, mouth='open', mo=0.1, hop=0.4 * abs(sn(t * 3)), blush=0.6,
                    ll=-44 + 8 * sn(t * 3), lr=44 + 8 * sn(t * 3 + 0.5)))
    return back + [body] + front


@anim('sweeping', 10)
def a_sweeping(i, N):
    t = i / N
    sw = sn(t)
    arms = arms_rest(t)
    aset(arms, 1, a=186 - 6 * sw, L=11.6, bend=-58, hand=0)
    hand = vine_tip(arms[1])
    ang = 8 + 18 * sw
    o = [sprout(P(arms=arms, rot=1.5 * sw, lx=0.8, ly=0.8, blush=0.55, mouth='smile', hold=broom(hand[0], hand[1] + 0.6, ang),
                  ll=-52 + 8 * sw, lr=52 + 8 * sn(t - 0.15), stem=-2 * sw))]
    bx = hand[0] - 12 * math.sin(math.radians(ang))
    for k in range(2):
        ph = (t + k * 0.5) % 1
        o.append(dust(bx - 3 - 8 * ph, 56.4 - 2.5 * ph, 0.6 + 0.5 * ph, 0.9 * (1 - ph) * (0.4 + 0.6 * max(0, -cs(t + 0.25)))))
    return o


@anim('notification', 8)
def a_notification(i, N):
    t = i / N
    bob = abs(sn(t * 2))
    arms = arms_rest(t)
    aset(arms, 0, a=232 + 10 * sn(t), L=12.6, bend=30 + 30 * sn(t), hand=10 * sn(t + 0.2))
    o = [sprout(P(arms=arms, hop=1.2 * bob, sy=1 + 0.02 * bob, sx=1 - 0.012 * bob, eyes='wide' if i % 4 else 'open',
                  mouth='open', mo=0.2, lx=0.3, ly=-0.3, brows='raised', blush=0.7, ll=-26 + 4 * sn(t * 2), lr=26 - 4 * sn(t * 2), stem_len=9))]
    o.append(bang_bubble(51, 12 - 0.8 * bob, 1.0 + 0.05 * bob, tail=-1))
    return o


@anim('attention', 10)
def a_attention(i, N):
    hop = [0, 2.5, 6, 7, 5, 1.5, 0, 0, 0.8, 0][i]
    sx, sy = [(1.08, 0.9), (0.95, 1.06), (0.97, 1.03), (1, 1), (1, 1.02), (0.98, 1.03), (1.07, 0.92), (1.02, 0.98), (1, 1), (1, 1)][i]
    up = [0.2, 0.8, 1, 1, 0.9, 0.8, 0.3, 0.8, 1, 0.8][i]
    lv = [-60, -30, -20, -26, -34, -40, -62, -36, -24, -32][i]
    arms = arms_rest(i / N)
    for k in (0, 1):
        aset(arms, k, a=lerp(196, 236, up), L=lerp(10.5, 12.6, up), bend=lerp(-104, 34, up), hand=0)
    o = [sprout(P(arms=arms, hop=hop, sx=sx, sy=sy, eyes='happy', mouth='open', mo=0.6 if i not in (0, 6) else 0.2, blush=0.9,
                  ll=lv, lr=-lv, stem_len=8.6))]
    o.append(confetti(i / N, [(10, 3, 26, 10), (18, 6, 24, 70), (46, 2.5, 28, 30), (55, 5, 26, 120), (27, 2.5, 22, 200), (38, 4, 26, 160)]))
    for k, (x, y) in enumerate(((9, 26), (55, 24), (50, 6))):
        ph = (i / N + k / 3) % 1
        o.append(star(x, y, 2.4 * (0.4 + 0.6 * math.sin(math.pi * ph)), '#ffd84a', OL, 0.6))
    return o


@anim('error', 8)
def a_error(i, N):
    t = i / N
    w = sn(t)
    arms = arms_rest(t, 0.4)
    for k in (0, 1):
        aset(arms, k, a=172, L=10.5, bend=-80, hand=20)
    o = [sprout(P(arms=arms, eyes='sad', brows='worried', mouth='wavy', tear=(i % 4) / 3, rot=2.5 * w, blush=0.35,
                  ll=-118 + 5 * w, lr=118 + 5 * sn(t - 0.15), wilt=1, stem=6 + 2 * w, stem_len=7.4, sx=1.02, sy=0.98))]
    for k in range(3):
        ph = (t + k / 3) % 1
        o.append(smoke(30 + 5 * math.sin(2 * math.pi * ph + k), 19 - 9 * ph, 0.75 + 0.5 * ph, keys(ph, [(0, 0), (0.15, 1), (0.6, 0.9), (0.92, 0), (1, 0)])))
    return o


@anim('sleeping', 8)
def a_sleeping(i, N):
    t = i / N
    s = sn(t)
    arms = arms_rest(t, 0.4)
    for k in (0, 1):
        aset(arms, k, a=188, L=10, bend=-120, hand=10)
    o = [sprout(P(arms=arms, eyes='sleep', sy=0.97 + 0.02 * s, sx=1.02 - 0.01 * s, rot=-2, blush=0.75, mouth='o', mo=0.0,
                  ll=-10 + 2 * s, lr=10 - 2 * s, stem=-4 + 1.5 * s, stem_len=7.6))]
    for k in range(3):
        ph = (t + k / 3) % 1
        o.append(zee(45 + 9 * ph + 1.5 * math.sin(ph * 6), 26 - 18 * ph, 0.85 + 0.75 * ph, keys(ph, [(0, 0), (0.2, 1), (0.75, 1), (1, 0)])))
    return o


@anim('waking', 10)
def a_waking(i, N):
    up = [0, 0, 0.5, 1, 1, 1, 0.4, 0, 0, 0][i]
    fold = [1, 0.9, 0.5, 0.1, 0, 0, 0, 0, 0, 0][i]
    st = [dict(eyes='sleep', sy=0.97, sx=1.02, rot=-2, mouth='o'),
          dict(eyes='sleepy', sy=0.98, sx=1.01, rot=-1, mouth='smile'),
          dict(eyes='squint', sy=1.0, mouth='o', mo=0.4),
          dict(eyes='squint', sy=1.05, sx=0.96, mouth='o', mo=1.0),
          dict(eyes='squint', sy=1.055, sx=0.96, mouth='o', mo=1.2),
          dict(eyes='squint', sy=1.04, sx=0.97, mouth='o', mo=0.9),
          dict(eyes='blink', sy=1.0, mouth='smile'),
          dict(eyes='half', sy=0.99, sx=1.01, mouth='smile'),
          dict(eyes='open', brows='raised', mouth='smile'),
          dict(eyes='open', mouth='smile')][i]
    arms = arms_rest(i / N)
    for k in (0, 1):
        if up > 0:
            aset(arms, k, a=lerp(196, 240, up), L=lerp(10.5, 12, up), bend=lerp(-104, 30, up), hand=0)
    ll = lerp(-52, -10, fold) + (-10 if 3 <= i <= 5 else 0)
    return [sprout(P(arms=arms, ll=ll, lr=-ll, stem_len=lerp(8, 9.6, up), **st))]


def tap(i, side):
    lean = [0, 8, 11, 6, 2][i] * -side
    lag = [0, 1, 0.6, -0.4, 0][i]
    st = dict(rot=lean, eyes='squint' if i in (1, 2, 3) else 'open', mouth='o' if i in (1, 2) else 'smile', mo=0.3,
              blush=0.9 if i in (1, 2, 3) else 0.6, sx=[1, 0.98, 0.97, 0.99, 1][i], sy=[1, 1.02, 1.03, 1.01, 1][i],
              ll=-52 + 18 * lag * side, lr=52 + 18 * lag * side, stem=6 * lag * side)
    return [sprout(P(**st))]


@anim('tapLeft', 5)
def a_tapleft(i, N):
    return tap(i, -1)


@anim('tapRight', 5)
def a_tapright(i, N):
    return tap(i, 1)


@anim('tickle', 8)
def a_tickle(i, N):
    t = i / N
    w = sn(t * 2)
    flap = [1, -1, 0.4, -1, 1, -0.4, 1, -1][i]
    arms = arms_rest(t)
    for k in (0, 1):
        f = flap if k == 0 else -flap
        aset(arms, k, a=lerp(196, 222, 0.5 + 0.5 * f), L=8.8, bend=lerp(-104, 10, 0.5 + 0.5 * f), hand=0)
    o = [sprout(P(arms=arms, rot=6 * w, eyes='happy', mouth='open', mo=0.4 + 0.4 * (i % 2), blush=1.0, hop=0.9 * (i % 2),
                  sx=1 + 0.025 * (i % 2), sy=1 - 0.025 * (i % 2), ll=-52 + 20 * flap, lr=52 + 20 * flap, stem=-4 * w))]
    for side in (-1, 1):
        x = 32 + side * 22
        o.append(grp('<path d="M0,-2 l%s,-1.4 M0,0.6 l%s,0 M0,3 l%s,1.2" stroke="%s" stroke-width="1" stroke-linecap="round"/>' % (
            n(side * 2), n(side * 2.4), n(side * 2), OL), 'translate(%s 42)' % n(x), 0.9 if (i + (side > 0)) % 2 else 0.4))
    return o


@anim('annoyed', 8)
def a_annoyed(i, N):
    puff = [0, 0.5, 1, 1, 1, 1, 0.9, 0.4][i]
    foot = [0, 0, 0, 1.5, 0, 1.5, 0, 0][i]
    shake = [0, 0, 1, -1, 1, -1, 0.5, 0][i]
    arms = arms_rest(0.0, 0.3)
    hips = [0.3, 0.8, 1, 1, 1, 1, 1, 0.8][i]
    for k in (0, 1):
        aset(arms, k, a=196, L=lerp(10.5, 9.4, hips), bend=lerp(-104, -168, hips), hand=lerp(0, -40, hips))
    o = [sprout(P(arms=arms, puff=puff, brows='angry', eyes='angry' if i else 'open', mouth='pout', footr=(foot, -8 * (foot > 0), 0),
                  sy=1 + 0.015 * puff - 0.012 * (foot > 0), sx=1 + 0.012 * puff, blush=0.5,
                  ll=-26 + 3 * shake, lr=26 + 3 * shake, stem=1.5 * shake, stem_len=8.6))]
    if 2 <= i <= 6:
        for side in (-1, 1):
            ph = ((i - 2) / 5 + (0.3 if side > 0 else 0)) % 1
            o.append(smoke(32 + side * (17 + 5 * ph), 22 - 8 * ph, 0.55 + 0.4 * ph, 1 - ph * 0.8))
    return o


@anim('drag', 8)
def a_drag(i, N):
    t = i / N
    k_ = sn(t * 2)
    arms = arms_rest(t)
    for k, ph in ((0, 0.0), (1, 0.5)):
        aset(arms, k, a=212 + 14 * sn(t * 2 + ph), L=11.5, bend=-20 + 40 * sn(t * 2 + ph + 0.2), hand=0)
    o = [sprout(P(arms=arms, origin=(32, 28), sy=1.03, sx=0.98, pivot=(32, 26), rot=4 * sn(t), eyes='wide', mouth='o', mo=0.4,
                  brows='worried', sweat=0.5 + 0.5 * abs(k_), blush=0.7, ll=-34 + 10 * sn(t * 2), lr=34 + 10 * sn(t * 2 + 0.3),
                  footl=(1.2 + 1.2 * max(0, k_), 14 * k_, -0.5), footr=(1.2 + 1.2 * max(0, -k_), -14 * k_, 0.5), stem=3 * sn(t - 0.2)))]
    return o


@anim('walk', 8)
def a_walk(i, N):
    t = i / N
    ph = 2 * math.pi * t
    lift_l = 1.7 * max(0.0, math.sin(ph))
    lift_r = 1.7 * max(0.0, -math.sin(ph))
    arms = arms_rest(t)
    aset(arms, 0, a=196 + 12 * math.sin(ph), bend=-104)
    aset(arms, 1, a=196 - 12 * math.sin(ph), bend=-104, layer='back')
    st = dict(turn=1.0, rot=4 * math.sin(ph), hop=0.7 * abs(math.sin(ph)), lx=0.5, arms=arms, mouth='smile', blush=0.6,
              footl=(lift_l, -12 * max(0, math.sin(ph)), -2.0 * math.cos(ph) + 1.5),
              footr=(lift_r, -12 * max(0, -math.sin(ph)), 2.0 * math.cos(ph) - 1.0),
              stem=-5 - 3 * math.sin(ph - 0.6), ll=-70 - 6 * math.sin(ph - 0.8), lr=34 - 6 * math.sin(ph - 0.8))
    return [sprout(P(**st))]


@anim('dance', 12)
def a_dance(i, N):
    t = i / N
    s = sn(t)
    beat = abs(sn(t * 2))
    arms = arms_rest(t)
    aset(arms, 0, a=lerp(196, 238, max(0, -s) * 0.35 + 0.65), L=10.5, bend=lerp(-104, 30, max(0, -s) * 0.35 + 0.65), hand=0)
    aset(arms, 1, a=lerp(196, 238, max(0, s) * 0.35 + 0.65), L=10.5, bend=lerp(-104, 30, max(0, s) * 0.35 + 0.65), hand=0)
    o = [sprout(P(arms=arms, rot=8 * s, hop=2.2 * beat, sx=1 + 0.035 * (1 - beat), sy=1 - 0.035 * (1 - beat), eyes='happy',
                  mouth='open', mo=0.4 * beat, turn=0.35 * s, blush=0.85, stem=-6 * s,
                  ll=-50 + 26 * sn(t * 2), lr=50 + 26 * sn(t * 2 + 0.5)))]
    for k in range(2):
        ph = (t + k / 2) % 1
        x = 9 + 3 * math.sin(ph * 6) if k == 0 else 54 + 3 * math.sin(ph * 6)
        o.append(note(x, 30 - 18 * ph, 1.0, keys(ph, [(0, 0), (0.2, 1), (0.8, 1), (1, 0)]), '#5aa83a' if k == 0 else '#ff8fb3'))
    return o


@anim('eat', 12)
def a_eat(i, N):
    # a water drop falls onto the sprout: splash, bliss, leaves perk up
    o = []
    dy = [None, 6, 12, 19, None, None, None, None, None, None, None, None][i]
    look = [0, -0.6, -0.8, -0.9, -0.5, 0, 0, 0, 0, 0, 0, 0][i]
    eyes = ['sparkle', 'sparkle', 'sparkle', 'sparkle', 'happy', 'happy', 'happy', 'happy', 'happy', 'happy', 'open', 'open'][i]
    mth = ['o', 'open', 'open', 'open', 'cat', 'open', 'cat', 'cat', 'open', 'cat', 'smile', 'smile'][i]
    lv = [-52, -46, -42, -40, -70, -30, -22, -30, -26, -36, -46, -52][i]
    sq = [(1, 1), (1, 1), (1, 1.01), (1, 1.01), (1.06, 0.93), (0.97, 1.04), (1, 1.02), (1, 1), (1, 1.02), (1, 1), (1, 1), (1, 1)][i]
    arms = arms_rest(i / N)
    if 5 <= i <= 9:
        for k in (0, 1):
            aset(arms, k, a=226, L=12, bend=20, hand=0)
    if i == 0:
        o.append(water_drop(32, 4, 0.6, 0.6))
    if dy is not None:
        o.append(water_drop(32, dy, 1.0))
    o.append(sprout(P(arms=arms, eyes=eyes, ly=look, mouth=mth, mo=0.4, blush=1.0 if i >= 4 else 0.65, ll=lv, lr=-lv,
                      sx=sq[0], sy=sq[1], hop=[0, 0, 0, 0, 0, 1.2, 0.5, 0, 1.0, 0.3, 0, 0][i], stem_len=[8, 8, 8, 8, 7.4, 9, 8.8, 8.6, 8.8, 8.4, 8, 8][i])))
    if i in (4, 5):
        k = i - 4
        for a, r in ((-60, 1), (-25, 0.8), (25, 0.8), (60, 1)):
            rr = 5 + 4 * k
            x = 32 + rr * math.sin(math.radians(a))
            y = 25 - rr * math.cos(math.radians(a)) * 0.8 + 3 * k
            o.append(water_drop(x, y, 0.42 * r, 1 - 0.4 * k))
    if 5 <= i <= 9:
        for k, (x, y) in enumerate(((13, 24), (51, 22), (20, 14), (45, 12))):
            ph = ((i - 5) / 5 + k / 4) % 1
            o.append(star(x, y, 2.2 * math.sin(math.pi * ph), '#ffe36e', OL, 0.6))
    return o


@anim('special', 14)
def a_special(i, N):
    # Bloom: leaves open wide, a bud rises, pops into a flower, sparkles, closes again
    o = []
    bud = [0, 0.2, 0.6, 1, 1, 1, 1, 1, 1, 1, 1, 0.7, 0.3, 0][i]
    bloom = [0, 0, 0, 0, 0.45, 0.9, 1, 1, 1, 1, 1, 0.4, 0, 0][i]
    lv = [-52, -62, -74, -80, -86, -84, -82, -82, -80, -80, -76, -66, -58, -52][i]
    st = [dict(eyes='open', mouth='smile'),
          dict(eyes='squint', mouth='pout', sx=1.04, sy=0.96),
          dict(eyes='squint', mouth='pout', sx=1.06, sy=0.94),
          dict(eyes='half', mouth='o', mo=0.3),
          dict(eyes='wide', mouth='o', mo=0.6, sy=1.04, sx=0.97, hop=1.5),
          dict(eyes='sparkle', mouth='open', mo=0.6, hop=2.2),
          dict(eyes='sparkle', mouth='open', mo=0.5, hop=0.6),
          dict(eyes='happy', mouth='open', mo=0.5),
          dict(eyes='happy', mouth='cat'),
          dict(eyes='happy', mouth='cat'),
          dict(eyes='happy', mouth='smile'),
          dict(eyes='open', mouth='smile'),
          dict(eyes='open', mouth='smile'),
          dict(eyes='open', mouth='smile')][i]
    arms = arms_rest(i / N)
    if 5 <= i <= 9:
        for k in (0, 1):
            aset(arms, k, a=230, L=12.4, bend=26, hand=0)
    o.append(sprout(P(arms=arms, bud=bud, bloom=bloom, ll=lv, lr=-lv, stem_len=8 + 2.6 * bud, blush=0.9, **st)))
    if 5 <= i <= 10:
        for k, (x, y) in enumerate(((16, 14), (48, 12), (11, 26), (53, 26), (32, 4))):
            ph = ((i - 5) / 5 + k / 5) % 1
            o.append(star(x, y, 2.4 * math.sin(math.pi * ph), '#ffe36e' if k % 2 else '#ffc2dc', OL, 0.6))
    if 6 <= i <= 9:
        for k, (x, y) in enumerate(((22, 8), (42, 6))):
            ph = ((i - 6) / 4 + k / 2) % 1
            o.append(heart(x, y + 4 * (1 - ph), 0.6, '#ff8fb5', math.sin(math.pi * ph)))
    return o


# ------------------------------------------------------------------ main

def main():
    only = sys.argv[1:]
    unknown = [a for a in only if a not in ANIMS]
    if unknown:
        sys.exit('unknown animation(s): %s' % ', '.join(unknown))
    jobs = []
    total = 0
    for name, (count, fn) in ANIMS.items():
        if only and name not in only:
            continue
        sd = os.path.join(HERE, 'svg', name)
        pd = os.path.join(HERE, 'frames', name)
        for d in (sd, pd):
            shutil.rmtree(d, ignore_errors=True)
            os.makedirs(d)
        for i in range(count):
            _uid[0] = 0
            svg = doc(*fn(i, count))
            sp = os.path.join(sd, '%02d.svg' % i)
            with open(sp, 'w', encoding='utf-8') as f:
                f.write(svg)
            jobs.append((sp, os.path.join(pd, '%02d.png' % i)))
        total += count

    def render(job):
        r = subprocess.run(['rsvg-convert', '-w', str(PX), '-h', str(PX), job[0], '-o', job[1]], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit('%s: %s' % (job[0], r.stderr.strip()))

    with ThreadPoolExecutor(os.cpu_count() or 4) as ex:
        list(ex.map(render, jobs))
    print('sprout: %d animations, %d frames' % (len(ANIMS) if not only else len(only), total))


if __name__ == '__main__':
    main()

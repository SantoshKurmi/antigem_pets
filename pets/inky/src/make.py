#!/usr/bin/env python3
"""
Inky, a small friendly octopus: draws every frame as SVG (64x64 art units) and renders it to a 192x192 PNG.

    python3 make.py              every animation
    python3 make.py idle walk    only these

Writes src/svg/<anim>/NN.svg and src/frames/<anim>/NN.png (both rebuilt any time, not kept in git).
Needs Python 3 (standard library only) and rsvg-convert. Then: python3 tools/frames_to_pack.py pets/inky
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

OL = '#3d2352'       # outline
SW = 1.6             # outline width
PINK = '#ff7fb3'
DEFS = '''<defs>
<radialGradient id="head" cx="0.36" cy="0.25" r="0.82"><stop offset="0" stop-color="#fbdcfc"/><stop offset="0.48" stop-color="#dca2ec"/><stop offset="1" stop-color="#a463d0"/></radialGradient>
<linearGradient id="tent" gradientUnits="userSpaceOnUse" x1="0" y1="38" x2="0" y2="60"><stop offset="0" stop-color="#d8a0ec"/><stop offset="1" stop-color="#a467d2"/></linearGradient>
<radialGradient id="eye" cx="0.5" cy="0.78" r="0.75"><stop offset="0" stop-color="#8a62c8"/><stop offset="0.55" stop-color="#341d4a"/><stop offset="1" stop-color="#1c0f28"/></radialGradient>
<radialGradient id="glow" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="#c9f3ff" stop-opacity="0.75"/><stop offset="1" stop-color="#c9f3ff" stop-opacity="0"/></radialGradient>
<linearGradient id="lid" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f1effa"/><stop offset="1" stop-color="#bdb6d6"/></linearGradient>
<linearGradient id="straw" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffd978"/><stop offset="1" stop-color="#e0a73c"/></linearGradient>
<radialGradient id="smoke" cx="0.4" cy="0.35" r="0.7"><stop offset="0" stop-color="#e6e2ee"/><stop offset="1" stop-color="#a9a3bd"/></radialGradient>
<linearGradient id="shrimp" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ffc29a"/><stop offset="1" stop-color="#ff7d6b"/></linearGradient>
<radialGradient id="ink" cx="0.38" cy="0.3" r="0.75"><stop offset="0" stop-color="#6f78d8"/><stop offset="0.55" stop-color="#3b3f96"/><stop offset="1" stop-color="#252765"/></radialGradient>
<linearGradient id="mug" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#dcdcee"/></linearGradient>
<linearGradient id="pan" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#9ee6c4"/><stop offset="1" stop-color="#4fb88f"/></linearGradient>
</defs>'''


def doc(*parts):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="%d" height="%d">' % (PX, PX)
            + DEFS + '<g transform="translate(0 2)">' + ''.join(parts) + '</g></svg>')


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



# ------------------------------------------------------------------ the octopus

HEAD = ('M32,17.4 C42.6,17.4 48.9,25.4 48.9,35 C48.9,41.6 46.6,45.8 42,46.8 C37,47.8 27,47.8 22,46.8 '
        'C17.4,45.8 15.1,41.6 15.1,35 C15.1,25.4 21.4,17.4 32,17.4 Z')
EYE_L, EYE_R, EYE_Y = 26.0, 38.0, 32.4
MOUTH_Y = 38.4

# the six tentacles, left to right: arm, outer leg, inner leg, inner leg, outer leg, arm
REST_L = [dict(b=(18.6, 40.4), a=122, L=11.5, bend=6, curl=150, w0=4.8, w1=2.2),
          dict(b=(23.6, 44.6), a=106, L=13.2, bend=2, curl=175, w0=5.4, w1=2.3),
          dict(b=(29.2, 45.6), a=95, L=13.0, bend=0, curl=180, w0=5.4, w1=2.3)]


def mirror(t):
    m = dict(t)
    m['b'] = (64 - t['b'][0], t['b'][1])
    m['a'] = 180 - t['a']
    m['bend'] = -t['bend']
    m['curl'] = -t['curl']
    return m


def rest(t=0.0, amp=1.0):
    """The six tentacles at rest, waving gently with time t (0..1 = one loop)."""
    out = [dict(x) for x in REST_L] + [mirror(x) for x in reversed(REST_L)]
    for k, x in enumerate(out):
        side = -1 if k < 3 else 1
        ph = t - k * 0.13
        x['a'] += amp * 3.5 * sn(ph) * -side
        x['curl'] += amp * 14 * sn(ph - 0.1) * -side
        x['layer'] = 'back'
    return out


def tset(tents, k, **kw):
    """Change tentacle k of a set (angles given for the left side are mirrored for k >= 3)."""
    x = tents[k]
    if k >= 3:
        if 'a' in kw:
            kw['a'] = 180 - kw['a']
        for key in ('bend', 'curl'):
            if key in kw:
                kw[key] = -kw[key]
        if 'b' in kw:
            kw['b'] = (64 - kw['b'][0], kw['b'][1])
    x.update(kw)
    return tents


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


def tentacle(t, cap_base=False, suckers=True):
    bx, by = t['b']
    a0 = math.radians(t['a'])
    L, bend, curl = t['L'], t['bend'], t['curl']
    w0, w1 = t.get('w0', 5.0), t.get('w1', 2.3)
    M = 16
    ds = L / M
    x, y = bx, by
    cen = [(x, y, a0, w0)]
    for k in range(1, M + 1):
        s = k / M
        sm = (k - 0.5) / M
        ang = a0 + math.radians(bend * sm + curl * sm ** 2.4)
        x += math.cos(ang) * ds
        y += math.sin(ang) * ds
        cen.append((x, y, a0 + math.radians(bend * s + curl * s ** 2.4), lerp(w0, w1, s ** 0.85)))
    left = [(cx - math.sin(a) * w / 2, cy + math.cos(a) * w / 2) for cx, cy, a, w in cen]
    right = [(cx + math.sin(a) * w / 2, cy - math.cos(a) * w / 2) for cx, cy, a, w in cen]
    d = catmull(left)
    d += ' A%s,%s 0 0 0 %s,%s' % (n(w1 / 2), n(w1 / 2), n(right[-1][0]), n(right[-1][1]))
    rr = list(reversed(right))
    for k in range(len(rr) - 1):
        p0 = rr[max(0, k - 1)]
        p1, p2 = rr[k], rr[k + 1]
        p3 = rr[min(len(rr) - 1, k + 2)]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d += ' C%s,%s %s,%s %s,%s' % (n(c1[0]), n(c1[1]), n(c2[0]), n(c2[1]), n(p2[0]), n(p2[1]))
    if cap_base:
        d += ' A%s,%s 0 0 0 %s,%s' % (n(w0 / 2), n(w0 / 2), n(left[0][0]), n(left[0][1]))
    d += ' Z'
    o = ['<path d="%s" fill="url(#tent)" stroke="%s" stroke-width="1.5" stroke-linejoin="round"/>' % (d, OL)]
    # a soft light stripe along the top side
    hl = [(cx - math.sin(a) * w * 0.22, cy + math.cos(a) * w * 0.22) for cx, cy, a, w in cen[2:int(M * 0.7)]]
    if len(hl) > 2:
        o.append('<path d="%s" fill="none" stroke="#fff" stroke-opacity="0.32" stroke-width="0.9" stroke-linecap="round"/>' % catmull(hl))
    if suckers and abs(curl) > 60:
        sg = 1 if curl > 0 else -1
        for s in (0.66, 0.8, 0.92):
            k = int(s * M)
            cx, cy, a, w = cen[k]
            px = cx - math.sin(a) * (w / 2 - 0.55) * sg
            py = cy + math.cos(a) * (w / 2 - 0.55) * sg
            o.append('<circle cx="%s" cy="%s" r="%s" fill="#ffd6ef" stroke="%s" stroke-width="0.45"/>' % (n(px), n(py), n(0.32 + 0.2 * w / 4), OL))
    return ''.join(o)


BASE = dict(dx=0.0, hop=0.0, rot=0.0, pivot=(32, 58), sx=1.0, sy=1.0, origin=(32, 58),
            eyes='open', eyes_r=None, lx=0.0, ly=0.0, turn=0.0, fdx=0.0, fdy=0.0,
            mouth='smile', mo=0.0, brows=None, blush=0.55, puff=0.0, tear=0.0, sweat=0.0, flush=0.0,
            tents=None, hold=None, front=None, glow=0.0)


def P(**kw):
    d = dict(BASE)
    d.update(kw)
    if d['tents'] is None:
        d['tents'] = rest()
    return d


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
        return '<path d="M%s,%s Q%s,%s %s,%s T%s,%s T%s,%s" %s/>' % (
            n(x - 2.4), n(y + 0.3), n(x - 1.8), n(y - 0.7), n(x - 1.2), n(y + 0.3), n(x), n(y + 0.3), n(x + 1.2), n(y + 0.3), st) + \
            '<path d="M%s,%s Q%s,%s %s,%s" %s/>' % (n(x + 1.2), n(y + 0.3), n(x + 1.8), n(y + 1.3), n(x + 2.4), n(y + 0.3), st)
    if kind == 'o':
        rx, ry = 1.1 + 0.6 * op, 1.2 + 1.4 * op
        return ('<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="#5a1f45" stroke="%s" stroke-width="1.2"/>'
                '<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="#ff8fb5"/>') % (
            n(x), n(y + 0.4 + ry * 0.4), n(rx), n(ry), OL, n(x), n(y + 0.4 + ry * 0.9), n(rx * 0.6), n(ry * 0.35))
    # 'open': a happy open D mouth
    h = 2.2 + 1.6 * op
    return ('<path d="M%s,%s Q%s,%s %s,%s Q%s,%s %s,%s Q%s,%s %s,%s Z" fill="#5a1f45" stroke="%s" stroke-width="1.2" stroke-linejoin="round"/>'
            '<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="#ff8fb5"/>') % (
        n(x - 2.3), n(y - 0.6), n(x), n(y - 0.1), n(x + 2.3), n(y - 0.6), n(x + 2.0), n(y - 0.4 + h), n(x), n(y - 0.3 + h),
        n(x - 2.0), n(y - 0.4 + h), n(x - 2.3), n(y - 0.6), OL, n(x), n(y - 0.6 + h * 0.8), n(1.2), n(h * 0.22))


def face(p):
    tn = p['turn']
    fdx = tn * 4.0 + p['fdx']
    fdy = p['fdy']
    k = 1 - 0.12 * abs(tn)
    cid = uid()
    o = ['<clipPath id="%s"><path d="%s"/></clipPath><g clip-path="url(#%s)">' % (cid, HEAD, cid)]
    if p['flush'] > 0:
        o.append('<ellipse cx="32" cy="27" rx="16" ry="10" fill="#ff5c8a" opacity="%s"/>' % n(0.35 * p['flush']))
    if p['glow'] > 0:
        o.append('<ellipse cx="%s" cy="44" rx="14" ry="7" fill="url(#glow)" opacity="%s"/>' % (n(32 + fdx), n(p['glow'])))
    puff = p['puff']
    for cx, side in ((21.4, -1), (42.6, 1)):
        x = 32 + (cx - 32) * k + fdx
        y = 37.2 + fdy
        if puff > 0:
            r = 2.4 + 1.8 * puff
            x += side * 0.6 * puff
            o.append('<circle cx="%s" cy="%s" r="%s" fill="#ffa8cf" stroke="%s" stroke-width="%s"/>' % (n(x), n(y), n(r), OL, n(0.9 * puff)))
            o.append('<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="#fff" opacity="0.7"/>' % (n(x + side * 0.5 * r - 0.3), n(y - 0.9), n(0.45 * r), n(0.28 * r)))
        else:
            o.append('<ellipse cx="%s" cy="%s" rx="2.7" ry="1.65" fill="%s" opacity="%s"/>' % (n(x), n(y), PINK, n(p['blush'])))
        # freckles
        for fx, fy in ((-1.3, -0.4), (0.1, -0.9), (1.3, -0.2)):
            o.append('<circle cx="%s" cy="%s" r="0.42" fill="#a63f86" opacity="0.8"/>' % (n(x + fx * (1 + 0.4 * puff)), n(y + fy)))
    o.append('</g>')
    for ex, side in ((EYE_L, -1), (EYE_R, 1)):
        x = 32 + (ex - 32) * k + fdx
        rx = 3.3 * (1 - 0.22 * max(0.0, tn * side))
        kind = p['eyes'] if side < 0 or not p['eyes_r'] else p['eyes_r']
        o.append(eye(x, EYE_Y + fdy, kind, side, rx=rx, ry=3.95, lx=p['lx'], ly=p['ly']))
    o.append(brows(p['brows'], 32 + (EYE_L - 32) * k + fdx + p['lx'] * 0.6, 32 + (EYE_R - 32) * k + fdx + p['lx'] * 0.6, EYE_Y - 5.6 + fdy))
    if p['tear'] > 0:
        o.append(drop(32 + (EYE_L - 32) * k + fdx - 2.0, EYE_Y + 3.4 + fdy + 2.5 * p['tear'], 0.9, '#8fd6ff', '#3d7fc1'))
    o.append(mouth(32 + fdx + 1.0 * tn, MOUTH_Y + fdy, p['mouth'], p['mo']))
    if p['sweat'] > 0:
        o.append(drop(46.6, 25 + 1.6 * p['sweat'], 1.0, '#bfeaff', '#4a8fd0'))
    return ''.join(o)


def octopus(p):
    ox, oy = p['origin']
    sq = 'translate(%s %s) scale(%s %s) translate(%s %s)' % (n(ox), n(oy), n(p['sx']), n(p['sy']), n(-ox), n(-oy))
    s = []
    for t in p['tents']:
        if t.get('layer', 'back') == 'back':
            s.append(tentacle(t))
    s.append('<path d="%s" fill="url(#head)" stroke="%s" stroke-width="%s" stroke-linejoin="round"/>' % (HEAD, OL, SW))
    # light spots on the dome and a shine
    s.append('<g fill="#fde8ff" opacity="0.6"><circle cx="38.4" cy="22.6" r="1.6"/><circle cx="42.4" cy="26" r="1.05"/>'
             '<circle cx="35" cy="20.6" r="0.8"/><circle cx="44.2" cy="30.4" r="0.7"/></g>')
    s.append('<ellipse cx="24.4" cy="23.6" rx="4.4" ry="2.4" transform="rotate(-38 24.4 23.6)" fill="#fff" opacity="0.5"/>')
    s.append(face(p))
    if p['hold']:
        s.append(p['hold'])
    for t in p['tents']:
        if t.get('layer') == 'top':
            s.append(tentacle(t, cap_base=True))
    if p['front']:
        s.append(p['front'])
    px, py = p['pivot']
    outer = 'translate(%s %s) rotate(%s %s %s)' % (n(p['dx']), n(-p['hop']), n(p['rot']), n(px), n(py))
    return grp(grp(''.join(s), sq), outer)


# ------------------------------------------------------------------ Inky's own props

def mug(x, y, s=1.0, steam=0.0):
    o = ('<path d="M2.6,-1.2 C5,-1.4 5,2.6 2.4,2.4" fill="none" stroke="%s" stroke-width="2.4"/>'
         '<path d="M2.6,-1.2 C5,-1.4 5,2.6 2.4,2.4" fill="none" stroke="#ffffff" stroke-width="0.9"/>'
         '<path d="M-3,-3 L3,-3 L2.6,3.4 Q2.5,4.2 1.6,4.2 L-1.6,4.2 Q-2.5,4.2 -2.6,3.4 Z" fill="url(#mug)" stroke="%s" stroke-width="1.1" stroke-linejoin="round"/>'
         '<ellipse cx="0" cy="-3" rx="3" ry="0.8" fill="#8a5a3c" stroke="%s" stroke-width="0.8"/>') % (OL, OL, OL)
    o += heart(0, 0.9, 0.38, '#ff8fb5')
    if steam > 0:
        o += ('<path d="M-1,-4.6 C-2,-6 0,-6.8 -1,-8.4 M1.2,-4.8 C0.4,-6.2 2.2,-7 1.2,-8.8" fill="none" stroke="#b7aecb" '
              'stroke-width="0.8" stroke-linecap="round" opacity="%s"/>') % n(steam)
    return grp(o, 'translate(%s %s) scale(%s)' % (n(x), n(y), n(s)))


def dustpan(x, y, ang):
    return grp('<path d="M0,0 L0,-7" stroke="%s" stroke-width="2.4" stroke-linecap="round"/><path d="M0,0 L0,-7" stroke="#4fb88f" stroke-width="1" stroke-linecap="round"/>'
               '<path d="M-5,0 L5,0 L6,4.4 L-6,4.4 Z" fill="url(#pan)" stroke="%s" stroke-width="1.2" stroke-linejoin="round"/>' % (OL, OL),
               'translate(%s %s) rotate(%s)' % (n(x), n(y), n(ang)))


def shrimp(x, y, s=1.0, rot=0.0, bite=0):
    """A curled shrimp; bite 0 whole, 1 head bitten, 2 tail only."""
    segs = [(-2.4, -2.8, 2.5), (-3.2, -0.2, 2.4), (-2.4, 2.2, 2.2), (-0.4, 3.4, 1.9), (1.6, 3.3, 1.6)]
    if bite == 1:
        segs = segs[1:]
    elif bite == 2:
        segs = segs[3:]
    o = []
    o.append('<path d="M2.8,3.3 L5.4,1.6 L5.2,5.2 Z" fill="#ff9e85" stroke="%s" stroke-width="0.9" stroke-linejoin="round"/>' % OL)
    o.append(''.join('<circle cx="%s" cy="%s" r="%s" fill="url(#shrimp)" stroke="%s" stroke-width="1.1"/>' % (n(a), n(b), n(r), OL) for a, b, r in segs))
    o.append(''.join('<circle cx="%s" cy="%s" r="%s" fill="url(#shrimp)"/>' % (n(a), n(b), n(r - 0.55)) for a, b, r in segs))
    o.append(''.join('<path d="M%s,%s q%s,%s %s,%s" fill="none" stroke="#fff" stroke-opacity="0.6" stroke-width="0.6" stroke-linecap="round"/>' % (
        n(a - 0.6), n(b - r * 0.5), n(0.6), n(-0.4), n(1.2), n(0)) for a, b, r in segs))
    if bite == 0:
        o.append('<circle cx="-2.8" cy="-3.4" r="0.55" fill="%s"/>' % OL)
        o.append('<path d="M-1.4,-4.8 C0,-7.2 2.4,-7.6 3.8,-6.4 M-1,-4.2 C1,-5.6 3,-5.4 4,-4.4" fill="none" stroke="#ff7d6b" stroke-width="0.6" stroke-linecap="round"/>')
    return grp(''.join(o), 'translate(%s %s) rotate(%s) scale(%s)' % (n(x), n(y), n(rot), n(s)))


def ink_cloud(cx, cy, s, op, spin=0.0):
    circ = [(0, 0, 6.2), (-6.4, 1.6, 4.6), (6.4, 1.4, 4.8), (-3.4, -4.4, 4.4), (3.6, -4.6, 4.2), (-9.6, 4.4, 3), (9.8, 4.2, 3.1), (0, 4.2, 4.6)]
    pts = [(cx + a * s, cy + b * s, r * s) for a, b, r in circ]
    o = cloud(pts, 'url(#ink)', '#1b1c4a', 0.7)
    o += ''.join('<circle cx="%s" cy="%s" r="%s" fill="#aab4ff" opacity="0.45"/>' % (n(cx + a * s), n(cy + b * s), n(r * s)) for a, b, r in
                 ((-3.6, -5.6, 1.6), (3.2, -5.8, 1.3), (-7.2, 0.2, 1.2)))
    for k, (a, b, r) in enumerate(((-4, 0, 1.6), (4.6, 1.4, 1.3), (0.4, -3.4, 1.1), (-7.4, 3.6, 0.9), (7.6, 3.6, 0.9))):
        o += star(cx + a * s, cy + b * s, r * s * 1.2, '#fff', None, 0, spin * (1 if k % 2 else -1))
    return grp(o, None, op)


def sea_bubble(x, y, r, op):
    return grp('<circle cx="%s" cy="%s" r="%s" fill="#e9f8ff" fill-opacity="0.35" stroke="#7fb6e0" stroke-width="0.6"/>'
               '<circle cx="%s" cy="%s" r="%s" fill="#fff" opacity="0.9"/>' % (n(x), n(y), n(r), n(x - r * 0.35), n(y - r * 0.35), n(r * 0.28)), None, op)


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


def laptop(cx=32.0, top=44.0, w=25.0):
    x0 = cx - w / 2
    return ('<rect x="%s" y="%s" width="%s" height="11" rx="2" fill="url(#lid)" stroke="%s" stroke-width="1.5"/>'
            '<rect x="%s" y="%s" width="%s" height="1.3" rx="0.6" fill="#fff" opacity="0.7"/>'
            '%s'
            '<rect x="%s" y="%s" width="%s" height="2.6" rx="1.2" fill="#8d96b2" stroke="%s" stroke-width="1.4"/>') % (
        n(x0), n(top), n(w), OL,
        n(x0 + 1.6), n(top + 1.2), n(w - 3.2),
        heart(cx, top + 6.0, 0.72, '#ff9fb6'),
        n(x0 - 2), n(top + 10.5), n(w + 4), OL)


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


def chat_chip(x, y, ang=0.0, s=1.0):
    return grp('<path d="M-3.8,-2.8 L3.8,-2.8 Q4.6,-2.8 4.6,-2 L4.6,1.6 Q4.6,2.4 3.8,2.4 L-1,2.4 L-3,4.2 L-2.8,2.4 L-3.8,2.4 '
               'Q-4.6,2.4 -4.6,1.6 L-4.6,-2 Q-4.6,-2.8 -3.8,-2.8 Z" fill="#ffd3e2" stroke="%s" stroke-width="1.1" stroke-linejoin="round"/>'
               '<circle cx="-2" cy="-0.2" r="0.7" fill="%s"/><circle cx="0" cy="-0.2" r="0.7" fill="%s"/><circle cx="2" cy="-0.2" r="0.7" fill="%s"/>' % (OL, OL, OL, OL),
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


def speed_lines(x, y, op, length=7):
    o = []
    for k, dy in enumerate((-4, 0, 4)):
        L = length * (1 - 0.25 * (k % 2))
        o.append('<path d="M%s,%s L%s,%s" stroke="#8fd8ff" stroke-width="1.2" stroke-linecap="round"/>' % (n(x - L), n(y + dy), n(x), n(y + dy)))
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
    return dict(sy=1 + 0.022 * amp * s, sx=1 - 0.012 * amp * s)


def arm_up(tents, k, up, wave=0.0, curl=None):
    """Raise arm k (0 left, 5 right) from rest (0) to high beside the head (1); wave swings it."""
    tset(tents, k, b=(lerp(18.6, 17.6, up), lerp(40.4, 39.6, up)), a=lerp(122, 196, up) + wave, L=lerp(11.5, 17.2, up),
         bend=lerp(6, 72, up), curl=lerp(150, 45, up) if curl is None else curl)
    return tents


def typing(tents, i, fast=False):
    """Both arms and both inner legs tap the keys, two at a time."""
    a = i % 2 == 0
    for k, side in ((0, -1), (5, 1)):
        up = a if side < 0 else not a
        tset(tents, k, layer='top', b=(19.2, 40.6), a=-26 if up else -4, L=9.4, bend=70 if up else 62, curl=40)
    for k, side in ((2, -1), (3, 1)):
        up = (not a) if side < 0 else a
        tset(tents, k, layer='top', b=(27.6, 48.4), a=-74, L=7.4 if up else 5.4, bend=-10, curl=-60 if fast else -45, w0=4.6, w1=2.2)
    return tents


@anim('idle', 12)
def a_idle(i, N):
    t = i / N
    eyes = {8: 'half', 9: 'blink', 10: 'half'}.get(i, 'open')
    return [octopus(P(eyes=eyes, tents=rest(t), **breathe(t)))]


@anim('look', 12)
def a_look(i, N):
    seq = [(0, 0, 'open', 0), (-0.55, -0.2, 'open', 0), (-1, -0.35, 'open', 0), (-1, -0.35, 'open', -3), (-0.4, -0.1, 'open', 0),
           (0, 0, 'blink', 0), (0.55, 0.2, 'open', 0), (1, 0.35, 'open', 0), (1, 0.35, 'open', 3), (0.4, 0.1, 'open', 0),
           (0, 0, 'open', 0), (0, 0, 'open', 0)]
    lx, tn, eyes, tilt = seq[i]
    tents = rest(i / N * 0.5)
    for k in range(6):
        tents[k]['a'] += -tilt * 1.5
    return [octopus(P(lx=lx, ly=-0.1 * abs(lx), turn=tn, eyes=eyes, rot=tilt, tents=tents, mouth='smile' if i not in (2, 3, 7, 8) else 'cat'))]


@anim('stretch', 10)
def a_stretch(i, N):
    up = [0, 0.15, 0.55, 1, 1, 0.6, 0.15, 0, 0, 0][i]
    st = [dict(), dict(sx=1.04, sy=0.96), dict(sy=1.03, sx=0.98, eyes='half'),
          dict(sx=0.95, sy=1.07, eyes='squint', mouth='o', mo=0.5),
          dict(sx=0.95, sy=1.075, eyes='squint', mouth='o', mo=0.6, rot=1.5),
          dict(sx=0.98, sy=1.03, eyes='happy', mouth='cat'),
          dict(sx=1.03, sy=0.97, eyes='happy', mouth='cat'), dict(eyes='happy', mouth='cat', sy=1.01),
          dict(eyes='happy', mouth='smile'), dict()][i]
    tents = rest(i / N)
    if up > 0:
        for k in (0, 5):
            arm_up(tents, k, up)
        for k in (1, 4):
            tset(tents, k, a=lerp(106, 128, up), curl=lerp(175, 120, up))
        for k in (2, 3):
            tset(tents, k, a=lerp(95, 104, up), curl=lerp(180, 140, up))
    return [octopus(P(tents=tents, **st))]


@anim('thinking', 10)
def a_thinking(i, N):
    t = i / N
    o = []
    o.append(cloud([(51.5, 9.6, 5.4), (46.4, 11.6, 3.8), (56.6, 11.6, 4), (51, 13.8, 4), (55.8, 7, 3.6), (47.6, 7.2, 3.4)], '#fff', OL, 0.8))
    for k in range(3):
        lit = (i * 3 // N) == k
        o.append('<circle cx="%s" cy="%s" r="%s" fill="%s"/>' % (n(47.6 + 3.9 * k), n(10.4 - (0.6 if lit else 0)), n(1.45 if lit else 1.15), '#b05fd6' if lit else '#c6b6d8'))
    o.append('<circle cx="44" cy="19.8" r="1.9" fill="#fff" stroke="%s" stroke-width="1"/>' % OL)
    o.append('<circle cx="42.4" cy="24" r="1.2" fill="#fff" stroke="%s" stroke-width="0.9"/>' % OL)
    tents = rest(t)
    # left arm curls up under the chin
    tset(tents, 0, layer='top', b=(19.8, 41.4), a=8, L=10.6, bend=-30, curl=-150)
    # right arm taps the ground slowly
    tset(tents, 5, a=112 + 6 * sn(t * 2), curl=120 + 30 * sn(t * 2))
    sway = sn(t)
    o.insert(0, octopus(P(tents=tents, lx=0.75, ly=-0.85, brows='think', rot=-2 + 1.2 * sway, mouth='pout', blush=0.45,
                          sy=1 + 0.012 * sway, sx=1 - 0.006 * sway, eyes='blink' if i == 7 else 'open')))
    return o


@anim('working', 8)
def a_working(i, N):
    t = i / N
    tents = typing(rest(t, 0.5), i)
    # an outer leg holds a cup of coffee
    tset(tents, 4, a=196, L=11.4, bend=-34, curl=-120)
    o = [octopus(P(tents=tents, ly=0.75, lx=0.1 * sn(t), hop=0.25 * (i % 2), glow=0.5, blush=0.5, mouth='smile'))]
    o.append(mug(54.2, 45.6 - 0.3 * (i % 2), 1.0, keys((i % 4) / 4, [(0, 0.3), (0.5, 1), (1, 0.3)])))
    o.append(screen_glow(32, 45.5))
    o.append(laptop(32, 45.5, 24))
    side = -1 if i % 2 else 1
    o.append('<path d="M%s,43 l-0.7,-1.5 M%s,42.6 l0,-1.7 M%s,43 l0.7,-1.5" stroke="#9a6fe0" stroke-width="0.8" stroke-linecap="round"/>' % (
        n(32 + side * 8 - 1.3), n(32 + side * 8), n(32 + side * 8 + 1.3)))
    ct = (i % 8) / 8
    o.append(code_tag(11.5, 32 - 10 * ct, keys(ct, [(0, 0), (0.2, 1), (0.75, 1), (1, 0)]), 0.9 + 0.1 * ct))
    return o


@anim('building', 8)
def a_building(i, N):
    t = i / N
    tents = typing(rest(t, 0.5), i, True)
    a = i % 2 == 0
    # outer legs work two more screens at the sides
    tset(tents, 1, layer='back', a=170 if a else 178, L=11, bend=30, curl=70)
    tset(tents, 4, layer='back', a=178 if a else 170, L=11, bend=30, curl=70)
    o = []
    o.append(mini_screen(7.6, 46.6, -8, 1.25))
    o.append(mini_screen(56.4, 46.6, 8, 1.25))
    o.append(octopus(P(tents=tents, ly=0.8, hop=0.5 * (i % 2), glow=0.6, brows='angry', sweat=(i % 4) / 3, blush=0.65, mouth='flat')))
    o.append(screen_glow(32, 45.5))
    o.append(laptop(32, 45.5, 24))
    o.append(gear(52, 13, 5.6, 8, 360 / 8 * t * 2, '#c7a6ff'))
    o.append(gear(44.4, 7.4, 3.9, 6, -360 / 6 * t * 2 * 1.9 + 15, '#ffd34d'))
    for k in range(3):
        x = 32 + (k - 1) * 7 + (2 if i % 2 else -2)
        o.append('<path d="M%s,43.4 l%s,-2" stroke="#9a6fe0" stroke-width="0.8" stroke-linecap="round"/>' % (n(x), n(-0.6 + 0.6 * k)))
    return o


@anim('juggling', 12)
def a_juggling(i, N):
    t = i / N
    back, front = [], []
    top_x = 0
    cols = [0, 1, 2, 3]
    for k in cols:
        th = 2 * math.pi * (t + k / 4)
        x = 32 + 21 * math.cos(th)
        y = 22.5 - 16 * math.sin(th)
        g = mini_screen(x, y, 14 * math.cos(th), 1.2)
        (front if math.sin(th) > -0.3 else back).append(g)
        if y < 12:
            top_x = (x - 32) / 21
    tents = rest(t, 0.6)
    for k, ph in ((0, 0.25), (5, 0.75)):
        u = max(0.0, sn(t * 4 + ph))
        arm_up(tents, k, 0.8 + 0.2 * u, wave=-12 * u, curl=lerp(100, 50, u))
    body = octopus(P(tents=tents, lx=top_x * 0.9, ly=-0.9, mouth='open', mo=0.1, hop=0.4 * abs(sn(t * 4)), blush=0.6))
    return back + [body] + front


@anim('sweeping', 10)
def a_sweeping(i, N):
    t = i / N
    sw = sn(t)
    tents = rest(t, 0.6)
    # right arm holds the broom out at the side, left arm holds a dustpan
    tset(tents, 5, layer='top', b=(17.8, 41.2), a=150 + 8 * sw, L=8.6, bend=-30, curl=-20)
    tset(tents, 0, layer='back', a=150, L=11.6, bend=-24, curl=-40)
    hand = tentacle_tip(tents[5])
    pan = tentacle_tip(tents[0])
    ang = 8 + 18 * sw
    o = [dustpan(pan[0] - 0.4, pan[1] + 6.4, 6)]
    o.append(octopus(P(tents=tents, rot=1.5 * sw, lx=0.8, ly=0.8, blush=0.5, mouth='smile', hold=broom(hand[0], hand[1], ang))))
    bx = hand[0] - 12 * math.sin(math.radians(ang))
    for k in range(2):
        ph = (t + k * 0.5) % 1
        o.append(dust(bx - 3 - 8 * ph, 56.2 - 2.5 * ph, 0.6 + 0.5 * ph, 0.9 * (1 - ph) * (0.4 + 0.6 * max(0, -cs(t + 0.25)))))
    return o


def tentacle_tip(t):
    a0 = math.radians(t['a'])
    M = 16
    ds = t['L'] / M
    x, y = t['b']
    for k in range(1, M + 1):
        sm = (k - 0.5) / M
        ang = a0 + math.radians(t['bend'] * sm + t['curl'] * sm ** 2.4)
        x += math.cos(ang) * ds
        y += math.sin(ang) * ds
    return x, y


@anim('notification', 8)
def a_notification(i, N):
    t = i / N
    bob = abs(sn(t * 2))
    tents = rest(t, 0.6)
    arm_up(tents, 0, 1.0, wave=16 + 10 * sn(t), curl=40 + 55 * sn(t + 0.15))
    tset(tents, 0, L=19, bend=52 + 16 * sn(t))
    o = [octopus(P(tents=tents, hop=1.2 * bob, sy=1 + 0.02 * bob, sx=1 - 0.012 * bob, eyes='wide' if i % 4 else 'open',
                   mouth='open', mo=0.2, lx=0.3, ly=-0.3, brows='raised', blush=0.65))]
    o.append(bang_bubble(50.5, 11.6 - 0.8 * bob, 1.0 + 0.05 * bob, tail=-1))
    return o


@anim('attention', 10)
def a_attention(i, N):
    hop = [0, 2.5, 6, 7, 5, 1.5, 0, 0, 0.8, 0][i]
    sx, sy = [(1.1, 0.88), (0.94, 1.08), (0.97, 1.04), (1, 1), (1, 1.02), (0.98, 1.03), (1.08, 0.91), (1.02, 0.98), (1, 1), (1, 1)][i]
    up = [0.2, 0.8, 1, 1, 0.9, 0.8, 0.3, 0.8, 1, 0.8][i]
    spread = [0, 0.6, 1, 1, 0.8, 0.4, 0, 0.2, 0.4, 0.2][i]
    tents = rest(i / N)
    for k in (0, 5):
        arm_up(tents, k, up)
    for k in (1, 4):
        tset(tents, k, a=106 + 30 * spread, curl=175 - 70 * spread)
    for k in (2, 3):
        tset(tents, k, a=95 + 12 * spread, curl=180 - 60 * spread)
    o = [octopus(P(tents=tents, hop=hop, sx=sx, sy=sy, eyes='happy', mouth='open', mo=0.6 if i not in (0, 6) else 0.2, blush=0.85))]
    o.append(confetti(i / N, [(10, 3, 26, 10), (18, 6, 24, 70), (46, 2.5, 28, 30), (55, 5, 26, 120), (27, 2.5, 22, 200), (38, 4, 26, 160)]))
    for k, (x, y) in enumerate(((10, 24), (54, 22), (50, 6))):
        ph = (i / N + k / 3) % 1
        o.append(star(x, y, 2.4 * (0.4 + 0.6 * math.sin(math.pi * ph)), '#ffd84a', OL, 0.6))
    return o


@anim('error', 8)
def a_error(i, N):
    t = i / N
    w = sn(t)
    tents = rest(t, 0.4)
    for k in range(6):
        side = -1 if k < 3 else 1
        tents[k]['curl'] *= 0.45
        tents[k]['a'] += (8 if k in (0, 5) else 4) * -side
    tset(tents, 2, curl=260 + 30 * w)   # one tangled tip
    o = [octopus(P(tents=tents, eyes='dizzy', rot=4 * w, mouth='wavy', brows='worried', sweat=1, blush=0.3, sx=1.02, sy=0.97))]
    for k in range(3):
        ph = (t + k / 3) % 1
        o.append(smoke(31 + 5 * math.sin(2 * math.pi * ph + k), 13.5 - 7.5 * ph, 0.8 + 0.5 * ph, keys(ph, [(0, 0), (0.15, 1), (0.6, 0.9), (0.92, 0), (1, 0)])))
    for k in range(2):
        a = 2 * math.pi * (t + k / 2)
        o.append(star(32 + 13 * math.cos(a), 18.5 + 3 * math.sin(a), 1.8, '#ffd84a', OL, 0.6))
    return o


@anim('sleeping', 8)
def a_sleeping(i, N):
    t = i / N
    s = sn(t)
    tents = rest(t, 0.5)
    for k in range(6):
        tents[k]['curl'] *= 1.45
        tents[k]['L'] *= 0.92
    o = [octopus(P(tents=tents, eyes='sleep', sy=0.955 + 0.03 * s, sx=1.035 - 0.015 * s, rot=-3, blush=0.7, mouth='o', mo=0.0, fdy=0.6))]
    for k in range(3):
        ph = (t + k / 3) % 1
        o.append(zee(45 + 9 * ph + 1.5 * math.sin(ph * 6), 24 - 18 * ph, 0.85 + 0.75 * ph, keys(ph, [(0, 0), (0.2, 1), (0.75, 1), (1, 0)])))
    ph = t
    o.append(sea_bubble(29 - 3 * ph, 36 - 16 * ph, 0.9 + 1.0 * ph, keys(ph, [(0, 0), (0.2, 0.9), (0.8, 0.9), (1, 0)])))
    return o


@anim('waking', 10)
def a_waking(i, N):
    up = [0, 0, 0.5, 1, 1, 1, 0.4, 0, 0, 0][i]
    st = [dict(eyes='sleep', sy=0.96, sx=1.03, rot=-3, fdy=0.6, mouth='o'),
          dict(eyes='sleepy', sy=0.97, sx=1.02, rot=-2, mouth='smile'),
          dict(eyes='squint', sy=1.0, mouth='o', mo=0.4),
          dict(eyes='squint', sy=1.06, sx=0.95, mouth='o', mo=1.0),
          dict(eyes='squint', sy=1.07, sx=0.95, mouth='o', mo=1.2),
          dict(eyes='squint', sy=1.05, sx=0.96, mouth='o', mo=0.9),
          dict(eyes='blink', sy=1.0, mouth='smile'),
          dict(eyes='half', sy=0.98, sx=1.01, mouth='smile'),
          dict(eyes='open', brows='raised', mouth='smile'),
          dict(eyes='open', mouth='smile')][i]
    tents = rest(i / N)
    if i < 2:
        for k in range(6):
            tents[k]['curl'] *= 1.4
    for k in (0, 5):
        if up > 0:
            arm_up(tents, k, up)
    return [octopus(P(tents=tents, **st))]


def tap(i, side):
    lean = [0, 9, 13, 7, 2][i] * -side
    tents = rest(0.0)
    lag = [0, 1, 0.6, -0.4, 0][i]
    for k in range(6):
        tents[k]['a'] += 14 * lag * side
        tents[k]['curl'] += 30 * lag * side
    st = dict(rot=lean, eyes='squint' if i in (1, 2, 3) else 'open', mouth='o' if i in (1, 2) else 'smile', mo=0.3,
              blush=0.85 if i in (1, 2, 3) else 0.55, sx=[1, 0.98, 0.97, 0.99, 1][i], sy=[1, 1.02, 1.03, 1.01, 1][i], tents=tents)
    return [octopus(P(**st))]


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
    tents = rest(t * 2, 1.8)
    for k in (0, 5):
        tset(tents, k, a=lerp(122, -60, 0.5 + 0.5 * flap * (1 if k == 0 else -1)), curl=120)
    o = [octopus(P(tents=tents, rot=7 * w, eyes='happy', mouth='open', mo=0.4 + 0.4 * (i % 2), blush=1.0, hop=0.9 * (i % 2),
                   sx=1 + 0.025 * (i % 2), sy=1 - 0.025 * (i % 2)))]
    for side in (-1, 1):
        x = 32 + side * 22
        o.append(grp('<path d="M0,-2 l%s,-1.4 M0,0.6 l%s,0 M0,3 l%s,1.2" stroke="%s" stroke-width="1" stroke-linecap="round"/>' % (
            n(side * 2), n(side * 2.4), n(side * 2), OL), 'translate(%s 30)' % n(x), 0.9 if (i + (side > 0)) % 2 else 0.4))
    return o


@anim('annoyed', 8)
def a_annoyed(i, N):
    puff = [0, 0.5, 1, 1, 1, 1, 0.9, 0.4][i]
    tap_ = [0, 0, 0, 1, 0, 1, 0, 0][i]
    tents = rest(0.0, 0.3)
    cross = [0.3, 0.8, 1, 1, 1, 1, 1, 0.8][i]
    # arms crossed in front
    tset(tents, 0, layer='top', b=(19.4, 41), a=lerp(60, 22, cross), L=lerp(9, 13.5, cross), bend=-8, curl=-30)
    tset(tents, 5, layer='top', b=(19.4, 41.6), a=lerp(60, 18, cross), L=lerp(9, 13.5, cross), bend=-12, curl=-40)
    tset(tents, 4, a=106 - 25 * tap_, curl=175 - 60 * tap_)
    o = [octopus(P(tents=tents, puff=puff, brows='angry', eyes='angry' if i else 'open', mouth='pout', flush=puff,
                   sy=1 + 0.02 * puff, sx=1 + 0.015 * puff, blush=0.5))]
    if 2 <= i <= 6:
        for side in (-1, 1):
            ph = ((i - 2) / 5 + (0.3 if side > 0 else 0)) % 1
            o.append(smoke(32 + side * (17 + 5 * ph), 17 - 8 * ph, 0.55 + 0.4 * ph, 1 - ph * 0.8))
    return o


@anim('drag', 8)
def a_drag(i, N):
    t = i / N
    k_ = sn(t * 2)
    tents = rest(t * 2, 0.4)
    for k in range(6):
        side = -1 if k < 3 else 1
        ph = t * 2 - k * 0.17
        if k in (0, 5):
            tset(tents, k, a=-150 + 22 * sn(ph), L=12, bend=20, curl=70 + 30 * sn(ph + 0.2))
        else:
            base = REST_L[k if k < 3 else 5 - k]
            tset(tents, k, a=base['a'] - 8 + 10 * sn(ph) * -side * (1 if k < 3 else -1), L=base['L'] + 0.8, bend=6 * sn(ph), curl=50 + 40 * sn(ph + 0.25))
    o = [octopus(P(tents=tents, origin=(32, 20), sy=1.03, sx=0.97, pivot=(32, 20), rot=4 * sn(t), hop=1.5, eyes='wide', mouth='o', mo=0.4,
                   brows='worried', sweat=0.5 + 0.5 * abs(k_), blush=0.65))]
    return o


@anim('walk', 8)
def a_walk(i, N):
    t = i / N
    ph = 2 * math.pi * t
    tents = rest(t, 0.3)
    # legs step in pairs, tips trailing back (left) as they push
    for k, off in ((1, 0.0), (2, 0.5), (3, 0.0), (4, 0.5)):
        side = -1 if k < 3 else 1
        s_ = math.sin(ph + off * 2 * math.pi)
        lift = max(0.0, s_)
        a_world = 92 - 22 * math.cos(ph + off * 2 * math.pi) - 8
        base = (lerp(23.6, 29.2, (k in (2, 3)) * 1.0) if k < 3 else 64 - lerp(23.6, 29.2, (k in (2, 3)) * 1.0), 44.6 + (k in (2, 3)))
        tents[k].update(b=(base[0] + 2.0, base[1]), a=a_world, L=12.6 - 2.6 * lift, bend=0, curl=150 + 40 * lift, layer='back')
    for k in (0, 5):
        sw = math.sin(ph + (0 if k == 0 else math.pi))
        tset(tents, k, a=122 + 16 * sw if k == 0 else 122 - 16 * sw, curl=130)
    st = dict(turn=1.0, rot=3 + 2.5 * math.sin(ph * 2), hop=0.8 * abs(math.sin(ph)), lx=0.5, tents=tents, mouth='smile', blush=0.55)
    return [octopus(P(**st))]


@anim('dance', 12)
def a_dance(i, N):
    t = i / N
    s = sn(t)
    beat = abs(sn(t * 2))
    tents = rest(0)
    for k in range(6):
        ph = t * 2 - k / 6
        tents[k]['a'] += 16 * sn(ph)
        tents[k]['curl'] += 60 * sn(ph + 0.15)
    arm_up(tents, 0, 1 - 0.3 * max(0, -s), curl=80 + 50 * sn(t * 2))
    arm_up(tents, 5, 1 - 0.3 * max(0, s), curl=80 + 50 * sn(t * 2 + 0.5))
    for k in (0, 5):
        tents[k]['L'] -= 2.5
    o = [octopus(P(tents=tents, rot=9 * s, hop=2.2 * beat, sx=1 + 0.04 * (1 - beat), sy=1 - 0.04 * (1 - beat), eyes='happy',
                   mouth='open', mo=0.4 * beat, turn=0.35 * s, blush=0.85))]
    for k in range(2):
        ph = (t + k / 2) % 1
        x = 9 + 3 * math.sin(ph * 6) if k == 0 else 54 + 3 * math.sin(ph * 6)
        o.append(note(x, 30 - 18 * ph, 1.0, keys(ph, [(0, 0), (0.2, 1), (0.8, 1), (1, 0)]), '#b07ae8' if k == 0 else '#ff8fb3'))
    return o


@anim('eat', 12)
def a_eat(i, N):
    # right arm brings a shrimp to the mouth, two bites, gulp, happy
    pos = [(50, 47), (44, 44.5), (37, 41.4), (38.4, 42.4), (38.4, 42.4), (37, 41.4), (38.4, 42.4), (38.4, 42.4), None, None, None, None][i]
    bite = [0, 0, 0, 1, 1, 1, 2, 2, 3, 3, 3, 3][i]
    mth = ['smile', 'o', 'o', 'cat', 'cat', 'o', 'cat', 'cat', 'cat', 'open', 'smile', 'smile'][i]
    mo = [0, 0.5, 0.9, 0, 0, 0.8, 0, 0, 0, 0.5, 0, 0][i]
    eyes = ['sparkle', 'sparkle', 'squint', 'happy', 'happy', 'squint', 'happy', 'happy', 'happy', 'happy', 'open', 'open'][i]
    tents = rest(i / N, 0.6)
    if pos:
        tip = pos
        reach = [0, 0.5, 1, 0.9, 0.9, 1, 0.9, 0.9][i]
        tset(tents, 5, layer='top', b=(19.4, 41.6), a=lerp(30, -2, reach), L=lerp(9, 8.6, reach), bend=lerp(-60, -70, reach), curl=-60)
        tip = tentacle_tip(tents[5])
        hold = shrimp(tip[0] - 0.6, tip[1] - 2.4, 0.95, 20, bite)
    else:
        hold = None
        if i in (8, 9):
            for k in (0, 5):
                arm_up(tents, k, 0.9)
    o = [octopus(P(tents=tents, eyes=eyes, mouth=mth, mo=mo, hold=hold, blush=0.95 if i >= 3 else 0.6,
                   hop=[0, 0, 0, 0, 0.6, 0, 0, 0, 1.6, 0.5, 0, 0][i], sy=[1, 1, 1.01, 0.98, 1, 1.01, 0.98, 1, 1.02, 1, 1, 1][i]))]
    if i in (8, 9):
        o.append(star(50, 22, 2.4, '#ffd84a'))
        o.append(star(14, 20, 1.8, '#ffd84a'))
    return o


@anim('special', 12)
def a_special(i, N):
    # Ink burst: puff up, pfff! a cute ink cloud, shoot up, land proud while the cloud drifts apart
    o = []
    tents = rest(i / N)
    hop = [0, 0, 5, 8.5, 8, 5, 0, 0, 0, 0, 0, 0][i]
    if i == 1:
        for k in range(6):
            tents[k]['curl'] *= 1.3
    if 2 <= i <= 5:
        for k in range(6):
            side = -1 if k < 3 else 1
            tents[k]['a'] = 90 + side * -8 * (k % 3)
            tents[k]['curl'] = 20 * -side
            tents[k]['L'] += 1.5
    st = [dict(eyes='open', mouth='smile'),
          dict(eyes='squint', mouth='pout', puff=1, sx=1.07, sy=1.06, flush=0.6),
          dict(eyes='squint', mouth='o', mo=0.6, sy=1.08, sx=0.94),
          dict(eyes='happy', mouth='open', mo=0.6, sy=1.05, sx=0.96),
          dict(eyes='happy', mouth='open', mo=0.5),
          dict(eyes='happy', mouth='open', mo=0.4, sy=1.02),
          dict(eyes='happy', mouth='cat', sx=1.07, sy=0.92),
          dict(eyes='sparkle', mouth='cat', sy=1.02),
          dict(eyes='sparkle', mouth='cat'),
          dict(eyes='happy', mouth='smile'),
          dict(eyes='happy', mouth='smile'),
          dict(eyes='open', mouth='smile')][i]
    whole = {2: (53.5, 0.5, 1), 3: (51.5, 0.92, 1), 4: (49.6, 1.18, 1), 5: (48.8, 1.26, 0.95)}
    split = {6: (11, 50, 0.95, 0.95), 7: (17, 47.5, 0.8, 0.8), 8: (21, 45, 0.66, 0.55), 9: (23.5, 43, 0.55, 0.25)}
    if i in whole:
        cy, sc, op = whole[i]
        o.append(ink_cloud(32, cy, sc, op, 30 * i))
    if i in split:
        dx, cy, sc, op = split[i]
        o.append(ink_cloud(32 - dx, cy, sc, op, 30 * i))
        o.append(ink_cloud(32 + dx, cy, sc, op, -30 * i))
    o.append(octopus(P(tents=tents, hop=hop, blush=0.85, **st)))
    if 3 <= i <= 9:
        for k, (x, y) in enumerate(((9, 38), (55, 36), (12, 24), (52, 22))):
            ph = ((i - 3) / 6 + k / 4) % 1
            o.append(star(x, y, 2.3 * math.sin(math.pi * ph), '#fff', '#3b3f96', 0.6))
    if i == 2:
        for side in (-1, 1):
            o.append('<path d="M%s,56 l%s,1.2 M%s,59 l%s,0.2" stroke="%s" stroke-width="1" stroke-linecap="round"/>' % (
                n(32 + side * 9), n(side * 3), n(32 + side * 8), n(side * 3.4), OL))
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
    print('inky: %d animations, %d frames' % (len(ANIMS) if not only else len(only), total))


if __name__ == '__main__':
    main()

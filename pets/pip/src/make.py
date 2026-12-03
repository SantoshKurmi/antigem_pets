#!/usr/bin/env python3
"""
Pip, a round penguin chick: draws every frame as SVG (64x64 art units) and renders it to a 192x192 PNG.

    python3 make.py              every animation
    python3 make.py idle walk    only these

Writes src/svg/<anim>/NN.svg and src/frames/<anim>/NN.png (both rebuilt any time, not kept in git).
Needs Python 3 (standard library only) and rsvg-convert. Then: python3 tools/frames_to_pack.py pets/pip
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

OL = '#2b2f47'       # outline
SW = 1.6             # outline width
PINK = '#ff8fa6'
DEFS = '''<defs>
<radialGradient id="body" cx="0.38" cy="0.28" r="0.78"><stop offset="0" stop-color="#cbd2e2"/><stop offset="0.5" stop-color="#9aa4bd"/><stop offset="1" stop-color="#6a7493"/></radialGradient>
<radialGradient id="flip" cx="0.3" cy="0.15" r="1"><stop offset="0" stop-color="#a9b2c8"/><stop offset="1" stop-color="#626c8a"/></radialGradient>
<radialGradient id="face" cx="0.5" cy="0.32" r="0.72"><stop offset="0" stop-color="#ffffff"/><stop offset="0.6" stop-color="#f4f6fb"/><stop offset="1" stop-color="#dce2ee"/></radialGradient>
<radialGradient id="belly" cx="0.5" cy="0.45" r="0.55"><stop offset="0" stop-color="#e3e8f1" stop-opacity="0.95"/><stop offset="1" stop-color="#c3cad9" stop-opacity="0"/></radialGradient>
<linearGradient id="beak" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffc062"/><stop offset="1" stop-color="#f27a2c"/></linearGradient>
<linearGradient id="foot" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffb24f"/><stop offset="1" stop-color="#e56f24"/></linearGradient>
<radialGradient id="eye" cx="0.5" cy="0.78" r="0.75"><stop offset="0" stop-color="#55639a"/><stop offset="0.55" stop-color="#262a45"/><stop offset="1" stop-color="#15172a"/></radialGradient>
<radialGradient id="glow" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="#c9f3ff" stop-opacity="0.75"/><stop offset="1" stop-color="#c9f3ff" stop-opacity="0"/></radialGradient>
<linearGradient id="lid" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#eef0f8"/><stop offset="1" stop-color="#b6bdd3"/></linearGradient>
<linearGradient id="hat" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffe36e"/><stop offset="1" stop-color="#f4b62a"/></linearGradient>
<linearGradient id="fish" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#a6e1fb"/><stop offset="1" stop-color="#4f9fdc"/></linearGradient>
<linearGradient id="straw" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffd978"/><stop offset="1" stop-color="#e0a73c"/></linearGradient>
<radialGradient id="smoke" cx="0.4" cy="0.35" r="0.7"><stop offset="0" stop-color="#e4e6ee"/><stop offset="1" stop-color="#a7abbd"/></radialGradient>
<radialGradient id="ice" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="#e8fbff" stop-opacity="0.9"/><stop offset="1" stop-color="#bdeeff" stop-opacity="0"/></radialGradient>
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


# ------------------------------------------------------------------ the chick

BODY = ('M32,21 C42.6,21 49.6,29.6 49.6,40.6 C49.6,50.3 42.4,56.2 32,56.2 '
        'C21.6,56.2 14.4,50.3 14.4,40.6 C14.4,29.6 21.4,21 32,21 Z')
MASK = ('M32,30.4 C35,27.4 41.4,27.1 43.9,31.4 C46.3,35.8 44.9,42 40.1,44.4 C36.6,46.1 27.4,46.1 23.9,44.4 '
        'C19.1,42 17.7,35.8 20.1,31.4 C22.6,27.1 29,27.4 32,30.4 Z')
FLIP = 'M-2.3,-0.8 C-3.3,2.8 -2.9,6.9 -0.8,9.7 C-0.1,10.6 1.1,10.4 1.4,9.4 C2.4,6.4 2.7,2.7 2.3,-0.8 Z'
FL_X, FR_X, FL_Y, FL_LEN = 17.9, 46.1, 38.3, 10.0
FOOT = ('M-3.9,0.6 C-4.1,-1.8 -2.2,-3 0,-3 C2.2,-3 4.1,-1.8 3.9,0.6 C3.8,1.8 3,2.1 2.3,1.5 '
        'C1.8,2.3 0.7,2.4 0,1.7 C-0.7,2.4 -1.8,2.3 -2.3,1.5 C-3,2.1 -3.8,1.8 -3.9,0.6 Z')
SPIKE = 'M-1.9,2.6 C-2.1,-0.4 -1.2,-3.2 0.7,-5.6 C0.8,-2.8 2.1,-0.6 1.9,2.6 Z'
EYE_L, EYE_R, EYE_Y = 26.3, 37.7, 36.3
BEAK_Y = 40.3

BASE = dict(dx=0.0, hop=0.0, rot=0.0, pivot=(32, 58), sx=1.0, sy=1.0, origin=(32, 58),
            eyes='open', lx=0.0, ly=0.0, turn=0.0, fdx=0.0, fdy=0.0, eyes_r=None,
            beak=0.0, brows=None, blush=0.5, puff=0.0, chew=0.0,
            fl=20.0, fr=20.0, fl_back=False, fr_back=False, flx=0.0, frx=0.0,
            footl=(0, 0, 0), footr=(0, 0, 0), feetdx=0.0, tuft=0.0, tuft_droop=0.0,
            hat=False, glow=0.0, tear=0.0, sweat=0.0, hold=None)


def P(**kw):
    d = dict(BASE)
    d.update(kw)
    return d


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


def beak_svg(x, y, op, rot):
    """op 0 = closed, 1 = wide open."""
    o = []
    h = 3.4 * op
    if op > 0.02:
        o.append('<ellipse cx="%s" cy="%s" rx="1.9" ry="%s" fill="#7a2638" stroke="%s" stroke-width="1"/>' % (
            n(x), n(y + 1.0 + h / 2), n(h / 2 + 0.6), OL))
        o.append('<ellipse cx="%s" cy="%s" rx="1.1" ry="%s" fill="#ff8a9c"/>' % (n(x), n(y + 1.3 + h * 0.75), n(max(0.3, h * 0.22))))
        ly = y + 0.9 + h
        o.append('<path d="M%s,%s Q%s,%s %s,%s Q%s,%s %s,%s Z" fill="url(#beak)" stroke="%s" stroke-width="1.05" stroke-linejoin="round"/>' % (
            n(x - 2.0), n(ly), n(x), n(ly + 2.4), n(x + 2.0), n(ly), n(x), n(ly + 0.7), n(x - 2.0), n(ly), OL))
        tip = y + 2.6 - 1.1 * min(1.0, op * 2)
    else:
        tip = y + 2.6
    o.append('<path d="M%s,%s Q%s,%s %s,%s Q%s,%s %s,%s Q%s,%s %s,%s Z" fill="url(#beak)" stroke="%s" stroke-width="1.1" stroke-linejoin="round"/>' % (
        n(x - 2.5), n(y - 0.3), n(x), n(y - 1.4), n(x + 2.5), n(y - 0.3), n(x + 1.3), n(tip - 0.2), n(x), n(tip),
        n(x - 1.3), n(tip - 0.2), n(x - 2.5), n(y - 0.3), OL))
    o.append('<ellipse cx="%s" cy="%s" rx="0.9" ry="0.45" fill="#fff" opacity="0.6"/>' % (n(x - 0.7), n(y - 0.35)))
    return '<g transform="rotate(%s %s %s)">%s</g>' % (n(rot), n(x), n(y), ''.join(o))


def face(p):
    tn = p['turn']
    fdx = tn * 4.4 + p['fdx']
    fdy = p['fdy']
    k = 1 - 0.12 * abs(tn)
    cid = uid()
    o = ['<clipPath id="%s"><path d="%s"/></clipPath><g clip-path="url(#%s)">' % (cid, BODY, cid)]
    o.append('<path d="%s" fill="url(#face)" transform="translate(%s %s) scale(%s 1) translate(-32 0)"/>' % (
        MASK, n(32 + fdx), n(fdy), n(1 - 0.1 * abs(tn))))
    if p['glow'] > 0:
        o.append('<ellipse cx="%s" cy="45" rx="13" ry="7" fill="url(#glow)" opacity="%s"/>' % (n(32 + fdx), n(p['glow'])))
    # cheeks
    puff = p['puff']
    for cx, side in ((21.9, -1), (42.1, 1)):
        x = 32 + (cx - 32) * k + fdx
        if puff > 0:
            r = 2.3 + 1.7 * puff
            x += side * 0.8 * puff
            o.append('<circle cx="%s" cy="%s" r="%s" fill="#ffb3c0" stroke="%s" stroke-width="%s"/>' % (
                n(x), n(41.2 + fdy), n(r), OL, n(0.9 * puff)))
            o.append('<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="#fff" opacity="0.7"/>' % (
                n(x - 0.6 * r * side * -1 - 0.4), n(40.0 + fdy), n(0.5 * r), n(0.3 * r)))
        elif p['blush'] > 0:
            o.append('<ellipse cx="%s" cy="%s" rx="2.4" ry="1.45" fill="%s" opacity="%s"/>' % (
                n(x), n(40.9 + fdy), PINK, n(p['blush'])))
    o.append('</g>')
    # eyes
    for ex, side in ((EYE_L, -1), (EYE_R, 1)):
        x = 32 + (ex - 32) * k + fdx
        rx = 3.1 * (1 - 0.22 * max(0.0, tn * side))
        kind = p['eyes'] if side < 0 or not p['eyes_r'] else p['eyes_r']
        o.append(eye(x, EYE_Y + fdy, kind, side, rx=rx, lx=p['lx'], ly=p['ly']))
    o.append(brows(p['brows'], 32 + (EYE_L - 32) * k + fdx + p['lx'] * 0.6, 32 + (EYE_R - 32) * k + fdx + p['lx'] * 0.6, EYE_Y - 5.2 + fdy))
    if p['tear'] > 0:
        o.append(drop(32 + (EYE_L - 32) * k + fdx - 1.6, EYE_Y + 3.2 + fdy + 2.5 * p['tear'], 0.9, '#8fd6ff', '#3d7fc1'))
    # beak
    bx = 32 + fdx + 0.9 * tn
    o.append(beak_svg(bx, BEAK_Y + fdy, p['beak'], -50 * tn))
    if p['chew'] > 0:
        for side in (-1, 1):
            o.append('<circle cx="%s" cy="42.6" r="%s" fill="#f4c6cf" stroke="%s" stroke-width="0.8"/>' % (
                n(bx + side * 3.6), n(1.3 * p['chew']), OL))
    if p['sweat'] > 0:
        o.append(drop(45.8, 29 + 1.6 * p['sweat'], 1.0, '#bfeaff', '#4a8fd0'))
    return ''.join(o)


def flipper(side, raise_, dxp=0.0):
    if side < 0:
        x, y, a, m = FL_X + dxp, FL_Y, raise_, 1
    else:
        x, y, a, m = FR_X + dxp, FL_Y, -raise_, -1
    return ('<g transform="translate(%s %s) rotate(%s) scale(%s 1)"><path d="%s" fill="url(#flip)" stroke="%s" '
            'stroke-width="1.5" stroke-linejoin="round"/><path d="M-0.9,1.4 C-1.4,3.8 -1.2,6 -0.5,7.6" fill="none" '
            'stroke="#fff" stroke-opacity="0.35" stroke-width="0.8" stroke-linecap="round"/></g>') % (
        n(x), n(y), n(a), m, FLIP, OL)


def feet(p):
    o = []
    for cx, (lift, ang, dx) in ((26.4, p['footl']), (37.6, p['footr'])):
        o.append('<g transform="translate(%s %s) rotate(%s)"><path d="%s" fill="url(#foot)" stroke="%s" stroke-width="1.4" '
                 'stroke-linejoin="round"/></g>' % (n(cx + dx + p['feetdx']), n(56.3 - lift), n(ang), FOOT, OL))
    return ''.join(o)


def spikes(x, y, rot, items):
    o = []
    for a, s in items:
        o.append('<g transform="translate(%s %s) rotate(%s) scale(%s)"><path d="%s" fill="url(#body)" stroke="%s" '
                 'stroke-width="%s" stroke-linejoin="round"/></g>' % (n(x), n(y), n(rot + a), n(s), SPIKE, OL, n(1.5 / s)))
    return ''.join(o)


def chick(p):
    """The whole chick for a pose."""
    ox, oy = p['origin']
    sq = 'translate(%s %s) scale(%s %s) translate(%s %s)' % (n(ox), n(oy), n(p['sx']), n(p['sy']), n(-ox), n(-oy))
    s = []
    # down tufts behind the body
    if not p['hat']:
        s.append(spikes(32, 23.6, p['tuft'] + p['tuft_droop'], [(0, 1.16), (-36, 0.84), (34, 0.88)]))
    s.append(spikes(16.4, 47.5, 0, [(-105, 0.5), (-135, 0.42)]))
    s.append(spikes(47.6, 47.5, 0, [(105, 0.5), (135, 0.42)]))
    if p['fl_back']:
        s.append(flipper(-1, p['fl'], p['flx']))
    if p['fr_back']:
        s.append(flipper(1, p['fr'], p['frx']))
    s.append('<path d="%s" fill="url(#body)" stroke="%s" stroke-width="%s" stroke-linejoin="round"/>' % (BODY, OL, SW))
    s.append('<ellipse cx="32" cy="50.2" rx="11" ry="5.6" fill="url(#belly)"/>')
    s.append('<ellipse cx="23.6" cy="26.6" rx="4" ry="2.2" transform="rotate(-38 23.6 26.6)" fill="#fff" opacity="0.4"/>')
    s.append(face(p))
    if p['hat']:
        s.append(hard_hat())
    if p['hold']:
        s.append(p['hold'])
    if not p['fl_back']:
        s.append(flipper(-1, p['fl'], p['flx']))
    if not p['fr_back']:
        s.append(flipper(1, p['fr'], p['frx']))
    px, py = p['pivot']
    outer = 'translate(%s %s) rotate(%s %s %s)' % (n(p['dx']), n(-p['hop']), n(p['rot']), n(px), n(py))
    return grp(feet(p) + grp(''.join(s), sq), outer)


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


def hard_hat():
    return ('<path d="M20.6,25.6 C20.6,18.6 25.6,14.6 32,14.6 C38.4,14.6 43.4,18.6 43.4,25.6 Z" fill="url(#hat)" stroke="%s" stroke-width="1.5" stroke-linejoin="round"/>'
            '<path d="M32,14.8 L32,25.4" stroke="#e39b1c" stroke-width="2.2"/>'
            '<rect x="17.6" y="24.6" width="28.8" height="2.8" rx="1.4" fill="#ffd34d" stroke="%s" stroke-width="1.4"/>'
            '<ellipse cx="26.4" cy="18.6" rx="2" ry="1.2" transform="rotate(-30 26.4 18.6)" fill="#fff" opacity="0.6"/>') % (OL, OL)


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


def fish(x, y, s=1.0, rot=0.0, bite=0):
    """Fish standing on its tail, head up. bite: 0 whole, 1 head bitten, 2 tail only."""
    body = ('<path d="M0,-6 C2.6,-5.2 3.4,-1.6 3,1.2 C2.6,3.4 1.4,4.6 0,5 C-1.4,4.6 -2.6,3.4 -3,1.2 C-3.4,-1.6 -2.6,-5.2 0,-6 Z" '
            'fill="url(#fish)" stroke="%s" stroke-width="1.2" stroke-linejoin="round"/>'
            '<path d="M-1.5,-2.4 C-0.6,-1.4 0.6,-1.4 1.5,-2.4" fill="none" stroke="%s" stroke-width="0.7" stroke-linecap="round"/>'
            '<circle cx="-1.1" cy="-4" r="0.55" fill="%s"/><circle cx="1.1" cy="-4" r="0.55" fill="%s"/>'
            '<path d="M-1.2,0.6 L1.2,1.4 M-1.2,2.4 L1,3" stroke="#d6f3ff" stroke-width="0.6" stroke-linecap="round"/>') % (OL, OL, OL, OL)
    tail = ('<path d="M0,4.4 L-3,8.6 C-1,8 1,8 3,8.6 Z" fill="#7cc4ef" stroke="%s" stroke-width="1.1" stroke-linejoin="round"/>') % OL
    o = tail
    if bite == 0:
        o += body
    elif bite == 1:
        cid = uid()
        o += ('<clipPath id="%s"><path d="M-5,-1.4 C-3.6,-3 -2.4,-0.6 -1.2,-2.2 C0,-3.6 1.2,-1 2.4,-2.6 C3.4,-3.4 4,-1.6 5,-2 L5,9 L-5,9 Z"/></clipPath>'
              '<g clip-path="url(#%s)">%s</g>') % (cid, cid, body)
    elif bite == 2:
        cid = uid()
        o += ('<clipPath id="%s"><path d="M-5,3 C-3.6,1.6 -2.2,3.6 -1,2.2 C0.2,1 1.4,3.4 2.6,2 C3.6,1.2 4.2,2.8 5,2.4 L5,9 L-5,9 Z"/></clipPath>'
              '<g clip-path="url(#%s)">%s</g>') % (cid, cid, body)
    return grp(o, 'translate(%s %s) rotate(%s) scale(%s)' % (n(x), n(y), n(rot), n(s)))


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
    return dict(sy=1 + 0.022 * amp * s, sx=1 - 0.012 * amp * s, tuft=5 * sn(t - 0.18), fl=20 + 3 * sn(t - 0.12), fr=20 + 3 * sn(t - 0.12))


@anim('idle', 12)
def a_idle(i, N):
    t = i / N
    eyes = {8: 'half', 9: 'blink', 10: 'half'}.get(i, 'open')
    return [chick(P(eyes=eyes, **breathe(t)))]


@anim('look', 12)
def a_look(i, N):
    # center, left, left hold, back, blink, right, right hold, back, center
    seq = [(0, 0, 'open', 0), (-0.55, -0.2, 'open', 0), (-1, -0.35, 'open', 0), (-1, -0.35, 'open', -3), (-0.4, -0.1, 'open', 0),
           (0, 0, 'blink', 0), (0.55, 0.2, 'open', 0), (1, 0.35, 'open', 0), (1, 0.35, 'open', 3), (0.4, 0.1, 'open', 0),
           (0, 0, 'open', 0), (0, 0, 'open', 0)]
    lx, tn, eyes, tilt = seq[i]
    return [chick(P(lx=lx, ly=-0.1 * abs(lx), turn=tn, eyes=eyes, rot=tilt, tuft=-tilt * 2 - lx * 4))]


@anim('stretch', 10)
def a_stretch(i, N):
    st = [dict(), dict(sx=1.04, sy=0.96, fl=30, fr=30),
          dict(sx=0.99, sy=1.03, fl=95, fr=95, eyes='half'),
          dict(sx=0.95, sy=1.07, fl=162, fr=162, eyes='squint', beak=0.35, tuft=-6),
          dict(sx=0.95, sy=1.075, fl=166, fr=166, eyes='squint', beak=0.45, rot=1.5, tuft=6),
          dict(sx=0.98, sy=1.03, fl=110, fr=110, eyes='happy'),
          dict(sx=1.03, sy=0.97, fl=35, fr=35, eyes='happy', tuft=-5),
          dict(sx=1.0, sy=1.01, fl=18, fr=18, eyes='happy', tuft=3),
          dict(eyes='happy'), dict()][i]
    return [chick(P(**st))]


@anim('thinking', 10)
def a_thinking(i, N):
    t = i / N
    o = []
    o.append(cloud([(51.5, 10, 5.4), (46.4, 12, 3.8), (56.6, 12, 4), (51, 14.2, 4), (55.8, 7.4, 3.6), (47.6, 7.6, 3.4)], '#fff', OL, 0.8))
    for k in range(3):
        lit = (i * 3 // N) == k
        o.append('<circle cx="%s" cy="%s" r="%s" fill="%s"/>' % (n(47.6 + 3.9 * k), n(10.8 - (0.6 if lit else 0)), n(1.45 if lit else 1.15), '#5b8def' if lit else '#aab4d0'))
    o.append('<circle cx="43.4" cy="20.6" r="1.9" fill="#fff" stroke="%s" stroke-width="1"/>' % OL)
    o.append('<circle cx="41.2" cy="24.8" r="1.2" fill="#fff" stroke="%s" stroke-width="0.9"/>' % OL)
    sway = sn(t)
    body = chick(P(fl=-74, fr=22, lx=0.75, ly=-0.85, brows='think', rot=-2.5 + 1.2 * sway, sy=1 + 0.012 * sn(t), sx=1 - 0.006 * sn(t),
                   eyes='blink' if i == 7 else 'open', tuft=4 * sn(t - 0.2), blush=0.4))
    return [body] + o


def typing_pose(i, fast=False):
    a = i % 2 == 0
    up, down = (-62, -40) if not fast else (-66, -38)
    fl, fr = (up, down) if a else (down, up)
    return fl, fr


@anim('working', 8)
def a_working(i, N):
    t = i / N
    fl, fr = typing_pose(i)
    o = [chick(P(fl=fl, fr=fr, ly=0.75, lx=0.1 * sn(t), hop=0.25 * (i % 2), glow=0.5, blush=0.45, tuft=3 * sn(t * 2)))]
    o.append(screen_glow())
    o.append(laptop())
    # tap marks over the key the flipper hits
    side = -1 if i % 2 else 1
    o.append('<path d="M%s,41.6 l-0.7,-1.5 M%s,41.2 l0,-1.7 M%s,41.6 l0.7,-1.5" stroke="#6b7bd6" stroke-width="0.8" stroke-linecap="round"/>' % (
        n(32 + side * 7.5 - 1.3), n(32 + side * 7.5), n(32 + side * 7.5 + 1.3)))
    ct = (i % 8) / 8
    o.append(code_tag(53, 33 - 10 * ct, keys(ct, [(0, 0), (0.2, 1), (0.75, 1), (1, 0)]), 0.9 + 0.1 * ct))
    return o


@anim('building', 8)
def a_building(i, N):
    t = i / N
    fl, fr = typing_pose(i, True)
    o = [chick(P(fl=fl, fr=fr, ly=0.8, hop=0.5 * (i % 2), glow=0.6, hat=True, brows='angry', sweat=(i % 4) / 3, blush=0.6))]
    o.append(screen_glow(op=1))
    o.append(laptop())
    o.append(gear(52.5, 14, 6, 8, 360 / 8 * t * 2, '#9ad0ff'))
    o.append(gear(44.2, 7.6, 4.2, 6, -360 / 6 * t * 2 * 8 / 6 * 1.43 + 15, '#ffd34d'))
    for k in range(3):
        x = 32 + (k - 1) * 7 + (2 if i % 2 else -2)
        o.append('<path d="M%s,42 l%s,-2" stroke="#6b7bd6" stroke-width="0.8" stroke-linecap="round"/>' % (n(x), n(-0.6 + 0.6 * k)))
    return o


@anim('juggling', 12)
def a_juggling(i, N):
    t = i / N
    items = [mini_screen, paper, chat_chip]
    back, front = [], []
    top_x = 0
    for k, fn in enumerate(items):
        th = 2 * math.pi * (t + k / 3)
        x = 32 + 20 * math.cos(th)
        y = 23.5 - 16 * math.sin(th)
        g = fn(x, y, 15 * math.cos(th), 1.3)
        (front if math.sin(th) > -0.35 else back).append(g)
        if y < 14:
            top_x = (x - 32) / 19
    fl = 70 + 45 * max(0.0, sn(t * 3 + 0.25))
    fr = 70 + 45 * max(0.0, sn(t * 3 + 0.75))
    body = chick(P(fl=fl, fr=fr, lx=top_x * 0.9, ly=-0.9, beak=0.25, hop=0.4 * abs(sn(t * 3)), tuft=4 * sn(t * 3)))
    return back + [body] + front


@anim('sweeping', 10)
def a_sweeping(i, N):
    t = i / N
    sw = sn(t)
    fr = 24 + 10 * sw
    hx = FR_X + 9.4 * math.sin(math.radians(fr))
    hy = FL_Y + 9.4 * math.cos(math.radians(fr))
    ang = 10 + 18 * sw
    o = [chick(P(fr=fr, fl=22, rot=1.5 * sw, lx=0.8, ly=0.8, tuft=-4 * sw, blush=0.5, hold=broom(hx, hy, ang)))]
    bx = hx - 12 * math.sin(math.radians(ang))
    for k in range(2):
        ph = (t + k * 0.5) % 1
        o.append(dust(bx - 3 - 7 * ph, 56.2 - 2.5 * ph, 0.6 + 0.5 * ph, 0.9 * (1 - ph) * (0.4 + 0.6 * max(0, -cs(t + 0.25)))))
    return o


@anim('notification', 8)
def a_notification(i, N):
    t = i / N
    o = []
    bob = abs(sn(t))
    o.append(chick(P(fr=138 + 26 * sn(t), fl=24, hop=1.2 * bob, sy=1 + 0.02 * bob, sx=1 - 0.012 * bob, eyes='wide' if i % 4 else 'open',
                     beak=0.55, lx=-0.3, ly=-0.3, brows='raised', tuft=-5 * sn(t * 2), blush=0.6)))
    o.append(bang_bubble(14.5, 12.5 - 0.8 * bob, 1.0 + 0.05 * bob, tail=1))
    return o


@anim('attention', 10)
def a_attention(i, N):
    hop = [0, 2.5, 6, 7, 5, 1.5, 0, 0, 0.8, 0][i]
    sx, sy = [(1.1, 0.88), (0.94, 1.08), (0.97, 1.04), (1, 1), (1, 1.02), (0.98, 1.03), (1.08, 0.91), (1.02, 0.98), (1, 1), (1, 1)][i]
    fl = [30, 120, 160, 165, 155, 140, 60, 140, 150, 140][i]
    o = [chick(P(hop=hop, sx=sx, sy=sy, fl=fl, fr=fl, eyes='happy', beak=0.6 if i not in (0, 6) else 0.3, blush=0.85,
                 tuft=[0, -8, -4, 4, 8, 4, -6, 2, -2, 0][i]))]
    o.append(confetti(i / N, [(10, 3, 26, 10), (18, 6, 24, 70), (46, 2.5, 28, 30), (55, 5, 26, 120), (27, 2.5, 22, 200), (38, 4, 26, 160)]))
    for k, (x, y) in enumerate(((11, 24), (53, 22), (49, 6))):
        ph = (i / N + k / 3) % 1
        o.append(star(x, y, 2.4 * (0.4 + 0.6 * math.sin(math.pi * ph)), '#ffd84a', OL, 0.6))
    return o


@anim('error', 8)
def a_error(i, N):
    t = i / N
    w = sn(t)
    o = [chick(P(eyes='dizzy', rot=4 * w, pivot=(32, 58), beak=0.25 + 0.1 * abs(w), fl=8 + 4 * w, fr=8 - 4 * w, tuft_droop=-28 + 6 * w,
                 brows='worried', sweat=1, blush=0.3, sx=1.02, sy=0.98))]
    for k in range(3):
        ph = (t + k / 3) % 1
        o.append(smoke(31 + 5 * math.sin(2 * math.pi * ph + k), 16.5 - 9 * ph, 0.8 + 0.5 * ph, keys(ph, [(0, 0), (0.15, 1), (0.6, 0.9), (0.92, 0), (1, 0)])))
    for k in range(2):
        a = 2 * math.pi * (t + k / 2)
        o.append(star(32 + 12 * math.cos(a), 21 + 3 * math.sin(a), 1.8, '#ffd84a', OL, 0.6))
    return o


@anim('sleeping', 8)
def a_sleeping(i, N):
    t = i / N
    s = sn(t)
    o = [chick(P(eyes='sleep', sy=0.955 + 0.03 * s, sx=1.035 - 0.015 * s, fl=10, fr=10, rot=-3, tuft_droop=-24, tuft=4 * sn(t - 0.2),
                 blush=0.65, beak=0.0, fdy=0.6))]
    for k in range(3):
        ph = (t + k / 3) % 1
        o.append(zee(45 + 9 * ph + 1.5 * math.sin(ph * 6), 25 - 19 * ph, 0.85 + 0.75 * ph, keys(ph, [(0, 0), (0.2, 1), (0.75, 1), (1, 0)])))
    return o


@anim('waking', 10)
def a_waking(i, N):
    st = [dict(eyes='sleep', sy=0.96, sx=1.03, fl=10, fr=10, rot=-3, tuft_droop=-24, fdy=0.6),
          dict(eyes='sleepy', sy=0.97, sx=1.02, fl=14, fr=14, rot=-2, tuft_droop=-18),
          dict(eyes='squint', sy=1.0, fl=70, fr=70, beak=0.3, tuft_droop=-8),
          dict(eyes='squint', sy=1.06, sx=0.95, fl=150, fr=150, beak=0.85, tuft=-6),
          dict(eyes='squint', sy=1.07, sx=0.95, fl=160, fr=160, beak=1.0, tuft=4),
          dict(eyes='squint', sy=1.05, sx=0.96, fl=150, fr=150, beak=0.8, tuft=6),
          dict(eyes='blink', sy=1.0, fl=60, fr=60, beak=0.1, tuft=-4),
          dict(eyes='half', sy=0.98, sx=1.01, fl=24, fr=24, tuft=2),
          dict(eyes='open', fl=20, fr=20, brows='raised'),
          dict(eyes='open')][i]
    return [chick(P(**st))]


def tap(i, side):
    # side -1: tapped on the left -> lean right
    lean = [0, 9, 13, 7, 2][i] * -side
    st = dict(rot=lean, eyes='squint' if i in (1, 2, 3) else 'open', beak=[0, 0.4, 0.5, 0.2, 0][i],
              tuft=-lean * 1.6, fl=20 + (25 if side < 0 else 0) * (i in (1, 2, 3)), fr=20 + (25 if side > 0 else 0) * (i in (1, 2, 3)),
              blush=0.8 if i in (1, 2, 3) else 0.5, sx=[1, 0.98, 0.97, 0.99, 1][i], sy=[1, 1.02, 1.03, 1.01, 1][i])
    return [chick(P(**st))]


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
    o = [chick(P(rot=7 * w, eyes='happy', beak=0.55 + 0.3 * (i % 2), blush=1.0, fl=50 + 32 * flap, fr=50 - 32 * flap,
                 hop=0.9 * (i % 2), tuft=-10 * w + 4 * flap, sx=1 + 0.025 * (i % 2), sy=1 - 0.025 * (i % 2)))]
    for side in (-1, 1):
        x = 32 + side * 21
        o.append(grp('<path d="M0,-2 l%s,-1.4 M0,0.6 l%s,0 M0,3 l%s,1.2" stroke="%s" stroke-width="1" stroke-linecap="round"/>' % (
            n(side * 2), n(side * 2.4), n(side * 2), OL), 'translate(%s 32)' % n(x), 0.9 if (i + (side > 0)) % 2 else 0.4))
    return o


@anim('annoyed', 8)
def a_annoyed(i, N):
    puff = [0, 0.5, 1, 1, 1, 1, 0.9, 0.4][i]
    foot = [0, 0, 0, 1.6, 0, 1.6, 0, 0][i]
    o = [chick(P(puff=puff, brows='angry', eyes='angry' if i else 'open', beak=0, fl=6, fr=6, footr=(foot, -8 * (foot > 0), 0),
                 sy=1 + 0.02 * puff - 0.015 * (foot > 0), sx=1 + 0.015 * puff, tuft=-6 if foot else 3, blush=0.5))]
    if 2 <= i <= 6:
        for side in (-1, 1):
            ph = ((i - 2) / 5 + (0.3 if side > 0 else 0)) % 1
            o.append(smoke(32 + side * (15 + 5 * ph), 19 - 8 * ph, 0.55 + 0.4 * ph, 1 - ph * 0.8))
    return o


@anim('drag', 8)
def a_drag(i, N):
    t = i / N
    k = sn(t * 2)
    o = [chick(P(origin=(32, 22), sy=1.05, sx=0.97, pivot=(32, 22), rot=4 * sn(t), fl=105 + 18 * k, fr=105 - 18 * k,
                 footl=(1.2 + 1.2 * max(0, k), 14 * k, -0.5), footr=(1.2 + 1.2 * max(0, -k), -14 * k, 0.5),
                 eyes='wide', beak=0.45, brows='worried', sweat=0.5 + 0.5 * abs(k), tuft=8 * sn(t - 0.2), blush=0.6))]
    return o


@anim('walk', 8)
def a_walk(i, N):
    t = i / N
    ph = 2 * math.pi * t
    lift_l = 1.8 * max(0.0, math.sin(ph))
    lift_r = 1.8 * max(0.0, -math.sin(ph))
    st = dict(turn=1.0, rot=4.5 * math.sin(ph), hop=0.7 * abs(math.sin(ph)), lx=0.5,
              fl=24 + 14 * math.sin(ph), flx=3.0, fr=26 - 14 * math.sin(ph), fr_back=True, frx=-1.5,
              footl=(lift_l, -12 * max(0, math.sin(ph)), -2.0 * math.cos(ph) + 1.5),
              footr=(lift_r, -12 * max(0, -math.sin(ph)), 2.0 * math.cos(ph) - 1.0),
              tuft=-6 - 4 * math.sin(ph - 0.6), blush=0.5)
    return [chick(P(**st))]


@anim('dance', 12)
def a_dance(i, N):
    t = i / N
    s = sn(t)
    beat = abs(sn(t * 2))
    o = [chick(P(rot=9 * s, hop=2.2 * beat, sx=1 + 0.04 * (1 - beat), sy=1 - 0.04 * (1 - beat), eyes='happy', beak=0.5 * beat,
                 fl=60 + 80 * max(0, s), fr=60 + 80 * max(0, -s), turn=0.35 * s, tuft=-10 * s, blush=0.8,
                 footl=(1.2 * max(0, s), 0, 0), footr=(1.2 * max(0, -s), 0, 0)))]
    for k in range(2):
        ph = (t + k / 2) % 1
        x = 10 + 3 * math.sin(ph * 6) if k == 0 else 53 + 3 * math.sin(ph * 6)
        o.append(note(x, 30 - 18 * ph, 1.0, keys(ph, [(0, 0), (0.2, 1), (0.8, 1), (1, 0)]), '#7d8de0' if k == 0 else '#ff8fb3'))
    return o


@anim('eat', 12)
def a_eat(i, N):
    # fish appears, goes up to the beak, two bites, gulp, happy
    fy = [52, 49.5, 47.6, 49.4, 49.4, 48.2, 49.6, 49.6, 0, 0, 0, 0][i]
    bite = [0, 0, 0, 1, 1, 1, 2, 2, 3, 3, 3, 3][i]
    beak = [0, 0.35, 0.95, 0, 0, 0.8, 0, 0, 0, 0, 0, 0][i]
    eyes = ['sparkle', 'sparkle', 'squint', 'happy', 'happy', 'squint', 'happy', 'happy', 'happy', 'happy', 'open', 'open'][i]
    chew = [0, 0, 0, 0.8, 0.5, 0, 0.9, 0.6, 0.3, 0, 0, 0][i]
    fl = [-50, -58, -62, -58, -58, -62, -58, -44, 60, 34, 22, 20][i]
    hold = fish(32, fy, 1.1, 0, bite) if bite < 3 else None
    st = dict(eyes=eyes, ly=0.7 if i < 2 else 0, beak=beak, chew=chew, fl=fl, fr=fl, blush=0.95 if i >= 3 else 0.6,
              hop=[0, 0, 0, 0, 0.6, 0, 0, 0, 1.6, 0.5, 0, 0][i], sy=[1, 1, 1.01, 0.98, 1, 1.01, 0.98, 1, 1.02, 1, 1, 1][i], hold=hold,
              tuft=[0, 0, 3, -4, 3, 3, -4, 2, -6, 3, 0, 0][i])
    o = [chick(P(**st))]
    if i in (8, 9):
        o.append(star(48, 24, 2.4, '#ffd84a'))
        o.append(star(16, 22, 1.8, '#ffd84a'))
    return o


def slide_pose(cx, eyes='happy', beak=0.4, tilt=0.0, splash=0.0, lines=0.0, fl=0.0):
    """Pip lying on its tummy, sliding to the right."""
    o = []
    cy = 44.0
    R = 'rotate(%s %s %s)' % (n(tilt), n(cx), n(cy))
    if lines > 0:
        xe = max(cx - 21, 11.5)
        o.append(speed_lines(xe, cy + 2, lines, min(9, xe - 2)))
    T = 'translate(%s %s) rotate(90) scale(0.78 1.1) translate(-32 -38.6)' % (n(cx), n(cy))
    w = []
    # feet trailing on the left, the far flipper behind
    w.append('<g transform="translate(%s %s) rotate(75)"><path d="%s" fill="url(#foot)" stroke="%s" stroke-width="1.4" stroke-linejoin="round"/></g>' % (n(cx - 19.6), n(cy + 2.4), FOOT, OL))
    w.append('<g transform="translate(%s %s) rotate(100)"><path d="%s" fill="url(#foot)" stroke="%s" stroke-width="1.4" stroke-linejoin="round"/></g>' % (n(cx - 19.0), n(cy + 7.6), FOOT, OL))
    # tuft blown back (head top is on the right)
    w.append(spikes(cx + 17.4, cy - 7.6, -62 + fl * 0.3, [(0, 1.1), (-30, 0.8), (26, 0.8)]))
    w.append('<path d="%s" fill="url(#body)" stroke="%s" stroke-width="%s" stroke-linejoin="round" transform="%s"/>' % (BODY, OL, n(SW), T))
    w.append('<ellipse cx="%s" cy="%s" rx="14" ry="4.2" fill="url(#belly)"/>' % (n(cx - 2), n(cy + 9.6)))
    w.append('<ellipse cx="%s" cy="%s" rx="5" ry="2" fill="#fff" opacity="0.35"/>' % (n(cx - 4), n(cy - 9.4)))
    hx, hy = cx + 8.2, cy - 2.6
    cid = uid()
    w.append('<clipPath id="%s"><path d="%s" transform="%s"/></clipPath>' % (cid, BODY, T))
    w.append('<g clip-path="url(#%s)"><path d="%s" fill="url(#face)" transform="translate(%s %s) scale(0.74 0.8) translate(-32 -36)"/></g>' % (
        cid, MASK, n(hx + 1.2), n(hy)))
    w.append(grp(''.join([
        eye(32 + (EYE_L - 32) * 0.88 + 4.4, EYE_Y, eyes, -1, 3.1, 3.75),
        eye(32 + (EYE_R - 32) * 0.88 + 4.4, EYE_Y, eyes, 1, 3.1 * 0.78, 3.75),
        '<ellipse cx="%s" cy="40.9" rx="2.4" ry="1.45" fill="%s" opacity="0.85"/>' % (n(32 + (21.9 - 32) * 0.88 + 4.4), PINK),
        beak_svg(32 + 4.4 + 0.9, BEAK_Y, beak, -55)]),
        'translate(%s %s) scale(0.8) translate(-32 -36)' % (n(hx), n(hy))))
    # near flipper swept back along the side
    w.append('<g transform="translate(%s %s) rotate(%s)"><path d="%s" fill="url(#flip)" stroke="%s" stroke-width="1.5" stroke-linejoin="round"/></g>' % (
        n(cx - 1), n(cy + 1.5), n(62 + fl), FLIP, OL))
    o.append(grp(''.join(w), R))
    if splash > 0:
        for k, (dx, dy, r) in enumerate(((16.4, 11, 1.2), (19, 8.4, 0.9), (20, 12.2, 0.75), (13.8, 7.6, 0.7))):
            o.append(star(min(cx + dx, 60.5), cy + dy, 1.9 * r, '#e6fbff', '#4f9ccc', 0.5))
        o.append('<ellipse cx="%s" cy="%s" rx="7" ry="2.4" fill="url(#ice)" opacity="%s"/>' % (n(min(cx + 15, 55)), n(cy + 13.4), n(splash)))
    return ''.join(o)


@anim('special', 14)
def a_special(i, N):
    o = []
    if i == 0:
        o.append(chick(P(sx=1.08, sy=0.9, fl=55, fr=55, eyes='angry', beak=0, tuft=-6)))
    elif i == 1:
        o.append(chick(P(sy=1.05, sx=0.96, hop=4, rot=30, pivot=(32, 40), fl=75, fr=75, eyes='happy', beak=0.4, tuft=-14)))
    elif i == 2:
        o.append(chick(P(hop=2.5, rot=64, pivot=(32, 40), dx=-4, fl=95, fr=95, eyes='happy', beak=0.5, tuft=-16)))
    elif 3 <= i <= 9:
        cx = [24, 27, 31, 35, 38, 40, 40.8][i - 3]
        lines = [0.5, 1, 1, 1, 0.8, 0.4, 0][i - 3]
        splash = [0.5, 1, 1, 1, 0.9, 0.6, 0.2][i - 3]
        tilt = [5, 0, -1.2, 0, -1, 0, 1.5][i - 3]
        o.append(slide_pose(cx, 'happy', 0.6 if i < 8 else 0.25, tilt, splash, lines, [0, 4, -3, 4, -3, 2, 0][i - 3]))
    elif i == 10:
        o.append(chick(P(hop=4, rot=-24, pivot=(32, 40), dx=4, fl=120, fr=120, eyes='happy', beak=0.5, tuft=10)))
    elif i == 11:
        o.append(chick(P(sx=1.08, sy=0.9, fl=150, fr=150, eyes='happy', beak=0.6, tuft=-6, blush=0.9)))
    elif i == 12:
        o.append(chick(P(sy=1.02, fl=160, fr=160, eyes='sparkle', beak=0.5, tuft=4, blush=0.9)))
        o.append(star(13, 22, 2.2, '#ffd84a'))
        o.append(star(51, 20, 2.6, '#ffd84a'))
    else:
        o.append(chick(P(fl=22, fr=22, eyes='happy', blush=0.8)))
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
    print('pip: %d animations, %d frames' % (len(ANIMS) if not only else len(only), total))


if __name__ == '__main__':
    main()

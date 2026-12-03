#!/usr/bin/env python3
"""
Nibble, an energetic hamster: draws every frame of every animation and renders it.

    python3 pets/nibble/src/make.py            (from the repo root, or from anywhere)
    python3 tools/frames_to_pack.py pets/nibble

Writes src/svg/<anim>/NN.svg (art in a 64x64 viewBox) and src/frames/<anim>/NN.png (192x192, rendered with
rsvg-convert). Python 3 standard library only. The body stays at the same place and size in every frame; only what
moves is animated, so the body box measured from the first idle frame is right for all of them.
"""
import math
import os
import random
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
SVG_DIR = os.path.join(HERE, 'svg')
PNG_DIR = os.path.join(HERE, 'frames')
PX = 192

CX, FY = 32.0, 58.8          # body centre line and the pivot for squash / tilt (bottom of the feet)
EX, EY = 6.8, 36.4           # eye offset from the centre line, eye height
HEAD_R = 16.5                # head "radius" used to turn the face
AX, AY = 9.4, 45.0           # shoulders (where the little arms hang from)
ARM_LEN = 5.4
FX = 6.2                     # feet offset from the centre line

# palette
OUT = '#46280f'
PUPIL = '#1d120a'
LID = '#eba84e'
BLUSH = '#ff8f9c'
PINK = '#f6a2ac'
WHISKER = '#9a6a42'

BODY = ('M32 24C42.8 24 49 31.8 49 42.2C49 51.8 42.2 57.4 32 57.4C21.8 57.4 15 51.8 15 42.2'
        'C15 31.8 21.2 24 32 24Z')
ARM = 'M-2.5 -0.6C-2.6 2 -2.1 3.8 -1.3 4.8Q0 5.6 1.3 4.8C2.1 3.8 2.6 2 2.5 -0.6C2 -2.6 -2 -2.6 -2.5 -0.6Z'
SIDE_BODY = ('M17.5 47C16.5 38.5 22 32 30.5 31.2C37.5 30.6 43.4 33.6 46.2 38.4C47.4 40.4 48.6 42 48.8 43.6'
             'C49 45.4 47.6 46.6 45.6 47.2C44.4 52.4 39 56.4 31.5 56.4C23.6 56.4 18.2 53.6 17.5 47Z')

DEFS = '''<defs>
<radialGradient id="gBody" cx="0.38" cy="0.28" r="0.85"><stop offset="0" stop-color="#ffd089"/><stop offset="0.5" stop-color="#f2ad55"/><stop offset="1" stop-color="#d0802c"/></radialGradient>
<linearGradient id="gWhite" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fffbf3"/><stop offset="1" stop-color="#f2e3cc"/></linearGradient>
<linearGradient id="gArm" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff7ea"/><stop offset="1" stop-color="#efdcc0"/></linearGradient>
<radialGradient id="gEarIn" cx="0.5" cy="0.6" r="0.6"><stop offset="0" stop-color="#ffc3c8"/><stop offset="1" stop-color="#f08f9b"/></radialGradient>
<linearGradient id="gPink" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffc0c6"/><stop offset="1" stop-color="#ee8c98"/></linearGradient>
<linearGradient id="gLid" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7a8db0"/><stop offset="1" stop-color="#4d5b78"/></linearGradient>
<linearGradient id="gDeck" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#d3dae6"/><stop offset="1" stop-color="#9aa6ba"/></linearGradient>
<linearGradient id="gHat" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffe066"/><stop offset="1" stop-color="#f3a92b"/></linearGradient>
<linearGradient id="gMetal" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#d9dee6"/><stop offset="1" stop-color="#8b95a5"/></linearGradient>
<linearGradient id="gStraw" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f7d56e"/><stop offset="1" stop-color="#d9a33a"/></linearGradient>
<radialGradient id="gSmoke" cx="0.4" cy="0.35" r="0.7"><stop offset="0" stop-color="#b9bcc4"/><stop offset="1" stop-color="#7c818c"/></radialGradient>
<radialGradient id="gGlow" cx="0.5" cy="0.9" r="0.75"><stop offset="0" stop-color="#9ff0ff" stop-opacity="0.5"/><stop offset="1" stop-color="#9ff0ff" stop-opacity="0"/></radialGradient>
<linearGradient id="gSeed" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#2c2b31"/><stop offset="0.5" stop-color="#4a4952"/><stop offset="1" stop-color="#2c2b31"/></linearGradient>
<clipPath id="cBody"><path d="%s"/></clipPath>
<clipPath id="cSide"><path d="%s"/></clipPath>
<clipPath id="ceL"><ellipse cx="%s" cy="%s" rx="2.6" ry="2.9"/></clipPath>
<clipPath id="ceR"><ellipse cx="%s" cy="%s" rx="2.6" ry="2.9"/></clipPath>
</defs>''' % (BODY, SIDE_BODY, CX - EX, EY, CX + EX, EY)


# ---------------------------------------------------------------- helpers

def n(v):
    s = ('%.2f' % v).rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s


def osc(t):
    return math.sin(2 * math.pi * t)


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def breath(t):
    return 0.5 - 0.5 * math.cos(2 * math.pi * t)


def turn_pt(ox, r, turn):
    """A face feature at ox from the centre line on a head of radius r, turned by `turn`: (x, x-scale, visible)."""
    phi = math.asin(clamp(ox / r, -1, 1))
    a = phi + math.radians(turn)
    c = math.cos(a) / max(math.cos(phi), 0.25)
    return CX + r * math.sin(a), c, math.cos(a) > 0.04


def tgroup(bx, ox, r, turn, inner):
    x, c, vis = turn_pt(ox, r, turn)
    if not vis:
        return ''
    if abs(x - bx) < 0.005 and abs(c - 1) < 0.005:
        return inner
    return '<g transform="translate(%s 0) scale(%s 1) translate(%s 0)">%s</g>' % (n(x), n(c), n(-bx), inner)


def outlined(shapes, fill, width=1.5, stroke=OUT):
    """Shapes merged with one outline: outline pass, then fill pass."""
    a = ''.join('<%s fill="%s" stroke="%s" stroke-width="%s" stroke-linejoin="round"/>' % (s, stroke, stroke, n(width)) for s in shapes)
    b = ''.join('<%s fill="%s"/>' % (s, fill) for s in shapes)
    return a + b


def lerp(a, b, t):
    return a + (b - a) * t


class Pose:
    def __init__(self, **kw):
        self.dx = 0.0          # body offset
        self.dy = 0.0
        self.sx = 1.0          # squash / stretch around the feet
        self.sy = 1.0
        self.rot = 0.0         # tilt around the feet (degrees, + = clockwise)
        self.turn = 0.0        # head turn (degrees, + = to the viewer's right)
        self.fdy = 0.0         # face moved down (nod)
        self.look = (0.0, 0.0)
        self.eyes = 'open'     # open wide half angry sad blink closed happy squint dizzy (or a (left, right) pair)
        self.spin = 0.0        # dizzy spiral angle
        self.brows = None      # None angry sad up
        self.mouth = 'closed'  # closed open small yawn chew smile flat nibble
        self.nose = 0.0        # nose twitch (up)
        self.blush = 0.55
        self.puff = 0.0        # cheeks stuffed / puffed (0..1)
        self.al = -42.0        # arm angles: 0 = hanging down, + = outward / up (180 = straight up), - = across the belly
        self.ar = -42.0
        self.al_len = 1.0
        self.ar_len = 1.0
        self.ay = AY           # shoulder height
        self.hold_r = ''       # drawn upright at the right paw
        self.tool_r = ''       # drawn in the right arm's own frame (turns with it)
        self.feet = (0.0, 0.0)  # foot drop (+ = down)
        self.feet_dx = (0.0, 0.0)
        self.ears = (0.0, 0.0)  # ear tilt (twitch)
        self.whisk = 0.0       # whisker twitch
        self.hat = ''
        self.mid = ''          # inside the body group, between the body and the arms
        self.front_in = ''     # inside the body group, in front of everything
        self.clip_in = ''      # inside the body group, clipped to the body
        self.__dict__.update(kw)


# ---------------------------------------------------------------- the hamster

def eye(side, p):
    cx, cy = CX + side * EX, EY
    kind = p.eyes[0 if side < 0 else 1] if isinstance(p.eyes, tuple) else p.eyes
    clip = 'ceL' if side < 0 else 'ceR'
    s = []
    lx, ly = p.look
    lx = clamp(lx + p.turn / 40.0, -1, 1) * 0.55
    ly = clamp(ly, -1, 1) * 0.5
    if kind in ('open', 'wide', 'half', 'angry', 'sad'):
        rx, ry = (2.75, 3.05) if kind == 'wide' else (2.55, 2.85)
        s.append('<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="%s"/>' % (n(cx + lx * 0.3), n(cy + ly * 0.3), n(rx), n(ry), PUPIL))
        s.append('<path d="M%s %s Q%s %s %s %s" stroke="#6b4a3a" stroke-width="0.7" fill="none" stroke-linecap="round" opacity="0.9"/>' % (
            n(cx - 1.4 + lx * 0.3), n(cy + 1.9), n(cx + lx * 0.3), n(cy + 2.6), n(cx + 1.4 + lx * 0.3), n(cy + 1.9)))
        s.append('<circle cx="%s" cy="%s" r="%s" fill="#fff"/>' % (n(cx + lx - 0.75), n(cy + ly - 1.0), '1.25' if kind == 'wide' else '1.1'))
        s.append('<circle cx="%s" cy="%s" r="0.5" fill="#fff" opacity="0.95"/>' % (n(cx + lx + 0.95), n(cy + ly + 0.95)))
        if kind == 'sad':
            s.append('<path d="M%s %s q1.3 0.7 2.6 0" stroke="#fff" stroke-width="0.5" fill="none" opacity="0.9"/>' % (n(cx - 1.3), n(cy + 1.7)))
        lid = {'half': (0.2, 0.2), 'angry': (-1.9, 0.1), 'sad': (0.1, -1.9)}.get(kind)
        if lid:
            yo, yi = cy + lid[0], cy + lid[1]
            xo, xi = cx - side * 3.4, cx + side * 3.4
            s.append('<g clip-path="url(#%s)"><path d="M%s %s L%s %s L%s %s L%s %s Z" fill="%s"/></g>' % (
                clip, n(xo), n(yo), n(xi), n(yi), n(xi), n(cy - 5), n(xo), n(cy - 5), LID))
            s.append('<path d="M%s %s L%s %s" stroke="%s" stroke-width="1.1" stroke-linecap="round"/>' % (
                n(cx - side * 2.8), n(lerp(yo, yi, 0.08)), n(cx + side * 2.7), n(lerp(yo, yi, 0.92)), OUT))
    elif kind in ('blink', 'closed'):
        d = 1.3 if kind == 'blink' else 1.8
        s.append('<path d="M%s %s Q%s %s %s %s" stroke="%s" stroke-width="1.15" fill="none" stroke-linecap="round"/>' % (
            n(cx - 2.6), n(cy), n(cx), n(cy + d), n(cx + 2.6), n(cy), OUT))
    elif kind == 'happy':
        s.append('<path d="M%s %s Q%s %s %s %s" stroke="%s" stroke-width="1.2" fill="none" stroke-linecap="round"/>' % (
            n(cx - 2.5), n(cy + 1), n(cx), n(cy - 2.2), n(cx + 2.5), n(cy + 1), OUT))
    elif kind == 'squint':
        k = -side
        s.append('<path d="M%s %s L%s %s L%s %s" stroke="%s" stroke-width="1.2" fill="none" stroke-linecap="round" stroke-linejoin="round"/>' % (
            n(cx - k * 2), n(cy - 2), n(cx + k * 1.8), n(cy), n(cx - k * 2), n(cy + 2), OUT))
    elif kind == 'dizzy':
        pts = []
        for i in range(24):
            a = i * 0.58 + math.radians(p.spin) * side
            r = 0.2 + i * 0.12
            pts.append('%s %s' % (n(cx + r * math.cos(a)), n(cy + r * math.sin(a))))
        s.append('<path d="M%s" stroke="%s" stroke-width="0.8" fill="none" stroke-linecap="round"/>' % (' L'.join(pts), OUT))
    if p.brows:
        if p.brows == 'angry':
            d = 'M%s %s L%s %s' % (n(cx - side * 3.0), n(cy - 5.4), n(cx + side * 2.3), n(cy - 3.9))
        elif p.brows == 'sad':
            d = 'M%s %s L%s %s' % (n(cx - side * 2.8), n(cy - 4.0), n(cx + side * 2.3), n(cy - 5.4))
        else:
            d = 'M%s %s Q%s %s %s %s' % (n(cx - 2.4), n(cy - 4.6), n(cx), n(cy - 6), n(cx + 2.4), n(cy - 4.6))
        s.append('<path d="%s" stroke="%s" stroke-width="1.2" fill="none" stroke-linecap="round"/>' % (d, OUT))
    return ''.join(s)


def mouth(p):
    k = p.mouth
    s = ['<path d="M32 42.1V42.9" stroke="%s" stroke-width="0.75" stroke-linecap="round"/>' % OUT]
    teeth = '<rect x="31.1" y="%s" width="1.8" height="1.35" rx="0.3" fill="#fff" stroke="%s" stroke-width="0.4"/><path d="M32 %s v1.2" stroke="%s" stroke-width="0.3"/>'
    if k in ('open', 'yawn', 'small', 'smile', 'nibble'):
        rx, ry = {'open': (1.6, 1.4), 'yawn': (2.1, 2.2), 'small': (1.1, 0.9), 'smile': (2, 1.3), 'nibble': (1.4, 1.05)}[k]
        top = 43
        if k == 'smile':
            s.append('<path d="M%s %s Q32 %s %s %s Z" fill="#6e2a20" stroke="%s" stroke-width="0.8" stroke-linejoin="round"/>' % (
                n(32 - rx), n(top), n(top + ry * 2), n(32 + rx), n(top), OUT))
            s.append('<ellipse cx="32" cy="%s" rx="0.9" ry="0.4" fill="#ff8a8a"/>' % n(top + ry * 1.25))
        else:
            s.append('<ellipse cx="32" cy="%s" rx="%s" ry="%s" fill="#6e2a20" stroke="%s" stroke-width="0.8"/>' % (n(top + ry * 0.8), n(rx), n(ry), OUT))
            s.append('<ellipse cx="32" cy="%s" rx="%s" ry="%s" fill="#ff8a8a"/>' % (n(top + ry * 1.25), n(rx * 0.55), n(ry * 0.32)))
        if k in ('nibble', 'open', 'smile'):
            s.append(teeth % (n(top - 0.05), OUT, n(top), OUT))
    elif k == 'chew':
        s.append('<path d="M30.7 42.8Q31.5 43.8 32.2 43Q33 43.8 33.7 42.8" stroke="%s" stroke-width="0.8" fill="none" stroke-linecap="round" stroke-linejoin="round"/>' % OUT)
    elif k == 'flat':
        s.append('<path d="M30.6 43.4Q32 42.9 33.4 43.4" stroke="%s" stroke-width="0.85" fill="none" stroke-linecap="round"/>' % OUT)
    else:
        s.append('<path d="M30.4 42.5Q31.2 43.7 32 42.8Q32.8 43.7 33.6 42.5" stroke="%s" stroke-width="0.8" fill="none" stroke-linecap="round" stroke-linejoin="round"/>' % OUT)
    return ''.join(s)


def face(p):
    t = p.turn
    s = []
    pf = p.puff
    if pf > 0.01:
        for side in (-1, 1):
            cx = 32 + side * (9.8 + 2.0 * pf)
            s.append(tgroup(cx, side * (9.8 + 2.0 * pf), HEAD_R + 1, t,
                            '<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="url(#gWhite)" stroke="%s" stroke-width="1.3"/>' % (
                                n(cx), n(43.4 + 0.4 * pf), n(6.4 + 2.1 * pf), n(5.3 + 1.6 * pf), OUT)))
        mz = '<ellipse cx="32" cy="42.6" rx="6.6" ry="4.4" fill="#fffaf1"/>'
        s.append(tgroup(32, 0, HEAD_R + 1, t, mz))
    for side in (-1, 1):
        bx = CX + side * 11
        s.append(tgroup(bx, side * 11, HEAD_R + 0.5, t, '<ellipse cx="%s" cy="40.6" rx="2.3" ry="1.25" fill="%s" opacity="%s"/>' % (
            n(bx), BLUSH, n(min(1, p.blush + 0.3 * pf)))))
    for side in (-1, 1):
        s.append(tgroup(CX + side * EX, side * EX, HEAD_R, t, eye(side, p)))
    # nose, mouth, whiskers
    nose = ('<path d="M30.8 %s Q32 %s 33.2 %s Q32.8 %s 32 %s Q31.2 %s 30.8 %s Z" fill="url(#gPink)" stroke="%s" stroke-width="0.6" stroke-linejoin="round"/>'
            '<ellipse cx="31.6" cy="%s" rx="0.45" ry="0.25" fill="#fff" opacity="0.8"/>') % (
        n(40.6 - p.nose), n(40.1 - p.nose), n(40.6 - p.nose), n(41.8 - p.nose), n(42.1 - p.nose), n(41.8 - p.nose), n(40.6 - p.nose), OUT, n(40.55 - p.nose))
    wk = []
    for side in (-1, 1):
        for k, (ex, ey) in enumerate(((13.6, -1.8), (14.2, 0.4), (13.4, 2.6))):
            x0 = 32 + side * 5
            y0 = 42.2 + (k - 1) * 0.6
            wk.append('M%s %s Q%s %s %s %s' % (n(x0), n(y0), n(32 + side * (ex - 3)), n(42.2 + ey * 0.5 - p.whisk * side * 0.2),
                                                n(32 + side * ex), n(42.2 + ey - p.whisk)))
    feat = nose + mouth(p) + '<path d="%s" stroke="%s" stroke-width="0.45" fill="none" stroke-linecap="round" opacity="0.75"/>' % (' '.join(wk), WHISKER)
    s.append(tgroup(32, 0, HEAD_R + 1.5, t, feat))
    return '<g transform="translate(0 %s)">%s</g>' % (n(p.fdy), ''.join(s))


def ears(p):
    s = []
    for i, side in enumerate((-1, 1)):
        x, c, vis = turn_pt(side * 11, HEAD_R - 2, p.turn * 0.6)
        s.append('<g transform="translate(%s 28.4) rotate(%s) scale(%s 1)">'
                 '<ellipse cx="0" cy="-1.6" rx="3.9" ry="3.8" fill="url(#gBody)" stroke="%s" stroke-width="1.35"/>'
                 '<ellipse cx="%s" cy="-1.9" rx="2.25" ry="2.15" fill="url(#gEarIn)"/></g>' % (
                     n(x), n(side * 14 + p.ears[i]), n(max(c, 0.5)), OUT, n(side * 0.3)))
    return ''.join(s)


def feet(p):
    s = []
    for i, side in enumerate((-1, 1)):
        x = CX + side * FX + p.feet_dx[i]
        y = 57.2 + p.feet[i]
        s.append('<ellipse cx="%s" cy="%s" rx="2.7" ry="1.6" fill="url(#gPink)" stroke="%s" stroke-width="1.2"/>' % (n(x), n(y), OUT))
        s.append('<path d="M%s %s v0.8M%s %s v0.8" stroke="#c76a78" stroke-width="0.5" stroke-linecap="round"/>' % (
            n(x - 0.8), n(y + 0.2), n(x + 0.8), n(y + 0.2)))
    return ''.join(s)


def paw_hand():
    return ('<ellipse cx="0" cy="5.3" rx="2.05" ry="1.6" fill="url(#gPink)" stroke="%s" stroke-width="0.85"/>'
            '<path d="M-1 6.3v0.6M0 6.6v0.6M1 6.3v0.6" stroke="#c76a78" stroke-width="0.5" stroke-linecap="round"/>'
            '<ellipse cx="-0.6" cy="4.8" rx="0.6" ry="0.35" fill="#fff" opacity="0.7"/>') % OUT


def arm(side, a, length=1.0, hold='', tool='', ay=AY):
    sx = CX + side * AX
    tip = (0, ARM_LEN * length)
    s = ['<g transform="translate(%s %s) scale(%s 1) rotate(%s)">' % (n(sx), n(ay), side, n(-a))]
    s.append(tool)
    s.append('<g transform="scale(1 %s)"><path d="%s" fill="url(#gArm)" stroke="%s" stroke-width="1.05" stroke-linejoin="round"/></g>' % (n(length), ARM, OUT))
    s.append('<g transform="translate(0 %s)">%s</g>' % (n(ARM_LEN * (length - 1)), paw_hand()))
    if hold:
        s.append('<g transform="translate(%s %s) rotate(%s) scale(%s 1)">%s</g>' % (n(tip[0]), n(tip[1]), n(a), side, hold))
    s.append('</g>')
    return ''.join(s)


def aim(side, tx, ty, ay=AY):
    """(angle, length) that puts the paw on (tx, ty)."""
    vx, vy = (tx - (CX + side * AX)) * side, ty - ay
    return math.degrees(math.atan2(vx, vy)), clamp(math.hypot(vx, vy) / ARM_LEN, 0.75, 1.45)


def hamster(p):
    s = [ears(p), feet(p)]
    s.append('<path d="%s" fill="url(#gBody)"/>' % BODY)
    s.append('<g clip-path="url(#cBody)">')
    s.append('<ellipse cx="32" cy="28.4" rx="7.4" ry="3.6" fill="#c9782a" opacity="0.28"/>')
    s.append('<ellipse cx="32" cy="52.2" rx="12.8" ry="8.4" fill="url(#gWhite)"/>')
    if p.puff <= 0.01:
        for side in (-1, 1):
            s.append(tgroup(32 + side * 9.8, side * 9.8, HEAD_R + 1, p.turn,
                            '<ellipse cx="%s" cy="43.6" rx="6.4" ry="5.2" fill="url(#gWhite)"/>' % n(32 + side * 9.8)))
        s.append(tgroup(32, 0, HEAD_R + 1, p.turn, '<ellipse cx="32" cy="42.6" rx="6.4" ry="4.6" fill="url(#gWhite)"/>'))
    s.append('<ellipse cx="24.4" cy="29" rx="4.2" ry="2" transform="rotate(-28 24.4 29)" fill="#fff" opacity="0.32"/>')
    s.append(p.clip_in)
    s.append('</g>')
    s.append('<path d="%s" fill="none" stroke="%s" stroke-width="1.6" stroke-linejoin="round"/>' % (BODY, OUT))
    s.append(face(p))
    s.append(p.mid)
    s.append(arm(-1, p.al, p.al_len, '', ay=p.ay))
    s.append(arm(1, p.ar, p.ar_len, p.hold_r, p.tool_r, ay=p.ay))
    s.append(p.hat)
    s.append(p.front_in)
    tr = 'translate(%s %s) rotate(%s) scale(%s %s) translate(%s %s)' % (
        n(CX + p.dx), n(FY + p.dy), n(p.rot), n(p.sx), n(p.sy), n(-CX), n(-FY))
    return '<g transform="%s">%s</g>' % (tr, ''.join(s))


def scene(p, back='', front=''):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">' + DEFS +
            back + hamster(p) + front + '</svg>')


def side_foot(x, y, near):
    return '<ellipse cx="%s" cy="%s" rx="2.3" ry="1.35" fill="%s" stroke="%s" stroke-width="1.1"/>' % (
        n(x), n(y), 'url(#gPink)' if near else '#dd8a95', OUT)


def hamster_side(t, speed=1.0, eyes='open', mouth_open=False):
    """Side view (facing right), scurrying: legs cycle, the body bobs, ears and whiskers trail."""
    c, s_ = math.cos(2 * math.pi * t), math.sin(2 * math.pi * t)
    bob = -1.0 * abs(s_) * speed
    out = []
    # far feet (behind)
    out.append(side_foot(25 - 2.6 * c * speed, 57.3 - 1.2 * max(0.0, s_) * speed, False))
    out.append(side_foot(40 + 2.6 * c * speed, 57.3 - 1.2 * max(0.0, -s_) * speed, False))
    out.append('<path d="M18.4 48.6q-2.2 0.2 -2.6 -1.2" stroke="%s" stroke-width="2.2" fill="none" stroke-linecap="round"/>'
               '<path d="M18.4 48.6q-2.2 0.2 -2.6 -1.2" stroke="#f6a2ac" stroke-width="1" fill="none" stroke-linecap="round"/>' % OUT)
    b = ['<path d="%s" fill="url(#gBody)"/>' % SIDE_BODY,
         '<g clip-path="url(#cSide)">',
         '<ellipse cx="30.5" cy="55.4" rx="11.6" ry="4.6" fill="url(#gWhite)"/>',
         '<ellipse cx="43.6" cy="47.6" rx="6.2" ry="5" fill="url(#gWhite)"/>',
         '<ellipse cx="25" cy="35.4" rx="5" ry="1.8" transform="rotate(-18 25 35.4)" fill="#fff" opacity="0.3"/>',
         '<ellipse cx="29" cy="33.4" rx="6" ry="2.4" fill="#c9782a" opacity="0.25"/>',
         '<ellipse cx="42.4" cy="44.6" rx="2.1" ry="1.2" fill="%s" opacity="0.6"/>' % BLUSH,
         '</g>',
         '<path d="%s" fill="none" stroke="%s" stroke-width="1.6" stroke-linejoin="round"/>' % (SIDE_BODY, OUT)]
    ear_r = -22 - 8 * speed + 5 * math.sin(2 * math.pi * (t - 0.2))
    b.append('<g transform="translate(37.2 33.4) rotate(%s)"><ellipse cx="0" cy="-2" rx="3.4" ry="3.5" fill="url(#gBody)" stroke="%s" stroke-width="1.3"/>'
             '<ellipse cx="0.2" cy="-2.2" rx="1.9" ry="2" fill="url(#gEarIn)"/></g>' % (n(ear_r), OUT))
    ex, ey = 40.4, 39.4
    if eyes == 'happy':
        b.append('<path d="M%s %s Q%s %s %s %s" stroke="%s" stroke-width="1.2" fill="none" stroke-linecap="round"/>' % (
            n(ex - 2.1), n(ey + 0.9), n(ex), n(ey - 2), n(ex + 2.1), n(ey + 0.9), OUT))
    else:
        b.append('<ellipse cx="%s" cy="%s" rx="2.2" ry="2.55" fill="%s"/>' % (n(ex), n(ey), PUPIL))
        b.append('<circle cx="%s" cy="%s" r="0.95" fill="#fff"/><circle cx="%s" cy="%s" r="0.42" fill="#fff"/>' % (
            n(ex - 0.6), n(ey - 0.9), n(ex + 0.8), n(ey + 0.9)))
    b.append('<ellipse cx="48.4" cy="43.2" rx="1.15" ry="0.9" fill="url(#gPink)" stroke="%s" stroke-width="0.6"/>' % OUT)
    if mouth_open:
        b.append('<path d="M46.2 46Q47.4 47.6 48.4 46.2Z" fill="#6e2a20" stroke="%s" stroke-width="0.6"/>' % OUT)
    else:
        b.append('<path d="M46.4 46.1q1 0.7 1.9 -0.1" stroke="%s" stroke-width="0.7" fill="none" stroke-linecap="round"/>' % OUT)
    w = 0.4 * s_
    b.append('<path d="M46.6 44.2L53.4 %s M46.8 45L53.8 %s M46.6 45.8L53 %s" stroke="%s" stroke-width="0.45" stroke-linecap="round" opacity="0.75"/>' % (
        n(42.4 + w), n(44.8 + w), n(47.2 + w), WHISKER))
    out.append(''.join(b))
    # near feet and the front paw
    out.append(side_foot(22 + 2.6 * c * speed, 57.3 - 1.2 * max(0.0, -s_) * speed, True))
    out.append(side_foot(37 - 2.6 * c * speed, 57.3 - 1.2 * max(0.0, s_) * speed, True))
    out.append('<ellipse cx="%s" cy="%s" rx="1.5" ry="1.15" fill="url(#gPink)" stroke="%s" stroke-width="0.8"/>' % (
        n(44.4 + 1.2 * c * speed), n(52.6 - 0.6 * s_ * speed), OUT))
    return '<g transform="translate(32 57.6) scale(1.12) translate(-32 %s)">%s</g>' % (n(-57.6 + bob), ''.join(out))


# ---------------------------------------------------------------- props

def sparkle(x, y, r, op=1.0, col='#ffe066'):
    d = 'M0 %s Q%s %s %s 0 Q%s %s 0 %s Q%s %s %s 0 Q%s %s 0 %s Z' % (
        n(-r), n(r * .22), n(-r * .22), n(r), n(r * .22), n(r * .22), n(r), n(-r * .22), n(r * .22), n(-r), n(-r * .22), n(-r * .22), n(-r))
    return '<g transform="translate(%s %s)" opacity="%s"><path d="%s" fill="%s" stroke="%s" stroke-width="0.7" stroke-linejoin="round"/></g>' % (
        n(x), n(y), n(op), d, col, OUT)


def drop(x, y, s=1.0, op=1.0):
    return ('<g transform="translate(%s %s) scale(%s)" opacity="%s"><path d="M0 -2.3C1.3 -0.4 1.7 0.6 1.7 1.1C1.7 2.1 0.9 2.7 0 2.7'
            'C-0.9 2.7 -1.7 2.1 -1.7 1.1C-1.7 0.6 -1.3 -0.4 0 -2.3Z" fill="#9ad8ff" stroke="%s" stroke-width="0.8"/>'
            '<ellipse cx="-0.6" cy="1" rx="0.4" ry="0.65" fill="#fff"/></g>') % (n(x), n(y), n(s), n(op), OUT)


def zee(x, y, s, op):
    d = 'M-1.6 -1.6H1.6L-1.6 1.6H1.6'
    return ('<g transform="translate(%s %s) scale(%s)" opacity="%s"><path d="%s" stroke="%s" stroke-width="2.3" fill="none" stroke-linejoin="round" stroke-linecap="round"/>'
            '<path d="%s" stroke="#c9d4ff" stroke-width="1" fill="none" stroke-linejoin="round" stroke-linecap="round"/></g>') % (
        n(x), n(y), n(s), n(op), d, OUT, d)


def puff(x, y, r, op, fill='url(#gSmoke)'):
    return '<g opacity="%s">%s</g>' % (n(op), outlined([
        'circle cx="%s" cy="%s" r="%s"' % (n(x - r * .55), n(y + r * .15), n(r * .7)),
        'circle cx="%s" cy="%s" r="%s"' % (n(x + r * .5), n(y + r * .2), n(r * .65)),
        'circle cx="%s" cy="%s" r="%s"' % (n(x), n(y - r * .3), n(r * .8))], fill, 0.9))


def note(x, y, s, op, col):
    return ('<g transform="translate(%s %s) scale(%s)" opacity="%s"><path d="M1.2 1.6V-3.6Q2.8 -2.8 3.4 -1.4" stroke="%s" stroke-width="1.9" fill="none" stroke-linecap="round"/>'
            '<ellipse cx="0" cy="1.8" rx="1.55" ry="1.2" fill="%s" stroke="%s" stroke-width="0.8" transform="rotate(-20 0 1.8)"/>'
            '<path d="M1.2 1.6V-3.6Q2.8 -2.8 3.4 -1.4" stroke="%s" stroke-width="0.8" fill="none" stroke-linecap="round"/></g>') % (
        n(x), n(y), n(s), n(op), OUT, col, OUT, col)


def bang_bubble(s):
    return ('<g transform="translate(11 11.5) scale(%s)">'
            '<path d="M-7.6 0A7.6 7.6 0 1 1 3.4 6.8L8.6 10.4L1.2 7.5A7.6 7.6 0 0 1 -7.6 0Z" fill="#fff" stroke="%s" stroke-width="1.3" stroke-linejoin="round"/>'
            '<rect x="-1.3" y="-5.2" width="2.6" height="6.6" rx="1.3" fill="#f2553c"/>'
            '<circle cx="0" cy="4" r="1.45" fill="#f2553c"/></g>') % (n(s), OUT)


def laptop(glow=1.0):
    return ('<path d="M20.6 56.6L43.4 56.6L42 49.8Q41.8 48.8 40.8 48.8L23.2 48.8Q22.2 48.8 22 49.8Z" fill="url(#gLid)" stroke="%s" stroke-width="1.3" stroke-linejoin="round"/>'
            '<path d="M23.4 49.5L40.6 49.5" stroke="#c9f6ff" stroke-width="0.7" stroke-linecap="round" opacity="%s"/>'
            '%s'
            '<rect x="17" y="55.8" width="30" height="2.9" rx="1.4" fill="url(#gDeck)" stroke="%s" stroke-width="1.2"/>'
            '<path d="M18.6 56.5H45.4" stroke="#fff" stroke-width="0.5" opacity="0.7"/>') % (
        OUT, n(0.5 + 0.5 * glow), sparkle(32, 52.8, 1.5, 0.9, '#e8f4ff'), OUT)


def hammer():
    return ('<rect x="-0.8" y="4.6" width="1.6" height="6.6" rx="0.7" fill="#b0703c" stroke="%s" stroke-width="0.85"/>'
            '<rect x="-4" y="9.6" width="8" height="3.8" rx="1" fill="url(#gMetal)" stroke="%s" stroke-width="1"/>'
            '<path d="M-3 10.6H3" stroke="#fff" stroke-width="0.6" stroke-linecap="round" opacity="0.8"/>') % (OUT, OUT)


def block(x, y, w, col, h=None, mark=True):
    h = h or w * 0.8
    s = ('<rect x="%s" y="%s" width="%s" height="%s" rx="1" fill="%s" stroke="%s" stroke-width="1.1"/>'
         '<path d="M%s %s h%s" stroke="#fff" stroke-width="0.6" opacity="0.6" stroke-linecap="round"/>') % (
        n(x), n(y), n(w), n(h), col, OUT, n(x + 1), n(y + 1), n(w - 2))
    if mark:
        s += '<path d="M%s %s l-1.3 1.3 1.3 1.3M%s %s l1.3 1.3 -1.3 1.3" stroke="#fff" stroke-width="0.8" fill="none" stroke-linecap="round" stroke-linejoin="round"/>' % (
            n(x + w / 2 - 0.8), n(y + h / 2 - 1.3), n(x + w / 2 + 0.8), n(y + h / 2 - 1.3))
    return s


def paper(r):
    return ('<g transform="rotate(%s)"><rect x="-2.2" y="-2.8" width="4.4" height="5.6" rx="0.5" fill="#fff" stroke="%s" stroke-width="0.8"/>'
            '<path d="M-1.2 -1.4h2.4M-1.2 0h2.4M-1.2 1.4h1.6" stroke="#8aa0c8" stroke-width="0.55" stroke-linecap="round"/></g>') % (n(r), OUT)


def screen(r):
    return ('<g transform="rotate(%s)"><rect x="-2.9" y="-2.2" width="5.8" height="4.4" rx="0.8" fill="#46557a" stroke="%s" stroke-width="0.8"/>'
            '<rect x="-2.1" y="-1.4" width="4.2" height="2.8" rx="0.4" fill="#8ff0c8"/>'
            '<path d="M-1.4 -0.4h1.6M-1.4 0.6h2.6" stroke="#2c6a55" stroke-width="0.45" stroke-linecap="round"/></g>') % (n(r), OUT)


def leaf_item(r):
    return ('<g transform="rotate(%s)"><path d="M-2.6 1.6Q-2.4 -2.4 2.6 -2Q2.2 2.4 -2.6 1.6Z" fill="#7cc46a" stroke="%s" stroke-width="0.8" stroke-linejoin="round"/>'
            '<path d="M-1.8 1Q0 -0.4 1.8 -1.4" stroke="#3f7d35" stroke-width="0.5" fill="none" stroke-linecap="round"/></g>') % (n(r), OUT)


def broom(px, py, ang):
    """A broom held at (px, py); its handle goes 14 up, its brush ends 9.8 below the grip."""
    return ('<g transform="translate(%s %s) rotate(%s)">'
            '<path d="M0 -14V3.2" stroke="%s" stroke-width="2.6" stroke-linecap="round"/><path d="M0 -14V3.2" stroke="#b77b45" stroke-width="1.3" stroke-linecap="round"/>'
            '<path d="M-1.7 2.6L1.7 2.6L5.4 9.3Q0 10.6 -5.4 9.3Z" fill="url(#gStraw)" stroke="%s" stroke-width="1" stroke-linejoin="round"/>'
            '<path d="M-1.9 3.9H1.9" stroke="#e2553f" stroke-width="1.3"/>'
            '<path d="M-1.8 5.6L-3.2 9.4M0 5.8V9.8M1.8 5.6L3.2 9.4" stroke="#b98226" stroke-width="0.55" stroke-linecap="round"/></g>') % (
        n(px), n(py), n(ang), OUT, OUT)


def vein(x, y, s):
    d = 'M-2.4 -0.8Q-0.8 -0.8 -0.8 -2.4M0.8 -2.4Q0.8 -0.8 2.4 -0.8M2.4 0.8Q0.8 0.8 0.8 2.4M-0.8 2.4Q-0.8 0.8 -2.4 0.8'
    return ('<g transform="translate(%s %s) scale(%s)"><path d="%s" stroke="#fff" stroke-width="2" fill="none" stroke-linecap="round"/>'
            '<path d="%s" stroke="#e5433a" stroke-width="1" fill="none" stroke-linecap="round"/></g>') % (n(x), n(y), n(s), d, d)


def confetti(t, seed=5, count=12):
    rnd = random.Random(seed)
    cols = ['#f2553c', '#ffd24a', '#5cc4f2', '#7fd67a', '#c58cf2', '#ff9ac0']
    s = []
    for i in range(count):
        side = -1 if i % 2 else 1
        ang = math.radians(-90 + side * rnd.uniform(28, 75))
        sp = rnd.uniform(18, 28)
        x0, y0 = 32 + side * rnd.uniform(4, 8), 20
        tt = t * 1.15 - rnd.uniform(0, 0.15)
        x = x0 + math.cos(ang) * sp * tt
        y = y0 + math.sin(ang) * sp * tt + 34 * tt * tt
        if tt <= 0 or y > 60 or not (2 < x < 62) or y < 2:
            continue
        r = rnd.uniform(0, 360) + 500 * tt
        s.append('<rect x="-1" y="-0.55" width="2" height="1.1" fill="%s" stroke="%s" stroke-width="0.35" transform="translate(%s %s) rotate(%s)" opacity="%s"/>' % (
            cols[i % len(cols)], OUT, n(x), n(y), n(r), n(clamp(1.7 - tt, 0, 1))))
    return ''.join(s)


def glow_on_face():
    return '<ellipse cx="32" cy="49" rx="15" ry="9" fill="url(#gGlow)" opacity="0.7"/>'


def thought(t):
    s = [outlined(['circle cx="46.6" cy="22.6" r="1.2"'], '#fff', 1.1),
         outlined(['circle cx="49.2" cy="18.4" r="1.8"'], '#fff', 1.1)]
    b = 1 + 0.03 * osc(t)
    s.append('<g transform="translate(54.2 9.6) scale(%s) translate(-54.2 -9.6)">' % n(b))
    s.append(outlined(['circle cx="50" cy="10.6" r="4.1"', 'circle cx="54.4" cy="7.6" r="4.7"',
                       'circle cx="58.7" cy="10.4" r="3.9"', 'circle cx="54.2" cy="12.6" r="3.9"'], '#fff', 1.2))
    for k in range(3):
        up = max(0.0, math.sin(2 * math.pi * (t - k / 5.0)))
        s.append('<circle cx="%s" cy="%s" r="1.05" fill="%s"/>' % (n(51.2 + 3 * k), n(10.4 - 1.1 * up), '#8a6a52' if up < 0.3 else '#e8962c'))
    s.append('</g>')
    return ''.join(s)


def hard_hat():
    return ('<path d="M20.6 27.4C20.6 19.6 25.8 16.2 32 16.2C38.2 16.2 43.4 19.6 43.4 27.4Z" fill="url(#gHat)" stroke="%s" stroke-width="1.3" stroke-linejoin="round"/>'
            '<path d="M30.6 16.7Q32 16.4 33.4 16.7L33.4 27.2L30.6 27.2Z" fill="#ffe98f" opacity="0.9"/>'
            '<path d="M23.6 24Q24 20 27.2 18.4" stroke="#fff" stroke-width="0.9" fill="none" stroke-linecap="round" opacity="0.7"/>'
            '<ellipse cx="32" cy="27.5" rx="13.4" ry="1.9" fill="#f6b432" stroke="%s" stroke-width="1.2"/>') % (OUT, OUT)


def seed(scale=1.0, rot=0.0):
    """A sunflower seed, tip up, centred at 0,0 (about 3.6 x 6.6)."""
    return ('<g transform="rotate(%s) scale(%s)"><path d="M0 -3.4C1.7 -2 2 0.9 1.6 2.4Q0 3.5 -1.6 2.4C-2 0.9 -1.7 -2 0 -3.4Z" fill="url(#gSeed)" stroke="%s" stroke-width="0.75" stroke-linejoin="round"/>'
            '<path d="M0 -2.8V2.8M-0.95 -1.6Q-1.2 0.6 -0.9 2.2M0.95 -1.6Q1.2 0.6 0.9 2.2" stroke="#e9e4da" stroke-width="0.42" fill="none" stroke-linecap="round"/></g>') % (
        n(rot), n(scale), OUT)


WC, WCY, WR = 32.0, 34.4, 23.2   # the wheel: centre and rim radius


def wheel_back(ang):
    s = ['<path d="M%s %s L21 59 M%s %s L43 59" stroke="%s" stroke-width="3" stroke-linecap="round"/>' % (n(WC), n(WCY), n(WC), n(WCY), OUT),
         '<path d="M%s %s L21 59 M%s %s L43 59" stroke="#9aa6ba" stroke-width="1.5" stroke-linecap="round"/>' % (n(WC), n(WCY), n(WC), n(WCY))]
    sp = []
    for k in range(8):
        a = math.radians(ang + k * 45)
        sp.append('M%s %s L%s %s' % (n(WC + 2 * math.cos(a)), n(WCY + 2 * math.sin(a)), n(WC + (WR - 1) * math.cos(a)), n(WCY + (WR - 1) * math.sin(a))))
    d = ' '.join(sp)
    s.append('<path d="%s" stroke="%s" stroke-width="1.6" stroke-linecap="round" opacity="0.6"/>' % (d, OUT))
    s.append('<path d="%s" stroke="#c4d4f6" stroke-width="0.8" stroke-linecap="round" opacity="0.9"/>' % d)
    s.append('<circle cx="%s" cy="%s" r="2.3" fill="url(#gMetal)" stroke="%s" stroke-width="1"/>' % (n(WC), n(WCY), OUT))
    return ''.join(s)


def wheel_front(ang):
    s = ['<circle cx="%s" cy="%s" r="%s" fill="none" stroke="%s" stroke-width="3.6"/>' % (n(WC), n(WCY), n(WR), OUT),
         '<circle cx="%s" cy="%s" r="%s" fill="none" stroke="#9fbcf2" stroke-width="2"/>' % (n(WC), n(WCY), n(WR))]
    ticks = []
    for k in range(24):
        a = math.radians(ang + k * 15)
        ticks.append('M%s %s L%s %s' % (n(WC + (WR - 0.9) * math.cos(a)), n(WCY + (WR - 0.9) * math.sin(a)),
                                        n(WC + (WR + 0.9) * math.cos(a)), n(WCY + (WR + 0.9) * math.sin(a))))
    s.append('<path d="%s" stroke="#5f79b8" stroke-width="0.6"/>' % ' '.join(ticks))
    s.append('<path d="M%s %s A%s %s 0 0 1 %s %s" stroke="#fff" stroke-width="0.7" fill="none" stroke-linecap="round" opacity="0.8"/>' % (
        n(WC - WR * 0.7), n(WCY - WR * 0.7), n(WR), n(WR), n(WC - WR * 0.05), n(WCY - WR)))
    return ''.join(s)


# ---------------------------------------------------------------- animations

REST = -42.0


def a_idle():
    out = []
    for i in range(16):
        t = (i % 8) / 8.0
        b = breath(t)
        nose = 0.35 if i in (3, 5) else 0.0
        ear = (-12.0, 0.0) if i == 9 else ((5.0, 0.0) if i == 10 else (0.0, 0.0))
        out.append(scene(Pose(sy=1 + 0.022 * b, sx=1 + 0.012 * b, al=REST + 3 * b, ar=REST + 3 * b, nose=nose,
                              whisk=0.5 if nose else 0.0, ears=ear, eyes='blink' if i == 13 else 'open')))
    return out


def a_look():
    turns = [0, -10, -20, -20, -20, -20, -10, 4, 16, 20, 20, 20, 10, 0]
    out = []
    prev = 0
    for i, t in enumerate(turns):
        d = t - prev
        out.append(scene(Pose(turn=t, look=(clamp(t / 20.0, -1, 1), 0), ears=(-d * 0.7, -d * 0.7),
                              nose=0.35 if i in (4, 10) else 0.0, whisk=0.5 if i in (4, 10) else 0.0)))
        prev = t
    return out


def a_stretch():
    ks = [0, 0.3, 0.65, 0.9, 1, 1, 1, 0.85, 0.55, 0.25, 0.08, 0]
    out = []
    for i, k in enumerate(ks):
        a = REST + (165 - REST) * k
        out.append(scene(Pose(sy=1 + 0.06 * k, sx=1 - 0.025 * k, al=a, ar=a,
                              eyes='happy' if k > 0.5 else 'open', mouth='yawn' if k > 0.95 else 'closed',
                              blush=0.55 + 0.3 * k, ears=(-12 * k, 12 * k))))
    return out


def a_thinking():
    out = []
    for i in range(10):
        t = i / 10.0
        a, ln = aim(1, 35.4 + 0.4 * osc(t * 2), 45.4 + 0.4 * osc(t * 2))
        out.append(scene(Pose(turn=-8, rot=-1.5, look=(-0.6, -1.0), ar=a, ar_len=ln, al=REST,
                              eyes='open', brows='up' if i % 5 < 2 else None, ears=(3 * osc(t), 0),
                              nose=0.3 if i % 5 == 3 else 0.0)),
                         )
        out[-1] = out[-1].replace('</svg>', thought(t) + '</svg>')
    return out


def a_working():
    out = []
    ay = 45.4
    for i in range(8):
        t = i / 8.0
        up_l = max(0.0, osc(t * 2))
        up_r = max(0.0, -osc(t * 2))
        al, ll = aim(-1, 26.6, 51.8 - 3 * up_l, ay=ay)
        ar, lr = aim(1, 37.4, 51.8 - 3 * up_r, ay=ay)
        taps = ''
        for side, up in ((-1, up_l), (1, up_r)):
            if up < 0.2:
                x = 32 + side * 7.2
                taps += '<path d="M%s 47l%s -1.6M%s 46.6l0 -1.9" stroke="%s" stroke-width="0.7" stroke-linecap="round" opacity="0.75"/>' % (
                    n(x + side * 1.2), n(side * 0.9), n(x - side * 0.6), OUT)
        out.append(scene(Pose(al=al, al_len=ll, ar=ar, ar_len=lr, ay=ay, look=(0, 1.0), dy=0.3 * (up_l + up_r),
                              clip_in=glow_on_face(), nose=0.3 * up_l, ears=(2 * osc(t * 2), -2 * osc(t * 2))),
                         front=laptop(0.6 + 0.4 * up_l) + taps))
    return out


def a_building():
    angles = [142, 142, 118, 86, 58, 61, 76, 100, 122, 138]
    out = []
    for i, a in enumerate(angles):
        hit = i in (4, 5)
        front = block(47.6, 52.8 if not hit else 53.3, 11.6, '#5aa9e6', h=5.8 if not hit else 5.3)
        if i == 4:
            front += sparkle(48.2, 48.6, 2) + sparkle(60.4, 49.4, 1.6) + sparkle(58.4, 44.6, 1.2)
        if i == 5:
            front += sparkle(47.8, 47.4, 1.3, 0.7) + sparkle(60.8, 48.2, 1.1, 0.6)
        out.append(scene(Pose(ar=a, ar_len=1, tool_r=hammer(), al=REST, hat=hard_hat(), brows='angry', eyes='open',
                              look=(0.9, 0.6), dy=0.5 if hit else 0, sy=0.985 if hit else 1, mouth='flat',
                              front_in=drop(18.4, 31, 0.9, 0.9)),
                         front=front))
    return out


def a_juggling():
    items = [paper, screen, lambda r: seed(1.05, r)]
    out = []
    for i in range(12):
        t = i / 12.0
        front = ''
        for k, f in enumerate(items):
            ang = 2 * math.pi * (t + k / 3.0)
            x = 32 + 17 * math.cos(ang)
            y = 12.8 - 6.4 * math.sin(ang)
            front += '<g transform="translate(%s %s) scale(1.3)">%s</g>' % (n(x), n(y), f(math.degrees(ang) * 0.6))
        lx = math.cos(2 * math.pi * t)
        out.append(scene(Pose(al=138 + 22 * osc(t), ar=138 - 22 * osc(t), look=(lx, -1.0), mouth='small',
                              dy=-0.6 * abs(osc(t)), ears=(5 * osc(t), -5 * osc(t))), front=front))
    return out


def a_sweeping():
    out = []
    for i in range(10):
        t = i / 10.0
        ang = 15 * osc(t)
        gx, gy = 17.2 + 1.2 * osc(t), 49.2
        al, ll = aim(-1, gx, gy)
        ra = math.radians(ang)
        bx = gx - math.sin(ra) * 9.8
        dust = ''
        for k in range(2):
            q = (t * 2 + k * 0.5) % 1.0
            dust += puff(bx - 1.5 - 4.5 * q, 57.4 - 2.6 * q, 1.3 + 1.1 * q, clamp(1 - q, 0, 0.85), '#efe8da')
        out.append(scene(Pose(al=al, al_len=ll, ar=REST, rot=-1.5 + 1.5 * osc(t), turn=-12, look=(-0.9, 0.9),
                              mouth='closed', mid=broom(gx, gy, ang), nose=0.3 if i % 5 == 2 else 0,
                              ears=(2 * osc(t - 0.2), 2 * osc(t - 0.2))), front=dust))
    return out


def a_notification():
    out = []
    for i in range(10):
        t = i / 10.0
        out.append(scene(Pose(ar=150 + 22 * osc(t * 2), al=REST, rot=-2, dy=-1.1 * abs(osc(t)),
                              eyes='wide', brows='up', mouth='open', look=(-0.2, -0.2), blush=0.75,
                              ears=(-6, 6)),
                         front=bang_bubble(1 + 0.07 * abs(osc(t)))))
    return out


def a_attention():
    dys = [0, -2.5, -6.5, -8, -8, -6.5, -2.5, 0, 0, 0]
    sxs = [1.08, 0.95, 0.97, 1, 1, 1, 0.98, 1.09, 1.02, 1]
    sys_ = [0.91, 1.07, 1.04, 1, 1, 1, 1.03, 0.91, 0.98, 1]
    arms = [20, 150, 165, 150, 165, 150, 140, 60, 110, 140]
    out = []
    for i in range(10):
        t = i / 10.0
        e = 12 if i in (1, 2) else (-12 if i in (7, 8) else 0)
        out.append(scene(Pose(dy=dys[i], sx=sxs[i], sy=sys_[i], al=arms[i], ar=arms[i], eyes='happy', mouth='smile',
                              blush=0.95, ears=(-e, e), feet=(1.2, 1.2) if 2 <= i <= 5 else (0, 0)),
                         front=confetti(t + 0.08)))
    return out


def a_error():
    out = []
    for i in range(10):
        t = i / 10.0
        smoke = ''
        for k in range(3):
            q = (t + k / 3.0) % 1.0
            smoke += puff(36 + 6 * q + 1.5 * math.sin(q * 6), 21 - 14 * q, 1.9 + 2.6 * q, clamp(1.2 - q, 0, 0.95))
        out.append(scene(Pose(eyes='dizzy', spin=i * 36, rot=3 * osc(t), al=18, ar=18, sy=0.98, mouth='small', blush=0.2,
                              ears=(20, -20), front_in=drop(46, 30.4, 0.9)),
                         back=smoke))
    return out


def a_sleeping():
    out = []
    for i in range(12):
        t = i / 12.0
        b = breath(t)
        zs = ''
        for k in range(3):
            q = (t + k / 3.0) % 1.0
            zs += zee(44 + 12 * q, 21 - 14 * q, 0.55 + 0.6 * q, clamp(min(q * 5, (1 - q) * 3), 0, 1))
        out.append(scene(Pose(eyes='closed', sy=0.975 + 0.03 * b, sx=1 + 0.014 * b, fdy=0.6, al=REST - 4, ar=REST - 4,
                              blush=0.5, ears=(16, -16), mouth='closed'), front=zs))
    return out


def a_waking():
    frames = [
        dict(eyes='closed', fdy=0.6, al=REST - 4, ar=REST - 4, ears=(16, -16)),
        dict(eyes='half', fdy=0.5, al=REST, ar=REST, ears=(10, -10), nose=0.35, whisk=0.5),
        dict(eyes='blink', fdy=0.3, al=20, ar=20, sy=1.02, ears=(4, -4)),
        dict(eyes='squint', mouth='yawn', al=120, ar=120, sy=1.05, sx=0.98, ears=(-10, 10)),
        dict(eyes='squint', mouth='yawn', al=160, ar=160, sy=1.065, sx=0.975, ears=(-14, 14)),
        dict(eyes='squint', mouth='yawn', al=164, ar=164, sy=1.065, sx=0.975, ears=(-14, 14)),
        dict(eyes='happy', mouth='small', al=90, ar=90, sy=1.02),
        dict(eyes='blink', al=10, ar=10, sy=0.98, sx=1.02),
        dict(eyes='half', al=REST, ar=None),
        dict(eyes='open', al=REST, ar=None, nose=0.35, whisk=0.5),
        dict(eyes='wide', al=REST, ar=REST, blush=0.75, ears=(-8, 8), dy=-0.8),
        dict(eyes='open', al=REST, ar=REST),
    ]
    out = []
    for f in frames:
        if f.get('ar', 0) is None:
            a, ln = aim(1, 38.6, 37.4)
            f['ar'], f['ar_len'] = a, ln
        out.append(scene(Pose(**f)))
    return out


def a_tap(side):
    rots = [5, 9, 8, 4, 1]
    out = []
    for i, r in enumerate(rots):
        k = -side
        out.append(scene(Pose(rot=k * r, dx=k * r * 0.12, eyes='squint' if i < 4 else 'open',
                              mouth='small' if 1 <= i <= 2 else 'closed', blush=0.85,
                              al=40 if side < 0 and i < 3 else REST, ar=40 if side > 0 and i < 3 else REST,
                              look=(k * 0.5, 0), ears=(-k * r * 1.6, -k * r * 1.6))))
    return out


def a_tickle():
    rots = [-6, 6, -7, 7, -6, 5, -3, 0]
    out = []
    for i, r in enumerate(rots):
        marks = ''
        for side in (-1, 1):
            x = 32 + side * 20
            marks += '<path d="M%s 37q%s 3 0 6M%s 34q%s 5 0 11" stroke="%s" stroke-width="0.8" fill="none" stroke-linecap="round" opacity="0.7"/>' % (
                n(x), n(side * 1.3), n(x + side * 2), n(side * 1.8), OUT)
        out.append(scene(Pose(rot=r, dy=-0.8 * (i % 2), eyes='happy', mouth='smile', blush=1,
                              al=30 + 25 * (i % 2), ar=55 - 25 * (i % 2), ears=(-r * 1.6, -r * 1.6)),
                         back=marks if i < 7 else '',
                         front=sparkle(50, 23, 1.4, 0.9) if i % 2 == 0 and i < 6 else sparkle(14, 25, 1.2, 0.9) if i < 6 else ''))
    return out


def a_annoyed():
    ks = [0.4, 0.8, 1, 1, 1, 1, 1, 1, 0.8, 0.6]
    out = []
    for i, k in enumerate(ks):
        fx = ''
        if 2 <= i <= 8:
            fx += vein(45.4, 25.6, 0.8 + 0.15 * (i % 2))
        if 3 <= i <= 7:
            q = ((i - 3) % 3) / 3.0
            fx += puff(11.6 - 3 * q, 32 - 3 * q, 1.2 + q, 0.9 - 0.4 * q, '#ffffff') + puff(52.4 + 3 * q, 32 - 3 * q, 1.2 + q, 0.9 - 0.4 * q, '#ffffff')
        al, ll = aim(-1, 35.6, 51)
        ar, lr = aim(1, 28.4, 51.4)
        out.append(scene(Pose(sx=1 + 0.02 * k, sy=1 + 0.01 * k, dx=0.25 * ((-1) ** i) if 3 <= i <= 7 else 0,
                              eyes='angry', brows='angry', mouth='flat', puff=k, blush=0.6, look=(0, 0.2),
                              al=al, al_len=ll, ar=ar, ar_len=lr, ears=(-12 * k, 12 * k),
                              feet=(-0.8, 0) if i in (3, 5, 7) else (0, -0.8) if i in (4, 6) else (0, 0)), front=fx))
    return out


def a_drag():
    out = []
    for i in range(6):
        t = i / 6.0
        out.append(scene(Pose(dy=-1.5, sy=1.035, sx=0.985, al=125 + 18 * osc(t), ar=125 - 18 * osc(t),
                              feet=(2.2 + 1.5 * osc(t), 2.2 - 1.5 * osc(t)), feet_dx=(-0.4, 0.4),
                              eyes='wide', brows='up', mouth='open', blush=0.65,
                              ears=(12 * osc(t - 0.25), -12 * osc(t - 0.25)), front_in=drop(46.4, 29, 0.85))))
    return out


def a_walk():
    out = []
    for i in range(8):
        t = i / 8.0
        out.append('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">' + DEFS +
                   hamster_side(t) + '</svg>')
    return out


def a_dance():
    out = []
    cols = ['#5cc4f2', '#ff8fb3']
    for i in range(12):
        t = i / 12.0
        s = osc(t)
        notes = ''
        for k in range(2):
            q = (t + k / 2.0) % 1.0
            side = -1 if k == 0 else 1
            notes += note(32 + side * (20 + 4 * q), 31 - 16 * q, 0.9 + 0.2 * q, clamp(min(q * 5, (1 - q) * 3), 0, 1), cols[k])
        out.append(scene(Pose(rot=8 * s, dx=1.6 * s, dy=-1.6 * abs(s), al=95 + 60 * s, ar=95 - 60 * s,
                              eyes='happy', mouth='smile' if i % 3 != 2 else 'small', blush=0.9,
                              feet=(-1.2 * max(0.0, -s), -1.2 * max(0.0, s)), ears=(-10 * osc(t - 0.15), -10 * osc(t - 0.15))),
                         front=notes))
    return out


def a_eat():
    # seed size, seed y, mouth, eyes, cheeks
    plan = [(1.0, 49, 'closed', 'wide', 0), (1.0, 46.2, 'open', 'open', 0), (1.0, 45.4, 'nibble', 'happy', 0),
            (0.8, 45.8, 'nibble', 'happy', 0), (0.55, 45.8, 'nibble', 'happy', 0.1), (0, 0, 'chew', 'happy', 0.55),
            (0, 0, 'closed', 'happy', 0.9), (0, 0, 'closed', 'open', 1), (0, 0, 'chew', 'happy', 1),
            (0, 0, 'closed', 'happy', 0.95), (0, 0, 'chew', 'happy', 0.9), (0, 0, 'closed', 'happy', 0.85)]
    out = []
    for i, (sz, y, m, e, pf) in enumerate(plan):
        if sz:
            jit = 0.35 * (1 if i % 2 else -1) if m == 'nibble' else 0
            al, ll = aim(-1, 29.4, y + 1.4)
            ar, lr = aim(1, 34.6, y + 1.4)
            food = '<g transform="translate(%s %s)">%s</g>' % (n(32 + jit), n(y), seed(1.35 * sz))
            crumbs = ''
            if m == 'nibble' and i >= 3:
                crumbs = ''.join('<circle cx="%s" cy="%s" r="0.45" fill="#e9e4da" stroke="%s" stroke-width="0.3"/>' % (
                    n(32 + dx), n(y + 4 + dy), OUT) for dx, dy in ((-3, 1.2), (2.6, 2.4), (-1.4, 3.6))[: i - 2])
        else:
            al, ll, ar, lr = REST, 1.0, REST, 1.0
            food, crumbs = '', ''
        out.append(scene(Pose(al=al, al_len=ll, ar=ar, ar_len=lr, mid=food, mouth=m, eyes=e, look=(0, 1.0) if sz else (0, 0),
                              puff=pf, blush=0.9, dy=0.3 if m == 'chew' else 0, nose=0.35 if m == 'nibble' and i % 2 else 0,
                              whisk=0.5 if m == 'nibble' and i % 2 else 0, ears=(-6, 6) if m == 'chew' else (0, 0)),
                         front=crumbs + (sparkle(51.4, 38, 1.6) if i == 6 else '')))
    return out


def a_special():
    out = []
    steps = [0, 8, 22, 44, 68, 92, 116, 140, 164, 186, 202, 210]
    for i in range(12):
        t = (i % 4) / 4.0
        ang = steps[i]
        fast = 3 <= i <= 9
        speed = 1.0 if fast else 0.5
        inner = hamster_side(t, speed=speed, eyes='happy' if i >= 10 else 'open', mouth_open=fast)
        ham = '<g transform="translate(32 56.4) scale(0.76) translate(-32 -57.6)">%s</g>' % inner
        lines = ''
        if fast:
            for k, (y, w) in enumerate(((42, 5), (47, 6.5), (52, 4.5))):
                x = 14.4 + ((i + k) % 2) * 1.2
                lines += '<path d="M%s %s h%s" stroke="#fff" stroke-width="1" stroke-linecap="round" opacity="0.85"/>' % (n(x), n(y), n(w))
        fx = ''
        if i >= 10:
            fx = sparkle(50, 12, 2 if i == 10 else 1.5) + sparkle(14, 16, 1.4)
        out.append('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">' + DEFS +
                   wheel_back(ang) + lines + ham + wheel_front(ang) + fx + '</svg>')
    return out


ANIMS = {
    'idle': a_idle, 'look': a_look, 'stretch': a_stretch, 'thinking': a_thinking, 'working': a_working,
    'building': a_building, 'juggling': a_juggling, 'sweeping': a_sweeping, 'notification': a_notification,
    'attention': a_attention, 'error': a_error, 'sleeping': a_sleeping, 'waking': a_waking,
    'tapLeft': lambda: a_tap(-1), 'tapRight': lambda: a_tap(1), 'tickle': a_tickle, 'annoyed': a_annoyed,
    'drag': a_drag, 'walk': a_walk, 'dance': a_dance, 'eat': a_eat, 'special': a_special,
}


def render(job):
    svg, png = job
    subprocess.run(['rsvg-convert', '-w', str(PX), '-h', str(PX), svg, '-o', png], check=True)


def main():
    only = sys.argv[1:]
    jobs = []
    for name, fn in ANIMS.items():
        if only and name not in only:
            continue
        sd, pd = os.path.join(SVG_DIR, name), os.path.join(PNG_DIR, name)
        shutil.rmtree(sd, ignore_errors=True)
        shutil.rmtree(pd, ignore_errors=True)
        os.makedirs(sd)
        os.makedirs(pd)
        frames = fn()
        for i, svg in enumerate(frames):
            sp, pp = os.path.join(sd, '%02d.svg' % i), os.path.join(pd, '%02d.png' % i)
            with open(sp, 'w', encoding='utf-8') as f:
                f.write(svg)
            jobs.append((sp, pp))
        print('  %-13s %2d frames' % (name, len(frames)))
    with ThreadPoolExecutor(max_workers=os.cpu_count() or 4) as ex:
        list(ex.map(render, jobs))
    print('%d frames rendered' % len(jobs))


if __name__ == '__main__':
    main()

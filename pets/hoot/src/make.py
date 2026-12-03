#!/usr/bin/env python3
"""
Hoot, a small scholarly owl: draws every frame of every animation and renders it.

    python3 pets/hoot/src/make.py            (from the repo root, or from anywhere)
    python3 tools/frames_to_pack.py pets/hoot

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

CX, FY = 32.0, 58.4          # body centre line and the pivot for squash / tilt (bottom of the feet)
EX, EY = 6.2, 36.5           # eye offset from the centre line, eye height
HEAD_R = 14.6                # head "radius" used to turn the face
WX, WY = 13.8, 38.5          # shoulders (where the wings hang from)
FX = 5.0                     # feet offset from the centre line

# palette
OUT = '#3b2417'
BODY_D = '#744526'
WING_D = '#6a3f24'
DISC = '#f6e3bf'
DISC_EDGE = '#c9955f'
PUPIL = '#26160c'
BLUSH = '#f39a8c'
CHEVRON = '#d7b27e'

BODY = ('M32 23.5C42.2 23.5 47.5 31 47.5 41.5C47.5 50.6 41.4 56 32 56C22.6 56 16.5 50.6 16.5 41.5'
        'C16.5 31 21.8 23.5 32 23.5Z')
WING = 'M-3.5 -1.2C-4.5 3.8 -3.3 9.2 0.4 13C3.2 9.8 4.4 4.4 3.5 -1.2C2.8 -3.6 -2.8 -3.6 -3.5 -1.2Z'
TUFT = 'M30.4 25C29.8 21.2 31.2 18.4 34.6 17.9C33.4 19.4 33.3 21.2 34.1 22.6C34.9 21.1 36.4 20.3 37.7 20.6C36.2 21.8 35.6 23.4 35.6 25.2Z'

DEFS = '''<defs>
<radialGradient id="gBody" cx="0.36" cy="0.28" r="0.85"><stop offset="0" stop-color="#cf9a68"/><stop offset="0.55" stop-color="#a86f40"/><stop offset="1" stop-color="#744526"/></radialGradient>
<linearGradient id="gBelly" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fdf3df"/><stop offset="1" stop-color="#ecd3a7"/></linearGradient>
<radialGradient id="gDisc" cx="0.5" cy="0.42" r="0.62"><stop offset="0" stop-color="#fff4dd"/><stop offset="1" stop-color="#efd3a3"/></radialGradient>
<radialGradient id="gLens" cx="0.4" cy="0.34" r="0.72"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#efe1c4"/></radialGradient>
<radialGradient id="gIris" cx="0.42" cy="0.36" r="0.7"><stop offset="0" stop-color="#ffd67c"/><stop offset="0.6" stop-color="#e8962c"/><stop offset="1" stop-color="#b3621b"/></radialGradient>
<linearGradient id="gWing" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#b98450"/><stop offset="1" stop-color="#78482a"/></linearGradient>
<linearGradient id="gTuft" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8f5b35"/><stop offset="1" stop-color="#a56d40"/></linearGradient>
<linearGradient id="gBeak" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffcb66"/><stop offset="1" stop-color="#e3861f"/></linearGradient>
<linearGradient id="gFeet" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffc35e"/><stop offset="1" stop-color="#df8a22"/></linearGradient>
<linearGradient id="gLid" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7a8db0"/><stop offset="1" stop-color="#4d5b78"/></linearGradient>
<linearGradient id="gDeck" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#d3dae6"/><stop offset="1" stop-color="#9aa6ba"/></linearGradient>
<linearGradient id="gHat" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffe066"/><stop offset="1" stop-color="#f3a92b"/></linearGradient>
<linearGradient id="gMetal" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#d9dee6"/><stop offset="1" stop-color="#8b95a5"/></linearGradient>
<linearGradient id="gStraw" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f7d56e"/><stop offset="1" stop-color="#d9a33a"/></linearGradient>
<radialGradient id="gBerry" cx="0.38" cy="0.32" r="0.75"><stop offset="0" stop-color="#8e9cf0"/><stop offset="0.55" stop-color="#4b5cc4"/><stop offset="1" stop-color="#2b3486"/></radialGradient>
<radialGradient id="gSmoke" cx="0.4" cy="0.35" r="0.7"><stop offset="0" stop-color="#b9bcc4"/><stop offset="1" stop-color="#7c818c"/></radialGradient>
<radialGradient id="gGlow" cx="0.5" cy="0.9" r="0.75"><stop offset="0" stop-color="#9ff0ff" stop-opacity="0.55"/><stop offset="1" stop-color="#9ff0ff" stop-opacity="0"/></radialGradient>
<clipPath id="cBody"><path d="%s"/></clipPath>
<clipPath id="ceL"><circle cx="%s" cy="%s" r="4.05"/></clipPath>
<clipPath id="ceR"><circle cx="%s" cy="%s" r="4.05"/></clipPath>
</defs>''' % (BODY, CX - EX, EY, CX + EX, EY)


# ---------------------------------------------------------------- helpers

def n(v):
    s = ('%.2f' % v).rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s


def ease(t):
    t = max(0.0, min(1.0, t))
    return 0.5 - 0.5 * math.cos(math.pi * t)


def osc(t):
    return math.sin(2 * math.pi * t)


def lerp(a, b, t):
    return a + (b - a) * t


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


class Pose:
    def __init__(self, **kw):
        self.dx = 0.0          # body offset
        self.dy = 0.0
        self.sx = 1.0          # squash / stretch around the feet
        self.sy = 1.0
        self.rot = 0.0         # tilt around the feet (degrees, + = clockwise)
        self.turn = 0.0        # head turn (degrees, + = to the viewer's right; 360 = all the way round)
        self.fdy = 0.0         # face moved down (nod)
        self.look = (0.0, 0.0)
        self.eyes = 'open'     # open wide half sleepy angry sad blink closed happy squint dizzy (or a (left, right) pair)
        self.spin = 0.0        # dizzy spiral angle
        self.brows = None      # None angry sad up
        self.beak = 'closed'   # closed open small yawn chew
        self.blush = 0.5
        self.wl = 8.0          # wing angles: 0 = hanging down, + = outward / up (180 = straight up), - = across the belly
        self.wr = 8.0
        self.wl_len = 1.0
        self.wr_len = 1.0
        self.hold_l = ''       # drawn upright at the wing tip
        self.hold_r = ''
        self.tool_r = ''       # drawn in the wing's own frame (turns with it)
        self.feet = (0.0, 0.0)  # foot drop (+ = down)
        self.feet_dx = (0.0, 0.0)
        self.tuft = 0.0
        self.body_turn = 0.0   # whole body turned (walking): belly, wings and feet shift, the far wing goes behind
        self.wy = WY           # shoulder height (lower it for reaching in front)
        self.reflect = None    # screen reflection in the glasses (scroll phase)
        self.mid = ''          # inside the body group, between the body and the wings
        self.glasses_rot = 0.0
        self.glasses_dy = 0.0
        self.hat = ''
        self.front_in = ''     # inside the body group, in front of everything
        self.clip_in = ''      # inside the body group, clipped to the body
        self.__dict__.update(kw)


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


# ---------------------------------------------------------------- the owl

def eye(side, p):
    cx, cy = CX + side * EX, EY
    kind = p.eyes[0 if side < 0 else 1] if isinstance(p.eyes, tuple) else p.eyes
    clip = 'ceL' if side < 0 else 'ceR'
    s = ['<circle cx="%s" cy="%s" r="4.15" fill="url(#gLens)"/>' % (n(cx), n(cy))]
    lx, ly = p.look
    lx = clamp(lx + p.turn / 45.0 if abs(p.turn) < 90 else lx, -1.2, 1.2)
    if kind in ('open', 'wide', 'half', 'sleepy', 'angry', 'sad'):
        ir, pr = (3.0, 1.55) if kind == 'wide' else (3.25, 2.2)
        s.append('<g clip-path="url(#%s)">' % clip)
        s.append('<circle cx="%s" cy="%s" r="%s" fill="url(#gIris)"/>' % (n(cx + lx * 0.75), n(cy + ly * 0.75), n(ir)))
        s.append('<circle cx="%s" cy="%s" r="%s" fill="%s"/>' % (n(cx + lx), n(cy + ly), n(pr), PUPIL))
        s.append('<circle cx="%s" cy="%s" r="1.05" fill="#fff"/>' % (n(cx + lx - 1.05), n(cy + ly - 1.15)))
        s.append('<circle cx="%s" cy="%s" r="0.45" fill="#fff" opacity="0.9"/>' % (n(cx + lx + 0.95), n(cy + ly + 0.95)))
        if kind == 'sad':
            s.append('<path d="M%s %s q1.6 0.9 3.2 0" stroke="#fff" stroke-width="0.55" fill="none" opacity="0.85"/>' % (n(cx - 1.6), n(cy + 2.4)))
        if p.reflect is not None:
            s.append('<rect x="%s" y="%s" width="9" height="9" fill="#a8f2ff" opacity="0.28"/>' % (n(cx - 4.5), n(cy - 4.5)))
            cols = ['#5fe39a', '#ff9ec4', '#7cc8ff', '#ffd36b']
            for k in range(5):
                y = cy + 4.6 - ((k * 1.6 + p.reflect * 8.0) % 8.0) - 0.4
                w = [3.2, 2.2, 3.8, 1.8, 2.8][k]
                s.append('<path d="M%s %s h%s" stroke="%s" stroke-width="0.62" stroke-linecap="round" opacity="0.85"/>' % (
                    n(cx - 2.6 + (k % 2) * 0.8), n(y), n(w), cols[k % 4]))
        lid = None
        if kind == 'half':
            lid = (-0.7, -0.7)
        elif kind == 'sleepy':
            lid = (0.6, 0.6)
        elif kind == 'angry':
            lid = (-2.3, -0.1)   # (outer, inner) heights of the lid edge
        elif kind == 'sad':
            lid = (-0.2, -2.4)
        if lid:
            yo, yi = cy + lid[0], cy + lid[1]
            xo, xi = cx - side * 5, cx + side * 5
            s.append('<path d="M%s %s L%s %s L%s %s L%s %s Z" fill="url(#gDisc)"/>' % (
                n(xo), n(yo), n(xi), n(yi), n(xi), n(cy - 6), n(xo), n(cy - 6)))
            s.append('<path d="M%s %s L%s %s" stroke="%s" stroke-width="1.1" stroke-linecap="round"/>' % (
                n(xo), n(yo), n(xi), n(yi), OUT))
        s.append('</g>')
    elif kind in ('blink', 'closed'):
        d = 1.4 if kind == 'blink' else 1.9
        s.append('<path d="M%s %s Q%s %s %s %s" stroke="%s" stroke-width="1.15" fill="none" stroke-linecap="round"/>' % (
            n(cx - 3.1), n(cy + 0.2), n(cx), n(cy + 0.2 + d), n(cx + 3.1), n(cy + 0.2), OUT))
        if kind == 'closed':
            s.append('<path d="M%s %s l-0.9 0.9 M%s %s l0.9 0.9" stroke="%s" stroke-width="0.7" stroke-linecap="round"/>' % (
                n(cx - 2.6), n(cy + 0.9), n(cx + 2.6), n(cy + 0.9), OUT))
    elif kind == 'happy':
        s.append('<path d="M%s %s Q%s %s %s %s" stroke="%s" stroke-width="1.2" fill="none" stroke-linecap="round"/>' % (
            n(cx - 2.9), n(cy + 1.2), n(cx), n(cy - 2.4), n(cx + 2.9), n(cy + 1.2), OUT))
    elif kind == 'squint':
        k = -side   # left eye ">", right eye "<"
        s.append('<path d="M%s %s L%s %s L%s %s" stroke="%s" stroke-width="1.2" fill="none" stroke-linecap="round" stroke-linejoin="round"/>' % (
            n(cx - k * 2.3), n(cy - 2.2), n(cx + k * 2.0), n(cy), n(cx - k * 2.3), n(cy + 2.2), OUT))
    elif kind == 'dizzy':
        pts = []
        for i in range(26):
            a = i * 0.55 + math.radians(p.spin) * side
            r = 0.25 + i * 0.13
            pts.append('%s %s' % (n(cx + r * math.cos(a)), n(cy + r * math.sin(a))))
        s.append('<path d="M%s" stroke="%s" stroke-width="0.85" fill="none" stroke-linecap="round"/>' % (' L'.join(pts), OUT))
    if p.brows:
        if p.brows == 'angry':
            d = 'M%s %s L%s %s' % (n(cx - side * 4.3), n(cy - 7.3), n(cx + side * 3.0), n(cy - 5.3))
        elif p.brows == 'sad':
            d = 'M%s %s L%s %s' % (n(cx - side * 4.0), n(cy - 5.4), n(cx + side * 3.0), n(cy - 7.2))
        else:
            d = 'M%s %s Q%s %s %s %s' % (n(cx - 3.4), n(cy - 6.6), n(cx), n(cy - 8.6), n(cx + 3.4), n(cy - 6.6))
        s.append('<path d="%s" stroke="%s" stroke-width="1.35" fill="none" stroke-linecap="round"/>' % (d, OUT))
    return ''.join(s)


def lens(side):
    cx, cy = CX + side * EX, EY
    return ('<circle cx="%s" cy="%s" r="4.95" fill="none" stroke="%s" stroke-width="1.15"/>'
            '<path d="M%s %s L%s %s" stroke="#fff" stroke-width="0.7" stroke-linecap="round" opacity="0.8"/>'
            '<path d="M%s %s L%s %s" stroke="%s" stroke-width="0.9" stroke-linecap="round"/>') % (
        n(cx), n(cy), OUT, n(cx + 1.3), n(cy - 3.0), n(cx + 3.0), n(cy - 1.3),
        n(cx - side * 4.95), n(cy - 0.4), n(cx - side * 7.6), n(cy - 1.2), OUT)


def face(p):
    t = p.turn
    s = []
    # facial disc (heart shaped): two circles with one outline
    discs = []
    for side in (-1, 1):
        bx = CX + side * EX
        x, c, vis = turn_pt(side * EX, HEAD_R, t)
        if vis:
            discs.append((bx, x, c))
    for pas in (0, 1):
        for bx, x, c in discs:
            circ = '<circle cx="%s" cy="%s" r="7"%s/>' % (
                n(bx), n(EY), ' fill="%s" stroke="%s" stroke-width="1"' % (DISC_EDGE, DISC_EDGE) if pas == 0 else ' fill="url(#gDisc)"')
            s.append('<g transform="translate(%s 0) scale(%s 1) translate(%s 0)">%s</g>' % (n(x), n(c), n(-bx), circ))
    # back of the head: three light spots come round when it turns away
    for ox, oy in ((-5.5, 33.5), (0, 31.5), (5.5, 33.5), (-3, 38.5), (3, 38.5)):
        phi = math.asin(ox / HEAD_R) + math.pi
        a = phi + math.radians(t)
        if math.cos(a) > 0.1:
            s.append('<ellipse cx="%s" cy="%s" rx="%s" ry="1.1" fill="#e2b98a" opacity="0.9"/>' % (
                n(CX + HEAD_R * math.sin(a)), n(oy), n(1.3 * math.cos(a))))
    for side in (-1, 1):
        bx = CX + side * 10.2
        s.append(tgroup(bx, side * 10.2, HEAD_R + 1, t, '<ellipse cx="%s" cy="41.6" rx="2.3" ry="1.25" fill="%s" opacity="%s"/>' % (
            n(bx), BLUSH, n(p.blush))))
    for side in (-1, 1):
        s.append(tgroup(CX + side * EX, side * EX, HEAD_R, t, eye(side, p)))
    # glasses
    g = []
    ends = []
    for side in (-1, 1):
        bx = CX + side * EX
        x, c, vis = turn_pt(side * EX, HEAD_R, t)
        if vis:
            g.append('<g transform="translate(%s 0) scale(%s 1) translate(%s 0)">%s</g>' % (n(x), n(c), n(-bx), lens(side)))
            ends.append(x + (-side) * 4.5 * c)
    if len(ends) == 2:
        g.insert(0, '<path d="M%s 35.2 Q%s 33.6 %s 35.2" stroke="%s" stroke-width="1" fill="none" stroke-linecap="round"/>' % (
            n(ends[0]), n((ends[0] + ends[1]) / 2), n(ends[1]), OUT))
    if g:
        s.append('<g transform="translate(0 %s) rotate(%s %s %s)">%s</g>' % (n(p.glasses_dy), n(p.glasses_rot), n(CX), n(EY), ''.join(g)))
    return '<g transform="translate(0 %s)">%s</g>' % (n(p.fdy), ''.join(s))


def beak(p):
    x, c, vis = turn_pt(0, HEAD_R + 2.2, p.turn)
    if not vis:
        return ''
    kind = p.beak
    s = []
    if kind in ('open', 'yawn', 'small'):
        ry = {'open': 1.8, 'yawn': 2.7, 'small': 1.2}[kind]
        rx = {'open': 1.9, 'yawn': 2.3, 'small': 1.5}[kind]
        cy = 41.6 + ry * 0.55
        s.append('<ellipse cx="32" cy="%s" rx="%s" ry="%s" fill="#7a2f22" stroke="%s" stroke-width="1"/>' % (n(cy), n(rx), n(ry), OUT))
        s.append('<ellipse cx="32" cy="%s" rx="%s" ry="%s" fill="#e9776b"/>' % (n(cy + ry * 0.45), n(rx * 0.55), n(ry * 0.35)))
        s.append('<path d="M30.3 %s Q32 %s 33.7 %s" fill="url(#gBeak)" stroke="%s" stroke-width="0.9" stroke-linejoin="round"/>' % (
            n(cy + ry - 0.2), n(cy + ry + 1.3), n(cy + ry - 0.2), OUT))
        top = 'M29.7 39.1Q32 38 34.3 39.1Q33.3 41.2 32 42.1Q30.7 41.2 29.7 39.1Z'
    elif kind == 'chew':
        top = 'M29.8 39.3Q32 38.3 34.2 39.3Q33.2 42 32 43.1Q30.8 42 29.8 39.3Z'
        s.append('<path d="M30.8 42.3Q32 43.9 33.2 42.3" fill="url(#gBeak)" stroke="%s" stroke-width="0.9"/>' % OUT)
    else:
        top = 'M29.7 39.1Q32 38 34.3 39.1Q33.3 41.9 32 43.5Q30.7 41.9 29.7 39.1Z'
    s.append('<path d="%s" fill="url(#gBeak)" stroke="%s" stroke-width="1" stroke-linejoin="round"/>' % (top, OUT))
    s.append('<path d="M30.9 39.2Q32 38.8 33 39.2" stroke="#fff3c4" stroke-width="0.55" fill="none" stroke-linecap="round" opacity="0.9"/>')
    inner = ''.join(s)
    return '<g transform="translate(0 %s) translate(%s 0) scale(%s 1) translate(-32 0)">%s</g>' % (n(p.fdy), n(x), n(c), inner)


def tuft(p):
    x = CX + 2.2 * math.sin(math.radians(p.turn))
    c = 0.35 + 0.65 * abs(math.cos(math.radians(p.turn)))
    return '<g transform="translate(%s 25) scale(%s 1) rotate(%s) translate(-33 -25)"><path d="%s" fill="url(#gTuft)" stroke="%s" stroke-width="1.3" stroke-linejoin="round"/></g>' % (
        n(x + 1), n(c), n(p.tuft), TUFT, OUT)


def feet(p):
    shapes = []
    bsh = 2.4 * math.sin(math.radians(p.body_turn))
    for i, side in enumerate((-1, 1)):
        x = CX + side * FX + p.feet_dx[i] + bsh
        y = 56.95 + p.feet[i]
        for tx, ty in ((-1.55, -0.3), (0, 0), (1.55, -0.3)):
            shapes.append('ellipse cx="%s" cy="%s" rx="1.15" ry="1.45"' % (n(x + tx), n(y + ty)))
    return outlined(shapes, 'url(#gFeet)', 1.4)


def wing(side, a, length=1.0, hold='', tool='', dx=0.0, wy=WY):
    sx = CX + side * WX + dx
    tip = (0.4, 12.6 * length)
    s = ['<g transform="translate(%s %s) scale(%s 1) rotate(%s)">' % (n(sx), n(wy), side, n(-a))]
    s.append(tool)
    s.append('<g transform="scale(1 %s)"><path d="%s" fill="url(#gWing)" stroke="%s" stroke-width="1.35" stroke-linejoin="round"/>' % (n(length), WING, OUT))
    s.append('<path d="M-1.5 7.4Q0.3 8.8 2.2 7.6M-2.3 3.9Q0.2 5.5 2.8 4.1" stroke="%s" stroke-width="0.6" fill="none" stroke-linecap="round" opacity="0.75"/>' % WING_D)
    s.append('<path d="M-2.2 -0.6Q-2.6 3.4 -1.4 6.8" stroke="#d9a575" stroke-width="0.7" fill="none" stroke-linecap="round" opacity="0.7"/></g>')
    if hold:
        s.append('<g transform="translate(%s %s) rotate(%s) scale(%s 1)">%s</g>' % (n(tip[0]), n(tip[1]), n(a), side, hold))
    s.append('</g>')
    return ''.join(s)


def aim(side, tx, ty, base=12.6, wy=WY):
    """(angle, length) that puts the wing tip on (tx, ty)."""
    vx, vy = (tx - (CX + side * WX)) * side, ty - wy
    return math.degrees(math.atan2(vx, vy)), clamp(math.hypot(vx, vy) / base, 0.7, 1.25)


def owl(p):
    bsh = math.sin(math.radians(p.body_turn))
    back_r = p.body_turn > 8
    s = [tuft(p)]
    if back_r:
        s.append(wing(1, p.wr, p.wr_len, p.hold_r, p.tool_r, dx=-1.5 * bsh, wy=p.wy))
    s.append(feet(p))
    s.append('<path d="%s" fill="url(#gBody)"/>' % BODY)
    s.append('<g clip-path="url(#cBody)"><g transform="translate(%s 0)">' % n(7 * bsh))
    s.append('<ellipse cx="32" cy="48.8" rx="10.3" ry="7.6" fill="url(#gBelly)"/>')
    s.append('<path d="M26.6 46.4l1.4 1.2 1.4-1.2M30.6 46l1.4 1.2 1.4-1.2M34.6 46.4l1.4 1.2 1.4-1.2'
             'M28.6 50.4l1.4 1.2 1.4-1.2M32.6 50.4l1.4 1.2 1.4-1.2" stroke="%s" stroke-width="0.75" fill="none" stroke-linecap="round" stroke-linejoin="round"/>' % CHEVRON)
    s.append('</g>')
    s.append('<ellipse cx="24.6" cy="28.4" rx="3.6" ry="1.7" transform="rotate(-30 24.6 28.4)" fill="#fff" opacity="0.2"/>')
    s.append(face(p))
    s.append(p.clip_in)
    s.append('</g>')
    s.append('<path d="%s" fill="none" stroke="%s" stroke-width="1.6" stroke-linejoin="round"/>' % (BODY, OUT))
    s.append(beak(p))
    s.append(p.mid)
    s.append(wing(-1, p.wl, p.wl_len, p.hold_l, dx=5 * bsh, wy=p.wy))
    if not back_r:
        s.append(wing(1, p.wr, p.wr_len, p.hold_r, p.tool_r, wy=p.wy))
    s.append(p.hat)
    s.append(p.front_in)
    tr = 'translate(%s %s) rotate(%s) scale(%s %s) translate(%s %s)' % (
        n(CX + p.dx), n(FY + p.dy), n(p.rot), n(p.sx), n(p.sy), n(-CX), n(-FY))
    return '<g transform="%s">%s</g>' % (tr, ''.join(s))


def scene(p, back='', front=''):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">' + DEFS +
            back + owl(p) + front + '</svg>')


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
    return ('<g transform="translate(11 12.5) scale(%s)">'
            '<path d="M-7.6 0A7.6 7.6 0 1 1 3.4 6.8L8.6 10.4L1.2 7.5A7.6 7.6 0 0 1 -7.6 0Z" fill="#fff" stroke="%s" stroke-width="1.3" stroke-linejoin="round"/>'
            '<rect x="-1.3" y="-5.2" width="2.6" height="6.6" rx="1.3" fill="#f2553c"/>'
            '<circle cx="0" cy="4" r="1.45" fill="#f2553c"/></g>') % (n(s), OUT)


def thought(t):
    s = [outlined(['circle cx="44.6" cy="22.4" r="1.2"'], '#fff', 1.1),
         outlined(['circle cx="47.6" cy="18" r="1.8"'], '#fff', 1.1)]
    b = 1 + 0.03 * osc(t)
    s.append('<g transform="translate(53.6 10.2) scale(%s) translate(-53.6 -10.2)">' % n(b))
    s.append(outlined(['circle cx="49.4" cy="11.2" r="4.1"', 'circle cx="53.8" cy="8.2" r="4.7"',
                       'circle cx="58.1" cy="11" r="3.9"', 'circle cx="53.6" cy="13.2" r="3.9"'], '#fff', 1.2))
    for k in range(3):
        up = max(0.0, math.sin(2 * math.pi * (t - k / 5.0)))
        s.append('<circle cx="%s" cy="%s" r="1.05" fill="%s"/>' % (n(50.6 + 3 * k), n(11 - 1.1 * up), '#8a6a52' if up < 0.3 else '#e8962c'))
    s.append('</g>')
    return ''.join(s)


def laptop(glow=1.0):
    return ('<path d="M20.6 56.2L43.4 56.2L42 49.4Q41.8 48.4 40.8 48.4L23.2 48.4Q22.2 48.4 22 49.4Z" fill="url(#gLid)" stroke="%s" stroke-width="1.3" stroke-linejoin="round"/>'
            '<path d="M23.4 49.1L40.6 49.1" stroke="#c9f6ff" stroke-width="0.7" stroke-linecap="round" opacity="%s"/>'
            '%s'
            '<rect x="17" y="55.4" width="30" height="2.9" rx="1.4" fill="url(#gDeck)" stroke="%s" stroke-width="1.2"/>'
            '<path d="M18.6 56.1H45.4" stroke="#fff" stroke-width="0.5" opacity="0.7"/>') % (
        OUT, n(0.5 + 0.5 * glow), sparkle(32, 52.4, 1.5, 0.9, '#e8f4ff'), OUT)


def chip(x, y, w, col, op):
    return '<rect x="%s" y="%s" width="%s" height="1.7" rx="0.85" fill="%s" stroke="%s" stroke-width="0.6" opacity="%s"/>' % (
        n(x - w / 2), n(y - 0.85), n(w), col, OUT, n(op))


def hard_hat():
    return ('<path d="M21.4 28.8C21.4 21.6 26.1 18.6 32 18.6C37.9 18.6 42.6 21.6 42.6 28.8Z" fill="url(#gHat)" stroke="%s" stroke-width="1.3" stroke-linejoin="round"/>'
            '<path d="M30.7 19.1Q32 18.8 33.3 19.1L33.3 28.6L30.7 28.6Z" fill="#ffe98f" opacity="0.9"/>'
            '<path d="M24.2 25.6Q24.6 22 27.6 20.6" stroke="#fff" stroke-width="0.9" fill="none" stroke-linecap="round" opacity="0.7"/>'
            '<ellipse cx="32" cy="28.9" rx="12.6" ry="1.8" fill="#f6b432" stroke="%s" stroke-width="1.2"/>') % (OUT, OUT)


def hammer():
    return ('<rect x="-0.8" y="6.6" width="1.6" height="6.6" rx="0.7" fill="#b0703c" stroke="%s" stroke-width="0.85"/>'
            '<rect x="-4" y="11.6" width="8" height="3.8" rx="1" fill="url(#gMetal)" stroke="%s" stroke-width="1"/>'
            '<path d="M-3 12.6H3" stroke="#fff" stroke-width="0.6" stroke-linecap="round" opacity="0.8"/>') % (OUT, OUT)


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


def cog(r):
    teeth = []
    for k in range(8):
        a = math.radians(r + k * 45)
        teeth.append('circle cx="%s" cy="%s" r="0.85"' % (n(2.4 * math.cos(a)), n(2.4 * math.sin(a))))
    return outlined(teeth + ['circle cx="0" cy="0" r="2.4"'], '#f2a23c', 0.8) + '<circle cx="0" cy="0" r="0.9" fill="%s"/>' % OUT


def berries(k):
    pos = [(-1.7, 0.4), (1.7, 0.5), (0, -1.9)][:k]
    s = ['<path d="M0.4 -3.8Q2.6 -5.6 4 -4.4Q2.4 -3 0.4 -3.8Z" fill="#7cc46a" stroke="%s" stroke-width="0.6"/>' % OUT] if k == 3 else []
    for x, y in pos:
        s.append('<circle cx="%s" cy="%s" r="2" fill="url(#gBerry)" stroke="%s" stroke-width="0.8"/>' % (n(x), n(y), OUT))
        s.append('<path d="M%s %s l0.45 0.45 0.45 -0.45" stroke="#1d2260" stroke-width="0.45" fill="none"/>' % (n(x - 0.45), n(y - 1.45)))
        s.append('<circle cx="%s" cy="%s" r="0.5" fill="#fff" opacity="0.85"/>' % (n(x - 0.75), n(y - 0.5)))
    return ''.join(s)


def broom(px, py, ang):
    """A broom held at (px, py); its handle goes 14 up, its brush ends 9.8 below the grip."""
    return ('<g transform="translate(%s %s) rotate(%s)">'
            '<path d="M0 -14V3.2" stroke="%s" stroke-width="2.6" stroke-linecap="round"/><path d="M0 -14V3.2" stroke="#b77b45" stroke-width="1.3" stroke-linecap="round"/>'
            '<path d="M-1.7 2.6L1.7 2.6L5.4 9.3Q0 10.6 -5.4 9.3Z" fill="url(#gStraw)" stroke="%s" stroke-width="1" stroke-linejoin="round"/>'
            '<path d="M-1.9 3.9H1.9" stroke="#e2553f" stroke-width="1.3"/>'
            '<path d="M-1.8 5.6L-3.2 9.4M0 5.8V9.8M1.8 5.6L3.2 9.4" stroke="#b98226" stroke-width="0.55" stroke-linecap="round"/></g>') % (
        n(px), n(py), n(ang), OUT, OUT)


def vein(x, y, s):
    return ('<g transform="translate(%s %s) scale(%s)"><path d="M-2.4 -0.8Q-0.8 -0.8 -0.8 -2.4M0.8 -2.4Q0.8 -0.8 2.4 -0.8M2.4 0.8Q0.8 0.8 0.8 2.4M-0.8 2.4Q-0.8 0.8 -2.4 0.8" '
            'stroke="#fff" stroke-width="2" fill="none" stroke-linecap="round"/><path d="M-2.4 -0.8Q-0.8 -0.8 -0.8 -2.4M0.8 -2.4Q0.8 -0.8 2.4 -0.8M2.4 0.8Q0.8 0.8 0.8 2.4M-0.8 2.4Q-0.8 0.8 -2.4 0.8" '
            'stroke="#e5433a" stroke-width="1" fill="none" stroke-linecap="round"/></g>') % (n(x), n(y), n(s))


def swoosh(cx, cy, r, a0, a1, op):
    x0, y0 = cx + r * math.cos(math.radians(a0)), cy + r * math.sin(math.radians(a0))
    x1, y1 = cx + r * math.cos(math.radians(a1)), cy + r * math.sin(math.radians(a1))
    return '<path d="M%s %s A%s %s 0 0 1 %s %s" stroke="#fff" stroke-width="2.2" fill="none" stroke-linecap="round" opacity="%s"/><path d="M%s %s A%s %s 0 0 1 %s %s" stroke="#8fc6ff" stroke-width="1" fill="none" stroke-linecap="round" opacity="%s"/>' % (
        n(x0), n(y0), n(r), n(r), n(x1), n(y1), n(op * 0.8), n(x0), n(y0), n(r), n(r), n(x1), n(y1), n(op))


def confetti(t, seed=3, count=12):
    rnd = random.Random(seed)
    cols = ['#f2553c', '#ffd24a', '#5cc4f2', '#7fd67a', '#c58cf2', '#ff9ac0']
    s = []
    for i in range(count):
        side = -1 if i % 2 else 1
        ang = math.radians(-90 + side * rnd.uniform(28, 75))
        sp = rnd.uniform(18, 28)
        x0, y0 = 32 + side * rnd.uniform(4, 8), 22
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
    return '<ellipse cx="32" cy="47" rx="15" ry="10" fill="url(#gGlow)"/>'


# ---------------------------------------------------------------- animations

def breath(t):
    return 0.5 - 0.5 * math.cos(2 * math.pi * t)


def a_idle():
    out = []
    for i in range(16):
        t = (i % 8) / 8.0
        b = breath(t)
        out.append(scene(Pose(sy=1 + 0.022 * b, sx=1 + 0.008 * b, tuft=3 * math.sin(2 * math.pi * (t - 0.15)),
                              wl=8 + 3 * b, wr=8 + 3 * b, eyes='blink' if i == 11 else 'open')))
    return out


def a_look():
    turns = [0, -10, -22, -22, -22, -22, -10, 4, 18, 22, 22, 22, 10, 0]
    out = []
    prev = 0
    for t in turns:
        out.append(scene(Pose(turn=t, look=(clamp(t / 22.0, -1, 1) * 0.5, 0), tuft=-(t - prev) * 0.4,
                              eyes='open')))
        prev = t
    return out


def a_stretch():
    ks = [0, 0.3, 0.65, 0.9, 1, 1, 1, 0.85, 0.55, 0.25, 0.08, 0]
    out = []
    for i, k in enumerate(ks):
        out.append(scene(Pose(sy=1 + 0.06 * k, sx=1 - 0.025 * k, wl=8 + 150 * k, wr=8 + 150 * k,
                              eyes='happy' if k > 0.5 else 'open', beak='small' if k > 0.95 else 'closed',
                              tuft=-8 * k + (3 if 0 < i < 4 else 0), blush=0.5 + 0.3 * k, feet=(0, 0))))
    return out


def a_thinking():
    out = []
    for i in range(10):
        t = i / 10.0
        a, ln = aim(1, 36.4 + 0.4 * osc(t * 2), 44.6 + 0.5 * osc(t * 2))
        out.append(scene(Pose(turn=-8, rot=-1.5, look=(-0.6, -1.0), wr=a, wr_len=ln, tuft=2 * osc(t),
                              eyes='open', brows='up' if i % 5 < 2 else None),
                         front=thought(t)))
    return out


def a_working():
    out = []
    wy = 42.5
    for i in range(8):
        t = i / 8.0
        up_l = max(0.0, osc(t * 2))
        up_r = max(0.0, -osc(t * 2))
        al, ll = aim(-1, 26.4, 52 - 3.2 * up_l, wy=wy)
        ar, lr = aim(1, 37.6, 52 - 3.2 * up_r, wy=wy)
        taps = ''
        for side, up in ((-1, up_l), (1, up_r)):
            if up < 0.2:
                x = 32 + side * 7.6
                taps += '<path d="M%s 46.4l%s -1.6M%s 46l0 -1.9" stroke="%s" stroke-width="0.7" stroke-linecap="round" opacity="0.75"/>' % (
                    n(x + side * 1.2), n(side * 0.9), n(x - side * 0.6), OUT)
        out.append(scene(Pose(wl=al, wl_len=ll, wr=ar, wr_len=lr, wy=wy, look=(0, 1.0), dy=0.25 * (up_l + up_r),
                              clip_in=glow_on_face(), tuft=1.5 * osc(t * 2), reflect=t),
                         front=laptop(0.6 + 0.4 * up_l) + taps))
    return out


def a_building():
    angles = [142, 142, 118, 80, 44, 47, 64, 92, 118, 136]
    out = []
    for i, a in enumerate(angles):
        hit = i in (4, 5)
        front = block(47.6, 51.8 if not hit else 52.3, 12.4, '#5aa9e6', h=6.6 if not hit else 6.1)
        if i == 4:
            front += sparkle(48.4, 47.6, 2) + sparkle(61, 48.4, 1.6) + sparkle(59, 43.6, 1.2)
        if i == 5:
            front += sparkle(48, 46.4, 1.3, 0.7) + sparkle(61.4, 47.2, 1.1, 0.6)
        out.append(scene(Pose(wr=a, wr_len=0.85, tool_r=hammer(), wl=16, hat=hard_hat(), brows='angry', eyes='open',
                              look=(0.9, 0.6), dy=0.5 if hit else 0, sy=0.985 if hit else 1, tuft=0,
                              front_in=drop(19.4, 31.4, 0.9, 0.9)),
                         front=front))
    return out


def a_juggling():
    items = [paper, screen, cog]
    out = []
    for i in range(12):
        t = i / 12.0
        front = ''
        for k, f in enumerate(items):
            ang = 2 * math.pi * (t + k / 3.0)
            x = 32 + 17 * math.cos(ang)
            y = 13.2 - 6.6 * math.sin(ang)
            front += '<g transform="translate(%s %s) scale(1.3)">%s</g>' % (n(x), n(y), f(math.degrees(ang) * 0.6))
        lx = math.cos(2 * math.pi * t) * 0.8
        out.append(scene(Pose(wl=128 + 26 * osc(t), wr=128 - 26 * osc(t), look=(lx, -1.1), beak='small',
                              dy=-0.5 * abs(osc(t)), tuft=3 * osc(t + 0.2)), front=front))
    return out


def a_sweeping():
    out = []
    for i in range(10):
        t = i / 10.0
        ang = 15 * osc(t)
        gx, gy = 12.4 + 1.4 * osc(t), 48.6
        al, ll = aim(-1, gx, gy)
        ra = math.radians(ang)
        bx = gx - math.sin(ra) * 9.8
        dust = ''
        for k in range(2):
            q = (t * 2 + k * 0.5) % 1.0
            dust += puff(bx - 1.5 - 4.5 * q, 57.4 - 2.6 * q, 1.3 + 1.1 * q, clamp(1 - q, 0, 0.85), '#efe8da')
        out.append(scene(Pose(wl=al, wl_len=ll, wr=-14, rot=-1.5 + 1.5 * osc(t), turn=-14, look=(-0.9, 0.9),
                              tuft=3 * osc(t - 0.15), mid=broom(gx, gy, ang)), front=dust))
    return out


def a_notification():
    out = []
    for i in range(10):
        t = i / 10.0
        out.append(scene(Pose(wr=152 + 20 * osc(t * 2), wl=14, rot=-2, dy=-0.9 * abs(osc(t)),
                              eyes='open', brows='up', beak='open', look=(-0.2, -0.2), blush=0.7, tuft=4 * osc(t - 0.1)),
                         front=bang_bubble(1 + 0.07 * abs(osc(t)))))
    return out


def a_attention():
    # squash, jump, hang, land, settle
    dys = [0, -2.5, -6, -7.5, -7.5, -6, -2.5, 0, 0, 0]
    sxs = [1.07, 0.96, 0.97, 1, 1, 1, 0.98, 1.08, 1.02, 1]
    sys_ = [0.92, 1.06, 1.04, 1, 1, 1, 1.03, 0.92, 0.98, 1]
    wings = [30, 150, 165, 150, 165, 150, 140, 60, 110, 140]
    out = []
    for i in range(10):
        t = i / 10.0
        out.append(scene(Pose(dy=dys[i], sx=sxs[i], sy=sys_[i], wl=wings[i], wr=wings[i], eyes='happy', beak='open',
                              blush=0.85, tuft=-10 if i in (1, 2) else (8 if i in (7, 8) else 0),
                              feet=(1.2, 1.2) if 2 <= i <= 5 else (0, 0)),
                         front=confetti(t + 0.08)))
    return out


def a_error():
    out = []
    for i in range(10):
        t = i / 10.0
        smoke = ''
        for k in range(3):
            q = (t + k / 3.0) % 1.0
            smoke += puff(37 + 6 * q + 1.5 * math.sin(q * 6), 20 - 14 * q, 1.9 + 2.6 * q, clamp(1.2 - q, 0, 0.95))
        out.append(scene(Pose(eyes='dizzy', spin=i * 36, glasses_rot=-9, glasses_dy=0.4, rot=3 * osc(t), wl=22, wr=22,
                              sy=0.98, beak='small', blush=0.2, tuft=-14 + 4 * osc(t),
                              front_in=drop(45, 30.4, 0.9)),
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
            zs += zee(41 + 13 * q, 24 - 17 * q, 0.55 + 0.6 * q, clamp(min(q * 5, (1 - q) * 3), 0, 1))
        out.append(scene(Pose(eyes='closed', sy=0.975 + 0.03 * b, sx=1 + 0.012 * b, fdy=0.8, glasses_dy=1.6, wl=4, wr=4,
                              tuft=14 + 2 * b, blush=0.4), front=zs))
    return out


def a_waking():
    frames = [
        dict(eyes='closed', fdy=0.8, glasses_dy=1.6, tuft=14, wl=4, wr=4),
        dict(eyes='sleepy', fdy=0.6, glasses_dy=1.6, tuft=12, wl=6, wr=6),
        dict(eyes='blink', fdy=0.4, glasses_dy=1.6, tuft=8, wl=40, wr=40, sy=1.02),
        dict(eyes='squint', beak='yawn', glasses_dy=1.4, tuft=-4, wl=120, wr=120, sy=1.05, sx=0.98),
        dict(eyes='squint', beak='yawn', glasses_dy=1.4, tuft=-8, wl=158, wr=158, sy=1.065, sx=0.975),
        dict(eyes='squint', beak='yawn', glasses_dy=1.4, tuft=-8, wl=162, wr=162, sy=1.065, sx=0.975),
        dict(eyes='happy', beak='small', glasses_dy=1.4, tuft=-2, wl=90, wr=90, sy=1.02),
        dict(eyes='blink', glasses_dy=1.4, tuft=4, wl=20, wr=20, sy=0.98, sx=1.02),
        dict(eyes='half', glasses_dy=1.4, tuft=2, wl=10, wr=None),
        dict(eyes='open', glasses_dy=0.4, tuft=0, wl=10, wr=None),
        dict(eyes='open', tuft=-3, wl=10, wr=8, blush=0.7),
        dict(eyes='open', tuft=0, wl=8, wr=8),
    ]
    out = []
    for f in frames:
        if f.get('wr', 0) is None:
            a, ln = aim(1, 37.6, 37.2)
            f['wr'], f['wr_len'] = a, ln
        out.append(scene(Pose(**f)))
    return out


def a_tap(side):
    # side: the side that was tapped (-1 left, 1 right); leans away from it
    rots = [5, 9, 8, 4, 1]
    out = []
    for i, r in enumerate(rots):
        k = -side
        out.append(scene(Pose(rot=k * r, dx=k * r * 0.12, eyes='squint' if i < 4 else 'open',
                              beak='small' if 1 <= i <= 2 else 'closed', blush=0.8,
                              wl=40 if side < 0 and i < 3 else 10, wr=40 if side > 0 and i < 3 else 10,
                              tuft=-k * r * 1.2, look=(k * 0.5, 0))))
    return out


def a_tickle():
    rots = [-6, 6, -7, 7, -6, 5, -3, 0]
    out = []
    for i, r in enumerate(rots):
        marks = ''
        for side in (-1, 1):
            x = 32 + side * 19
            marks += '<path d="M%s 34q%s 3 0 6M%s 31q%s 5 0 11" stroke="%s" stroke-width="0.8" fill="none" stroke-linecap="round" opacity="0.7"/>' % (
                n(x), n(side * 1.3), n(x + side * 2), n(side * 1.8), OUT)
        out.append(scene(Pose(rot=r, dy=-0.8 * (i % 2), eyes='happy', beak='open', blush=0.95,
                              wl=40 + 25 * (i % 2), wr=65 - 25 * (i % 2), tuft=-r * 1.4),
                         back=marks if i < 7 else '', front=sparkle(48, 24, 1.4, 0.9) if i % 2 == 0 and i < 6 else sparkle(15, 26, 1.2, 0.9) if i < 6 else ''))
    return out


def a_annoyed():
    ks = [0.4, 0.8, 1, 1, 1, 1, 1, 1, 0.8, 0.6]
    out = []
    for i, k in enumerate(ks):
        fx = ''
        if 2 <= i <= 8:
            fx += vein(43.6, 25.4, 0.8 + 0.15 * (i % 2))
        if 3 <= i <= 7:
            q = ((i - 3) % 3) / 3.0
            fx += puff(14 - 3 * q, 30 - 3 * q, 1.2 + q, 0.9 - 0.4 * q, '#ffffff') + puff(50 + 3 * q, 30 - 3 * q, 1.2 + q, 0.9 - 0.4 * q, '#ffffff')
        al, ll = aim(-1, 37.6, 47.4)
        ar, lr = aim(1, 26.4, 47.8)
        out.append(scene(Pose(sx=1 + 0.075 * k, sy=1 + 0.03 * k, dx=0.25 * ((-1) ** i) if 3 <= i <= 7 else 0,
                              eyes='angry', brows='angry', beak='closed', blush=0.9, look=(0, 0.2),
                              wl=al, wl_len=ll, wr=ar, wr_len=lr, tuft=-6 * k), front=fx))
    return out


def a_drag():
    out = []
    for i in range(6):
        t = i / 6.0
        out.append(scene(Pose(dy=-1.5, sy=1.035, sx=0.985, wl=118 + 18 * osc(t), wr=118 - 18 * osc(t),
                              feet=(2.2 + 1.4 * osc(t), 2.2 - 1.4 * osc(t)), feet_dx=(-0.4, 0.4),
                              eyes='wide', brows='up', beak='open', tuft=8 * osc(t - 0.2), blush=0.6,
                              front_in=drop(45.4, 28.4, 0.85))))
    return out


def a_walk():
    out = []
    for i in range(8):
        t = i / 8.0
        s = osc(t)
        out.append(scene(Pose(turn=20, body_turn=20, rot=3 * s, dy=-0.7 * abs(math.cos(2 * math.pi * t)) + 0.7,
                              feet=(-1.5 * max(0.0, s), -1.5 * max(0.0, -s)), feet_dx=(1.2 * s, -1.2 * s),
                              wl=10 + 12 * s, wr=10 - 12 * s, look=(0.5, 0), tuft=-4 * osc(t - 0.15))))
    return out


def a_dance():
    out = []
    cols = ['#5cc4f2', '#ff8fb3', '#7fd67a']
    for i in range(12):
        t = i / 12.0
        s = osc(t)
        notes = ''
        for k in range(2):
            q = (t + k / 2.0) % 1.0
            side = -1 if k == 0 else 1
            notes += note(32 + side * (19 + 4 * q), 30 - 16 * q, 0.9 + 0.2 * q, clamp(min(q * 5, (1 - q) * 3), 0, 1), cols[k])
        out.append(scene(Pose(rot=7 * s, dx=1.4 * s, dy=-1.2 * abs(s), wl=95 + 55 * s, wr=95 - 55 * s,
                              eyes='happy', beak='open' if i % 3 != 2 else 'small', blush=0.85,
                              tuft=-9 * osc(t - 0.12), feet=(-1.0 * max(0.0, -s), -1.0 * max(0.0, s))),
                         front=notes))
    return out


def a_eat():
    #        berries, beak, eyes, lift
    plan = [(3, 'closed', 'open', 0), (3, 'closed', 'open', 2.2), (3, 'open', 'open', 3.2), (2, 'chew', 'happy', 2.4),
            (2, 'closed', 'happy', 2), (2, 'open', 'open', 3.2), (1, 'chew', 'happy', 2.4), (1, 'closed', 'happy', 2),
            (1, 'open', 'open', 3.2), (0, 'chew', 'happy', 1.6), (0, 'closed', 'happy', 0.6), (0, 'closed', 'happy', 0)]
    out = []
    wy = 42
    for i, (k, b, e, lift) in enumerate(plan):
        y = 50.4 - lift
        al, ll = aim(-1, 28.6, y + 0.6, wy=wy)
        ar, lr = aim(1, 35.4, y + 0.6, wy=wy)
        food = '<g transform="translate(32 %s) scale(1.45)">%s</g>' % (n(y - 0.8), berries(k)) if k else ''
        out.append(scene(Pose(wl=al, wl_len=ll, wr=ar, wr_len=lr, wy=wy, mid=food, beak=b, eyes=e, look=(0, 1.0),
                              blush=0.9 if e == 'happy' else 0.55, dy=0.3 if b == 'chew' else 0,
                              tuft=3 if b == 'chew' else 0)))
    return out


def a_special():
    turns = [0, -20, -6, 50, 120, 190, 260, 320, 352, 366, 360, 360]
    out = []
    prev = 0
    for i, tr in enumerate(turns):
        fx = ''
        if 3 <= i <= 8:
            a0 = -150 + (i - 3) * 50
            fx += swoosh(32, 36, 19.5, a0, a0 + 70, 0.9)
        if i >= 9:
            fx += sparkle(48.5, 22, 2.2 if i == 9 else 1.6, 1 if i < 11 else 0.7) + sparkle(15.5, 26, 1.4 if i == 10 else 1.0, 0.9)
        out.append(scene(Pose(turn=tr, tuft=-(tr - prev) * 0.08, eyes='happy' if i >= 10 else ('squint' if i == 1 else 'open'),
                              beak='small' if i >= 10 else 'closed', blush=0.85 if i >= 10 else 0.5,
                              sy=0.97 if i == 1 else 1, sx=1.02 if i == 1 else 1), front=fx))
        prev = tr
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

#!/usr/bin/env python3
"""
Capy, a very calm capybara: draws every frame of every animation and renders it.

    python3 pets/capy/src/make.py            (from the repo root, or from anywhere)
    python3 tools/frames_to_pack.py pets/capy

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

CX, FY = 32.0, 59.0          # body centre line and the pivot for squash / tilt (bottom of the feet)
EX, EY = 8.0, 33.4           # eye offset from the centre line, eye height
HEAD_R = 16.5                # head "radius" used to turn the face
AX, AY = 13.4, 42.4          # shoulders (where the arms hang from)
ARM_LEN = 8.4
FX = 6.6                     # feet offset from the centre line

# palette
OUT = '#3a2416'
PUPIL = '#2a170c'
LID = '#c89566'
BLUSH = '#f59a8a'
NOSE = '#3a2416'

BODY = ('M32 21.5C41.6 21.5 46.6 26.6 47.6 34C48.7 41.6 50.1 47 49.7 51.6C49.3 55.7 45.6 57.1 40 57.1L24 57.1'
        'C18.4 57.1 14.7 55.7 14.3 51.6C13.9 47 15.3 41.6 16.4 34C17.4 26.6 22.4 21.5 32 21.5Z')
ARM = 'M-2.7 -0.6C-3 3.4 -2.7 6.4 -1.5 7.9Q0 9 1.5 7.9C2.7 6.4 3 3.4 2.7 -0.6C2.2 -2.8 -2.2 -2.8 -2.7 -0.6Z'

DEFS = '''<defs>
<radialGradient id="gBody" cx="0.38" cy="0.3" r="0.85"><stop offset="0" stop-color="#dcab7b"/><stop offset="0.55" stop-color="#b98153"/><stop offset="1" stop-color="#8a5734"/></radialGradient>
<linearGradient id="gBelly" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ecd0a8"/><stop offset="1" stop-color="#d9b088"/></linearGradient>
<linearGradient id="gMuzzle" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#a5704a"/><stop offset="1" stop-color="#875535"/></linearGradient>
<linearGradient id="gArm" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#c58e5f"/><stop offset="1" stop-color="#9a633d"/></linearGradient>
<linearGradient id="gEar" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#a66f47"/><stop offset="1" stop-color="#8a5734"/></linearGradient>
<linearGradient id="gFeet" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8f5c38"/><stop offset="1" stop-color="#6c4329"/></linearGradient>
<linearGradient id="gLid" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7a8db0"/><stop offset="1" stop-color="#4d5b78"/></linearGradient>
<linearGradient id="gDeck" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#d3dae6"/><stop offset="1" stop-color="#9aa6ba"/></linearGradient>
<linearGradient id="gHat" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffe066"/><stop offset="1" stop-color="#f3a92b"/></linearGradient>
<linearGradient id="gMetal" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#d9dee6"/><stop offset="1" stop-color="#8b95a5"/></linearGradient>
<linearGradient id="gStraw" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f7d56e"/><stop offset="1" stop-color="#d9a33a"/></linearGradient>
<linearGradient id="gWood" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#d79a5e"/><stop offset="1" stop-color="#a5693a"/></linearGradient>
<linearGradient id="gWater" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#b8ecff"/><stop offset="1" stop-color="#6fc3ea"/></linearGradient>
<radialGradient id="gYuzu" cx="0.38" cy="0.32" r="0.75"><stop offset="0" stop-color="#ffe27a"/><stop offset="1" stop-color="#f0a21f"/></radialGradient>
<radialGradient id="gSmoke" cx="0.4" cy="0.35" r="0.7"><stop offset="0" stop-color="#b9bcc4"/><stop offset="1" stop-color="#7c818c"/></radialGradient>
<radialGradient id="gGlow" cx="0.5" cy="0.9" r="0.75"><stop offset="0" stop-color="#9ff0ff" stop-opacity="0.5"/><stop offset="1" stop-color="#9ff0ff" stop-opacity="0"/></radialGradient>
<radialGradient id="gBubble" cx="0.35" cy="0.3" r="0.8"><stop offset="0" stop-color="#ffffff" stop-opacity="0.95"/><stop offset="1" stop-color="#bfe8ff" stop-opacity="0.55"/></radialGradient>
<clipPath id="cBody"><path d="%s"/></clipPath>
<clipPath id="ceL"><ellipse cx="%s" cy="%s" rx="2" ry="2.35"/></clipPath>
<clipPath id="ceR"><ellipse cx="%s" cy="%s" rx="2" ry="2.35"/></clipPath>
</defs>''' % (BODY, CX - EX, EY, CX + EX, EY)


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


class Pose:
    def __init__(self, **kw):
        self.dx = 0.0          # body offset
        self.dy = 0.0
        self.sx = 1.0          # squash / stretch around the feet
        self.sy = 1.0
        self.rot = 0.0         # tilt around the feet (degrees, + = clockwise)
        self.turn = 0.0        # head turn (degrees, + = to the viewer's right)
        self.body_turn = 0.0   # whole body turned (walking): belly, arms and feet shift, the far arm goes behind
        self.fdy = 0.0         # face moved down (nod)
        self.look = (0.0, 0.0)
        self.eyes = 'content'  # content open wide half angry sad blink closed happy squint dizzy (or a (left, right) pair)
        self.spin = 0.0        # dizzy spiral angle
        self.brows = None      # None angry sad up
        self.mouth = 'closed'  # closed open small yawn chew smile flat
        self.blush = 0.5
        self.puff = 0.0        # puffed cheeks (annoyed)
        self.al = 10.0         # arm angles: 0 = hanging down, + = outward / up (180 = straight up), - = across the belly
        self.ar = 10.0
        self.al_len = 1.0
        self.ar_len = 1.0
        self.ay = AY           # shoulder height
        self.hold_r = ''       # drawn upright at the right paw
        self.tool_r = ''       # drawn in the right arm's own frame (turns with it)
        self.feet = (0.0, 0.0)  # foot drop (+ = down)
        self.feet_dx = (0.0, 0.0)
        self.ears = (0.0, 0.0)  # ear tilt (twitch)
        self.tuft = 0.0
        self.hat = ''
        self.bubble = 0.0      # nose bubble size (sleeping)
        self.mid = ''          # inside the body group, between the body and the arms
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


# ---------------------------------------------------------------- the capybara

def eye(side, p):
    cx, cy = CX + side * EX, EY
    kind = p.eyes[0 if side < 0 else 1] if isinstance(p.eyes, tuple) else p.eyes
    clip = 'ceL' if side < 0 else 'ceR'
    s = []
    lx, ly = p.look
    lx = clamp(lx + p.turn / 50.0, -0.8, 0.8) * 0.6
    ly = clamp(ly, -1, 1) * 0.45
    if kind in ('open', 'wide', 'content', 'half', 'angry', 'sad'):
        rx, ry = (2.0, 2.35) if kind == 'wide' else (1.8, 2.15)
        s.append('<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="%s"/>' % (n(cx + lx), n(cy + ly), n(rx), n(ry), PUPIL))
        s.append('<circle cx="%s" cy="%s" r="%s" fill="#fff"/>' % (n(cx + lx - 0.55), n(cy + ly - 0.8), '0.85' if kind == 'wide' else '0.72'))
        s.append('<circle cx="%s" cy="%s" r="0.36" fill="#fff" opacity="0.9"/>' % (n(cx + lx + 0.65), n(cy + ly + 0.85)))
        if kind == 'sad':
            s.append('<path d="M%s %s q1 0.6 2 0" stroke="#fff" stroke-width="0.45" fill="none" opacity="0.9"/>' % (n(cx - 1), n(cy + 1.5)))
        lid = {'content': (0.1, 0.1), 'half': (0.6, 0.6), 'angry': (-1.4, 0.2), 'sad': (0.1, -1.5)}.get(kind)
        if lid:
            yo, yi = cy + lid[0], cy + lid[1]
            xo, xi = cx - side * 3, cx + side * 3
            s.append('<g clip-path="url(#%s)"><path d="M%s %s L%s %s L%s %s L%s %s Z" fill="%s"/></g>' % (
                clip, n(xo), n(yo), n(xi), n(yi), n(xi), n(cy - 4), n(xo), n(cy - 4), LID))
            if kind in ('content', 'half'):
                s.append('<path d="M%s %s Q%s %s %s %s" stroke="%s" stroke-width="1.1" fill="none" stroke-linecap="round"/>' % (
                    n(cx - 2.5), n(yo + 0.45), n(cx), n(yo - 0.75), n(cx + 2.5), n(yo + 0.45), OUT))
            else:
                s.append('<path d="M%s %s L%s %s" stroke="%s" stroke-width="1.05" stroke-linecap="round"/>' % (
                    n(cx - side * 2.4), n(yo), n(cx + side * 2.2), n(lerp(yo, yi, 0.92)), OUT))
    elif kind in ('blink', 'closed'):
        d = 1.1 if kind == 'blink' else 1.5
        s.append('<path d="M%s %s Q%s %s %s %s" stroke="%s" stroke-width="1.1" fill="none" stroke-linecap="round"/>' % (
            n(cx - 2.3), n(cy), n(cx), n(cy + d), n(cx + 2.3), n(cy), OUT))
    elif kind == 'happy':
        s.append('<path d="M%s %s Q%s %s %s %s" stroke="%s" stroke-width="1.15" fill="none" stroke-linecap="round"/>' % (
            n(cx - 2.2), n(cy + 0.9), n(cx), n(cy - 1.9), n(cx + 2.2), n(cy + 0.9), OUT))
    elif kind == 'squint':
        k = -side
        s.append('<path d="M%s %s L%s %s L%s %s" stroke="%s" stroke-width="1.15" fill="none" stroke-linecap="round" stroke-linejoin="round"/>' % (
            n(cx - k * 1.8), n(cy - 1.7), n(cx + k * 1.6), n(cy), n(cx - k * 1.8), n(cy + 1.7), OUT))
    elif kind == 'dizzy':
        pts = []
        for i in range(22):
            a = i * 0.6 + math.radians(p.spin) * side
            r = 0.2 + i * 0.11
            pts.append('%s %s' % (n(cx + r * math.cos(a)), n(cy + r * math.sin(a))))
        s.append('<path d="M%s" stroke="%s" stroke-width="0.75" fill="none" stroke-linecap="round"/>' % (' L'.join(pts), OUT))
    if p.brows:
        if p.brows == 'angry':
            d = 'M%s %s L%s %s' % (n(cx - side * 2.8), n(cy - 4.6), n(cx + side * 2.0), n(cy - 3.2))
        elif p.brows == 'sad':
            d = 'M%s %s L%s %s' % (n(cx - side * 2.6), n(cy - 3.3), n(cx + side * 2.0), n(cy - 4.7))
        else:
            d = 'M%s %s Q%s %s %s %s' % (n(cx - 2.2), n(cy - 4.0), n(cx), n(cy - 5.3), n(cx + 2.2), n(cy - 4.0))
        s.append('<path d="%s" stroke="%s" stroke-width="1.15" fill="none" stroke-linecap="round"/>' % (d, OUT))
    return ''.join(s)


def lerp(a, b, t):
    return a + (b - a) * t


def mouth(p):
    k = p.mouth
    s = ['<path d="M32 39.6V42" stroke="%s" stroke-width="0.85" stroke-linecap="round"/>' % NOSE]
    if k in ('open', 'yawn', 'small', 'smile'):
        rx, ry = {'open': (1.7, 1.4), 'yawn': (2.3, 2.3), 'small': (1.2, 0.95), 'smile': (2.1, 1.3)}[k]
        cy = 42.2 + ry * 0.6
        if k == 'smile':
            s.append('<path d="M%s 42.1Q32 %s %s 42.1Z" fill="#6e2a20" stroke="%s" stroke-width="0.85" stroke-linejoin="round"/>' % (
                n(32 - rx), n(42.1 + ry * 2), n(32 + rx), NOSE))
            s.append('<ellipse cx="32" cy="%s" rx="1" ry="0.45" fill="#ee7d72"/>' % n(42.1 + ry * 1.25))
        else:
            s.append('<ellipse cx="32" cy="%s" rx="%s" ry="%s" fill="#6e2a20" stroke="%s" stroke-width="0.85"/>' % (n(cy), n(rx), n(ry), NOSE))
            s.append('<ellipse cx="32" cy="%s" rx="%s" ry="%s" fill="#ee7d72"/>' % (n(cy + ry * 0.45), n(rx * 0.55), n(ry * 0.35)))
    elif k == 'chew':
        s.append('<path d="M30.5 42.4Q31.4 43.6 32.3 42.6Q33.2 43.6 34.1 42.4" stroke="%s" stroke-width="0.85" fill="none" stroke-linecap="round" stroke-linejoin="round"/>' % NOSE)
    elif k == 'flat':
        s.append('<path d="M30.4 42.6Q32 42.1 33.6 42.6" stroke="%s" stroke-width="0.9" fill="none" stroke-linecap="round"/>' % NOSE)
    else:
        s.append('<path d="M30 41.8Q31 43.2 32 42Q33 43.2 34 41.8" stroke="%s" stroke-width="0.85" fill="none" stroke-linecap="round" stroke-linejoin="round"/>' % NOSE)
    return ''.join(s)


def muzzle(p):
    s = []
    if p.puff:
        for side in (-1, 1):
            r = 3.2 + 0.8 * p.puff
            s.append('<circle cx="%s" cy="41.8" r="%s" fill="#d29d6d" stroke="%s" stroke-width="0.9"/>' % (n(32 + side * (8.2 + 0.5 * p.puff)), n(r), OUT))
    s.append('<path d="M21.8 40.2C21.8 35.9 26 34.8 32 34.8C38 34.8 42.2 35.9 42.2 40.2C42.2 44.9 38.4 47.2 32 47.2C25.6 47.2 21.8 44.9 21.8 40.2Z" fill="url(#gMuzzle)" stroke="#5b3820" stroke-width="0.95"/>')
    s.append('<path d="M25.6 36.4Q32 35.4 38.4 36.4" stroke="#c99263" stroke-width="1" fill="none" stroke-linecap="round" opacity="0.8"/>')
    for side in (-1, 1):
        x = 32 + side * 3.7
        s.append('<path d="M%s 37.4Q%s 37.6 %s 39.2" stroke="%s" stroke-width="1.05" fill="none" stroke-linecap="round"/>' % (
            n(x - side * 0.9), n(x + side * 0.6), n(x + side * 0.5), NOSE))
    s.append(mouth(p))
    if p.bubble > 0.05:
        r = p.bubble
        s.append('<circle cx="%s" cy="%s" r="%s" fill="url(#gBubble)" stroke="#5aa6d6" stroke-width="0.6"/>' % (n(35 + r * 0.6), n(40.2 + r * 0.25), n(r)))
        s.append('<circle cx="%s" cy="%s" r="%s" fill="#fff" opacity="0.9"/>' % (n(35 + r * 0.25), n(40.2 - r * 0.3), n(r * 0.22)))
    x, c, vis = turn_pt(0, HEAD_R + 2.5, p.turn)
    if not vis:
        return ''
    return '<g transform="translate(%s 0) scale(%s 1) translate(-32 0)">%s</g>' % (n(x), n(c), ''.join(s))


def face(p):
    t = p.turn
    s = []
    for side in (-1, 1):
        bx = CX + side * 12
        s.append(tgroup(bx, side * 12, HEAD_R + 0.5, t, '<ellipse cx="%s" cy="38" rx="2.5" ry="1.35" fill="%s" opacity="%s"/>' % (
            n(bx), BLUSH, n(p.blush))))
    for side in (-1, 1):
        s.append(tgroup(CX + side * EX, side * EX, HEAD_R, t, eye(side, p)))
    s.append(muzzle(p))
    return '<g transform="translate(0 %s)">%s</g>' % (n(p.fdy), ''.join(s))


def ears(p):
    s = []
    for i, side in enumerate((-1, 1)):
        x, c, vis = turn_pt(side * 10.6, HEAD_R - 3, p.turn * 0.6)
        s.append('<g transform="translate(%s 23.6) rotate(%s) scale(%s 1)">'
                 '<ellipse cx="0" cy="-0.6" rx="2.8" ry="2.4" fill="url(#gEar)" stroke="%s" stroke-width="1.3"/>'
                 '<ellipse cx="%s" cy="-0.9" rx="1.35" ry="1.1" fill="#6b4024"/></g>' % (
                     n(x), n(side * 12 + p.ears[i]), n(max(c, 0.5)), OUT, n(side * 0.2)))
    return ''.join(s)


def hair(p):
    x = CX + 2.5 * math.sin(math.radians(p.turn))
    return '<g transform="translate(%s 22.2) rotate(%s)"><path d="M-1.3 0.2Q-1.9 -1.2 -1.5 -2.1M0 0Q0 -1.6 0.5 -2.5M1.3 0.2Q2 -0.9 2.6 -1.3" stroke="%s" stroke-width="0.95" fill="none" stroke-linecap="round"/></g>' % (
        n(x), n(p.tuft), OUT)


def feet(p):
    s = []
    bsh = 2.2 * math.sin(math.radians(p.body_turn))
    for i, side in enumerate((-1, 1)):
        x = CX + side * FX + p.feet_dx[i] + bsh
        y = 57.1 + p.feet[i]
        s.append('<ellipse cx="%s" cy="%s" rx="3.3" ry="1.9" fill="url(#gFeet)" stroke="%s" stroke-width="1.3"/>' % (n(x), n(y), OUT))
        s.append('<path d="M%s %s v1M%s %s v1" stroke="#4a2c18" stroke-width="0.55" stroke-linecap="round"/>' % (
            n(x - 0.9), n(y + 0.5), n(x + 0.9), n(y + 0.5)))
    return ''.join(s)


def arm(side, a, length=1.0, hold='', tool='', dx=0.0, ay=AY):
    sx = CX + side * AX + dx
    tip = (0, ARM_LEN * length)
    s = ['<g transform="translate(%s %s) scale(%s 1) rotate(%s)">' % (n(sx), n(ay), side, n(-a))]
    s.append(tool)
    s.append('<g transform="scale(1 %s)"><path d="%s" fill="url(#gArm)" stroke="%s" stroke-width="1.3" stroke-linejoin="round"/>' % (n(length), ARM, OUT))
    s.append('<path d="M-0.7 7.7v0.9M0.7 7.7v0.9" stroke="#5b3820" stroke-width="0.5" stroke-linecap="round"/>')
    s.append('<path d="M-1.7 0Q-2.1 2.6 -1.4 5" stroke="#e2b384" stroke-width="0.7" fill="none" stroke-linecap="round" opacity="0.7"/></g>')
    if hold:
        s.append('<g transform="translate(%s %s) rotate(%s) scale(%s 1)">%s</g>' % (n(tip[0]), n(tip[1]), n(a), side, hold))
    s.append('</g>')
    return ''.join(s)


def aim(side, tx, ty, ay=AY):
    """(angle, length) that puts the paw on (tx, ty)."""
    vx, vy = (tx - (CX + side * AX)) * side, ty - ay
    return math.degrees(math.atan2(vx, vy)), clamp(math.hypot(vx, vy) / ARM_LEN, 0.75, 1.35)


def capy(p):
    bsh = math.sin(math.radians(p.body_turn))
    back_r = p.body_turn > 8
    s = [ears(p)]
    if back_r:
        s.append(arm(1, p.ar, p.ar_len, p.hold_r, p.tool_r, dx=-1.5 * bsh, ay=p.ay))
    s.append(feet(p))
    s.append('<path d="%s" fill="url(#gBody)"/>' % BODY)
    s.append('<g clip-path="url(#cBody)">')
    s.append('<ellipse cx="%s" cy="52.4" rx="11.6" ry="6.6" fill="url(#gBelly)"/>' % n(32 + 6 * bsh))
    s.append('<ellipse cx="25" cy="27" rx="4.2" ry="1.8" transform="rotate(-22 25 27)" fill="#fff" opacity="0.22"/>')
    s.append('<path d="M15.6 46Q16.4 52.6 21 56" stroke="#7a4a2b" stroke-width="1.2" fill="none" opacity="0.25" stroke-linecap="round"/>')
    s.append(face(p))
    s.append(p.clip_in)
    s.append('</g>')
    s.append('<path d="%s" fill="none" stroke="%s" stroke-width="1.6" stroke-linejoin="round"/>' % (BODY, OUT))
    s.append(hair(p))
    s.append(p.mid)
    s.append(arm(-1, p.al, p.al_len, '', dx=5 * bsh, ay=p.ay))
    if not back_r:
        s.append(arm(1, p.ar, p.ar_len, p.hold_r, p.tool_r, ay=p.ay))
    s.append(p.hat)
    s.append(p.front_in)
    tr = 'translate(%s %s) rotate(%s) scale(%s %s) translate(%s %s)' % (
        n(CX + p.dx), n(FY + p.dy), n(p.rot), n(p.sx), n(p.sy), n(-CX), n(-FY))
    return '<g transform="%s">%s</g>' % (tr, ''.join(s))


def scene(p, back='', front=''):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">' + DEFS +
            back + capy(p) + front + '</svg>')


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


def thought(t):
    s = [outlined(['circle cx="46.8" cy="21" r="1.2"'], '#fff', 1.1),
         outlined(['circle cx="49.2" cy="17" r="1.8"'], '#fff', 1.1)]
    b = 1 + 0.03 * osc(t)
    s.append('<g transform="translate(54.2 9.6) scale(%s) translate(-54.2 -9.6)">' % n(b))
    s.append(outlined(['circle cx="50" cy="10.6" r="4.1"', 'circle cx="54.4" cy="7.6" r="4.7"',
                       'circle cx="58.7" cy="10.4" r="3.9"', 'circle cx="54.2" cy="12.6" r="3.9"'], '#fff', 1.2))
    for k in range(3):
        up = max(0.0, math.sin(2 * math.pi * (t - k / 5.0)))
        s.append('<circle cx="%s" cy="%s" r="1.05" fill="%s"/>' % (n(51.2 + 3 * k), n(10.4 - 1.1 * up), '#8a6a52' if up < 0.3 else '#e8962c'))
    s.append('</g>')
    return ''.join(s)


def laptop(glow=1.0):
    return ('<path d="M20.6 56.6L43.4 56.6L42 49.8Q41.8 48.8 40.8 48.8L23.2 48.8Q22.2 48.8 22 49.8Z" fill="url(#gLid)" stroke="%s" stroke-width="1.3" stroke-linejoin="round"/>'
            '<path d="M23.4 49.5L40.6 49.5" stroke="#c9f6ff" stroke-width="0.7" stroke-linecap="round" opacity="%s"/>'
            '%s'
            '<rect x="17" y="55.8" width="30" height="2.9" rx="1.4" fill="url(#gDeck)" stroke="%s" stroke-width="1.2"/>'
            '<path d="M18.6 56.5H45.4" stroke="#fff" stroke-width="0.5" opacity="0.7"/>') % (
        OUT, n(0.5 + 0.5 * glow), sparkle(32, 52.8, 1.5, 0.9, '#e8f4ff'), OUT)


def hard_hat():
    return ('<path d="M20.4 26.6C20.4 18.8 25.6 15.4 32 15.4C38.4 15.4 43.6 18.8 43.6 26.6Z" fill="url(#gHat)" stroke="%s" stroke-width="1.3" stroke-linejoin="round"/>'
            '<path d="M30.6 15.9Q32 15.6 33.4 15.9L33.4 26.4L30.6 26.4Z" fill="#ffe98f" opacity="0.9"/>'
            '<path d="M23.4 23.2Q23.8 19.2 27 17.6" stroke="#fff" stroke-width="0.9" fill="none" stroke-linecap="round" opacity="0.7"/>'
            '<ellipse cx="32" cy="26.7" rx="13.6" ry="1.9" fill="#f6b432" stroke="%s" stroke-width="1.2"/>') % (OUT, OUT)


def towel(rot=-6, dy=0.0):
    return ('<g transform="translate(32.4 %s) rotate(%s)">'
            '<rect x="-7.6" y="-2.4" width="15.2" height="4.8" rx="1.8" fill="#fdf8ee" stroke="%s" stroke-width="1.2"/>'
            '<path d="M-7.2 -0.6H7.2M-7.2 0.9H7.2" stroke="#7cc0e8" stroke-width="0.8"/>'
            '<path d="M-5.8 -1.6H4.6" stroke="#fff" stroke-width="0.6" stroke-linecap="round"/>'
            '<path d="M7.4 -1.4q1.4 1.2 0 2.6" stroke="%s" stroke-width="0.8" fill="#f1e7d6"/></g>') % (n(20.8 + dy), n(rot), OUT, OUT)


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


def melon(bites):
    """A watermelon slice, tip up, centred at 0,0 (about 10 x 8). bites 0..3 eat it from the tip."""
    if bites >= 3:
        return ('<path d="M-5 1.4Q0 4.2 5 1.4" stroke="%s" stroke-width="2.6" fill="none" stroke-linecap="round"/>'
                '<path d="M-5 1.4Q0 4.2 5 1.4" stroke="#5fb34f" stroke-width="1.2" fill="none" stroke-linecap="round"/>') % OUT
    holes = ''
    if bites >= 1:
        holes += 'M2.2 -5A2.2 2.2 0 1 0 -2.2 -5A2.2 2.2 0 1 0 2.2 -5Z'
    if bites >= 2:
        holes += 'M1.2 -2.6A2.2 2.2 0 1 0 -3.2 -2.6A2.2 2.2 0 1 0 1.2 -2.6ZM3.6 -2.2A2 2 0 1 0 -0.4 -2.2A2 2 0 1 0 3.6 -2.2Z'
    cid = 'cMelon%d' % bites
    s = ['<clipPath id="%s"><path clip-rule="evenodd" d="M-9 -9H9V9H-9Z%s"/></clipPath>' % (cid, holes)]
    s.append('<g clip-path="url(#%s)">' % cid)
    s.append('<path d="M-5 1.4L0 -5.6L5 1.4Q0 4.2 -5 1.4Z" fill="#f2554f" stroke="%s" stroke-width="1.1" stroke-linejoin="round"/>' % OUT)
    s.append('<path d="M-4.3 1.5Q0 3.6 4.3 1.5" stroke="#fff3e0" stroke-width="0.9" fill="none"/>')
    s.append('<path d="M-5 1.4Q0 4.2 5 1.4" stroke="#5fb34f" stroke-width="1.4" fill="none" stroke-linecap="round"/>')
    for x, y in ((-1.6, -0.6), (1.6, -0.6), (0, -2.6), (0, 0.6)):
        s.append('<ellipse cx="%s" cy="%s" rx="0.35" ry="0.55" fill="%s"/>' % (n(x), n(y), OUT))
    s.append('<path d="M-2.2 -1.6L-0.8 -3.8" stroke="#fff" stroke-width="0.6" stroke-linecap="round" opacity="0.6"/>')
    s.append('</g>')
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


def steam(x, y, h, op, ph):
    pts = []
    for k in range(9):
        q = k / 8.0
        pts.append('%s %s' % (n(x + 1.3 * math.sin(q * 5 + ph)), n(y - h * q)))
    d = 'M' + ' L'.join(pts)
    return ('<path d="%s" stroke="#fff" stroke-width="2.2" fill="none" stroke-linecap="round" opacity="%s"/>'
            '<path d="%s" stroke="#a9b9c8" stroke-width="0.5" fill="none" stroke-linecap="round" opacity="%s"/>') % (d, n(op * 0.9), d, n(op * 0.5))


def tub_back():
    return ('<ellipse cx="32" cy="46" rx="21" ry="3.6" fill="#7a4a28" stroke="%s" stroke-width="1.3"/>') % OUT


def tub_front(t):
    s = ['<ellipse cx="32" cy="46.2" rx="19.8" ry="2.7" fill="url(#gWater)" opacity="0.92"/>']
    s.append('<path d="M%s 45.6q2 -0.8 4 0M%s 46.6q2 -0.8 4 0" stroke="#fff" stroke-width="0.6" fill="none" stroke-linecap="round" opacity="0.9"/>' % (
        n(16 + 2 * osc(t)), n(42 - 2 * osc(t))))
    s.append('<path d="M11 46Q32 52.4 53 46L50.4 58.4Q32 60.6 13.6 58.4Z" fill="url(#gWood)" stroke="%s" stroke-width="1.3" stroke-linejoin="round"/>' % OUT)
    for x in (19, 25.5, 32, 38.5, 45):
        s.append('<path d="M%s %s L%s 59.2" stroke="#8a5530" stroke-width="0.55" opacity="0.7"/>' % (n(x), n(49.6 + 0.8 * (1 - abs(x - 32) / 13)), n(x + (x - 32) * -0.08)))
    s.append('<path d="M12.2 50.4Q32 56.4 51.8 50.4M13 55.2Q32 60.6 51 55.2" stroke="%s" stroke-width="1.6" fill="none"/>' % OUT)
    s.append('<path d="M12.2 50.4Q32 56.4 51.8 50.4M13 55.2Q32 60.6 51 55.2" stroke="#9aa3b3" stroke-width="0.8" fill="none"/>')
    s.append('<path d="M14.6 47.8Q32 52.6 49.4 47.8" stroke="#f0c08a" stroke-width="0.6" fill="none" opacity="0.8"/>')
    return ''.join(s)


def yuzu(x, y):
    return ('<circle cx="%s" cy="%s" r="2.2" fill="url(#gYuzu)" stroke="%s" stroke-width="0.9"/>'
            '<path d="M%s %s q1.2 -1.4 2.4 -0.6q-1 1 -2.4 0.6Z" fill="#7cc46a" stroke="%s" stroke-width="0.5"/>') % (
        n(x), n(y), OUT, n(x - 0.2), n(y - 2), OUT)


# ---------------------------------------------------------------- animations

def a_idle():
    out = []
    for i in range(16):
        t = (i % 8) / 8.0
        b = breath(t)
        ear = (0.0, 0.0)
        if i == 5:
            ear = (-14.0, 0.0)
        elif i == 6:
            ear = (6.0, 0.0)
        out.append(scene(Pose(sy=1 + 0.018 * b, sx=1 + 0.008 * b, tuft=4 * math.sin(2 * math.pi * (t - 0.15)),
                              al=10 + 2 * b, ar=10 + 2 * b, ears=ear, eyes='blink' if i == 12 else 'content')))
    return out


def a_look():
    turns = [0, -10, -20, -20, -20, -20, -10, 4, 16, 20, 20, 20, 10, 0]
    out = []
    prev = 0
    for t in turns:
        d = t - prev
        out.append(scene(Pose(turn=t, look=(clamp(t / 20.0, -1, 1), 0), tuft=-d * 0.5, ears=(-d * 0.6, -d * 0.6),
                              eyes='open' if abs(t) > 12 else 'content')))
        prev = t
    return out


def a_stretch():
    ks = [0, 0.3, 0.65, 0.9, 1, 1, 1, 0.85, 0.55, 0.25, 0.08, 0]
    out = []
    for i, k in enumerate(ks):
        out.append(scene(Pose(sy=1 + 0.055 * k, sx=1 - 0.025 * k, al=10 + 150 * k, ar=10 + 150 * k,
                              eyes='happy' if k > 0.5 else 'content', mouth='yawn' if k > 0.95 else 'closed',
                              tuft=-8 * k + (3 if 0 < i < 4 else 0), blush=0.5 + 0.3 * k, ears=(-10 * k, 10 * k))))
    return out


def a_thinking():
    out = []
    for i in range(10):
        t = i / 10.0
        a, ln = aim(1, 36.6 + 0.4 * osc(t * 2), 46.6 + 0.4 * osc(t * 2))
        out.append(scene(Pose(turn=-8, rot=-1.5, look=(-0.6, -1.0), ar=a, ar_len=ln, tuft=2 * osc(t),
                              eyes='open', brows='up' if i % 5 < 2 else None, ears=(3 * osc(t), 0)),
                         front=thought(t)))
    return out


def a_working():
    out = []
    ay = 44
    for i in range(8):
        t = i / 8.0
        up_l = max(0.0, osc(t * 2))
        up_r = max(0.0, -osc(t * 2))
        al, ll = aim(-1, 26, 52.6 - 3 * up_l, ay=ay)
        ar, lr = aim(1, 38, 52.6 - 3 * up_r, ay=ay)
        taps = ''
        for side, up in ((-1, up_l), (1, up_r)):
            if up < 0.2:
                x = 32 + side * 7.6
                taps += '<path d="M%s 47l%s -1.6M%s 46.6l0 -1.9" stroke="%s" stroke-width="0.7" stroke-linecap="round" opacity="0.75"/>' % (
                    n(x + side * 1.2), n(side * 0.9), n(x - side * 0.6), OUT)
        out.append(scene(Pose(al=al, al_len=ll, ar=ar, ar_len=lr, ay=ay, look=(0, 1.0), eyes='open', dy=0.25 * (up_l + up_r),
                              clip_in=glow_on_face(), tuft=1.5 * osc(t * 2)),
                         front=laptop(0.6 + 0.4 * up_l) + taps))
    return out


def a_building():
    angles = [142, 142, 118, 82, 48, 51, 66, 94, 118, 136]
    out = []
    for i, a in enumerate(angles):
        hit = i in (4, 5)
        front = block(48.6, 51.8 if not hit else 52.3, 12, '#5aa9e6', h=6.6 if not hit else 6.1)
        if i == 4:
            front += sparkle(49.2, 47.4, 2) + sparkle(61.4, 48.2, 1.6) + sparkle(59.6, 43.4, 1.2)
        if i == 5:
            front += sparkle(48.8, 46.2, 1.3, 0.7) + sparkle(61.6, 47, 1.1, 0.6)
        out.append(scene(Pose(ar=a, ar_len=1, tool_r=hammer(), al=16, hat=hard_hat(), brows='angry', eyes='open',
                              look=(0.9, 0.6), dy=0.5 if hit else 0, sy=0.985 if hit else 1, tuft=0, mouth='flat',
                              front_in=drop(18.6, 29.4, 0.9, 0.9)),
                         front=front))
    return out


def a_juggling():
    items = [paper, screen, leaf_item]
    out = []
    for i in range(12):
        t = i / 12.0
        front = ''
        for k, f in enumerate(items):
            ang = 2 * math.pi * (t + k / 3.0)
            x = 32 + 17 * math.cos(ang)
            y = 12.4 - 6.4 * math.sin(ang)
            front += '<g transform="translate(%s %s) scale(1.3)">%s</g>' % (n(x), n(y), f(math.degrees(ang) * 0.6))
        lx = math.cos(2 * math.pi * t)
        out.append(scene(Pose(al=132 + 22 * osc(t), ar=132 - 22 * osc(t), look=(lx, -1.0), eyes='open', mouth='small',
                              dy=-0.5 * abs(osc(t)), tuft=3 * osc(t + 0.2), ears=(4 * osc(t), -4 * osc(t))), front=front))
    return out


def a_sweeping():
    out = []
    for i in range(10):
        t = i / 10.0
        ang = 15 * osc(t)
        gx, gy = 13 + 1.4 * osc(t), 48.8
        al, ll = aim(-1, gx, gy)
        ra = math.radians(ang)
        bx = gx - math.sin(ra) * 9.8
        dust = ''
        for k in range(2):
            q = (t * 2 + k * 0.5) % 1.0
            dust += puff(bx - 1.5 - 4.5 * q, 57.4 - 2.6 * q, 1.3 + 1.1 * q, clamp(1 - q, 0, 0.85), '#efe8da')
        out.append(scene(Pose(al=al, al_len=ll, ar=-16, rot=-1.5 + 1.5 * osc(t), turn=-12, look=(-0.9, 0.9),
                              eyes='content', mouth='closed', tuft=3 * osc(t - 0.15), mid=broom(gx, gy, ang),
                              ears=(2 * osc(t - 0.2), 2 * osc(t - 0.2))), front=dust))
    return out


def a_notification():
    out = []
    for i in range(10):
        t = i / 10.0
        out.append(scene(Pose(ar=150 + 22 * osc(t * 2), al=14, rot=-2, dy=-0.9 * abs(osc(t)),
                              eyes='open', brows='up', mouth='open', look=(-0.2, -0.2), blush=0.7, tuft=4 * osc(t - 0.1),
                              ears=(-6, 6)),
                         front=bang_bubble(1 + 0.07 * abs(osc(t)))))
    return out


def a_attention():
    dys = [0, -2.5, -6, -7.5, -7.5, -6, -2.5, 0, 0, 0]
    sxs = [1.07, 0.96, 0.97, 1, 1, 1, 0.98, 1.08, 1.02, 1]
    sys_ = [0.92, 1.06, 1.04, 1, 1, 1, 1.03, 0.92, 0.98, 1]
    arms = [30, 150, 165, 150, 165, 150, 140, 60, 110, 140]
    out = []
    for i in range(10):
        t = i / 10.0
        e = 10 if i in (1, 2) else (-10 if i in (7, 8) else 0)
        out.append(scene(Pose(dy=dys[i], sx=sxs[i], sy=sys_[i], al=arms[i], ar=arms[i], eyes='happy', mouth='smile',
                              blush=0.9, tuft=-10 if i in (1, 2) else (8 if i in (7, 8) else 0), ears=(-e, e),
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
            smoke += puff(36 + 6 * q + 1.5 * math.sin(q * 6), 19 - 13 * q, 1.9 + 2.6 * q, clamp(1.2 - q, 0, 0.95))
        out.append(scene(Pose(eyes='dizzy', spin=i * 36, rot=3 * osc(t), al=22, ar=22, sy=0.98, mouth='small', blush=0.2,
                              tuft=-14 + 4 * osc(t), ears=(18, -18), front_in=drop(46.4, 29, 0.9)),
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
            zs += zee(44 + 12 * q, 20 - 14 * q, 0.55 + 0.6 * q, clamp(min(q * 5, (1 - q) * 3), 0, 1))
        out.append(scene(Pose(eyes='closed', sy=0.975 + 0.028 * b, sx=1 + 0.012 * b, fdy=0.6, al=6, ar=6,
                              tuft=10 + 2 * b, blush=0.45, bubble=0.6 + 1.9 * b, ears=(14, -14),
                              hat=towel(-6, 0.3)), front=zs))
    return out


def a_waking():
    frames = [
        dict(eyes='closed', fdy=0.6, tuft=10, al=6, ar=6, bubble=2.5, ears=(14, -14)),
        dict(eyes='closed', fdy=0.6, tuft=10, al=6, ar=6, bubble=0, ears=(14, -14), front_in=sparkle(37.6, 40.4, 1.6, 0.9, '#cfefff')),
        dict(eyes='half', fdy=0.4, tuft=6, al=30, ar=30, sy=1.02, ears=(4, -4)),
        dict(eyes='squint', mouth='yawn', tuft=-4, al=120, ar=120, sy=1.05, sx=0.98, ears=(-10, 10)),
        dict(eyes='squint', mouth='yawn', tuft=-8, al=158, ar=158, sy=1.06, sx=0.975, ears=(-14, 14)),
        dict(eyes='squint', mouth='yawn', tuft=-8, al=162, ar=162, sy=1.06, sx=0.975, ears=(-14, 14)),
        dict(eyes='happy', mouth='small', tuft=-2, al=90, ar=90, sy=1.02),
        dict(eyes='blink', tuft=4, al=20, ar=20, sy=0.98, sx=1.02),
        dict(eyes='half', tuft=2, al=10, ar=None),
        dict(eyes='content', tuft=0, al=10, ar=None),
        dict(eyes='open', tuft=-3, al=10, ar=10, blush=0.7, ears=(-8, 8)),
        dict(eyes='content', tuft=0, al=10, ar=10),
    ]
    out = []
    for f in frames:
        if f.get('ar', 0) is None:
            a, ln = aim(1, 38.4, 35.6)
            f['ar'], f['ar_len'] = a, ln
        f.setdefault('hat', towel(-6, 0.3))
        out.append(scene(Pose(**f)))
    return out


def a_tap(side):
    rots = [5, 9, 8, 4, 1]
    out = []
    for i, r in enumerate(rots):
        k = -side
        out.append(scene(Pose(rot=k * r, dx=k * r * 0.12, eyes='squint' if i < 4 else 'open',
                              mouth='small' if 1 <= i <= 2 else 'closed', blush=0.8,
                              al=40 if side < 0 and i < 3 else 10, ar=40 if side > 0 and i < 3 else 10,
                              tuft=-k * r * 1.2, look=(k * 0.5, 0), ears=(-k * r * 1.5, -k * r * 1.5))))
    return out


def a_tickle():
    rots = [-6, 6, -7, 7, -6, 5, -3, 0]
    out = []
    for i, r in enumerate(rots):
        marks = ''
        for side in (-1, 1):
            x = 32 + side * 20.5
            marks += '<path d="M%s 36q%s 3 0 6M%s 33q%s 5 0 11" stroke="%s" stroke-width="0.8" fill="none" stroke-linecap="round" opacity="0.7"/>' % (
                n(x), n(side * 1.3), n(x + side * 2), n(side * 1.8), OUT)
        out.append(scene(Pose(rot=r, dy=-0.8 * (i % 2), eyes='happy', mouth='smile', blush=0.95,
                              al=40 + 25 * (i % 2), ar=65 - 25 * (i % 2), tuft=-r * 1.4, ears=(-r * 1.5, -r * 1.5)),
                         back=marks if i < 7 else '',
                         front=sparkle(50, 22, 1.4, 0.9) if i % 2 == 0 and i < 6 else sparkle(14, 24, 1.2, 0.9) if i < 6 else ''))
    return out


def a_annoyed():
    ks = [0.4, 0.8, 1, 1, 1, 1, 1, 1, 0.8, 0.6]
    out = []
    for i, k in enumerate(ks):
        fx = ''
        if 2 <= i <= 8:
            fx += vein(45, 24.6, 0.8 + 0.15 * (i % 2))
        if 3 <= i <= 7:
            q = ((i - 3) % 3) / 3.0
            fx += puff(12 - 3 * q, 30 - 3 * q, 1.2 + q, 0.9 - 0.4 * q, '#ffffff') + puff(52 + 3 * q, 30 - 3 * q, 1.2 + q, 0.9 - 0.4 * q, '#ffffff')
        al, ll = aim(-1, 37.4, 50.6)
        ar, lr = aim(1, 26.6, 51)
        out.append(scene(Pose(sx=1 + 0.03 * k, sy=1 + 0.012 * k, dx=0.25 * ((-1) ** i) if 3 <= i <= 7 else 0,
                              eyes='angry', brows='angry', mouth='flat', puff=k, blush=0.95, look=(0, 0.2),
                              al=al, al_len=ll, ar=ar, ar_len=lr, tuft=-6 * k, ears=(-12 * k, 12 * k)), front=fx))
    return out


def a_drag():
    out = []
    for i in range(6):
        t = i / 6.0
        out.append(scene(Pose(dy=-1.5, sy=1.035, sx=0.985, al=120 + 18 * osc(t), ar=120 - 18 * osc(t),
                              feet=(2.2 + 1.4 * osc(t), 2.2 - 1.4 * osc(t)), feet_dx=(-0.4, 0.4),
                              eyes='wide', brows='up', mouth='open', tuft=8 * osc(t - 0.2), blush=0.6,
                              ears=(10 * osc(t - 0.25), -10 * osc(t - 0.25)), front_in=drop(47, 28, 0.85))))
    return out


SIDE_BODY = ('M14.2 46.4C12.4 38.6 16.4 31.6 24 30C30 28.8 34.8 26.4 39.8 25C45 23.6 50.2 24.6 52.8 27.8'
             'C55.2 30.8 56 35.4 55.2 38.8C54.5 41.8 51.8 43.6 48.6 43.8C46.8 44 45.8 45.6 45.2 48'
             'C44 53.4 38.2 55.8 30.2 55.8C22.2 55.8 16 54.2 14.2 46.4Z')


def side_leg(x, swing, near, lift):
    """A short stubby leg hanging from (x, 50.5), swung by `swing` degrees, foot lifted by `lift`."""
    fill = 'url(#gArm)' if near else '#87542f'
    b = 7.9 - lift
    return ('<g transform="translate(%s 50.5) rotate(%s)"><path d="M-2.2 -2.5V%s Q-2.2 %s 0 %s Q2.2 %s 2.2 %s V-2.5Z" fill="%s" stroke="%s" stroke-width="1.25" stroke-linejoin="round"/>'
            '<path d="M-1.9 %s Q0 %s 1.9 %s" stroke="#5b3820" stroke-width="0.9" fill="none" stroke-linecap="round" opacity="0.8"/></g>') % (
        n(x), n(swing), n(b - 2.4), n(b), n(b), n(b), n(b - 2.4), fill, OUT, n(b - 1.3), n(b - 0.5), n(b - 1.3))


def capy_side(t):
    """Side view (facing right) for walking: four little legs in a diagonal gait."""
    s = osc(t)
    c = math.cos(2 * math.pi * t)
    bob = -0.6 * abs(c) + 0.6
    swing_a, swing_b = 16 * s, -16 * s
    lift_a, lift_b = 1.2 * max(0.0, c), 1.2 * max(0.0, -c)
    out = []
    # far legs (behind the body), then the ear
    out.append(side_leg(22.4, swing_b, False, lift_b) + side_leg(41.4, swing_a, False, lift_a))
    body = ['<path d="%s" fill="url(#gBody)"/>' % SIDE_BODY,
            '<clipPath id="cSide"><path d="%s"/></clipPath><g clip-path="url(#cSide)">' % SIDE_BODY,
            '<ellipse cx="29" cy="55.2" rx="12.4" ry="3.6" fill="url(#gBelly)"/>',
            '<ellipse cx="52.2" cy="35.4" rx="5" ry="7.4" fill="url(#gMuzzle)" stroke="#5b3820" stroke-width="0.9"/>',
            '<path d="M49.4 29.6Q51.6 28.6 53.6 30" stroke="#c99263" stroke-width="0.9" fill="none" stroke-linecap="round" opacity="0.8"/>',
            '<ellipse cx="25" cy="33.6" rx="5" ry="1.6" transform="rotate(-14 25 33.6)" fill="#fff" opacity="0.2"/>',
            '<ellipse cx="46.4" cy="37.4" rx="2.2" ry="1.2" fill="%s" opacity="0.5"/>' % BLUSH,
            '</g>',
            '<path d="%s" fill="none" stroke="%s" stroke-width="1.6" stroke-linejoin="round"/>' % (SIDE_BODY, OUT),
            '<path d="M53.4 31.2Q54.4 31.6 54.5 33" stroke="%s" stroke-width="1" fill="none" stroke-linecap="round"/>' % NOSE,
            '<path d="M51.2 39.8Q52.6 40.8 54.2 40" stroke="%s" stroke-width="0.85" fill="none" stroke-linecap="round"/>' % NOSE]
    body.append('<g transform="translate(39.4 26.6) rotate(%s)"><ellipse cx="0" cy="-1.4" rx="2.4" ry="2.6" fill="url(#gEar)" stroke="%s" stroke-width="1.25"/>'
                '<ellipse cx="0.2" cy="-1.6" rx="1.1" ry="1.3" fill="#6b4024"/></g>' % (n(-14 + 6 * osc(t - 0.2)), OUT))
    # eye: content, half closed
    ex, ey = 45.2, 31.2
    body.append('<ellipse cx="%s" cy="%s" rx="1.6" ry="2" fill="%s"/>' % (n(ex + 0.3), n(ey), PUPIL))
    body.append('<circle cx="%s" cy="%s" r="0.65" fill="#fff"/>' % (n(ex - 0.2), n(ey - 0.6)))
    body.append('<path d="M%s %s Q%s %s %s %s Z" fill="%s"/>' % (n(ex - 2.2), n(ey + 0.3), n(ex + 0.3), n(ey - 4), n(ex + 2.6), n(ey + 0.3), LID))
    body.append('<path d="M%s %s Q%s %s %s %s" stroke="%s" stroke-width="1.1" fill="none" stroke-linecap="round"/>' % (
        n(ex - 2.1), n(ey + 0.5), n(ex + 0.3), n(ey - 0.7), n(ex + 2.5), n(ey + 0.5), OUT))
    body.append('<g transform="translate(41.4 25.2) rotate(%s)"><path d="M-1.3 0.2Q-1.9 -1.2 -1.5 -2.1M0 0Q0 -1.6 0.5 -2.5M1.3 0.2Q2 -0.9 2.6 -1.3" stroke="%s" stroke-width="0.95" fill="none" stroke-linecap="round"/></g>' % (
        n(-4 * osc(t - 0.15)), OUT))
    out.append(''.join(body))
    # near legs (in front)
    out.append(side_leg(19.4, swing_a, True, lift_a) + side_leg(38.4, swing_b, True, lift_b))
    tilt = 1.2 * s
    return '<g transform="translate(0 %s) rotate(%s 32 58)">%s</g>' % (n(bob), n(tilt), ''.join(out))


def a_walk():
    out = []
    for i in range(8):
        t = i / 8.0
        out.append('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">' + DEFS +
                   capy_side(t) + '</svg>')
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
            notes += note(32 + side * (20 + 4 * q), 30 - 16 * q, 0.9 + 0.2 * q, clamp(min(q * 5, (1 - q) * 3), 0, 1), cols[k])
        out.append(scene(Pose(rot=7 * s, dx=1.4 * s, dy=-1.2 * abs(s), al=95 + 55 * s, ar=95 - 55 * s,
                              eyes='happy', mouth='smile' if i % 3 != 2 else 'small', blush=0.85,
                              tuft=-9 * osc(t - 0.12), feet=(-1.0 * max(0.0, -s), -1.0 * max(0.0, s)),
                              ears=(-8 * osc(t - 0.15), -8 * osc(t - 0.15))),
                         front=notes))
    return out


def a_eat():
    #        bites, mouth, eyes, lift
    plan = [(0, 'closed', 'open', 0), (0, 'closed', 'open', 1.8), (0, 'open', 'open', 2.6), (1, 'chew', 'happy', 1.8),
            (1, 'closed', 'happy', 1.6), (1, 'open', 'content', 2.8), (2, 'chew', 'happy', 2), (2, 'closed', 'happy', 1.8),
            (2, 'open', 'content', 3), (3, 'chew', 'happy', 1.6), (3, 'closed', 'happy', 0.6), (3, 'closed', 'happy', 0)]
    out = []
    ay = 44
    for i, (k, m, e, lift) in enumerate(plan):
        y = 53 - lift
        al, ll = aim(-1, 26, y - 0.4, ay=ay)
        ar, lr = aim(1, 38, y - 0.4, ay=ay)
        food = '<g transform="translate(32 %s) scale(1.45)">%s</g>' % (n(y), melon(k))
        out.append(scene(Pose(al=al, al_len=ll, ar=ar, ar_len=lr, ay=ay, mid=food, mouth=m, eyes=e, look=(0, 1.0),
                              blush=0.95 if e == 'happy' else 0.6, dy=0.3 if m == 'chew' else 0,
                              tuft=3 if m == 'chew' else 0, ears=(-6, 6) if m == 'chew' else (0, 0))))
    return out


def a_special():
    out = []
    pops = [0.55, 1.08]
    for i in range(12):
        t = i / 12.0
        s = 1.0 if i >= 2 else pops[i]
        bob = 0.5 * osc(t * 2) if i >= 2 else 0
        st = ''
        for k in range(3):
            q = (t + k / 3.0) % 1.0
            x = [14.5, 49.5, 22][k]
            st += steam(x + 2 * q, 44 - 4 * q, 10 + 6 * q, clamp(min(q * 4, (1 - q) * 2.2), 0, 1) * (1 if i >= 2 else 0.4), q * 6 + k)
        tub = '<g transform="translate(32 58.6) scale(%s) translate(-32 -58.6)">%%s</g>' % n(s)
        back = st + tub % tub_back()
        front = tub % (tub_front(t) + yuzu(20 + 1.6 * osc(t), 45.6 + 0.4 * osc(t * 2)))
        if i < 2:
            front += sparkle(10, 40, 2, 1) + sparkle(54, 38, 1.6, 1)
        out.append(scene(Pose(dy=3 + bob, eyes='happy' if i >= 3 else 'content', mouth='smile' if i in (4, 5, 6) else 'closed',
                              blush=0.95, al=78, ar=78, al_len=1.15, ar_len=1.15, tuft=2 * osc(t), hat=towel(-6, 0),
                              ears=(4 * osc(t), -4 * osc(t))), back=back, front=front))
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

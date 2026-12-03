"""
Tiny PNG reader / writer (Python standard library only), enough for pet sheets and frames.

    w, h, px = read('frame.png')      # px: bytearray, RGBA, row after row
    write('sheet.png', w, h, px)      # RGBA, 8 bits
    w, h = size('frame.png')          # from the header only

Reads 8-bit greyscale, grey+alpha, RGB, RGBA and palette pictures (palette also at 1, 2 and 4 bits); not interlaced ones.
"""
import struct
import zlib

SIGNATURE = b'\x89PNG\r\n\x1a\n'


def _chunks(data):
    if data[:8] != SIGNATURE:
        raise ValueError('not a PNG')
    p = 8
    while p + 8 <= len(data):
        n = struct.unpack('>I', data[p:p + 4])[0]
        kind = data[p + 4:p + 8]
        yield kind, data[p + 8:p + 8 + n]
        p += 12 + n
        if kind == b'IEND':
            return


def size(path):
    with open(path, 'rb') as f:
        head = f.read(32)
    if head[:8] != SIGNATURE or head[12:16] != b'IHDR':
        raise ValueError('%s is not a PNG' % path)
    return struct.unpack('>II', head[16:24])


def read(path):
    with open(path, 'rb') as f:
        data = f.read()
    ihdr = None
    palette = b''
    trns = b''
    idat = []
    for kind, body in _chunks(data):
        if kind == b'IHDR':
            ihdr = body
        elif kind == b'PLTE':
            palette = body
        elif kind == b'tRNS':
            trns = body
        elif kind == b'IDAT':
            idat.append(body)
        elif kind in (b'acTL', b'fcTL', b'fdAT'):
            raise ValueError('%s is an animated PNG: give one frame per file' % path)
    if ihdr is None:
        raise ValueError('%s has no header' % path)
    w, h, depth, ctype, _, _, interlace = struct.unpack('>IIBBBBB', ihdr)
    if interlace:
        raise ValueError('%s is interlaced: save it without interlacing' % path)
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(ctype)
    if channels is None:
        raise ValueError('%s: unknown colour type %d' % (path, ctype))
    if depth != 8 and not (ctype == 3 and depth in (1, 2, 4)):
        raise ValueError('%s: %d-bit pictures are not supported (save as 8-bit)' % (path, depth))
    raw = zlib.decompress(b''.join(idat))
    bpp = max(1, channels * depth // 8)
    stride = (w * channels * depth + 7) // 8
    rows = []
    prev = bytearray(stride)
    p = 0
    for _ in range(h):
        ftype = raw[p]
        line = bytearray(raw[p + 1:p + 1 + stride])
        p += 1 + stride
        if ftype == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 255
        elif ftype == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 255
        elif ftype == 3:
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 255
        elif ftype == 4:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                pa = abs(b - c)
                pb = abs(a - c)
                pc = abs(a + b - 2 * c)
                pr = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
                line[i] = (line[i] + pr) & 255
        rows.append(line)
        prev = line
    out = bytearray(w * h * 4)
    o = 0
    for line in rows:
        if ctype == 6:
            out[o:o + w * 4] = line
            o += w * 4
            continue
        for x in range(w):
            if ctype == 2:
                r, g, b = line[x * 3:x * 3 + 3]
                a = 255
                if len(trns) == 6 and (r, g, b) == (trns[1], trns[3], trns[5]):
                    a = 0
            elif ctype == 0:
                r = g = b = line[x]
                a = 0 if len(trns) == 2 and line[x] == trns[1] else 255
            elif ctype == 4:
                r = g = b = line[x * 2]
                a = line[x * 2 + 1]
            else:
                if depth == 8:
                    idx = line[x]
                else:
                    per = 8 // depth
                    byte = line[x // per]
                    shift = 8 - depth * (x % per + 1)
                    idx = (byte >> shift) & ((1 << depth) - 1)
                r, g, b = palette[idx * 3:idx * 3 + 3] if idx * 3 + 2 < len(palette) else (0, 0, 0)
                a = trns[idx] if idx < len(trns) else 255
            out[o:o + 4] = bytes((r, g, b, a))
            o += 4
    return w, h, out


def write(path, w, h, px):
    """RGBA rows; each row picks the cheaper of the None / Sub / Up filters."""
    stride = w * 4
    raw = bytearray()
    prev = bytes(stride)
    for y in range(h):
        line = px[y * stride:(y + 1) * stride]
        sub = bytearray(stride)
        sub[:4] = line[:4]
        for i in range(4, stride):
            sub[i] = (line[i] - line[i - 4]) & 255
        up = bytearray((line[i] - prev[i]) & 255 for i in range(stride))
        best = min(((0, line), (1, sub), (2, up)), key=lambda c: sum(v if v < 128 else 256 - v for v in c[1]))
        raw.append(best[0])
        raw += best[1]
        prev = line

    def chunk(kind, body):
        return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body) & 0xffffffff)

    data = SIGNATURE + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)) + \
        chunk(b'IDAT', zlib.compress(bytes(raw), 9)) + chunk(b'IEND', b'')
    with open(path, 'wb') as f:
        f.write(data)


def bounds(w, h, px):
    """The smallest box (left, top, right, bottom; right/bottom exclusive) holding every pixel that isn't see-through."""
    l, t, r, b = w, h, -1, -1
    for y in range(h):
        row = px[y * w * 4:(y + 1) * w * 4]
        for x in range(w):
            if row[x * 4 + 3]:
                if x < l:
                    l = x
                if x > r:
                    r = x
                if y < t:
                    t = y
                b = y
    return None if r < 0 else (l, t, r + 1, b + 1)


def crop(w, h, px, box):
    l, t, r, b = box
    out = bytearray()
    for y in range(t, b):
        out += px[(y * w + l) * 4:(y * w + r) * 4]
    return r - l, b - t, out


def scale(w, h, px, nw, nh):
    """Box-filtered resize (good for shrinking)."""
    out = bytearray(nw * nh * 4)
    for y in range(nh):
        y0 = y * h // nh
        y1 = max(y0 + 1, (y + 1) * h // nh)
        for x in range(nw):
            x0 = x * w // nw
            x1 = max(x0 + 1, (x + 1) * w // nw)
            acc = [0, 0, 0, 0]
            n = 0
            for yy in range(y0, y1):
                base = yy * w * 4
                for xx in range(x0, x1):
                    i = base + xx * 4
                    a = px[i + 3]
                    acc[0] += px[i] * a
                    acc[1] += px[i + 1] * a
                    acc[2] += px[i + 2] * a
                    acc[3] += a
                    n += 1
            o = (y * nw + x) * 4
            if acc[3]:
                out[o] = acc[0] // acc[3]
                out[o + 1] = acc[1] // acc[3]
                out[o + 2] = acc[2] // acc[3]
            out[o + 3] = acc[3] // n
    return out

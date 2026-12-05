#!/usr/bin/env python3
"""
Checks every pet, makes its store picture and download, and writes index.json (what the AntiGem app's Pet Store reads)
and the pet table in README.md.

    python3 tools/build.py            check all pets, then write previews, dist/<id>.zip, index.json and README.md
    python3 tools/build.py --check    only check (exit code 1 on errors); used on pull requests
    python3 tools/build.py --zips     check, then previews and zips only (the publish workflow commits these first)
    python3 tools/build.py --index    index.json and README.md only (downloads pinned to the commit of each zip)
    python3 tools/build.py --pet <folder>   a pet in your own repository: check it and write <folder>/<id>.zip
                                            (community pets, see community/README.md)

A pet is pets/<id>/ with store.json, pack/ (pack.json + sheets) and preview.png (made from the first idle picture when
missing). Errors stop a pet from being published; warnings are only shown. Python 3.8+, nothing else.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import png  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PETS = os.path.join(ROOT, 'pets')
DIST = os.path.join(ROOT, 'dist')
INDEX = os.path.join(ROOT, 'index.json')
README = os.path.join(ROOT, 'README.md')
REPOSITORY = 'SantoshKurmi/antigem_pets'
README_START = '<!-- pets:start -->'
README_END = '<!-- pets:end -->'

PET_ID = re.compile(r'^[a-z0-9]+(-[a-z0-9]+)*$')
SEMVER = re.compile(r'^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?$')
GITHUB = re.compile(r'^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$')
LICENSES = {'CC0-1.0', 'CC-BY-4.0', 'CC-BY-SA-4.0', 'MIT', 'Apache-2.0', 'BSD-2-Clause', 'BSD-3-Clause'}
STATES = ['idle', 'thinking', 'working', 'juggling', 'sweeping', 'notification', 'attention', 'error', 'carrying',
          'sleeping', 'waking']
REACTIONS = ['tapLeft', 'tapRight', 'tickle', 'annoyed', 'drag']
STORE_FIELDS = {'$schema', 'id', 'name', 'version', 'description', 'authors', 'license', 'tags', 'emoji', 'source',
                'min_app', 'nsfw'}
PREVIEW_PX = 256
# the app's import limits (PackLimits)
ZIP_MAX = 64 * 1024 * 1024
SHEET_MAX = 12 * 1024 * 1024
SIDE_MAX = 4096
DECODED_MAX = 24 * 1024 * 1024
FIXED_TIME = (1980, 1, 1, 0, 0, 0)


class Report:
    def __init__(self, pid):
        self.pid = pid
        self.errors = []
        self.warnings = []

    def error(self, msg):
        self.errors.append(msg)

    def warn(self, msg):
        self.warnings.append(msg)


def git(*args):
    try:
        return subprocess.run(['git', '-C', ROOT] + list(args), capture_output=True, text=True, timeout=30).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ''


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 16), b''):
            h.update(block)
    return h.hexdigest()


def load_json(path, rep, what):
    try:
        with open(path, encoding='utf-8') as f:
            text = f.read()
        if text.startswith('﻿'):
            rep.error('%s starts with a BOM' % what)
        return json.loads(text)
    except OSError:
        rep.error('%s is missing' % what)
    except ValueError as e:
        rep.error('%s is not valid JSON: %s' % (what, e))
    return None


def check_store(pid, s, rep):
    if not isinstance(s, dict):
        rep.error('store.json must be an object')
        return
    for k in s:
        if k not in STORE_FIELDS:
            rep.warn('store.json: unknown field "%s" (ignored)' % k)
    if s.get('id', pid) != pid:
        rep.error('store.json id "%s" must be the folder name "%s"' % (s.get('id'), pid))
    name = s.get('name')
    if not isinstance(name, str) or not name.strip() or len(name) > 40:
        rep.error('store.json: name is required (at most 40 characters)')
    if not isinstance(s.get('version'), str) or not SEMVER.match(s['version']):
        rep.error('store.json: version must look like 1.0.0 (raise it for every change you want people to get)')
    d = s.get('description')
    if not isinstance(d, str) or not d.strip() or len(d) > 300:
        rep.error('store.json: description is required (at most 300 characters)')
    authors = s.get('authors')
    if not isinstance(authors, list) or not authors:
        rep.error('store.json: authors must list at least one {"name": ...}')
    else:
        for a in authors:
            if not isinstance(a, dict) or not str(a.get('name', '')).strip():
                rep.error('store.json: every author needs a name')
            elif a.get('github') and not GITHUB.match(str(a['github'])):
                rep.error('store.json: "%s" is not a GitHub user name' % a['github'])
    if s.get('license') not in LICENSES:
        rep.error('store.json: license must be one of %s' % ', '.join(sorted(LICENSES)))
    tags = s.get('tags', [])
    if not isinstance(tags, list) or len(tags) > 8 or any(not isinstance(t, str) or not t or len(t) > 24 for t in tags):
        rep.error('store.json: tags is a list of at most 8 short words')
    if s.get('min_app') and not SEMVER.match(str(s['min_app'])):
        rep.error('store.json: min_app must look like 2.1.0')


def check_pack(pid, pet, rep):
    pack_dir = os.path.join(pet, 'pack')
    p = load_json(os.path.join(pack_dir, 'pack.json'), rep, 'pack/pack.json')
    if not isinstance(p, dict):
        return None
    if p.get('schema') != 1:
        rep.error('pack.json: schema must be 1')
    if p.get('id') != pid:
        rep.error('pack.json: id must be "%s" (the folder name)' % pid)
    for k in ('canvas', 'contentBox'):
        if not isinstance(p.get(k), dict):
            rep.error('pack.json: %s is required' % k)
    anims = p.get('animations')
    if not isinstance(anims, dict) or not anims:
        rep.error('pack.json: animations is required')
        return p
    sizes = {}
    for name, a in anims.items():
        sheet = a.get('sheet', '')
        if not re.match(r'^[^/\\.][^/\\]{0,119}\.(png|webp)$', sheet, re.I):
            rep.error('%s: sheet "%s" must be a plain .png/.webp file name' % (name, sheet))
            continue
        path = os.path.join(pack_dir, sheet)
        if not os.path.isfile(path):
            rep.error('%s: sheet %s is missing' % (name, sheet))
            continue
        if os.path.getsize(path) > SHEET_MAX:
            rep.error('%s is over 12 MB' % sheet)
        if sheet not in sizes:
            if sheet.lower().endswith('.png'):
                try:
                    sizes[sheet] = png.size(path)
                except ValueError as e:
                    rep.error(str(e))
                    continue
            else:
                sizes[sheet] = None
        sz = sizes.get(sheet)
        if sz:
            w, h = sz
            if w > SIDE_MAX or h > SIDE_MAX or w * h * 4 > DECODED_MAX:
                rep.error('%s is %dx%d: at most 4096 px a side and 24 MB decoded' % (sheet, w, h))
            fw, fh, cols = a.get('frameW', 0), a.get('frameH', 0), a.get('cols', 0)
            frames = a.get('frames') or []
            if not frames:
                rep.error('%s has no frames' % name)
            for f in frames:
                i = f.get('i', -1)
                if not isinstance(i, int) or i < 0 or not isinstance(f.get('ms'), int) or f['ms'] < 1:
                    rep.error('%s: frames are {"i": cell, "ms": time}' % name)
                    break
                if cols and ((i % cols) + 1) * fw > w or (i // cols + 1) * fh > h:
                    rep.error('%s: cell %d is outside %s' % (name, i, sheet))
                    break
    states = p.get('states') or {}
    idle = states.get('idle')
    if not idle or (isinstance(idle, list) and idle[0] not in anims) or (isinstance(idle, str) and idle not in anims):
        rep.error('pack.json: states.idle must name an animation')
    for s in STATES:
        if s not in states and s not in ('carrying',):
            rep.warn('no "%s" animation (it borrows a related one, then idle)' % s)
    for r in REACTIONS:
        if r not in (p.get('reactions') or {}):
            rep.warn('no "%s" reaction' % r)

    def refs(v):
        return [v] if isinstance(v, str) else (v if isinstance(v, list) else [])
    for where, table in (('states', states), ('reactions', p.get('reactions') or {}),
                         ('antigem.moves', (p.get('antigem') or {}).get('moves') or {})):
        for k, v in table.items():
            for n in refs(v):
                if n not in anims:
                    rep.error('%s.%s names "%s", which is not an animation' % (where, k, n))
    return p


def make_preview(pet, p, rep):
    """The first idle picture, trimmed and fitted in a 256 px square (pixel art scaled up by whole pixels)."""
    try:
        idle = p['states']['idle']
        a = p['animations'][idle[0] if isinstance(idle, list) else idle]
        sheet = os.path.join(pet, 'pack', a['sheet'])
        w, h, px = png.read(sheet)
        cell = a['frames'][0]['i']
        cols = a['cols']
        cx, cy = (cell % cols) * a['frameW'], (cell // cols) * a['frameH']
        cw, ch, cpx = png.crop(w, h, px, (cx, cy, cx + a['frameW'], cy + a['frameH']))
        box = png.bounds(cw, ch, cpx)
        if box is None:
            rep.error('the first idle picture is empty: no preview')
            return
        tw, th, tpx = png.crop(cw, ch, cpx, box)
        fit = PREVIEW_PX * 0.86 / max(tw, th)
        if p.get('pixelArt') and fit >= 1:
            k = int(fit)
            nw, nh = tw * k, th * k
            spx = bytearray(nw * nh * 4)
            for y in range(nh):
                for x in range(nw):
                    s = ((y // k) * tw + x // k) * 4
                    spx[(y * nw + x) * 4:(y * nw + x) * 4 + 4] = tpx[s:s + 4]
        else:
            nw, nh = max(1, round(tw * fit)), max(1, round(th * fit))
            spx = png.scale(tw, th, tpx, nw, nh) if fit < 1 else png.scale(tw, th, tpx, nw, nh)
        out = bytearray(PREVIEW_PX * PREVIEW_PX * 4)
        ox, oy = (PREVIEW_PX - nw) // 2, (PREVIEW_PX - nh) // 2
        for y in range(nh):
            out[((oy + y) * PREVIEW_PX + ox) * 4:((oy + y) * PREVIEW_PX + ox + nw) * 4] = spx[y * nw * 4:(y + 1) * nw * 4]
        png.write(os.path.join(pet, 'preview.png'), PREVIEW_PX, PREVIEW_PX, out)
        print('  %s: made preview.png from the first idle picture' % os.path.basename(pet))
    except (KeyError, IndexError, ValueError, OSError) as e:
        rep.error('could not make preview.png: %s' % e)


def check_preview(pet, rep):
    path = os.path.join(pet, 'preview.png')
    if not os.path.isfile(path):
        rep.error('preview.png is missing (tools/build.py makes one from the first idle picture)')
        return
    try:
        w, h = png.size(path)
        if w > 512 or h > 512:
            rep.error('preview.png is %dx%d: at most 512 px a side' % (w, h))
    except ValueError as e:
        rep.error(str(e))
    if os.path.getsize(path) > 400 * 1024:
        rep.warn('preview.png is over 400 KB: the store loads it for everyone')


def write_zip(pid, pet, p, out_dir=DIST):
    """<out_dir>/<id>.zip (dist/ by default): pack.json and its sheets, the same bytes every time (fixed dates, fixed order)."""
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, pid + '.zip')
    tmp = path + '.tmp'
    sheets = sorted({a['sheet'] for a in p['animations'].values()})
    with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as z:
        for name in ['pack.json'] + sheets:
            info = zipfile.ZipInfo(name, FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            with open(os.path.join(pet, 'pack', name), 'rb') as f:
                z.writestr(info, f.read())
    if os.path.isfile(path) and sha256(path) == sha256(tmp):
        os.remove(tmp)
    else:
        os.replace(tmp, path)
    return path


def entry(pid, pet, store, p):
    zpath = os.path.join(DIST, pid + '.zip')
    rel_zip = os.path.relpath(zpath, ROOT)
    rel_prev = os.path.relpath(os.path.join(pet, 'preview.png'), ROOT)
    anims = p['animations']
    return {
        'id': pid,
        'name': store['name'],
        'version': store['version'],
        'description': store['description'],
        'authors': store['authors'],
        'license': store['license'],
        'tags': store.get('tags', []),
        'emoji': store.get('emoji') or (p.get('antigem') or {}).get('emoji', ''),
        'source': store.get('source') or 'https://github.com/%s/tree/main/pets/%s' % (REPOSITORY, pid),
        'min_app': store.get('min_app', ''),
        'pixel_art': bool(p.get('pixelArt', True)),
        'animations': len(anims),
        'frames': sum(len(a.get('frames', [])) for a in anims.values()),
        'states': [s for s in STATES if (p.get('states') or {}).get(s)],
        'reactions': [r for r in REACTIONS if (p.get('reactions') or {}).get(r)],
        'preview': rel_prev,
        'preview_sha256': sha256(os.path.join(pet, 'preview.png')),
        'preview_commit': git('log', '-1', '--format=%H', '--', rel_prev),
        'zip': rel_zip,
        'size': os.path.getsize(zpath),
        'sha256': sha256(zpath),
        'commit': git('log', '-1', '--format=%H', '--', rel_zip),
        'updated': git('log', '-1', '--format=%cI', '--', 'pets/' + pid),
    }


def write_readme(entries):
    if not os.path.isfile(README):
        return
    text = open(README, encoding='utf-8').read()
    if README_START not in text or README_END not in text:
        return
    rows = ['| | Pet | What it is | By | Licence |', '|---|---|---|---|---|']
    for e in entries:
        by = ', '.join(('[%s](https://github.com/%s)' % (a['name'], a['github'])) if a.get('github') else a['name'] for a in e['authors'])
        rows.append('| <img src="%s" width="64"> | **%s** %s<br>`%s` %s | %s | %s | %s |' % (
            e['preview'], e['name'], e.get('emoji', ''), e['id'], e['version'], e['description'].replace('|', '\\|'), by, e['license']))
    if not entries:
        rows.append('| | *No pets yet* | | | |')
    table = '\n'.join(rows)
    start = text.index(README_START) + len(README_START)
    end = text.index(README_END)
    new = text[:start] + '\n' + table + '\n' + text[end:]
    if new != text:
        open(README, 'w', encoding='utf-8').write(new)


def pet_folder(folder):
    """--pet <folder>: one pet kept in your own repository (a community pet, see community/README.md). Checks it like
    the pets here, makes preview.png when missing, and writes <folder>/<id>.zip, the download the store lists."""
    folder = os.path.abspath(folder)
    store = load_json(os.path.join(folder, 'store.json'), Report('?'), 'store.json')
    pid = store.get('id') if isinstance(store, dict) else None
    rep = Report(pid or '?')
    if not isinstance(pid, str) or not PET_ID.match(pid) or len(pid) > 40:
        rep.error('store.json: "id" must be lowercase letters, digits and dashes (at most 40)')
    else:
        check_store(pid, store, rep)
        p = check_pack(pid, folder, rep)
        if p is not None and not rep.errors and not os.path.isfile(os.path.join(folder, 'preview.png')):
            make_preview(folder, p, rep)
        check_preview(folder, rep)
    for w in rep.warnings:
        print('  warning: %s' % w)
    for e in rep.errors:
        print('  ERROR   %s' % e)
    if rep.errors:
        sys.exit(1)
    z = write_zip(pid, folder, p, folder)
    if os.path.getsize(z) > ZIP_MAX:
        print('  ERROR   the zip is over 64 MB')
        sys.exit(1)
    print('ok      %s %s → %s (commit it with store.json and preview.png)' % (pid, store['version'], os.path.relpath(z)))


def main():
    args = sys.argv[1:]
    if '--pet' in args:
        pet_folder(args[args.index('--pet') + 1])
        return
    check_only = '--check' in args
    zips = '--index' not in args
    index = '--zips' not in args and not check_only
    ids = sorted(d for d in os.listdir(PETS) if os.path.isdir(os.path.join(PETS, d))) if os.path.isdir(PETS) else []
    entries = []
    failed = 0
    for pid in ids:
        pet = os.path.join(PETS, pid)
        rep = Report(pid)
        if not PET_ID.match(pid) or len(pid) > 40:
            rep.error('the folder name must be lowercase letters, digits and dashes (at most 40)')
        store = load_json(os.path.join(pet, 'store.json'), rep, 'store.json')
        check_store(pid, store, rep)
        p = check_pack(pid, pet, rep)
        if p is not None and not rep.errors and not os.path.isfile(os.path.join(pet, 'preview.png')) and not check_only:
            make_preview(pet, p, rep)
        check_preview(pet, rep)
        for w in rep.warnings:
            print('  warning %s: %s' % (pid, w))
        for e in rep.errors:
            print('  ERROR   %s: %s' % (pid, e))
        if rep.errors:
            failed += 1
            continue
        if not check_only and zips:
            z = write_zip(pid, pet, p)
            if os.path.getsize(z) > ZIP_MAX:
                print('  ERROR   %s: the zip is over 64 MB' % pid)
                failed += 1
                continue
        if os.path.isfile(os.path.join(DIST, pid + '.zip')):
            entries.append(entry(pid, pet, store, p))
        print('ok      %s %s' % (pid, store.get('version')))
    if index:
        data = {
            'format': 'antigem-pet-index',
            'format_version': 1,
            'repository': REPOSITORY,
            'name': 'AntiGem Pets',
            'description': 'Pets for AntiGem, made by the community.',
            'pets': entries,
        }
        with open(INDEX, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write('\n')
        write_readme(entries)
        print('index.json: %d pets' % len(entries))
    if failed:
        print('%d pet(s) have errors' % failed)
        sys.exit(1)


if __name__ == '__main__':
    main()

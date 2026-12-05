#!/usr/bin/env python3
"""
Community pets: pets that stay in their maker's GitHub repository. This repository only lists them in index.json,
pinned to the commit a maintainer reviewed, with the SHA-256 of the download. AntiGem downloads a community pet from
the maker's repository at that commit and refuses it when the hash differs, so nothing can change after the review.

A community pet is one file, community/<id>.json:

    {
      "id": "my-pet",
      "owner": "your-github-name",
      "repo": "your-github-name/your-repo",
      "commit": "the full 40-character commit to publish",
      "path": "the pet's folder in that repository"
    }

The folder holds store.json, preview.png and <id>.zip, made by `python3 tools/build.py --pet <folder>` (see
community/README.md).

    python3 tools/community.py --check      a pull request: check the community files it adds, changes or removes
                                            (outside a pull request: check every community file)
    python3 tools/community.py --publish    add the community pets to index.json and the README table
                                            (after build.py --index)

Rules, checked on every pull request (a maintainer then reviews the pet at that commit and merges):
- The GitHub user who adds community/<id>.json owns it. Only they can change or remove it; "owner" never changes.
- A pull request from outside the AntiGem team may only touch community files its owner owns, nothing else.
- An id is used once, by a pet here or a community one; the file name is the id.
- "repo" is under the owner's account, or an organization the owner is a public member of.
- The pet passes the same checks as the pets here, and an update raises its version.

Python 3.8+, nothing else. GITHUB_TOKEN (when set) is used for GitHub API calls.
"""
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build  # noqa: E402  (the checks the pets here pass)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIND = 'pet'
OUT_NAME = 'index.json'

LOGIN = re.compile(r'^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$')
REPO = re.compile(r'^([A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38})/([A-Za-z0-9._-]{1,100})$')
COMMIT = re.compile(r'^[0-9a-f]{40}$')
SEMVER = re.compile(r'^v?(\d+)\.(\d+)\.(\d+)([-+][0-9A-Za-z.+-]+)?$')
SHEET = re.compile(r'^[^/\\.][^/\\]{0,119}\.(png|webp)$', re.I)
FIELDS = ('id', 'owner', 'repo', 'commit', 'path')
TEAM = {'OWNER', 'MEMBER', 'COLLABORATOR'}
# the app reads a community pet's files only from paths like this (PetStore.COMMUNITY_PATH)
URL_SAFE = re.compile(r'^[A-Za-z0-9_-][A-Za-z0-9._-]*(/[A-Za-z0-9_-][A-Za-z0-9._-]*)*$')


class Fail(Exception):
    pass


# ------------------------------------------------------------------------------------------------ GitHub

def _request(url, limit, accept=None):
    headers = {'User-Agent': 'antigem-community-check'}
    if accept:
        headers['Accept'] = accept
    token = os.environ.get('GITHUB_TOKEN')
    if token and url.startswith('https://api.github.com/'):
        headers['Authorization'] = 'Bearer ' + token
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
                data = r.read(limit + 1)
            if len(data) > limit:
                raise Fail('%s is larger than %d MB' % (url, limit >> 20))
            return data
        except urllib.error.HTTPError as e:
            if e.code in (404, 409, 422):
                raise Fail('not found: %s' % url)
            last = 'HTTP %d' % e.code
        except (urllib.error.URLError, OSError) as e:
            last = str(e)
        time.sleep(1 + attempt * 2)
    raise Fail('could not read %s (%s)' % (url, last))


def api(path):
    return json.loads(_request('https://api.github.com/' + path, 32 << 20, 'application/vnd.github+json'))


def raw_url(repo, commit, path):
    return 'https://raw.githubusercontent.com/%s/%s/%s' % (repo, commit, urllib.parse.quote(path, safe='/'))


def raw(repo, commit, path, limit):
    return _request(raw_url(repo, commit, path), limit)


def public_member(org, user):
    try:
        _request('https://api.github.com/orgs/%s/public_members/%s' % (org, user), 1024)
        return True
    except Fail:
        return False


def commit_date(repo, commit):
    try:
        c = api('repos/%s/commits/%s' % (repo, commit))
    except Fail:
        raise Fail('commit %s is not in https://github.com/%s (push it there first)' % (commit, repo))
    return ((c.get('commit') or {}).get('committer') or {}).get('date', '')


# ------------------------------------------------------------------------------------------------ files and git

def git(*args):
    r = subprocess.run(('git',) + args, cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        raise Fail('git %s: %s' % (' '.join(args), r.stderr.strip()))
    return r.stdout


def git_show(ref, rel):
    r = subprocess.run(['git', 'show', '%s:%s' % (ref, rel)], cwd=ROOT, capture_output=True)
    return r.stdout.decode('utf-8') if r.returncode == 0 else None


def safe_path(p):
    if len(p) == 0 or len(p) > 300 or '\\' in p or p.startswith('/') or p.endswith('/'):
        return False
    return all(s not in ('', '.', '..') for s in p.split('/'))


def parse_entry(text, rel):
    """community/<id>.json → its fields; Fail with what is wrong."""
    try:
        d = json.loads(text)
    except ValueError as e:
        raise Fail('%s is not valid JSON: %s' % (rel, e))
    if not isinstance(d, dict):
        raise Fail('%s must be a JSON object' % rel)
    extra = [k for k in d if k not in FIELDS]
    if extra:
        raise Fail('%s: unknown field(s) %s (allowed: %s)' % (rel, ', '.join(extra), ', '.join(FIELDS)))
    for k in FIELDS:
        if not isinstance(d.get(k), str):
            raise Fail('%s: "%s" is required (text)' % (rel, k))
    if not build.PET_ID.match(d['id']) or len(d['id']) > 40:
        raise Fail('%s: id must be lowercase letters, digits and dashes (at most 40)' % rel)
    if os.path.basename(rel) != d['id'] + '.json':
        raise Fail('%s: the file must be named after the id (community/%s.json)' % (rel, d['id']))
    if not LOGIN.match(d['owner']):
        raise Fail('%s: owner must be a GitHub user name' % rel)
    if not REPO.match(d['repo']):
        raise Fail('%s: repo must look like owner/name' % rel)
    if not COMMIT.match(d['commit']):
        raise Fail('%s: commit must be the full 40-character commit id (lowercase), not a branch or tag' % rel)
    if d['path'] != '' and (not safe_path(d['path']) or not URL_SAFE.match(d['path'])):
        raise Fail('%s: path must be the pet\'s folder in the repository, like "pets/my-pet" (letters, digits, . _ - and /), or ""' % rel)
    return d


def version_tuple(v):
    m = SEMVER.match(v or '')
    return tuple(int(x) for x in m.groups()[:3]) if m else None


# ------------------------------------------------------------------------------------------------ the pet

def official_ids():
    pets = os.path.join(ROOT, 'pets')
    return {d for d in os.listdir(pets) if os.path.isdir(os.path.join(pets, d))} if os.path.isdir(pets) else set()


def in_folder(d, name):
    return (d['path'] + '/' if d['path'] else '') + name


def listed_version(d):
    try:
        v = str(json.loads(raw(d['repo'], d['commit'], in_folder(d, 'store.json'), 1 << 20).decode('utf-8')).get('version', ''))
        return v if version_tuple(v) else None
    except (Fail, ValueError, AttributeError):
        return None


def build_entry(d):
    """Reads the pet at its commit, checks it like the pets here and returns (entry for index.json, review notes)."""
    pid, repo, commit = d['id'], d['repo'], d['commit']
    date = commit_date(repo, commit)
    try:
        store = json.loads(raw(repo, commit, in_folder(d, 'store.json'), 64 << 10).decode('utf-8'))
    except ValueError as e:
        raise Fail('store.json is not valid JSON: %s' % e)
    preview = raw(repo, commit, in_folder(d, 'preview.png'), 1 << 20)
    zdata = raw(repo, commit, in_folder(d, pid + '.zip'), build.ZIP_MAX)
    tmp = tempfile.mkdtemp(prefix='community-pet-')
    try:
        os.makedirs(os.path.join(tmp, 'pack'))
        with open(os.path.join(tmp, 'preview.png'), 'wb') as f:
            f.write(preview)
        try:
            z = zipfile.ZipFile(io.BytesIO(zdata))
        except zipfile.BadZipFile:
            raise Fail('%s.zip is not a zip file' % pid)
        names = [i.filename for i in z.infolist() if not i.is_dir()]
        for n in names:
            if n != 'pack.json' and not SHEET.match(n):
                raise Fail('%s.zip may only hold pack.json and its sheets at the top level, not %r (make it with tools/build.py --pet)' % (pid, n))
        total = 0
        for i in z.infolist():
            if i.is_dir():
                continue
            total += i.file_size
            if i.file_size > build.SHEET_MAX or total > build.ZIP_MAX:
                raise Fail('%s.zip unpacks to more than AntiGem allows' % pid)
            with z.open(i) as src, open(os.path.join(tmp, 'pack', i.filename), 'wb') as dst:
                shutil.copyfileobj(src, dst)
        rep = build.Report(pid)
        if not isinstance(store, dict) or store.get('id') != pid:
            rep.error('store.json "id" must be "%s", the id of this listing' % pid)
        # (the id was checked above: build.py's own message about it speaks of folders in this repository)
        build.check_store(pid, dict(store, id=pid) if isinstance(store, dict) else store, rep)
        p = build.check_pack(pid, tmp, rep)
        build.check_preview(tmp, rep)
        if p is not None and not rep.errors:
            used = {'pack.json'} | {a['sheet'] for a in p['animations'].values()}
            for n in names:
                if n not in used:
                    rep.error('%s.zip holds %s, which pack.json doesn\'t use' % (pid, n))
        if rep.errors:
            raise Fail('; '.join(rep.errors))
        notes = list(rep.warnings)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    anims = p['animations']
    folder = d['path']
    entry = {
        'id': pid,
        'name': store['name'],
        'version': store['version'],
        'description': store['description'],
        'authors': store['authors'],
        'license': store['license'],
        'tags': store.get('tags', []),
        'emoji': store.get('emoji') or (p.get('antigem') or {}).get('emoji', ''),
        'source': 'https://github.com/%s/tree/%s/%s' % (repo, commit, folder) if folder else 'https://github.com/%s/tree/%s' % (repo, commit),
        'min_app': store.get('min_app', ''),
        'pixel_art': bool(p.get('pixelArt', True)),
        'animations': len(anims),
        'frames': sum(len(a.get('frames', [])) for a in anims.values()),
        'states': [s for s in build.STATES if (p.get('states') or {}).get(s)],
        'reactions': [r for r in build.REACTIONS if (p.get('reactions') or {}).get(r)],
        'preview': in_folder(d, 'preview.png'),
        'preview_sha256': hashlib.sha256(preview).hexdigest(),
        'preview_commit': commit,
        'zip': in_folder(d, pid + '.zip'),
        'size': len(zdata),
        'sha256': hashlib.sha256(zdata).hexdigest(),
        'commit': commit,
        'updated': date,
        # a community pet: its files are in this repository of its maker (the app reads them from there)
        'repo': repo,
        'owner': d['owner'],
        'community': True,
    }
    return entry, notes


# ------------------------------------------------------------------------------------------------ the rules

class Report:
    def __init__(self):
        self.lines, self.errors = [], 0

    def error(self, what, msg):
        self.errors += 1
        self.lines.append('- ❌ **%s**: %s' % (what, msg))
        print('ERROR   %s: %s' % (what, msg))

    def ok(self, what, msg):
        self.lines.append('- ✅ **%s**: %s' % (what, msg))
        print('ok      %s: %s' % (what, msg))

    def note(self, msg):
        self.lines.append('    - %s' % msg)
        print('          %s' % msg)

    def write(self, title):
        out = os.environ.get('GITHUB_STEP_SUMMARY')
        if out:
            with open(out, 'a', encoding='utf-8') as f:
                f.write('## %s\n\n%s\n\n' % (title, '\n'.join(self.lines) or 'Nothing to check.'))


def pull_request():
    path = os.environ.get('GITHUB_EVENT_PATH')
    if os.environ.get('GITHUB_EVENT_NAME') not in ('pull_request', 'pull_request_target') or not path:
        return None
    pr = json.load(open(path, encoding='utf-8'))['pull_request']
    return {'author': pr['user']['login'], 'team': pr.get('author_association') in TEAM, 'base': pr['base']['sha']}


def check_item(rep, rel, new, old, pr, official, taken):
    what = rel
    if new is None:
        if pr and not pr['team'] and old and old['owner'].lower() != pr['author'].lower():
            rep.error(what, 'only @%s, who owns it, can remove it' % old['owner'])
        else:
            rep.ok(what, 'removed from the list')
        return
    if pr and not pr['team']:
        if old is None and new['owner'].lower() != pr['author'].lower():
            rep.error(what, '"owner" must be you (@%s): the GitHub user who adds a listing owns it' % pr['author'])
            return
        if old is not None and old['owner'].lower() != pr['author'].lower():
            rep.error(what, 'only @%s, who owns it, can change it' % old['owner'])
            return
    if old is not None and new['owner'] != old['owner']:
        rep.error(what, '"owner" can\'t change (it is @%s)' % old['owner'])
        return
    if old is None and new['id'] in official:
        rep.error(what, 'the id "%s" is a pet of this repository: choose another id' % new['id'])
        return
    if old is None and new['id'].lower() in taken:
        rep.error(what, 'the id "%s" is already listed: choose another id' % new['id'])
        return
    repo_owner = new['repo'].split('/')[0]
    if repo_owner.lower() != new['owner'].lower() and not (pr and pr['team']) and not public_member(repo_owner, new['owner']):
        rep.error(what, '%s is not under @%s (or an organization @%s is a public member of)' % (new['repo'], new['owner'], new['owner']))
        return
    try:
        entry, notes = build_entry(new)
    except Fail as e:
        rep.error(what, str(e))
        return
    if old is not None and old['commit'] == new['commit'] and old['repo'] == new['repo'] and old['path'] == new['path']:
        rep.ok(what, '%s %s (same commit as before)' % (entry['name'], entry['version']))
        return
    if old is not None:
        listed = listed_version(old)
        if listed and version_tuple(entry['version']) <= version_tuple(listed):
            rep.error(what, 'version %s must be higher than the listed %s' % (entry['version'], listed))
            return
    rep.ok(what, '%s %s %s by @%s · [files at %s](%s) · %d animations, %.1f KB · license %s' % (
        entry['name'], entry['emoji'], entry['version'], new['owner'], new['commit'][:12], entry['source'],
        entry['animations'], entry['size'] / 1024, entry['license']))
    rep.note('preview: %s' % raw_url(new['repo'], new['commit'], entry['preview']))
    if old is not None and old['repo'] == new['repo']:
        rep.note('changes since the listed version: https://github.com/%s/compare/%s...%s' % (new['repo'], old['commit'], new['commit']))
    for n in notes:
        rep.note('warning: %s' % n)


def check(pr):
    rep = Report()
    official = official_ids()
    community = os.path.join(ROOT, 'community')
    if pr:
        changed = [l.split('\t', 1) for l in git('diff', '--name-status', '--no-renames', pr['base'] + '...HEAD').splitlines() if l.strip()]
        listing = re.compile(r'^community/[^/]+\.json$')
        listings = [(s, p) for s, p in changed if listing.match(p)]
        if not pr['team']:
            for s, p in changed:
                if listing.match(p):
                    continue
                if p == OUT_NAME or p.startswith('dist/'):
                    rep.error(p, '%s is written after the merge: leave it out of the pull request' % p)
                elif listings:
                    rep.error(p, 'a pull request that lists a %s may only add or change community/<id>.json files: send other changes separately' % KIND)
        for status, rel in listings:
            old_text = git_show(pr['base'], rel)
            try:
                old = parse_entry(old_text, rel) if old_text is not None else None
            except Fail:
                old = None
            try:
                new = parse_entry(open(os.path.join(ROOT, rel), encoding='utf-8').read(), rel) if status != 'D' else None
            except Fail as e:
                rep.error(rel, str(e))
                continue
            taken = {f[:-5].lower() for f in os.listdir(community) if f.endswith('.json') and 'community/' + f != rel} if os.path.isdir(community) else set()
            check_item(rep, rel, new, old, pr, official, taken)
    else:
        for f in sorted(os.listdir(community)) if os.path.isdir(community) else []:
            if not f.endswith('.json'):
                continue
            rel = 'community/' + f
            try:
                new = parse_entry(open(os.path.join(ROOT, rel), encoding='utf-8').read(), rel)
            except Fail as e:
                rep.error(rel, str(e))
                continue
            check_item(rep, rel, new, None, None, official, set())
    rep.write('Community %ss' % KIND)
    if rep.errors:
        print('%d problem(s)' % rep.errors)
    return 1 if rep.errors else 0


def publish():
    """index.json: the pets here (from build.py --index) plus every community pet, and the README table. A listing whose
    repo, commit and folder are unchanged keeps its published entry (it was checked when it was merged)."""
    rep = Report()
    out = os.path.join(ROOT, OUT_NAME)
    data = json.load(open(out, encoding='utf-8'))
    official = official_ids()
    # build.py --index has just rewritten index.json with the pets here only: the last published one is in git
    try:
        last = json.loads(git_show('HEAD', OUT_NAME) or '{}')
    except ValueError:
        last = {}
    previous = {p['id']: p for p in last.get('pets', []) + data.get('pets', []) if p.get('community')}
    pets = [p for p in data.get('pets', []) if not p.get('community')]
    community = os.path.join(ROOT, 'community')
    for f in sorted(os.listdir(community)) if os.path.isdir(community) else []:
        if not f.endswith('.json'):
            continue
        rel = 'community/' + f
        try:
            d = parse_entry(open(os.path.join(ROOT, rel), encoding='utf-8').read(), rel)
        except Fail as e:
            rep.error(rel, str(e))
            continue
        if d['id'] in official:
            rep.error(rel, 'the id "%s" is a pet of this repository: not published' % d['id'])
            continue
        prev = previous.get(d['id'])
        if prev and prev.get('owner') == d['owner'] and prev.get('repo') == d['repo'] and prev.get('commit') == d['commit'] and prev.get('zip') == in_folder(d, d['id'] + '.zip'):
            pets.append(prev)
            continue
        try:
            entry, _ = build_entry(d)
        except Fail as e:
            rep.error(rel, 'not published: %s' % e)
            if prev:
                pets.append(prev)
            continue
        pets.append(entry)
        rep.ok(rel, '%s %s' % (entry['name'], entry['version']))
    data['pets'] = pets
    with open(out, 'w', encoding='utf-8') as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write('\n')
    # the README table shows community pets too, with their preview from their maker's repository
    build.write_readme([dict(p, preview=raw_url(p['repo'], p['preview_commit'], p['preview'])) if p.get('community') else p for p in pets])
    print('%s: %d pets (%d community)' % (OUT_NAME, len(pets), sum(1 for p in pets if p.get('community'))))
    rep.write('Published community %ss' % KIND)
    return 1 if rep.errors else 0


def main(argv):
    global ROOT
    if '--root' in argv:
        ROOT = os.path.abspath(argv[argv.index('--root') + 1])
    if '--publish' in argv:
        return publish()
    if '--check' in argv:
        return check(pull_request())
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

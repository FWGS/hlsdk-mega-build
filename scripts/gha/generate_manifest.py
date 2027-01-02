#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Walks out/ after artifacts have been collected and writes out/manifest.json
# describing every zip we shipped: which gamedir, which platform, which commit
# it was built from, and a sha256 so downloaders can verify it.
#
# Run from the repo root.

import hashlib
import json
import os
import sys
import zipfile
from pathlib import Path

OUT = Path('out')


def warn(msg):
    print(f'warning: {msg}', file=sys.stderr)


def sha256(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def split_stem(stem):
    parts = stem.rsplit('-', 2)
    if len(parts) < 3:
        return None, None
    gamedir, os_, arch = parts
    return gamedir, f'{os_}-{arch}'


# Load every gitinfo sidecar. Each one tells us which commit a given
# {gamedir, platform} pair was built from.
gitinfo = {}
for sidecar in sorted(OUT.glob('gitinfo-*.json')):
    gamedir, platform = split_stem(sidecar.stem[len('gitinfo-'):])
    if gamedir is None:
        warn(f'unrecognised sidecar name {sidecar.name}')
        continue
    if not gamedir:
        warn(f'empty gamedir in sidecar {sidecar.name}, skipping')
        continue
    gitinfo[gamedir, platform] = json.loads(sidecar.read_text())

gamedirs = {gd for gd, _ in gitinfo}
if not gamedirs:
    warn('no gitinfo-*.json sidecars found in out/')

def zip_gamedir(path):
    # archives have the game directory as the only top level entry
    with zipfile.ZipFile(path) as zf:
        tops = {name.split('/')[0] for name in zf.namelist()}
    if len(tops) != 1:
        warn(f'{path.name} must have one top level directory, got {sorted(tops)}')
        return None
    return tops.pop()


def load_entries(mod_keys, builds_source):
    # Find the manifest.yml entry of each mod. The
    # manifest is keyed by gamedir (dl_name when set, GAMEDIR otherwise), while
    # manifest.yml is keyed by branch, so match on dl_name first and fall back
    # to the source branch recorded in the gitinfo sidecars.
    #
    import yaml
    entries = yaml.safe_load(Path('manifest.yml').read_text())

    by_dl_name = {}
    by_branch = {}
    for entry in entries:
        if 'dl_name' in entry:
            by_dl_name[entry['dl_name']] = entry
        else:
            by_branch.setdefault(entry['branch'], entry)

    result = {}
    for key in mod_keys:
        if key in by_dl_name:
            result[key] = by_dl_name[key]
            continue
        # no dl_name: the key is the GAMEDIR; match by the build's source branch
        branches = {b for b in builds_source.get(key, ()) if b in by_branch}
        if len(branches) == 1:
            result[key] = by_branch[next(iter(branches))]
        elif not branches:
            warn(f'no manifest.yml entry matched mod {key!r}')
        else:
            warn(f'ambiguous manifest.yml entry for mod {key!r}: branches {branches}')
    return result

# Now walk the zips and bucket them under their gamedir. We use the same
# longest-prefix trick to recover the gamedir boundary from the filename.
mods = {gd: {'builds': {}} for gd in gamedirs}
zip_gamedirs = {gd: set() for gd in gamedirs}

for zip_path in sorted(OUT.glob('*.zip')):
    stem = zip_path.stem
    gamedir = max(
        (gd for gd in gamedirs if stem.startswith(gd + '-')),
        key=len,
        default=None,
    )
    if gamedir is None:
        warn(f'no gamedir matched for {zip_path.name}')
        continue

    platform = stem[len(gamedir) + 1:]
    source = gitinfo.get((gamedir, platform))
    if source is None:
        warn(f'no gitinfo sidecar for {gamedir} / {platform}')

    zip_gamedirs[gamedir].add(zip_gamedir(zip_path))
    mods[gamedir]['builds'][platform] = {
        'filename': zip_path.name,
        'sha256': sha256(zip_path),
        'source': source,
    }

# gamedir -> set of source branches its builds were made from, for matching
# manifest.yml entries that have no dl_name
builds_source = {
    gd: {(b.get('source') or {}).get('branch')
         for b in mod['builds'].values()}
    for gd, mod in mods.items()
}
entries = load_entries(mods.keys(), builds_source)
for key, mod in mods.items():
    entry = entries.get(key, {})
    for field in ('games', 'kind', 'server_dlls'):
        if entry.get(field):
            mod[field] = entry[field]

    # always present, so clients don't have to guess where the mod belongs
    packed = zip_gamedirs[key]
    if entry.get('targets'):
        mod['targets'] = entry['targets']
        if packed - {entry['targets'][0]['gamedir']}:
            warn(f'first target of {key!r} must be the packed directory {packed}')
    elif len(packed) == 1 and None not in packed:
        mod['targets'] = [{'gamedir': next(iter(packed))}]
    elif packed:
        warn(f'archives of {key!r} disagree on the game directory: {packed}')

    # Clients that don't know about targets take the key for the gamedir, and
    # some expect to find a directory with the same name in the archive
    if mod.get('kind', 'game') == 'game':
        if packed - {key}:
            warn(f'{key!r} is packed as {packed}, older clients will not find it')

server = os.environ.get('GITHUB_SERVER_URL', 'https://github.com')
repo = os.environ.get('GITHUB_REPOSITORY', '')

manifest = {
    'version': 1,
    'build': {
        'repo': f'{server}/{repo}',
        'commit': os.environ.get('GITHUB_SHA', ''),
        'run_id': os.environ.get('GITHUB_RUN_ID', ''),
    },
    'mods': mods,
}

out_path = OUT / 'manifest.json'
with out_path.open('w') as f:
    json.dump(manifest, f, indent=2, sort_keys=True)
    f.write('\n')

built = sum(1 for m in mods.values() if m['builds'])
print(f'wrote {out_path}: {len(mods)} mods, {built} with at least one build')

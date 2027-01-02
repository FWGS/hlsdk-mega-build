#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Mini client for hlsdk-mega-build
# Intended to be compatible with Python 3.6+
import argparse
import hashlib
import io
import json
import platform
import re
import sys
import urllib.request
import zipfile
from pathlib import Path

DEFAULT_MANIFEST_URL = (
	"https://github.com/FWGS/hlsdk-mega-build/releases/download/continuous/manifest.json"
)
SUPPORTED_VERSION = 1

# we're going to create the file with the build info, so that we can handle updates
BUILD_INFO_FILENAME = ".mod_build_info.json"

def log(s):
	print(s)

def err(s):
	print(s, file=sys.stderr)

def detect_platform():
	system = platform.system().lower()
	machine = platform.machine().lower()

	# need to normalize Python's system names to library_naming convention
	# unknown will be passed as verbatim in hopes that it will work
	os_map = {
		"windows": "win32",
		"darwin": "apple"
	}

	arch_map = {
		"x86_64": "amd64",
		"i686": "i386",
		"aarch64": "arm64",
		"armv7l": "armhf",
	}

	os_key = os_map.get(system) or system
	arch_key = arch_map.get(machine) or machine

	return f"{os_key}-{arch_key}"

def fetch_json(url):
	with urllib.request.urlopen(url) as r:
		return json.load(r)

def fetch_bytes(url):
	with urllib.request.urlopen(url) as r:
		return r.read()

def build_info_path(gamedir, mod, kind):
	# addons live next to the game libraries, so each one has its own record
	if kind == "addon":
		return gamedir / f".mod_build_info.{mod}.json"
	return gamedir / BUILD_INFO_FILENAME

def load_local_build_info(path):
	if not path.is_file():
		return None
	try:
		return json.loads(path.read_text())
	except (OSError, ValueError):
		return None

def find_dir(root, name):
	# the folder might be spelled in different case
	if (root / name).is_dir() or not root.is_dir():
		return root / name
	for d in sorted(root.iterdir()):
		if d.is_dir() and d.name.lower() == name.lower():
			return d
	return root / name

def read_title(gamedir):
	# gameinfo.txt takes priority over liblist.gam, like in the engine
	if not gamedir.is_dir():
		return None
	files = {f.name.lower(): f for f in gamedir.iterdir() if f.is_file()}
	for name, key in (("gameinfo.txt", "title"), ("liblist.gam", "game")):
		if name not in files:
			continue
		text = files[name].read_text(encoding="utf-8", errors="replace")
		m = re.search(rf'^\s*{key}\s+"([^"]*)"', text, re.MULTILINE | re.IGNORECASE)
		return m.group(1) if m else None
	return None

def normalize_title(title):
	# ignore color codes, case, spaces and ASCII punctuation
	title = re.sub(r"\^[0-9]", "", title).lower()
	return "".join(c for c in title if c.isalnum() or ord(c) > 127)

def mod_targets(key, mod):
	# manifests published before targets were added: the key is the gamedir
	return mod.get("targets") or [{"gamedir": key}]

def find_mod(mods, gamedir, title):
	# pick the libraries for a game directory. Returns key or None, and the
	# keys rejected because they're meant for another game with the same gamedir
	matched, generic, rejected = [], [], []
	for key, mod in mods.items():
		if mod.get("kind", "game") != "game":
			continue
		for target in mod_targets(key, mod):
			if target["gamedir"].lower() != gamedir.lower():
				continue
			titles = target.get("titles")
			if not titles:
				generic.append(key)
			elif title is None:
				# game content isn't installed yet, there is nothing to compare
				matched.append(key)
			elif normalize_title(title) in map(normalize_title, titles):
				matched.append(key)
			else:
				rejected.append(key)
	found = matched or generic
	if len(found) > 1:
		found = [k for k in found if k.lower() == gamedir.lower()] or found
	return (found[0] if len(found) == 1 else None), (found if len(found) > 1 else rejected)

def uninstall_recorded_files(install_root, files):
	# uninstallation procedure. We don't touch user modified files.
	pruned_dirs = set()

	for entry in files:
		rel = entry.get("path")
		recorded_sha = entry.get("sha256")

		if not rel or not recorded_sha:
			continue

		target = (install_root / rel).resolve()
		# Refuse to follow paths that escape install_root.
		try:
			target.relative_to(install_root)
		except ValueError:
			err(f"refusing to delete out-of-tree path: {rel}")
			continue
		if not target.is_file():
			continue

		actual = hashlib.sha256(target.read_bytes()).hexdigest()
		if actual != recorded_sha:
			err(f"keeping locally modified file: {rel}")
			continue

		log(f"removing: {rel}")
		target.unlink()
		pruned_dirs.add(target.parent)

	for d in sorted(pruned_dirs, key=lambda p: len(p.parts), reverse=True):
		try:
			d.rmdir()
			log(f"removed empty directory: {d}")
		except OSError:
			pass

def read_archive(blob, gamedir_name):
	# archives have the game directory at the top, its contents go into the
	# directory we are installing to, which might be named differently
	files = {}
	with zipfile.ZipFile(io.BytesIO(blob)) as zf:
		for info in zf.infolist():
			if info.is_dir():
				continue

			parts = info.filename.split("/")
			if len(parts) < 2 or any(p in ("", ".", "..") or "\\" in p or ":" in p for p in parts):
				raise ValueError(f"unsafe path in the archive: {info.filename}")
			files["/".join([gamedir_name] + parts[1:])] = zf.read(info)
	return files

def find_conflicts(gamedir, own_info, files):
	# files that belong to other libraries installed in the same directory
	conflicts = []
	for path in sorted(gamedir.glob(".mod_build_info*.json")):
		if path == own_info:
			continue
		for entry in (load_local_build_info(path) or {}).get("files") or []:
			if entry.get("path") in files:
				conflicts.append(entry["path"])
	return conflicts

def write_files(files, install_root):
	record = []
	for rel, data in files.items():
		target = install_root / rel
		target.parent.mkdir(parents=True, exist_ok=True)
		target.write_bytes(data)
		record.append({
			"path": rel,
			"sha256": hashlib.sha256(data).hexdigest(),
		})
	return record

def main():
	parser = argparse.ArgumentParser()
	parser.add_argument("gamedir", help="Game directory (valve, gearbox, etc) or a mod name from the manifest (bot10, hlfixed, etc)")
	parser.add_argument("--target", default=None, help="Game directory to install to, if the mod supports several")
	parser.add_argument("--platform", dest="plat", default=None, help="Platform key <os>-<arch>; defaults to current host")
	parser.add_argument("--manifest-url", default=DEFAULT_MANIFEST_URL, help="URL of manifest.json")
	parser.add_argument("--install-root", default=".", help="Parent directory the gamedir lives under")
	parser.add_argument("--force", action="store_true", help="Download even if local tree matches manifest, or if the game title doesn't match")
	args = parser.parse_args()

	plat = args.plat or detect_platform()
	install_root = Path(args.install_root).resolve()

	manifest = fetch_json(args.manifest_url)
	if manifest.get("version") != SUPPORTED_VERSION:
		err(f"unsupported manifest version: {manifest.get('version')!r} (expected {SUPPORTED_VERSION})")
		return 2

	mods = manifest.get("mods", {})
	key = args.gamedir
	if args.target is None and mods.get(key, {}).get("kind", "game") == "game":
		# a game directory, different games might share it
		title = read_title(find_dir(install_root, key))
		found, others = find_mod(mods, key, title)
		if found:
			key = found
		elif key not in mods or not args.force:
			if others:
				err(f"no libraries for {title or key!r}, but {args.gamedir!r} is also used by: {', '.join(others)}")
				err("use --force to install them anyway")
			else:
				err(f"gamedir {args.gamedir!r} not present in manifest")
			return 3
		target = args.gamedir
	elif key not in mods:
		err(f"{key!r} not present in manifest")
		return 3
	else:
		supported = [t["gamedir"] for t in mod_targets(key, mods[key])]
		target = args.target or supported[0]
		if target.lower() not in [t.lower() for t in supported]:
			err(f"{key!r} can't be installed to {target!r}, only to: {', '.join(supported)}")
			return 3

	mod = mods[key]
	kind = mod.get("kind", "game")
	if kind not in ("game", "replacement", "addon"):
		err(f"{key!r} is of unknown kind {kind!r}, update this script")
		return 3

	gamedir_path = find_dir(install_root, target)

	build = mod.get("builds", {}).get(plat)
	if build is None:
		err(f"no build for {key} on {plat}")
		return 4

	remote_source = build.get("source") or {}
	remote_tree = remote_source.get("tree")
	remote_sha = build["sha256"]
	filename = build["filename"]

	info_path = build_info_path(gamedir_path, key, kind)
	local = load_local_build_info(info_path)
	if not args.force and local and remote_tree:
		prev = (local.get("source") or {}).get("tree")
		prev_plat = local.get("platform")
		# records made before the mod was stored there only have the gamedir
		prev_mod = local.get("mod") or local.get("gamedir") or ""
		if prev == remote_tree and prev_plat == plat and prev_mod.lower() == key.lower():
			log(
				f"{key}/{plat}: tree {remote_tree[:12]} unchanged, "
				f"skipping"
			)
			return 0

	# zip is published next to manifest.json in the same release
	asset_url = args.manifest_url.rsplit("/", 1)[0] + "/" + filename
	log(f"downloading {asset_url}")
	blob = fetch_bytes(asset_url)

	actual_sha = hashlib.sha256(blob).hexdigest()
	if actual_sha != remote_sha:
		err(
			f"sha256 mismatch for {filename}: got {actual_sha}, "
			f"expected {remote_sha}"
		)
		return 5

	try:
		files = read_archive(blob, gamedir_path.name)
	except ValueError as e:
		err(str(e))
		return 6

	conflicts = find_conflicts(gamedir_path, info_path, files)
	if conflicts:
		err(f"{key} would overwrite files of other libraries: {', '.join(conflicts)}")
		return 7

	# Remove files from the previous install before laying down the new ones
	if local:
		uninstall_recorded_files(install_root, local.get("files") or [])

	gamedir_path.mkdir(parents=True, exist_ok=True)
	info_path.write_text(json.dumps({
		"gamedir": gamedir_path.name,
		"mod": key,
		"platform": plat,
		"filename": filename,
		"sha256": remote_sha,
		"source": remote_source,
		"manifest_build": manifest.get("build"),
		"files": write_files(files, install_root),
	}, indent=2, sort_keys=True))

	tree_short = remote_tree[:12] if remote_tree else "unknown"
	log(f"installed {key}/{plat} to {gamedir_path.name} @ tree {tree_short}")
	for dll in mod.get("server_dlls") or []:
		log(f"to play with {dll['title']}, run the engine with: -game {gamedir_path.name} -dll @{dll['name']}")
	return 0

if __name__ == "__main__":
	sys.exit(main())

#!/usr/bin/env python3
"""BCData-Auto updater.

Checks APKPure (via apkdown) for the latest Battle Cats version of each
region, and for every new version:
  1. downloads the (split) APK with apkdown
  2. merges it into a single APK with APKEditor
  3. extracts game data with tbctk-cli into a temporary directory
  4. packs it into out/<cc>-<ver>.tar.xz
  5. publishes and verifies release assets before committing metadata.json

metadata.json starts at the latest version; old versions are never
backfilled. Regions whose latest version is already recorded are skipped,
so scheduled runs are cheap.

Usage:
  python3 update.py                     # all regions, full run
  python3 update.py --regions en        # only en
  python3 update.py --dry-run           # only report latest versions
  python3 update.py --skip-git          # build data locally, no commit/tag/release
  python3 update.py --force             # reprocess even if already in metadata
"""

import argparse
import hashlib
import tempfile
import json
import os
import pathlib
import time
import re
import zipfile
from concurrent.futures import ThreadPoolExecutor
from verify_releases import inspect_archive
import subprocess
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent
REGIONS_FILE = ROOT / "regions.json"
METADATA_FILE = ROOT / "metadata.json"
CHECKS = ROOT / "checksums.json"
OUT_DIR = ROOT / "out"
APKEDITOR_JAR = ROOT / "lib" / "APKEditor.jar"

# tag region order matches upstream BCData convention (e.g. v15.6.1-en-kr-tw)
TAG_ORDER = ["en", "kr", "tw", "jp"]


def run(cmd, **kwargs):
    print("+ " + " ".join(str(c) for c in cmd), flush=True)
    return subprocess.run([str(c) for c in cmd], check=True, **kwargs)


def run_out(cmd, timeout=120):
    res = run(cmd, timeout=timeout, capture_output=True, text=True)
    return res.stdout.strip()


def git_remote_repo():
    """owner/name from git remote origin, or None."""
    try:
        url = run_out(["git", "-C", ROOT, "remote", "get-url", "origin"])
    except subprocess.CalledProcessError:
        return None
    url = url.removesuffix(".git")
    if "github.com" not in url:
        return None
    return url.split("github.com")[-1].lstrip(":/")


def load_metadata(repo):
    if METADATA_FILE.exists():
        meta = json.loads(METADATA_FILE.read_text())
    else:
        meta = {}
    meta.setdefault("versions", {})
    meta["base_url"] = f"https://github.com/{repo}/releases/download/"
    return meta


def save_metadata(meta):
    # keep region keys in TAG_ORDER, versions sorted oldest->newest
    ordered = {
        cc: dict(sorted(meta["versions"].get(cc, {}).items(),
                        key=lambda kv: [int(x) for x in kv[0].split(".")]))
        for cc in TAG_ORDER if cc in meta["versions"]
    }
    meta["versions"] = ordered
    atomic_json(METADATA_FILE, meta)


def atomic_json(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    os.replace(f.name, path)


def retry(fn):
    for attempt in range(4):
        try:
            return fn()
        except (OSError, subprocess.SubprocessError, ValueError):
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)


def latest_version(pkg):
    out = run_out(["apkdown", "get-latest", "-p", pkg])
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines:
        raise RuntimeError(f"apkdown get-latest returned nothing for {pkg}")
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", lines[-1]):
        raise ValueError("Invalid version")
    return lines[-1]


def download_apk(pkg, ver, directory):
    apk = directory / f"{ver}.apk"
    apk.unlink(missing_ok=True)
    run(["apkdown", "download", "--package-name", pkg, "--version", ver,
         "--output-path", apk], timeout=900)
    if not zipfile.is_zipfile(apk):
        raise ValueError("Invalid APK")
    return apk


def merge_apk(pkg, ver, apk):
    merged = apk.with_name(f"{ver}-merged.apk")
    run(["java", "-jar", APKEDITOR_JAR, "m", "-i", apk, "-o", merged,
         "-extractNativeLibs", "true", "-f"])
    if not zipfile.is_zipfile(merged):
        raise RuntimeError(f"merge produced no file: {merged}")
    return merged


def extract_data(cc, ver, merged, packs, dest):
    dest.mkdir(parents=True, exist_ok=True)
    cmd = ["tbctk-cli", "extract", "pkg", "-c", cc, "-g", ver,
           "-o", dest, "-p", merged, "-f", "--packs", *packs,
           "--ignore-no-exist"]
    run(cmd)
    if not any(dest.iterdir()):
        raise RuntimeError(f"extract produced no files in {dest}")
    return dest


def pack_tar(cc, ver, dest):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    tar = OUT_DIR / f"{cc}-{ver}.tar.xz"
    run(["tar", "--sort=name", "--mtime=@0", "--owner=0", "--group=0",
         "-I", "xz -9", "-cf", tar, "-C", dest, "."])
    return tar


def tag_for(ver, ccs):
    ordered = [c for c in TAG_ORDER if c in ccs]
    return "v" + ver + "-" + "-".join(ordered)


def git_commit_push(message):
    paths = ["metadata.json", "checksums.json"]
    run(["git", "-C", ROOT, "add", "--", *paths])
    if run_out(["git", "-C", ROOT, "diff", "--cached", "--name-only", "--", *paths]):
        run(["git", "-C", ROOT, "commit", "-m", message, "--only", "--", *paths])
    retry(lambda: run(["git", "-C", ROOT, "push"], timeout=120))


def publish(tag, assets, head):
    # Re-query after interrupted uploads. Never replace an existing file.
    tags = json.loads(run_out(["gh", "release", "list", "--limit", "1000", "--json", "tagName"]))
    if not any(t["tagName"] == tag for t in tags):
        run(["gh", "release", "create", tag, "--target", head, "--title", tag,
             "--notes", f"Battle Cats game data for {', '.join(assets)}"], timeout=120)
    remote = json.loads(run_out(["gh", "release", "view", tag, "--json", "assets"]))
    names = {a["name"] for a in remote["assets"]}
    for tar in assets.values():
        if tar.name not in names:
            run(["gh", "release", "upload", tag, tar], timeout=300)


def digest(stream):
    h = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        h.update(chunk)
    return h.digest()


def verify_urls(meta, entries, tars):
    for cc, ver, path in entries:
        url = meta["base_url"] + path
        with urllib.request.urlopen(url, timeout=60) as resp, tars[(ver, cc)].open("rb") as local:
            if resp.status != 200 or digest(resp) != digest(local):
                raise ValueError(f"verify failed ({resp.status}): {url}")
        print(f"verified: {url}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--regions", default=",".join(TAG_ORDER))
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--skip-git", action="store_true")
    ap.add_argument("--publish", action="store_true", help="publish prepared out/ archives")
    args = ap.parse_args()

    regions = json.loads(REGIONS_FILE.read_text())
    wanted = [c.strip() for c in args.regions.split(",") if c.strip()]
    for c in wanted:
        if c not in regions:
            sys.exit(f"unknown region: {c}")

    repo = git_remote_repo()
    if not repo and not args.skip_git:
        sys.exit("cannot determine GitHub repo from git remote origin")
    repo = repo or "SploeCyber/BCData-Auto"

    meta = load_metadata(repo)

    # 1. find latest versions
    if args.publish:
        todo = json.loads((OUT_DIR / "plan.json").read_text())
        if not todo or any(c not in wanted or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", v)
                           for c, v in todo.items()):
            sys.exit("Invalid build plan")
    else:
        with ThreadPoolExecutor(4) as pool:
            jobs = {c: pool.submit(retry, lambda cc=c: latest_version(regions[cc]["package_name"]))
                    for c in wanted}
            latest = {c: job.result() for c, job in jobs.items()}
        todo = {c: v for c, v in latest.items() if args.force or v not in meta["versions"].get(c, {})}
    summary = "Updates: " + (str(todo) if todo else "none")
    print(summary)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            print(summary, file=f)
    if args.dry_run:
        if os.getenv("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as f:
                print("needed=" + str(bool(todo)).lower(), file=f)
        return
    if not todo:
        return

    def build(item):
        cc, ver = item
        r = regions[cc]
        pkg = r["package_name"]
        with tempfile.TemporaryDirectory() as tmp:
            directory = pathlib.Path(tmp)
            apk = retry(lambda: download_apk(pkg, ver, directory))
            merged = merge_apk(pkg, ver, apk)
            dest = extract_data(cc, ver, merged, r["packs"], directory / cc / ver)
            if not any((dest / "DataLocal").rglob("*.csv")):
                raise ValueError(f"No DataLocal CSV for {cc}")
            return (ver, cc), pack_tar(cc, ver, dest)

    if args.publish:
        tars = {(v, c): OUT_DIR / f"{c}-{v}.tar.xz" for c, v in todo.items()}
    else:
        with ThreadPoolExecutor(2) as pool:
            tars = dict(pool.map(build, todo.items()))
        atomic_json(OUT_DIR / "plan.json", todo)

    # Preserve existing URLs even when forcing only one region of a shared tag.
    groups = {}
    new_entries = []
    for (ver, cc), tar in tars.items():
        versions = meta["versions"].setdefault(cc, {})
        tag = tag_for(ver, [c for c, v in todo.items() if v == ver])
        path = versions.setdefault(ver, f"{tag}/{tar.name}")
        tag, name = path.split("/", 1)
        if name != tar.name:
            raise ValueError(f"Unexpected asset name: {path}")
        groups.setdefault((ver, tag), {})[cc] = tar
        new_entries.append((cc, ver, path))

    if args.skip_git:
        print("--skip-git: built archives without changing metadata:")
        for cc, ver, path in new_entries:
            print(f"  {cc} {ver} -> {path}")
        return

    checks = json.loads(CHECKS.read_text())
    original = {(c, v) for c, vs in checks.items() for v in vs}
    for (ver, cc), tar in tars.items():
        info = inspect_archive(tar)
        if (cc, ver) not in original:
            checks.setdefault(cc, {})[ver] = info
    head = run_out(["git", "rev-parse", "HEAD"])
    for (version, tag), ccs in groups.items():
        pending = {c: t for c, t in ccs.items() if (c, version) not in original}
        if pending:
            retry(lambda: publish(tag, pending, head))
    for entry in new_entries:
        if entry[:2] not in original:
            retry(lambda: verify_urls(meta, [entry], tars))
    atomic_json(CHECKS, checks)
    save_metadata(meta)
    desc = ", ".join(f"{cc} {ver}" for cc, ver in sorted(todo.items()))
    git_commit_push(f"Add game data: {desc}")
    print("Done.")


if __name__ == "__main__":
    main()

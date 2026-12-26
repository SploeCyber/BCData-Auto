import hashlib
import json
import pathlib
import subprocess
import sys
import tarfile
import tempfile
from concurrent.futures import ThreadPoolExecutor


def inspect_archive(path):
    with path.open("rb") as stream:
        sha = hashlib.file_digest(stream, "sha256").hexdigest()
    with tarfile.open(path, "r|xz") as archive:
        count = 0
        for member in archive:
            name = pathlib.PurePosixPath(member.name)
            if name.is_absolute() or ".." in name.parts or not (member.isdir() or member.isfile()):
                raise ValueError(member.name)
            count += member.isfile()
    if not count:
        raise ValueError("Empty archive")
    return {"sha256": sha, "size": path.stat().st_size, "files": count}


def verify():
    meta = json.loads(pathlib.Path("metadata.json").read_text())

    def check(item):
        cc, version, asset = item
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "data.tar.xz"
            subprocess.run(["curl", "-fsSL", "--retry", "3", "--max-time", "180",
                            "-o", path, meta["base_url"] + asset], check=True)
            return cc, version, inspect_archive(path)

    entries = [(c, v, p) for c, versions in meta["versions"].items() for v, p in versions.items()]
    if not entries:
        raise ValueError("No release assets in metadata")
    result = {}
    with ThreadPoolExecutor(4) as pool:
        for c, v, info in pool.map(check, entries):
            result.setdefault(c, {})[v] = info
            print(c, v, info["files"])
    target = pathlib.Path("checksums.json")
    if sys.argv[1:] == ["--initialize"] and not target.exists():
        target.write_text(json.dumps(result, indent=2) + "\n")
    elif result != json.loads(target.read_text()):
        raise SystemExit("Release contents differ from checksums.json")
    return result


if __name__ == "__main__":
    verify()

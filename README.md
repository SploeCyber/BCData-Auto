# BCData-Auto

Game data for **The Battle Cats** across four regions — `en`, `jp`, `kr`, and
`tw`. [BCSFE-Extended](https://github.com/SploeCyber/BCSFE-Extended) uses
this repository to find game versions, verify downloads, and populate its
collaboration selector.

[Use the data](#use-the-data) · [Run an update](#run-an-update) · [Build locally](#build-locally) · [Maintain collab groups](#maintain-collab-groups) · [Verify releases](#verify-releases)

## Use the data

**Using BCSFE-Extended?** The editor already points here. To restore the
default game data URL, paste this address into the editor’s repository setting.

```text
https://raw.githubusercontent.com/SploeCyber/BCData-Auto/main/metadata.json
```

**Downloading manually?** Open [Releases](https://github.com/SploeCyber/BCData-Auto/releases)
and choose the `<region>-<version>.tar.xz` asset for your game. The source
code ZIP contains the updater and indexes. The game files are in the release
assets.

| File | What it contains |
| --- | --- |
| [metadata.json](metadata.json) | Download base URL and release path for each published region and version |
| [checksums.json](checksums.json) | SHA-256, compressed size in bytes, and extracted file count for each archive |
| [collabs.json](collabs.json) | Collaboration names and numeric cat IDs used by the selector |
| [regions.json](regions.json) | Android package names and data packs to extract for each region |

### Find an archive by version

Read `metadata.json` and join `base_url` with the stored path. Several regions
can share a release tag, so use the path exactly as published.

```python
import json
from urllib.request import urlopen

root = "https://raw.githubusercontent.com/SploeCyber/BCData-Auto/main/"
with urlopen(root + "metadata.json", timeout=15) as response:
    metadata = json.load(response)

region, version = "en", "16.0.1"
print(metadata["base_url"] + metadata["versions"][region][version])
```

Archives contain `DataLocal/` and `resLocal/`. English-region builds also
include available `resLocal_<lang>/` packs. The updater tracks new releases
as it finds them. Older versions may be absent.

## Run an update

Open [GitHub Actions](https://github.com/SploeCyber/BCData-Auto/actions),
choose a workflow, then select **Run workflow** on `main`.

| Workflow | Schedule (UTC) | What it does |
| --- | --- | --- |
| [Update game data](.github/workflows/update.yml) | Daily at 06:00 | Checks for new versions, builds archives, and publishes verified downloads |
| [Sync collabs](.github/workflows/collabs.yml) | Daily at 08:25 | Refreshes the selector list independently of game releases |
| [Verify game data](.github/workflows/verify.yml) | Sunday at 04:15, pushes to `main`, and pull requests | Runs tests and checks every indexed archive |

**To test a build safely**, choose **Update game data**, set `regions` to one
region such as `jp`, and enable **preview**. Enable **force** too if the
latest version is already indexed.

| Input | Effect |
| --- | --- |
| `regions` | Comma-separated region codes. Defaults to all four. |
| `preview` | Runs the build without publishing assets or committing indexes. |
| `force` | Rebuilds known versions while keeping their published assets and URLs. New versions can still publish unless preview is enabled. |

### What happens during an update

1. `apkdown` checks up to four regions concurrently. If nothing changed, the
   workflow stops before setting up Java and the extraction tools.
2. Up to two regions build at once. APKEditor merges split APKs and `tbctk-cli`
   extracts the configured packs into temporary folders.
3. GNU tar and **XZ -9** create one archive per region and version. Temporary
   APKs and extracted data are cleaned up after each build.
4. The publish job uploads missing assets, downloads them again, and compares
   SHA-256 hashes. It commits `metadata.json` and `checksums.json` together
   after verification succeeds.

## Build locally

Use Linux or WSL with Python 3.11+, Git, curl, Java 17, GNU tar, xz, Cargo,
pkg-config, and OpenSSL development headers. Run commands from the repository root.

```sh
git clone https://github.com/SploeCyber/BCData-Auto.git
cd BCData-Auto
export PATH="$HOME/.cargo/bin:$PATH"
bash scripts/setup_tools.sh check
python3 update.py --dry-run
```

To build the current English version even if it is already indexed, run the
following commands. The resulting archive and build plan stay in `out/`.

```sh
bash scripts/setup_tools.sh build
python3 update.py --regions en --force --skip-git
```

> [!IMPORTANT]
> Keep `--skip-git` for local builds. Running `python3 update.py` without
> `--skip-git` or `--dry-run` can create releases and push commits. Publishing
> requires a clean checkout of `main`, authenticated GitHub CLI, and write access.

## Maintain collab groups

[Sync collabs](sync_collabs.py) reads acquisition links from
[Cat Release Order](https://battlecats.miraheze.org/wiki/Cat_Release_Order)
by Battle Cats Wiki contributors. It recognizes collaboration events and
River City capsule links. Existing assignments stay in their original groups.

```sh
python3 sync_collabs.py
git diff -- collabs.json
```

For offline testing, pass a saved page to `python3 sync_collabs.py page.html`.
Both commands update the local JSON file. Review ambiguous rows, missing
links, and corrections to existing groups manually. If the source page loses
too much coverage, the importer stops and keeps the previous index.

## Verify releases

| Command | Network | Checks |
| --- | --- | --- |
| `python3 -m unittest discover -s tests -v` | Offline | Updater and collab importer tests |
| `python3 verify_releases.py` | Online | SHA-256, size, and file count of every listed archive |
| `python3 verify_ci.py` | Online | Both checks and a combined summary |

If an upload is interrupted, rerun the update. It skips existing assets and
uploads missing ones. If verification reports a mismatch, inspect the asset
and its checksum before retrying. The updater will not overwrite an existing
asset automatically.

## Credits

[fieryhenry](https://codeberg.org/fieryhenry) created the original
[BCData](https://git.battlecatsmodding.org/fieryhenry/BCData) pipeline,
`apkdown`, and `tbctk`. This project uses the
[apkdown](https://github.com/SploeCyber/apkdown),
[tbctk](https://github.com/SploeCyber/tbctk), and
[bccsv](https://github.com/SploeCyber/bccsv) forks maintained by SploeCyber,
along with [APKEditor](https://github.com/REAndroid/APKEditor) by REAndroid.

Game data © PONOS Corporation. This project supports modding and save-editor interoperability.

# BCData-Auto

Self-updating collection of game data for **The Battle Cats** (en / jp / kr / tw).

Unlike a static mirror, this repo updates **itself**: a scheduled GitHub
Actions workflow checks APKPure for new game versions every day, and when a
new version appears it downloads the APK, extracts the game data,
and publishes a release with the compressed archives — fully automatically.

## How it works

Pipeline (per region, only when a new version is detected):

1. [`apkdown`](https://github.com/SploeCyber/apkdown) — get latest version + download the APK from APKPure
2. [`APKEditor`](https://github.com/REAndroid/APKEditor) — merge split APKs into one APK (SHA-256 checked at installation)
3. [`tbctk-cli`](https://github.com/SploeCyber/tbctk) — extract/decrypt `DataLocal` + `resLocal` packs into a temporary directory
4. `tar.xz` — compress into `<cc>-<version>.tar.xz`
5. tag `v<version>-<regions>` + GitHub release with the archives
6. verify downloaded archives against local SHA-256 hashes, then commit [`metadata.json`](metadata.json) and [`checksums.json`](checksums.json) together

`metadata.json` starts at the latest version — old versions are not backfilled.

The Rust tools are installed from GitHub forks
([apkdown](https://github.com/SploeCyber/apkdown),
[tbctk](https://github.com/SploeCyber/tbctk) `build-fix` branch,
[bccsv](https://github.com/SploeCyber/bccsv)), so updates keep working even
if the original repositories disappear.

## Using with BCSFE

Set the game data URL in the BCSFE config to:

```
https://raw.githubusercontent.com/SploeCyber/BCData-Auto/main/metadata.json
```

The archives have the standard structure (`DataLocal/`, `resLocal/`, and
`resLocal_<lang>/` for en).

## Running manually

Use Linux with Python 3.11+, Git, curl, Java 17, GNU tar, xz, Cargo, pkg-config and OpenSSL development headers. Add ~/.cargo/bin to PATH. Publishing requires GitHub CLI with write access and a clean checkout of main.

```sh
bash scripts/setup_tools.sh        # installs apkdown, tbctk-cli (cargo), APKEditor.jar, needs java
python3 update.py --dry-run        # show latest versions only
python3 update.py --regions en     # process only en
python3 update.py --skip-git       # build data locally without changing metadata or publishing
python3 update.py                  # full run (needs gh auth + git push access)
```

Trigger the cloud workflow: **Actions → Update game data → Run workflow**
(or `gh workflow run update.yml`).

## Operations

The daily check queries up to four regions concurrently. Only apkdown is needed for the check. Separate caches hold each pinned binary and the JAR. A maximum of two builds run at once. Temporary APKs and extracted data are removed after each build. Archives use GNU tar and XZ -9.

Use the preview input to skip publishing. Force rebuilds already indexed versions for testing and preserves their existing URLs and release assets. Only the main branch publish job has write access. A retry checks for existing files, uploads missing assets and verifies new downloads before committing both indexes. A mismatched asset stops publication and requires investigation.

Run `python3 -m unittest discover -s tests -v` for offline tests and `python3 verify_releases.py` to download all indexed archives and compare hashes, sizes and file counts. GitHub Actions runs these checks weekly and on pushes to main.

## Layout

| Path | Purpose |
|---|---|
| `out/` | local archives, ignored by Git. Game data is distributed via Releases only. |
| `metadata.json` | version → release-asset map for BCSFE |
| `regions.json` | region → package name + packs config |
| `update.py` | the updater orchestrator |
| `scripts/setup_tools.sh` | tool installer (local + CI) |
| `lib/APKEditor.jar` | downloaded APK merge tool, ignored by Git |
| `.github/workflows/update.yml` | daily scheduled auto-update |

## Credits

- [fieryhenry](https://codeberg.org/fieryhenry) — apkdown, tbctk, and the original
  [BCData](https://git.battlecatsmodding.org/fieryhenry/BCData) pipeline this repo automates
- [REAndroid](https://github.com/REAndroid) — APKEditor
- Data is © PONOS Corporation; this repo is for modding/save-editing interoperability.

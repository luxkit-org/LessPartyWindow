# LessPartyWindow Setup


Clone the repository directly into the game's mods directory, using `party` as
the output folder name:

```bash
cd <BombSquad>/mods
git clone https://github.com/luxkit-org/LessPartyWindow.git party
cd party
chmod +x build_bundle.sh
```

## Debug

Creates `mods/LessPartyWindow.py` that imports `party/` directly, so edits to the
source are picked up without rebuilding. Uses the local dev URLs.

```bash
./build_bundle.sh debug 670
```

## Release

Generates `mods/LessPartyWindow.py` as a self-extracting single file with the
production URLs, ready to distribute.

```bash
./build_bundle.sh release 670
```

## Arguments

```
./build_bundle.sh [debug|release] [apver] [package]
```

- `debug` uses `party/` directly; `release` builds the self-extracting bundle.
- `apver` is the asset package version (example: `670`).
- `package` is the asset package id (optional, has a default).

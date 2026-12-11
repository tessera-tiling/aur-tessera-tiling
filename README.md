# Tessera AUR mirror (`tessera-tiling-bin`)

> **Repositories.** Release assets are read from the public releases-only repository `tessera-tiling/tessera-tiling`. The source repository is private (`tessera-tiling-src`); nothing here needs access to it.

GitHub mirror and automation repository for the Arch User Repository (AUR) package [`tessera-tiling-bin`](https://aur.archlinux.org/packages/tessera-tiling-bin) (split packages: `tessera-tiling-bin`, `tessera-tiling-ui-gtk-bin`, `tessera-tiling-ui-qt-bin`). The source is private, so the package installs the released portable tarballs (x86_64 and aarch64) and compiles nothing; `tessera.service` is kept here because the tarball does not carry the systemd unit.

> **Note:** `PKGBUILD` and `.SRCINFO` currently use `'SKIP'` checksums until the first public release tag of `tessera-tiling/tessera-tiling` is published.

## Manual build

```sh
git clone https://aur.archlinux.org/tessera-tiling-bin.git
cd tessera-tiling-bin
makepkg -si
```

## Automatic sync & AUR publishing

1. **[`.github/workflows/sync-aur.yml`](.github/workflows/sync-aur.yml)** is triggered by `tessera-tiling/tessera-tiling` via `repository_dispatch` (`tessera-release`) or manually via `workflow_dispatch`. It runs `python3 scripts/sync-aur.py` (checksums of both tarballs from the release, of the unit from this repository), regenerates `.SRCINFO` inside an Arch Linux container, and opens a PR (`release/v<version>`).
2. **[`.github/workflows/publish-aur.yml`](.github/workflows/publish-aur.yml)** publishes **only `PKGBUILD`, `.SRCINFO` and `tessera.service`** to `ssh://aur@aur.archlinux.org/tessera-tiling-bin.git` (`master`) when `PKGBUILD`, `.SRCINFO` or `tessera.service` lands on `main`. It refuses to push if a `'SKIP'` checksum is present.

### Required settings for AUR publishing (organization or repository)

- **Secret:** `AUR_SSH_PRIVATE_KEY` (SSH private key registered in your AUR account).
- **Variables (optional):** `AUR_USERNAME`, `AUR_EMAIL`.

## Local test

```sh
python3 scripts/sync-aur.py --selftest
bash -n PKGBUILD
```

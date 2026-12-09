# Tessera AUR mirror (`tessera-tiling`)

> **Repositories.** Release assets are read from the public releases-only repository `tessera-tiling/tessera-tiling`. The source repository is private (`tessera-tiling-src`); nothing here needs access to it.

GitHub mirror and automation repository for the Arch User Repository (AUR) package [`tessera-tiling`](https://aur.archlinux.org/packages/tessera-tiling) (split packages: `tessera-tiling`, `tessera-tiling-ui-gtk`, `tessera-tiling-ui-qt`).

> **Note:** `PKGBUILD` and `.SRCINFO` currently use `sha256sums=('SKIP')` until the first public release tag of `tessera-tiling/tessera-tiling` is published.

## Manual build

```sh
git clone https://aur.archlinux.org/tessera-tiling.git
cd tessera-tiling
makepkg -si
```

## Automatic sync & AUR publishing

1. **[`.github/workflows/sync-aur.yml`](.github/workflows/sync-aur.yml)** is triggered by `tessera-tiling/tessera-tiling` via `repository_dispatch` (`tessera-release`) or manually via `workflow_dispatch`. It runs `python3 scripts/sync-aur.py`, regenerates `.SRCINFO` inside an Arch Linux container, and opens a PR (`release/v<version>`).
2. **[`.github/workflows/publish-aur.yml`](.github/workflows/publish-aur.yml)** publishes **only `PKGBUILD` and `.SRCINFO`** to `ssh://aur@aur.archlinux.org/tessera-tiling.git` (`master`) when `PKGBUILD` or `.SRCINFO` lands on `main`. It refuses to push if `sha256sums=('SKIP')` is present.

### Required settings for AUR publishing (organization or repository)

- **Secret:** `AUR_SSH_PRIVATE_KEY` (SSH private key registered in your AUR account).
- **Variables (optional):** `AUR_USERNAME`, `AUR_EMAIL`.

## Local test

```sh
python3 scripts/sync-aur.py --selftest
bash -n PKGBUILD
```

# Tessera AUR mirror (`tessera-tiling-bin`)

> **Repositories.** Release assets are read from the public repository `tessera-tiling/tessera-tiling`, which also holds the open-core source; the Pro source is private (`tessera-tiling-pro`), and nothing here needs access to it.

GitHub mirror and automation repository for the Arch User Repository (AUR) package [`tessera-tiling-bin`](https://aur.archlinux.org/packages/tessera-tiling-bin) (split packages: `tessera-tiling-bin`, `tessera-tiling-ui-gtk-bin`, `tessera-tiling-ui-qt-bin`). The source is private, so the package installs the released portable tarballs (x86_64 and aarch64) and compiles nothing; `tessera.service` is kept here because the tarball does not carry the systemd unit.

> **Note:** `PKGBUILD` and `.SRCINFO` currently use `'SKIP'` checksums until the first public release tag of `tessera-tiling/tessera-tiling` is published.

## Manual build

```sh
git clone https://aur.archlinux.org/tessera-tiling-bin.git
cd tessera-tiling-bin
makepkg -si
```

## Automatic sync & AUR publishing

1. **[`.github/workflows/sync-aur.yml`](.github/workflows/sync-aur.yml)** is triggered by `tessera-tiling/tessera-tiling` via `repository_dispatch` (`tessera-release`, exact tag in `client_payload.version`) or manually via `workflow_dispatch` (exact `tag` input, no `latest` fallback). It runs `python3 scripts/sync-aur.py --tag` (checksums of both tarballs from that exact release, of the unit from this repository), always regenerates `.SRCINFO` inside an Arch Linux container, pushes the recipe straight to `main` (fast-forward only, no PR — including `.SRCINFO` drift fixes on no-change replays), and always invokes the publisher afterwards with the pushed commit SHA, so a mirror that advanced without publishing still gets published.
2. **[`.github/workflows/publish-aur.yml`](.github/workflows/publish-aur.yml)** publishes **only `PKGBUILD`, `.SRCINFO` and `tessera.service`** to `ssh://aur@aur.archlinux.org/tessera-tiling-bin.git` (`master`). It runs solely as `workflow_call` from the sync workflow (exact tag plus commit SHA it checks out, tag/sha required, only `AUR_SSH_PRIVATE_KEY` passed as a declared secret); it has no push or manual triggers, so it can never publish on its own. It refuses to push if a `'SKIP'` checksum is present, and exits quietly when the AUR already matches. Manual retries go through the sync workflow's `workflow_dispatch` with the exact tag, including no-op aligned replays.

`_tag` in `PKGBUILD` is the exact GitHub release tag; `pkgver` is the same version with hyphens dropped (pacman forbids hyphens, and `0.1.0alpha.1 < 0.1.0` under `vercmp` so alpha installs upgrade to stable).

### Required settings for AUR publishing (organization or repository)

- **Secret:** `AUR_SSH_PRIVATE_KEY` (SSH private key registered in your AUR account).
- **Variables (optional):** `AUR_USERNAME`, `AUR_EMAIL`.

## Local test

```sh
python3 scripts/sync-aur.py --selftest
bash -n PKGBUILD
```

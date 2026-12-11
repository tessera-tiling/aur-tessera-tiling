#!/usr/bin/env python3
"""Syncs PKGBUILD with the latest published release of tessera-tiling/tessera-tiling."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKGBUILD_PATH = ROOT / "PKGBUILD"
DEFAULT_REPO = "tessera-tiling/tessera-tiling"
PKGVER_RE = re.compile(r"^pkgver=([^\s#]+)", re.MULTILINE)
PKGREL_RE = re.compile(r"^pkgrel=([^\s#]+)", re.MULTILINE)
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


ARCHES = ("x86_64", "aarch64")
UNIT_PATH = ROOT / "tessera.service"


def tarball_url(repo: str, tag_name: str, arch: str) -> str:
    # The source repository is private: the package installs the released portable tarballs.
    return f"https://github.com/{repo}/releases/download/{tag_name}/tessera-{tag_name.lstrip('v')}-linux-{arch}.tar.gz"


def request_json(url: str) -> dict | None:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "tessera-aur-sync",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise


def sha256_of_url(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "tessera-aur-sync"})
    digest = hashlib.sha256()
    with urllib.request.urlopen(req, timeout=120) as resp:
        while True:
            chunk = resp.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def sha256_of_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def set_checksum(text: str, name: str, digest: str) -> str:
    if not HEX64_RE.match(digest):
        raise ValueError(f"Invalid SHA-256 digest: {digest!r}")
    pattern = re.compile(rf"^{name}=\('[^']+'\)", re.MULTILINE)
    updated, count = pattern.subn(f"{name}=('{digest}')", text, count=1)
    if count != 1:
        raise ValueError(f"Could not locate {name}=('...') in PKGBUILD")
    return updated


def update_pkgbuild_text(text: str, version: str, digests: dict[str, str]) -> tuple[str, bool]:
    ver_match = PKGVER_RE.search(text)
    if not ver_match:
        raise ValueError("Could not locate pkgver= in PKGBUILD")
    current_ver = ver_match.group(1)

    updated, v_count = PKGVER_RE.subn(f"pkgver={version}", text, count=1)
    if v_count != 1:
        raise ValueError("Could not update pkgver= in PKGBUILD")

    if current_ver != version:
        updated, r_count = PKGREL_RE.subn("pkgrel=1", updated, count=1)
        if r_count != 1:
            raise ValueError("Could not locate pkgrel= in PKGBUILD")

    for name, digest in digests.items():
        updated = set_checksum(updated, name, digest)

    return updated, updated != text


def resolve_release_pkgbuild(
    release: dict | None,
    pkgbuild_text: str,
    repo: str = DEFAULT_REPO,
    hash_url=None,
    unit_sha256: str | None = None,
) -> tuple[str, bool, str | None]:
    if not release or release.get("draft") or release.get("prerelease"):
        return pkgbuild_text, False, None

    tag_name = str(release.get("tag_name") or "")
    version = tag_name[1:] if tag_name.startswith("v") else tag_name
    if not version:
        return pkgbuild_text, False, None

    hasher = hash_url or sha256_of_url
    digests = {"sha256sums": unit_sha256 or sha256_of_file(UNIT_PATH)}
    for arch in ARCHES:
        digests[f"sha256sums_{arch}"] = hasher(tarball_url(repo, tag_name, arch))
    updated, changed = update_pkgbuild_text(pkgbuild_text, version, digests)
    return updated, changed, version


def run_selftest() -> None:
    sample = PKGBUILD_PATH.read_text(encoding="utf-8")
    unit = "c" * 64
    assert tarball_url("o/r", "v1.2.3", "aarch64").endswith("/v1.2.3/tessera-1.2.3-linux-aarch64.tar.gz")

    # 1. None / draft / prerelease must be a no-op
    for payload in [
        None,
        {"tag_name": "v0.1.0", "draft": True},
        {"tag_name": "v0.1.0-rc.1", "prerelease": True},
    ]:
        text, changed, _ = resolve_release_pkgbuild(payload, sample, unit_sha256=unit)
        assert not changed
        assert text == sample

    # 2. Initial SKIP replacement on v0.1.0: one digest per architecture and one for the unit
    d1 = "a" * 64
    rel_1 = {"tag_name": "v0.1.0", "draft": False, "prerelease": False}
    u1, c1, v1 = resolve_release_pkgbuild(rel_1, sample, hash_url=lambda _: d1, unit_sha256=unit)
    assert c1 and v1 == "0.1.0"
    assert "pkgver=0.1.0" in u1
    assert f"sha256sums=('{unit}')" in u1
    assert f"sha256sums_x86_64=('{d1}')" in u1
    assert f"sha256sums_aarch64=('{d1}')" in u1
    assert "'SKIP'" not in u1

    # 3. Idempotent when pkgrel was bumped manually (e.g., pkgrel=2) for same version
    u1_rel2 = PKGREL_RE.sub("pkgrel=2", u1, count=1)
    u_idem, c_idem, _ = resolve_release_pkgbuild(rel_1, u1_rel2, hash_url=lambda _: d1, unit_sha256=unit)
    assert not c_idem
    assert "pkgrel=2" in u_idem

    # 4. Version bump resets pkgrel=1
    d2 = "b" * 64
    rel_2 = {"tag_name": "v0.2.0", "draft": False, "prerelease": False}
    u2, c2, v2 = resolve_release_pkgbuild(rel_2, u1_rel2, hash_url=lambda _: d2, unit_sha256=unit)
    assert c2 and v2 == "0.2.0"
    assert "pkgver=0.2.0" in u2
    assert "pkgrel=1" in u2
    assert f"sha256sums_aarch64=('{d2}')" in u2

    print("sync-aur selftest: ok")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=DEFAULT_REPO, help="GitHub owner/repo")
    parser.add_argument("--fixture", type=Path, help="Local release JSON fixture")
    parser.add_argument("--dry-run", action="store_true", help="Do not write PKGBUILD")
    parser.add_argument("--selftest", action="store_true", help="Run built-in self-tests")
    args = parser.parse_args()

    if args.selftest:
        run_selftest()
        return 0

    release = (
        json.loads(args.fixture.read_text(encoding="utf-8"))
        if args.fixture
        else request_json(f"https://api.github.com/repos/{args.repo}/releases/latest")
    )

    pkgbuild_text = PKGBUILD_PATH.read_text(encoding="utf-8")
    updated, changed, version = resolve_release_pkgbuild(release, pkgbuild_text, repo=args.repo)

    if not changed:
        print("sync-aur: up to date (no changes)")
        return 0

    if args.dry_run:
        print(f"sync-aur (dry-run): would update PKGBUILD to {version}")
        return 0

    PKGBUILD_PATH.write_text(updated, encoding="utf-8")
    print(f"sync-aur: updated PKGBUILD to {version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

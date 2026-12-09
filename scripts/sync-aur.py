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
SHA256_RE = re.compile(r"^sha256sums=\('[^']+'\)", re.MULTILINE)
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


def source_tarball_url(repo: str, tag_name: str) -> str:
    # The source repository is private: the release carries its own source tarball.
    return f"https://github.com/{repo}/releases/download/{tag_name}/tessera-{tag_name.lstrip('v')}-source.tar.gz"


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


def update_pkgbuild_text(text: str, version: str, sha256: str) -> tuple[str, bool]:
    if not HEX64_RE.match(sha256):
        raise ValueError(f"Invalid SHA-256 digest: {sha256!r}")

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

    updated, s_count = SHA256_RE.subn(f"sha256sums=('{sha256}')", updated, count=1)
    if s_count != 1:
        raise ValueError("Could not locate sha256sums=('...') in PKGBUILD")

    return updated, updated != text


def resolve_release_pkgbuild(
    release: dict | None,
    pkgbuild_text: str,
    repo: str = DEFAULT_REPO,
    hash_url=None,
) -> tuple[str, bool, str | None]:
    if not release or release.get("draft") or release.get("prerelease"):
        return pkgbuild_text, False, None

    tag_name = str(release.get("tag_name") or "")
    version = tag_name[1:] if tag_name.startswith("v") else tag_name
    if not version:
        return pkgbuild_text, False, None

    tarball_url = source_tarball_url(repo, tag_name)
    hasher = hash_url or sha256_of_url
    sha256 = hasher(tarball_url)
    updated, changed = update_pkgbuild_text(pkgbuild_text, version, sha256)
    return updated, changed, version


def run_selftest() -> None:
    sample = PKGBUILD_PATH.read_text(encoding="utf-8")

    # 1. None / draft / prerelease must be a no-op
    for payload in [
        None,
        {"tag_name": "v0.1.0", "draft": True},
        {"tag_name": "v0.1.0-rc.1", "prerelease": True},
    ]:
        text, changed, _ = resolve_release_pkgbuild(payload, sample)
        assert not changed
        assert text == sample

    # 2. Initial SKIP replacement on v0.1.0
    d1 = "a" * 64
    rel_1 = {"tag_name": "v0.1.0", "draft": False, "prerelease": False}
    u1, c1, v1 = resolve_release_pkgbuild(rel_1, sample, hash_url=lambda _: d1)
    assert c1 and v1 == "0.1.0"
    assert "pkgver=0.1.0" in u1
    assert f"sha256sums=('{d1}')" in u1

    # 3. Idempotent when pkgrel was bumped manually (e.g., pkgrel=2) for same version
    u1_rel2 = PKGREL_RE.sub("pkgrel=2", u1, count=1)
    u_idem, c_idem, _ = resolve_release_pkgbuild(rel_1, u1_rel2, hash_url=lambda _: d1)
    assert not c_idem
    assert "pkgrel=2" in u_idem

    # 4. Version bump resets pkgrel=1
    d2 = "b" * 64
    rel_2 = {"tag_name": "v0.2.0", "draft": False, "prerelease": False}
    u2, c2, v2 = resolve_release_pkgbuild(rel_2, u1_rel2, hash_url=lambda _: d2)
    assert c2 and v2 == "0.2.0"
    assert "pkgver=0.2.0" in u2
    assert "pkgrel=1" in u2
    assert f"sha256sums=('{d2}')" in u2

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

#!/usr/bin/env python3
"""Syncs PKGBUILD with a published release of tessera-tiling/tessera-tiling.

Explicit mode (`--tag`, used by CI) pins the exact GitHub release tag: a
published prerelease is accepted, while a draft, missing, or mismatching
release fails. Without `--tag` (local use) the latest stable release is used
and prereleases stay a no-op, as before.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tarfile
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKGBUILD_PATH = ROOT / "PKGBUILD"
DEFAULT_REPO = "tessera-tiling/tessera-tiling"
PKGVER_RE = re.compile(r"^pkgver=([^\s#]+)", re.MULTILINE)
PKGREL_RE = re.compile(r"^pkgrel=([^\s#]+)", re.MULTILINE)
PTAG_RE = re.compile(r"^_tag=([^\s#]+)", re.MULTILINE)
TAG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+\-]*$")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


ARCHES = ("x86_64", "aarch64")
UNIT_PATH = ROOT / "tessera.service"


def _num(part: str) -> tuple[int, object]:
    return (0, int(part)) if part.isdigit() else (1, part)


def pacman_pkgver(tag_name: str) -> str:
    """Map an exact release tag to a pacman-safe pkgver (no hyphens).

    The hyphen is dropped, not underscored: vercmp orders
    ``0.1.0alpha.1 < 0.1.0`` (alpha upgrades to stable) while
    ``0.1.0_alpha.1 > 0.1.0`` (underscore would block the upgrade).
    """
    if not TAG_RE.match(tag_name):
        raise ValueError(f"Refusing unsafe release tag: {tag_name!r}")
    version = tag_name[1:] if tag_name.startswith("v") else tag_name
    pkgver = version.replace("-", "")
    if not pkgver or not TAG_RE.match(pkgver) or "-" in pkgver:
        raise ValueError(f"Refusing unsafe release tag: {tag_name!r}")
    return pkgver


def _tag_key(tag_name: str) -> tuple:
    version = tag_name[1:] if tag_name.startswith("v") else tag_name
    if "-" in version:
        base, pre = version.split("-", 1)
        return (tuple(_num(p) for p in base.split(".")), 0, pre)
    return (tuple(_num(p) for p in version.split(".")), 1, "")


def current_tag(text: str) -> str | None:
    match = PTAG_RE.search(text)
    return match.group(1) if match else None


def check_no_downgrade(target: str, current: str | None) -> None:
    """Refuse an older explicit target over a newer checkout (stale dispatch)."""
    if current is None or current == target:
        return
    try:
        older = _tag_key(target) < _tag_key(current)
    except Exception:
        return  # unparseable tags: no ordering claim, let the sync through
    if older:
        raise ValueError(f"Refusing downgrade: target {target!r} is older than {current!r}")


def tarball_url(repo: str, tag_name: str, arch: str) -> str:
    # The package installs the released portable tarballs.
    stem = tag_name[1:] if tag_name.startswith("v") else tag_name
    return f"https://github.com/{repo}/releases/download/{tag_name}/tessera-{stem}-linux-{arch}.tar.gz"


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


def verify_license(archive, stem: str, recipe: str) -> None:
    declared = re.findall(r"^license=\('([^']+)'\)$", recipe, re.MULTILINE)
    if declared != ["LicenseRef-Tessera-EULA"]:
        raise ValueError("Unexpected PKGBUILD license")
    member = f"{stem}/usr/share/licenses/tessera/LICENSE"
    with tarfile.open(fileobj=archive, mode="r:gz") as package:
        try:
            entry = package.getmember(member)
        except KeyError as exc:
            raise ValueError(f"Missing {member}") from exc
        if not entry.isfile():
            raise ValueError(f"Invalid {member}")
        with package.extractfile(entry) as license_file:
            if license_file.readline(256).rstrip(b"\r\n") != b"TESSERA END USER LICENSE AGREEMENT (LicenseRef-Tessera-EULA)":
                raise ValueError(f"{member} disagrees with PKGBUILD")


def sha256_of_url(url: str, recipe: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "tessera-aur-sync"})
    digest = hashlib.sha256()
    with tempfile.TemporaryFile() as archive, urllib.request.urlopen(req, timeout=120) as resp:
        while True:
            chunk = resp.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
            archive.write(chunk)
        archive.seek(0)
        verify_license(archive, url.rsplit("/", 1)[1].removesuffix(".tar.gz"), recipe)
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


def update_pkgbuild_text(
    text: str, tag_name: str, pkgver: str, digests: dict[str, str]
) -> tuple[str, bool]:
    ver_match = PKGVER_RE.search(text)
    if not ver_match:
        raise ValueError("Could not locate pkgver= in PKGBUILD")
    current_ver = ver_match.group(1)

    updated, v_count = PKGVER_RE.subn(f"pkgver={pkgver}", text, count=1)
    if v_count != 1:
        raise ValueError("Could not update pkgver= in PKGBUILD")

    if PTAG_RE.search(updated):
        updated = PTAG_RE.sub(f"_tag={tag_name}", updated, count=1)
    else:
        updated = PKGVER_RE.sub(lambda m: f"{m.group(0)}\n_tag={tag_name}", updated, count=1)

    if current_ver != pkgver:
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
    explicit_tag: str | None = None,
) -> tuple[str, bool, str | None]:
    if release is None:
        if explicit_tag is not None:
            raise ValueError(f"Release {explicit_tag!r} not found")
        return pkgbuild_text, False, None

    tag_name = str(release.get("tag_name") or "")
    if explicit_tag is not None and tag_name != explicit_tag:
        raise ValueError(f"Release mismatch: asked {explicit_tag!r}, API returned {tag_name!r}")
    if release.get("draft"):
        if explicit_tag is not None:
            raise ValueError(f"Release {tag_name!r} is a draft")
        return pkgbuild_text, False, None
    if release.get("prerelease") and explicit_tag is None:
        return pkgbuild_text, False, None
    if not tag_name:
        if explicit_tag is not None:
            raise ValueError(f"Release {explicit_tag!r} has no tag")
        return pkgbuild_text, False, None

    check_no_downgrade(tag_name, current_tag(pkgbuild_text))
    pkgver = pacman_pkgver(tag_name)  # also rejects shell-unsafe tags

    hasher = hash_url or (lambda url: sha256_of_url(url, pkgbuild_text))
    digests = {"sha256sums": unit_sha256 or sha256_of_file(UNIT_PATH)}
    for arch in ARCHES:
        digests[f"sha256sums_{arch}"] = hasher(tarball_url(repo, tag_name, arch))
    updated, changed = update_pkgbuild_text(pkgbuild_text, tag_name, pkgver, digests)
    return updated, changed, tag_name


def run_selftest() -> None:
    # Pin the fixture below every fixture release: the live PKGBUILD moves with each sync,
    # and the downgrade guard would refuse the fixture tags.
    sample = PTAG_RE.sub("_tag=0.0.1", PKGVER_RE.sub("pkgver=0.0.1", PKGBUILD_PATH.read_text(encoding="utf-8"), count=1), count=1)
    assert current_tag(sample) == "0.0.1"
    unit = "c" * 64
    assert tarball_url("o/r", "v1.2.3", "aarch64").endswith("/v1.2.3/tessera-1.2.3-linux-aarch64.tar.gz")
    assert tarball_url("o/r", "0.1.0-alpha.1", "x86_64").endswith(
        "/0.1.0-alpha.1/tessera-0.1.0-alpha.1-linux-x86_64.tar.gz"
    )

    def rejects(fn, *args, **kwargs) -> None:
        try:
            fn(*args, **kwargs)
        except ValueError:
            return
        raise AssertionError(f"expected ValueError from {fn.__name__}")

    # 0. Tag mapping: hyphen is dropped (vercmp alpha < stable), junk is refused.
    assert pacman_pkgver("0.1.0-alpha.1") == "0.1.0alpha.1"
    assert pacman_pkgver("v0.2.0") == "0.2.0"
    assert pacman_pkgver("0.1.0") == "0.1.0"
    for bad in ["", "v", "1.0; rm -rf /", "a'b", 'a"b', "a`b", "a$b", "a\nb", "../x", "-lead"]:
        rejects(pacman_pkgver, bad)

    # 1. Implicit (latest-stable) None / draft / prerelease must be a no-op.
    for payload in [
        None,
        {"tag_name": "v0.1.0", "draft": True},
        {"tag_name": "v0.1.0-rc.1", "prerelease": True},
    ]:
        text, changed, _ = resolve_release_pkgbuild(payload, sample, unit_sha256=unit)
        assert not changed
        assert text == sample

    # 2. R14-equivalent alpha via explicit tag: prerelease accepted, exact URLs.
    d1 = "a" * 64
    rel_r14 = {"tag_name": "0.1.0-alpha.1", "draft": False, "prerelease": True}
    seen: list[str] = []
    u1, c1, t1 = resolve_release_pkgbuild(
        rel_r14, sample, hash_url=lambda u: (seen.append(u), d1)[1],
        unit_sha256=unit, explicit_tag="0.1.0-alpha.1",
    )
    assert c1 and t1 == "0.1.0-alpha.1"
    assert "\npkgver=0.1.0alpha.1\n" in u1
    assert "\n_tag=0.1.0-alpha.1\n" in u1
    assert f"sha256sums=('{unit}')" in u1
    assert f"sha256sums_x86_64=('{d1}')" in u1
    assert f"sha256sums_aarch64=('{d1}')" in u1
    assert "'SKIP'" not in u1
    assert any(u.endswith("/0.1.0-alpha.1/tessera-0.1.0-alpha.1-linux-x86_64.tar.gz") for u in seen)
    assert any(u.endswith("/0.1.0-alpha.1/tessera-0.1.0-alpha.1-linux-aarch64.tar.gz") for u in seen)

    # 2b. Same prerelease without explicit tag stays a no-op (latest-stable semantics).
    text, changed, _ = resolve_release_pkgbuild(rel_r14, sample, hash_url=lambda _: d1, unit_sha256=unit)
    assert not changed
    assert text == sample

    # 3. Repeat/no-op: same tag twice with same digests; manual pkgrel survives.
    u1_rel2 = PKGREL_RE.sub("pkgrel=2", u1, count=1)
    u_idem, c_idem, _ = resolve_release_pkgbuild(
        rel_r14, u1_rel2, hash_url=lambda _: d1, unit_sha256=unit, explicit_tag="0.1.0-alpha.1",
    )
    assert not c_idem
    assert "pkgrel=2" in u_idem

    # 4. Explicit target errors: mismatch, draft, missing release.
    rejects(resolve_release_pkgbuild, rel_r14, sample, explicit_tag="0.2.0")
    rejects(
        resolve_release_pkgbuild,
        {"tag_name": "0.1.0-alpha.1", "draft": True}, sample, explicit_tag="0.1.0-alpha.1",
    )
    rejects(resolve_release_pkgbuild, None, sample, explicit_tag="0.1.0-alpha.1")

    # 5. Stale guard: stable on file, older alpha target refused; alpha to stable allowed.
    d2 = "b" * 64
    rel_stable = {"tag_name": "0.1.0", "draft": False, "prerelease": False}
    u_stable, c_stable, _ = resolve_release_pkgbuild(
        rel_stable, u1_rel2, hash_url=lambda _: d2, unit_sha256=unit, explicit_tag="0.1.0",
    )
    assert c_stable
    assert "\npkgver=0.1.0\n" in u_stable
    rejects(
        resolve_release_pkgbuild,
        rel_r14, u_stable, hash_url=lambda _: d1, unit_sha256=unit, explicit_tag="0.1.0-alpha.1",
    )

    # 6. v-prefixed stable: _tag keeps the v, pkgver strips it.
    rel_v = {"tag_name": "v0.2.0", "draft": False, "prerelease": False}
    u_v, c_v, t_v = resolve_release_pkgbuild(
        rel_v, u_stable, hash_url=lambda _: d2, unit_sha256=unit, explicit_tag="v0.2.0",
    )
    assert c_v and t_v == "v0.2.0"
    assert "\npkgver=0.2.0\n" in u_v
    assert "\n_tag=v0.2.0\n" in u_v
    assert "pkgrel=1" in u_v

    print("sync-aur selftest: ok")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=DEFAULT_REPO, help="GitHub owner/repo")
    parser.add_argument("--fixture", type=Path, help="Local release JSON fixture")
    parser.add_argument(
        "--tag",
        default=os.environ.get("RELEASE_TAG") or None,
        help="Exact release tag to sync (CI); accepts published prereleases, fails otherwise",
    )
    parser.add_argument("--dry-run", action="store_true", help="Do not write PKGBUILD")
    parser.add_argument("--selftest", action="store_true", help="Run built-in self-tests")
    args = parser.parse_args()

    if args.selftest:
        run_selftest()
        return 0

    if args.fixture:
        release = json.loads(args.fixture.read_text(encoding="utf-8"))
    elif args.tag:
        quoted = urllib.parse.quote(args.tag, safe="")
        release = request_json(f"https://api.github.com/repos/{args.repo}/releases/tags/{quoted}")
    else:
        release = request_json(f"https://api.github.com/repos/{args.repo}/releases/latest")

    pkgbuild_text = PKGBUILD_PATH.read_text(encoding="utf-8")
    try:
        updated, changed, version = resolve_release_pkgbuild(
            release, pkgbuild_text, repo=args.repo, explicit_tag=args.tag,
        )
    except ValueError as exc:
        print(f"sync-aur: error: {exc}", file=sys.stderr)
        return 2
    except urllib.error.URLError as exc:
        print(f"sync-aur: error: could not fetch release assets: {exc}", file=sys.stderr)
        return 2
    if "'SKIP'" in updated:
        print("sync-aur: error: PKGBUILD still contains a 'SKIP' checksum", file=sys.stderr)
        return 2

    if not changed:
        print(f"sync-aur: up to date at {version or 'unknown'} (no changes)")
        return 0

    if args.dry_run:
        print(f"sync-aur (dry-run): would update PKGBUILD to {version}")
        return 0

    PKGBUILD_PATH.write_text(updated, encoding="utf-8")
    print(f"sync-aur: updated PKGBUILD to {version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

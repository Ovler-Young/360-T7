#!/usr/bin/env python3
"""Restore explicit legacy network-tool selections from verified public upstream sources."""

from io import BytesIO
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile

NDISC_INDEX = "https://www.remlab.net/files/ndisc6/"


def curl(url):
    return subprocess.check_output(["curl", "-fsSL", "--retry", "3", "--max-time", "50", url])


def verify_tar(payload, prefix, expected_files):
    if not 1024 < len(payload) < 10_000_000:
        raise ValueError("Invalid source archive size")
    with tarfile.open(fileobj=BytesIO(payload), mode="r:*") as archive:
        paths = {member.name.removeprefix("./") for member in archive.getmembers()}
        if any(path.startswith("/") or ".." in Path(path).parts for path in paths):
            raise ValueError("Unsafe source archive paths")
        if not {f"{prefix}/{name}" for name in expected_files} <= paths:
            raise ValueError("Unexpected upstream source layout")
    return hashlib.sha256(payload).hexdigest()


def prepare_ndisc6(root):
    page = curl(NDISC_INDEX).decode("utf-8")
    versions = {tuple(map(int, match)) for match in
                re.findall(r'ndisc6-(\d+)\.(\d+)\.(\d+)\.tar\.bz2', page)}
    if not versions:
        raise ValueError("No official ndisc6 source release found")
    version = ".".join(map(str, max(versions)))
    url = f"{NDISC_INDEX}ndisc6-{version}.tar.bz2"
    digest = verify_tar(
        curl(url), f"ndisc6-{version}",
        ("configure", "COPYING", "src/ndisc.c", "rdnss/rdnssd.c"),
    )
    dest = root / "package/ndisc6"
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(Path(__file__).resolve().parent.parent / "packages/ndisc6/Makefile", dest / "Makefile")
    (dest / "release.mk").write_text(f"PKG_VERSION:={version}\nPKG_HASH:={digest}\n")
    print(f"ndisc6 {version}: official source SHA-256 {digest}")


if __name__ == "__main__":
    try:
        prepare_ndisc6(Path.cwd())
    except (ValueError, OSError, tarfile.TarError, subprocess.CalledProcessError) as error:
        sys.exit(f"Cannot prepare public network-tool packages: {error}")

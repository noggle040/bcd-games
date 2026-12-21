#!/usr/bin/env python3
"""Recover the exact successful 1031 build archive without the old upstream.

The preservation artifact contains the original, unchanged archive. Never
accept arbitrary build outputs or distribute individual runtime libraries.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import zipfile

REPO = "noggle040/bcd-games"
ORIGINAL_ID = 17421481529
ARCHIVE_NAME = "BCD-1031-artifact.zip"
BACKUP_NAME = "BCD-1031-runtime-recovery"
SHA256 = "8d3bcbd294ef0585925e8e6ed6f7af2da9d7a22bf38e57ccd40f883d4317cae0"
SIZE = 272446893
API = f"https://api.github.com/repos/{REPO}/actions/artifacts"


def verify(path):
    if not path.is_file() or path.is_symlink() or path.stat().st_size != SIZE:
        raise ValueError("Unexpected 1031 archive type or size")
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    if h.hexdigest() != SHA256:
        raise ValueError("1031 archive SHA-256 mismatch")


def fetch(url, destination):
    token = os.environ.get("GH_TOKEN")
    if not token:
        raise ValueError("GH_TOKEN is required for GitHub artifact recovery")
    # curl does not forward Authorization to a different redirect host.
    # Capture stderr so credentials are never printed by an exception.
    result = subprocess.run([
        "curl", "--fail", "--silent", "--show-error", "--location",
        "--retry", "2", "--connect-timeout", "20", "--max-time", "300",
        "--proto", "=https", "--proto-redir", "=https",
        "-H", f"Authorization: Bearer {token}",
        "-H", "Accept: application/vnd.github+json",
        "-o", str(destination), url,
    ], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if result.returncode:
        raise OSError(f"GitHub artifact request failed (curl {result.returncode})")


def unpack_backup(outer, target):
    with zipfile.ZipFile(outer) as archive:
        entries = archive.infolist()
        if len(entries) != 1:
            raise ValueError("Unexpected recovery artifact entry count")
        info = entries[0]
        if (info.filename != ARCHIVE_NAME or info.is_dir() or
                info.file_size != SIZE or
                stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG)):
            raise ValueError("Unexpected recovery artifact member")
        with archive.open(info) as source, target.open("wb") as dest:
            shutil.copyfileobj(source, dest)
    verify(target)


def recover(output):
    if output.exists() or output.is_symlink():
        verify(output)
        print("Using existing verified 1031 archive")
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        scratch = Path(tmp)
        candidate = scratch / ARCHIVE_NAME
        try:
            fetch(f"{API}/{ORIGINAL_ID}/zip", candidate)
            verify(candidate)
        except (OSError, ValueError):
            print("Original 1031 artifact unavailable; checking preservation artifacts")
            listing = scratch / "artifacts.json"
            fetch(f"{API}?name={BACKUP_NAME}&per_page=100", listing)
            entries = json.loads(listing.read_text())["artifacts"]
            viable = [a for a in entries if a.get("name") == BACKUP_NAME
                      and a.get("expired") is False and type(a.get("id")) is int
                      and a["id"] > 0 and a.get("workflow_run", {}).get("head_branch") == "native-windows-touch"]
            for artifact in sorted(viable, key=lambda a: a["id"], reverse=True):
                try:
                    outer = scratch / "backup.zip"
                    fetch(f"{API}/{artifact['id']}/zip", outer)
                    unpack_backup(outer, candidate)
                    break
                except (OSError, ValueError, zipfile.BadZipFile):
                    print(f"Skipping unavailable or invalid recovery artifact {artifact['id']}")
            else:
                raise ValueError("No valid 1031 recovery artifact; restore the saved archive")
        candidate.replace(output)
    print(f"Verified 1031 archive SHA-256: {SHA256}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    try:
        if args.verify_only:
            verify(args.archive)
            print(f"Verified 1031 archive SHA-256: {SHA256}")
        else:
            recover(args.archive)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        parser.exit(1, f"recover-1031-runtime: {error}\n")

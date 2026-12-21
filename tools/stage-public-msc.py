#!/usr/bin/env python3
"""Stage only the iOS shader-converter library from a pinned official BCD IPA.

The public source export deliberately omits the proprietary dylib. The
official IPA may have a different hash for the library because it has been
code-signed. Verify the entire official release archive, then verify the
staged file byte-for-byte against its unique member. Never execute or
extract any other content from the IPA.
"""
import argparse
import hashlib
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import zipfile

RELEASE_URL = "https://github.com/thebcd69/bcd-games/releases/download/v0.1.1023/BCD.ipa"
RELEASE_SHA256 = "1526944023f800c0ab8663c8cb4bfab2bc77e097cddb430fcb8793fc1f0cf9e2"
MEMBER = re.compile(r"Payload/[^/]+\.app/d3d12/libmetalirconverter\.dylib")
ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "app/Madeira/d3d12/libmetalirconverter.dylib"


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def release_library(archive):
    actual = digest(archive)
    if actual != RELEASE_SHA256:
        raise ValueError(f"Official IPA hash mismatch: expected {RELEASE_SHA256}, found {actual}")
    with zipfile.ZipFile(archive) as z:
        entries = [info for info in z.infolist() if MEMBER.fullmatch(info.filename)]
        if len(entries) != 1:
            raise ValueError(f"Expected one bundled iOS converter, found {len(entries)}")
        info = entries[0]
        filetype = stat.S_IFMT(info.external_attr >> 16)
        if info.is_dir() or filetype not in (0, stat.S_IFREG):
            raise ValueError("Converter archive member is not a regular file")
        if not 0 < info.file_size <= 256 * 1024 * 1024:
            raise ValueError("Unexpected converter size")
        print(f"Verified official BCD v0.1.1023 IPA; member: {info.filename}")
        return z.read(info)


def stage(archive, target, verify=False):
    library = release_library(archive)
    expected = hashlib.sha256(library).hexdigest()
    if verify:
        if not target.is_file() or target.is_symlink() or digest(target) != expected:
            raise ValueError("Staged converter differs from authenticated release member")
    else:
        if target.exists() or target.is_symlink():
            raise ValueError("Refusing to overwrite existing converter")
        target.parent.mkdir(parents=True, exist_ok=True)
        # The binary stays only in the source tree of this ephemeral runner.
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as f:
            temp = Path(f.name)
            try:
                f.write(library)
                f.close()
                temp.chmod(0o644)
                temp.replace(target)
            finally:
                temp.unlink(missing_ok=True)
    print(f"Verified release converter SHA-256: {expected}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--verify-staged", action="store_true")
    args = parser.parse_args()
    if args.download and args.verify_staged:
        parser.error("--download and --verify-staged are mutually exclusive")
    try:
        if args.download:
            args.archive.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["curl", "--fail", "--location", "--retry", "3",
                            "--proto", "=https", "--proto-redir", "=https",
                            "--output", str(args.archive), RELEASE_URL], check=True)
        stage(args.archive, TARGET, verify=args.verify_staged)
    except (OSError, ValueError, zipfile.BadZipFile, subprocess.CalledProcessError) as e:
        parser.exit(1, f"stage-public-msc: {e}\n")


if __name__ == "__main__":
    main()

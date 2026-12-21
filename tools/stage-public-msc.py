#!/usr/bin/env python3
"""Stage only the iOS shader-converter library from a pinned official BCD IPA.

The public source export deliberately omits the proprietary dylib. A pinned
successful fork artifact is permitted only as an exact-hash recovery input. The
official IPA may have a different hash for the library because it has been
code-signed. Verify the entire official release archive, then verify the
staged file byte-for-byte against its unique member. Never execute or
extract any other content from the IPA.
"""
import argparse
import hashlib
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import zipfile

RELEASE_URL = "https://github.com/thebcd69/bcd-games/releases/download/v0.1.1023/BCD.ipa"
RELEASE_SHA256 = "1526944023f800c0ab8663c8cb4bfab2bc77e097cddb430fcb8793fc1f0cf9e2"
# Verified successful build of this fork, with the original upstream
# converter and DXC members. Do not accept an arbitrary prior build.
PRIOR_ARTIFACT_SHA256 = "8d3bcbd294ef0585925e8e6ed6f7af2da9d7a22bf38e57ccd40f883d4317cae0"
PRIOR_IPA_SHA256 = "10e8d724d879f1bf8fc4af6f5eb8cc5878343b4f77e4e1dd553a7e9cd87284cc"
PRIOR_MSC_SHA256 = "10936d8b7bbd58d7ade333916efcd5b88d462f5506a8e368aabff0bef146ab63"
PRIOR_IPA_NAME = "BCD-NativeTouch-0.1.1031-unsigned.ipa"
PRIOR_SOURCE_COMMIT = "427d2d5502a9314f636bad2d848754ae3d1b4812"
MEMBER = re.compile(r"Payload/[^/]+\.app/d3d12/libmetalirconverter\.dylib")
ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "app/Madeira/d3d12/libmetalirconverter.dylib"


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def recover_prior_ipa(artifact, target):
    if digest(artifact) != PRIOR_ARTIFACT_SHA256:
        raise ValueError("Prior GitHub Actions artifact hash mismatch")
    if target.exists() or target.is_symlink():
        raise ValueError("Refusing to overwrite existing recovery IPA")
    with zipfile.ZipFile(artifact) as z:
        entries = [info for info in z.infolist() if info.filename == PRIOR_IPA_NAME]
        if len(entries) != 1:
            raise ValueError("Expected exactly one pinned prior IPA")
        info = entries[0]
        if info.is_dir() or stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG):
            raise ValueError("Prior IPA member is not a regular file")
        if not 0 < info.file_size <= 512 * 1024 * 1024:
            raise ValueError("Unexpected prior IPA size")
        if z.read("SOURCE-COMMIT.txt").decode("ascii").strip() != PRIOR_SOURCE_COMMIT:
            raise ValueError("Prior artifact source commit mismatch")
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as f:
            temp = Path(f.name)
            try:
                with z.open(info) as source:
                    shutil.copyfileobj(source, f)
                f.close()
                if digest(temp) != PRIOR_IPA_SHA256:
                    raise ValueError("Prior IPA hash mismatch")
                temp.replace(target)
            finally:
                temp.unlink(missing_ok=True)
    print("Verified successful fork build 1031 GitHub artifact and IPA")


def release_library(archive):
    actual = digest(archive)
    prior = actual == PRIOR_IPA_SHA256
    if actual != RELEASE_SHA256 and not prior:
        raise ValueError(f"Unrecognized IPA hash: {actual}")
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
        library = z.read(info)
        if prior and hashlib.sha256(library).hexdigest() != PRIOR_MSC_SHA256:
            raise ValueError("Prior build converter member hash mismatch")
        origin = "fork build 1031" if prior else "official BCD v0.1.1023"
        print(f"Verified {origin} IPA; member: {info.filename}")
        return library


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
    parser.add_argument("--recover-1031", type=Path, metavar="ARTIFACT_ZIP")
    args = parser.parse_args()
    if sum(bool(flag) for flag in (args.download, args.verify_staged, args.recover_1031)) > 1:
        parser.error("download, verify and prior recovery modes are mutually exclusive")
    try:
        if args.recover_1031:
            recover_prior_ipa(args.recover_1031, args.archive)
        if args.download:
            args.archive.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["curl", "--fail", "--location", "--retry", "3",
                            "--proto", "=https", "--proto-redir", "=https",
                            "--output", str(args.archive), RELEASE_URL], check=True)
        stage(args.archive, TARGET, verify=args.verify_staged)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, subprocess.CalledProcessError) as e:
        parser.exit(1, f"stage-public-msc: {e}\n")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Reuse the unchanged native DXC from the authenticated upstream BCD IPA."""
import argparse
import hashlib
from pathlib import Path
import re
import runpy
import stat
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
RELEASE = runpy.run_path(str(ROOT / "tools/stage-public-msc.py"))
IPA_SHA256 = RELEASE["RELEASE_SHA256"]
PRIOR_IPA_SHA256 = RELEASE["PRIOR_IPA_SHA256"]
PRIOR_DXC_SHA256 = "4c463c69f8a72d9b62edd23af8f225786e6e6e59b0652a9302477bda2f114914"
digest = RELEASE["digest"]
MEMBER = re.compile(r"Payload/[^/]+\.app/arm64ec-windows/dxcompiler-optin\.dll")
TARGET = ROOT / "app/Madeira/arm64ec-windows/dxcompiler-optin.dll"


def release_dxc(archive):
    actual = digest(archive)
    prior = actual == PRIOR_IPA_SHA256
    if actual != IPA_SHA256 and not prior:
        raise ValueError("Unrecognized IPA hash")
    with zipfile.ZipFile(archive) as z:
        entries = [info for info in z.infolist() if MEMBER.fullmatch(info.filename)]
        if len(entries) != 1:
            raise ValueError(f"Expected exactly one upstream DXC; found {len(entries)}")
        info = entries[0]
        if info.is_dir() or stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG):
            raise ValueError("DXC archive member is not a regular file")
        if not 15 * 1024**2 <= info.file_size <= 40 * 1024**2:
            raise ValueError("Unexpected DXC member size")
        data = z.read(info)
        if prior and hashlib.sha256(data).hexdigest() != PRIOR_DXC_SHA256:
            raise ValueError("Prior build DXC member hash mismatch")
        return data


def verify_native(path):
    sys.path.insert(0, str(ROOT / "build/wine12"))
    import native_dxc
    native_dxc.verify(path, True)
    with path.open("rb") as dll:
        dll.seek(60)
        dll.seek(int.from_bytes(dll.read(4), "little") + 8)
        if dll.read(4) != bytes(4):
            raise ValueError("Unexpected ARM64EC DXC linker timestamp")


def stage(archive, target, verify=False):
    data = release_dxc(archive)
    expected = hashlib.sha256(data).hexdigest()
    if verify:
        if not target.is_file() or target.is_symlink() or digest(target) != expected:
            raise ValueError("Staged DXC differs from authenticated release member")
        verify_native(target)
    else:
        if target.is_symlink():
            raise ValueError("Unexpected DXC target symlink")
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as f:
            temp = Path(f.name)
            try:
                f.write(data)
                f.close()
                verify_native(temp)
                temp.chmod(0o644)
                temp.replace(target)
            finally:
                temp.unlink(missing_ok=True)
    print(f"Verified pinned native DXC SHA-256: {expected}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--verify-staged", action="store_true")
    args = parser.parse_args()
    try:
        stage(args.archive, TARGET, args.verify_staged)
    except (OSError, ValueError, zipfile.BadZipFile) as e:
        parser.exit(1, f"stage-public-dxc: {e}\n")


if __name__ == "__main__":
    main()

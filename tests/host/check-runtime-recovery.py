#!/usr/bin/env python3
"""Regression checks for pinned archive recovery and tamper rejection."""
import hashlib
import importlib.util
from pathlib import Path
import tempfile
import zipfile

root = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("recovery", root / "tools/recover-1031-runtime.py")
recovery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recovery)


def reject(fn):
    try:
        fn()
    except (ValueError, OSError, zipfile.BadZipFile):
        return
    raise AssertionError("Invalid recovery input accepted")


with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    original = b"test archive bytes"
    recovery.SIZE = len(original)
    recovery.SHA256 = hashlib.sha256(original).hexdigest()
    good = root / "good.zip"
    good.write_bytes(original)
    recovery.verify(good)
    bad = root / "bad.zip"
    bad.write_bytes(b"X" + original[1:])
    reject(lambda: recovery.verify(bad))
    bad.write_bytes(original + b"X")
    reject(lambda: recovery.verify(bad))
    outer, target = root / "outer.zip", root / "target.zip"
    with zipfile.ZipFile(outer, "w") as z:
        z.writestr(recovery.ARCHIVE_NAME, original)
    recovery.unpack_backup(outer, target)
    assert target.read_bytes() == original
    with zipfile.ZipFile(outer, "w") as z:
        z.writestr("../" + recovery.ARCHIVE_NAME, original)
    reject(lambda: recovery.unpack_backup(outer, target))
    with zipfile.ZipFile(outer, "w") as z:
        z.writestr(recovery.ARCHIVE_NAME, b"X" + original[1:])
    reject(lambda: recovery.unpack_backup(outer, target))
    with zipfile.ZipFile(outer, "w") as z:
        z.writestr(recovery.ARCHIVE_NAME, original)
        z.writestr("extra", b"unexpected")
    reject(lambda: recovery.unpack_backup(outer, target))
    # Simulate expiry of the original, followed by a corrupt backup and then a good backup.
    import json
    def fake_fetch(url, destination):
        if url.endswith(f"/{recovery.ORIGINAL_ID}/zip"):
            raise OSError("expired")
        if "?name=" in url:
            destination.write_text(json.dumps({"artifacts": [
                {"id": x, "name": recovery.BACKUP_NAME, "expired": False,
                 "workflow_run": {"head_branch": "native-windows-touch"}}
                for x in (12, 11)]}))
            return
        with zipfile.ZipFile(destination, "w") as z:
            z.writestr(recovery.ARCHIVE_NAME, original if url.endswith("/11/zip") else b"X" + original[1:])
    recovery.fetch = fake_fetch
    output = root / "restored.zip"
    recovery.recover(output)
    assert output.read_bytes() == original
    recovery.recover(output)
    output.write_bytes(b"bad")
    reject(lambda: recovery.recover(output))
print("PASS: pinned runtime recovery, checksum, nested archive and expiry fallback")

#!/usr/bin/env python3
"""Host tests for release DXC extraction; native binary checks run on CI."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import warnings
import zipfile

root = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("stage_public_dxc", root / "tools/stage-public-dxc.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
member = "Payload/Madeira.app/arm64ec-windows/dxcompiler-optin.dll"
sample = b"\0" * (15 * 1024**2)


class ReleaseDXCTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.archive = Path(self.tmp.name) / "BCD.ipa"
        self.target = Path(self.tmp.name) / "dxcompiler-optin.dll"

    def fixture(self, names):
        with zipfile.ZipFile(self.archive, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for n in names:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", UserWarning)
                    z.writestr(n, sample)

    def test_verified_stage(self):
        self.fixture([member, "Payload/Madeira.app/other"])
        with patch.object(mod, "IPA_SHA256", mod.digest(self.archive)), patch.object(mod, "verify_native") as checked:
            mod.stage(self.archive, self.target)
            checked.assert_called_once()
            self.assertEqual(self.target.read_bytes(), sample)
            mod.stage(self.archive, self.target, True)
            self.target.write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                mod.stage(self.archive, self.target, True)

    def test_rejection(self):
        self.fixture([member])
        with self.assertRaises(ValueError):
            mod.release_dxc(self.archive)
        with patch.object(mod, "IPA_SHA256", mod.digest(self.archive)), patch.object(mod, "verify_native", side_effect=ValueError("not ARM64EC")):
            with self.assertRaises(ValueError):
                mod.stage(self.archive, self.target)
            self.assertFalse(self.target.exists())
        self.fixture([member, member])
        with patch.object(mod, "IPA_SHA256", mod.digest(self.archive)), self.assertRaises(ValueError):
            mod.release_dxc(self.archive)

    def test_prior_recovery_pin(self):
        import hashlib
        self.fixture([member])
        with patch.object(mod, "PRIOR_IPA_SHA256", mod.digest(self.archive)), \
             patch.object(mod, "PRIOR_DXC_SHA256", hashlib.sha256(sample).hexdigest()), \
             patch.object(mod, "verify_native"):
            mod.stage(self.archive, self.target)
            mod.stage(self.archive, self.target, True)
            with patch.object(mod, "PRIOR_DXC_SHA256", "0" * 64), self.assertRaises(ValueError):
                mod.release_dxc(self.archive)

    def test_symlink(self):
        link = zipfile.ZipInfo(member)
        link.create_system = 3
        link.external_attr = 0o120777 << 16
        with zipfile.ZipFile(self.archive, "w") as z:
            z.writestr(link, sample)
        with patch.object(mod, "IPA_SHA256", mod.digest(self.archive)), self.assertRaises(ValueError):
            mod.release_dxc(self.archive)


if __name__ == "__main__":
    unittest.main()

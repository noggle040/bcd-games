#!/usr/bin/env python3
"""Host-only tests for the public IPA converter staging and verification."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
import warnings
import zipfile

module_path = Path(__file__).resolve().parents[2] / "tools/stage-public-msc.py"
spec = importlib.util.spec_from_file_location("stage_public_msc", module_path)
msc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(msc)
member = "Payload/Madeira.app/d3d12/libmetalirconverter.dylib"


class StageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.archive = self.root / "BCD.ipa"
        self.target = self.root / "app/Madeira/d3d12/libmetalirconverter.dylib"
        original = msc.RELEASE_SHA256
        self.addCleanup(setattr, msc, "RELEASE_SHA256", original)

    def make_archive(self, names):
        with zipfile.ZipFile(self.archive, "w") as z:
            for name in names:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", UserWarning)
                    z.writestr(name, b"sample")
        msc.RELEASE_SHA256 = msc.digest(self.archive)

    def test_stage_and_verify(self):
        self.make_archive([member, "Payload/Madeira.app/other"])
        msc.stage(self.archive, self.target)
        self.assertEqual(self.target.read_bytes(), b"sample")
        self.assertFalse((self.root / "Payload").exists())
        msc.stage(self.archive, self.target, verify=True)
        self.target.write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            msc.stage(self.archive, self.target, verify=True)
        with self.assertRaises(ValueError):
            msc.stage(self.archive, self.target)

    def test_wrong_archive(self):
        self.make_archive([member])
        msc.RELEASE_SHA256 = "0" * 64
        with self.assertRaises(ValueError):
            msc.stage(self.archive, self.target)
        self.assertFalse(self.target.exists())

    def test_missing_or_ambiguous_member(self):
        for names in [[], [member, member], [member, member.replace("Madeira.app", "Other.app")]]:
            with self.subTest(names=names):
                self.make_archive(names)
                with self.assertRaises(ValueError):
                    msc.stage(self.archive, self.target)
                self.assertFalse(self.target.exists())

    def test_prior_recovery_and_tampering(self):
        from unittest.mock import patch
        import hashlib
        self.make_archive([member])
        ipa_bytes = self.archive.read_bytes()
        artifact = self.root / "prior.zip"
        output = self.root / "recovered.ipa"
        with zipfile.ZipFile(artifact, "w") as z:
            z.writestr(msc.PRIOR_IPA_NAME, ipa_bytes)
            z.writestr("SOURCE-COMMIT.txt", msc.PRIOR_SOURCE_COMMIT + "\n")
        with patch.object(msc, "PRIOR_ARTIFACT_SHA256", msc.digest(artifact)), \
             patch.object(msc, "PRIOR_IPA_SHA256", msc.digest(self.archive)), \
             patch.object(msc, "PRIOR_MSC_SHA256", hashlib.sha256(b"sample").hexdigest()), \
             patch.object(msc, "RELEASE_SHA256", "0" * 64):
            msc.recover_prior_ipa(artifact, output)
            msc.stage(output, self.target)
            self.assertEqual(self.target.read_bytes(), b"sample")
            msc.stage(output, self.target, verify=True)
            with patch.object(msc, "PRIOR_MSC_SHA256", "0" * 64), self.assertRaises(ValueError):
                msc.release_library(output)
            with patch.object(msc, "PRIOR_IPA_SHA256", "0" * 64), self.assertRaises(ValueError):
                msc.recover_prior_ipa(artifact, self.root / "invalid.ipa")
            with patch.object(msc, "PRIOR_ARTIFACT_SHA256", "0" * 64), self.assertRaises(ValueError):
                msc.recover_prior_ipa(artifact, self.root / "tampered.ipa")
            self.assertFalse((self.root / "invalid.ipa").exists())
            self.assertFalse((self.root / "tampered.ipa").exists())

    def test_symlink_member(self):
        link = zipfile.ZipInfo(member)
        link.create_system = 3
        link.external_attr = 0o120777 << 16
        with zipfile.ZipFile(self.archive, "w") as z:
            z.writestr(link, b"../../other")
        msc.RELEASE_SHA256 = msc.digest(self.archive)
        with self.assertRaises(ValueError):
            msc.stage(self.archive, self.target)


if __name__ == "__main__":
    unittest.main()

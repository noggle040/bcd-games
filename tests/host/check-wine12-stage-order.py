#!/usr/bin/env python3
"""Guard the public checkout's Wine 12 staging dependency order."""
from pathlib import Path

root = Path(__file__).resolve().parents[2]
workflow = (root / ".github/workflows/build-ipa.yml").read_text()
names = (
    "Build Wine 12 PE modules and profiles (arm64ec, aarch64, i386)",
    "Save Wine 12 PE build trees",
    "Restore i386 farm",
    "Build i386 farm (WoW64)",
    "Save i386 farm",
    "Stage Wine 12 PE farms, profiles, Vulkan, Gecko, spatial audio and NLS",
)
positions = [workflow.index("- name: " + name + "\n") for name in names]
assert positions == sorted(positions), "Restore/build i386 DXMT before staging and auditing the complete Wine farm"
stage = workflow[positions[-1]:workflow.index("\n      #", positions[-1])]
assert "stage-single-engine-pe.py --skip-audit" in stage
assert "set -euo pipefail" in stage and "tee wine12-stage.log" in stage
for dll in ("d3d10core.dll", "dxgi.dll", "d3d11.dll", "winemetal.dll"):
    assert dll in stage, f"{dll} missing from staging prerequisites"
assert "stage-single-engine-pe.py --audit-only" in workflow[positions[-1]:]
print("PASS i386 DXMT dependencies are staged before Wine Vulkan import checks; final farm audit retained")

#!/usr/bin/env python3
"""Check the opt-in input path is wired without replacing existing mouse paths."""
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
root = Path(__file__).resolve().parents[2]
read = lambda p: (root / p).read_text()
# BCD's original licence block must remain the first three lines. Preserve
# each fork's dated modification notice after the original licence/credits.
bcd_licence = (
    "// SPDX-License-Identifier: GPL-3.0-only\n"
    "// Copyright 2026 thebcd69 (BCD)\n"
    "// BCD Material: additional terms under GPL-3.0 section 7 apply; see LICENSE-BCD.md.\n"
)
for name in (
    "BCDGestureHelp.swift", "BCDMenuMore.swift", "BCDSessionFeel.swift",
    "BCDSessionFeelLive.swift", "BCDSessionLive.swift", "BCDSettingsLive.swift",
    "BCDSettingsSections.swift",
):
    assert read("app/Madeira/" + name).startswith(bcd_licence), f"{name}: original license header moved"
swift = read("app/Madeira/ContentView.swift")
bridge = read("app/Madeira/Winios/Winios.m")
driver = read("build/win32u-unix/driver_ios.c")
server = read("build/wineserver/queue_ios.c")
for phase in ("began", "moved", "ended", "cancelled"):
    assert f"if routeNativeTouch(touches, event, .{phase}) {{ return }}" in swift
assert 'nativeTouchMode = j["nativeTouchMode"] as? Bool ?? false' in swift
assert "nativeTouchInterrupted(); return" in swift
assert "winios_drain_native_touch();" in bridge
start = driver.index("void winios_drv_post_native_touch(")
end = driver.index("/* The dedicated navigation keys", start)
native = driver[start:end]
assert "input.type = INPUT_HARDWARE" in native
for msg in ("WM_POINTERDOWN", "WM_POINTERUPDATE", "WM_POINTERUP", "POINTER_MESSAGE_FLAG_CANCELED"):
    assert msg in native
assert "input.type = INPUT_MOUSE" not in native
assert "server_send_hardware_message( NULL, 0, &input, MAKELONG(nx, ny) )" in native
assert "input->hw.msg == WM_POINTERDOWN );" in server
assert "pointer->win = win ? win : shallow_window_from_point" in server
with TemporaryDirectory() as d:
    exe = str(Path(d) / "native-touch-test")
    run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", str(root / "tests/host/native_touch_queue_checks.c"), "-o", exe], check=True)
    run([exe], check=True)
print("native Windows touch integration checks PASS")

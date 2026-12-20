# Native Windows touch (experimental)
This fork adds an opt-in fourth pointer mode. Choose **Settings → Controls → Pointer → Native Windows touch (experimental)**, or in-game **Controls → Mouse & pointer → A finger on the game**. The mode is saved like the other pointer modes; the session's remembered settings accept it too.

Unlike Touch (mouse) / Tap to click, direct UIKit fingers become independent Wine hardware pointer contacts, with stable IDs 2–11, down/move/up/cancel phases and guest coordinates using BCD's existing surface/desktop and window mapping. The Wine hardware path produces `WM_POINTERDOWN`, `WM_POINTERUPDATE`, and `WM_POINTERUP` with `PT_TOUCH` pointer information; the wineserver hit-tests the initial contact and keeps its target until release. Wine may promote the primary contact to compatibility mouse messages (as Windows does); the iOS view does not synthesize additional clicks or scroll wheel events. On release/cancellation the queue reserves a slot even under saturation.

Existing Trackpad, Touch (mouse), Mouse-look, hardware mouse and controller modes remain. Native contacts bypass aim, mouse gesture bindings and the touch-to-mouse gate. The Duo lower trackpad and TV output keep their existing trackpad behavior. Native touch is off by default.

## Status and limitations
- Experimental source implementation, not yet validated by an iOS build or a real device.
- The pinned Wine 12 code supports pointer messages and basic `GetPointerInfo` / `GetPointerType`, but its legacy `WM_TOUCH`/ `GetTouchInputInfo` implementation, full pointer-frame history, contact geometry/pressure, and digitizer enumeration are not fully implemented. Games using those APIs exclusively may still need mouse mode. A follow-up needs to validate the exact input API used by each target game.
- No IPA is published by this branch. The upstream GitHub Actions IPA job is intentionally limited to the owner's repository and depends on its build environment. A compatible macOS/Xcode build environment, BCD's submodule pins, and permitted Metal Shader Converter inputs are needed. Do not simply remove the guard or assume upstream private assets exist in this fork.

## Host test
From the repository root:
```sh
cc -std=c11 -Wall -Wextra -Werror tests/host/native_touch_queue_checks.c -o /tmp/bcd-native-touch-test
/tmp/bcd-native-touch-test
```

The additional `python3 tests/host/check-native-windows-touch.py` runs the host test and checks the bridge wiring. `tests/host/native_touch_probe_win32.c` is a small Windows-side diagnostic to build with MSVC or MinGW and run in the fork before testing games; it logs each pointer contact and any promoted mouse clicks.

## Real-device validation checklist
1. Build the app and its Wine runtime together, sideload on iPhone/iPad, and enable Native Windows touch.
2. In a Win32 pointer-event diagnostic, verify that a tap produces down/up with `GetPointerType == PT_TOUCH`, and coordinates align at the edges of the viewport.
3. Touch with two fingers; IDs must differ and survive motion independently. Verify releasing one finger does not release the other.
4. Drag outside the initial window and verify its target still receives the release; interrupt the app and confirm cancellation. Repeat after rotation/fold.
5. Repeat in a direct launch and Wine desktop, with letterboxing and a windowed game. Test Duo tabletop and a connected mouse/controller.
6. Test *Slay the Spire 2* and other lawfully obtained touch-aware games; note whether they consume pointer events or depend on legacy WM_TOUCH. Test mouse mode remains unchanged. If the game doesn't see touch, don't mark the feature as working until its actual Windows input API is supported.

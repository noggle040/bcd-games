# Native Windows touch (experimental)
This fork adds an opt-in fourth pointer mode. Choose **Settings → Controls → Pointer → Native Windows touch (experimental)**, or in-game **Controls → Mouse & pointer → A finger on the game**. The mode is saved like the other pointer modes; the session's remembered settings accept it too.

Unlike Touch (mouse) / Tap to click, direct UIKit fingers become independent Wine hardware pointer contacts, with stable IDs 2–11, down/move/up/cancel phases and guest coordinates using BCD's existing surface/desktop and window mapping. The Wine hardware path produces `WM_POINTERDOWN`, `WM_POINTERUPDATE`, and `WM_POINTERUP` with `PT_TOUCH` pointer information; the wineserver hit-tests the initial contact and keeps its target until release. Wine may promote the primary contact to compatibility mouse messages (as Windows does); the iOS view does not synthesize additional clicks or scroll wheel events. On release/cancellation the queue reserves a slot even under saturation.

Existing Trackpad, Touch (mouse), Mouse-look, hardware mouse and controller modes remain. Native contacts bypass aim, mouse gesture bindings and the touch-to-mouse gate. The Duo lower trackpad and TV output keep their existing trackpad behavior. Native touch is off by default.

## Status and limitations
- Experimental source implementation, not yet validated by an iOS build or a real device.
- The pinned Wine 12 code supports pointer messages and basic `GetPointerInfo` / `GetPointerType`, but its legacy `WM_TOUCH`/ `GetTouchInputInfo` implementation, full pointer-frame history, contact geometry/pressure, and digitizer enumeration are not fully implemented. Games using those APIs exclusively may still need mouse mode. A follow-up needs to validate the exact input API used by each target game.
- This branch includes a GitHub Actions build on the standard `xcode-27` arm64 runner. It uses the pinned public BCD sources and verified converter inputs, and skips the upstream owner's private signing, upload and email steps. It produces an ad-hoc-signed unsigned IPA and a Windows diagnostic as a 3-day Actions artifact, not a public release. Artifacts in the public fork may be downloaded by authenticated GitHub users. The build is experimental and not a guarantee of device compatibility.
- The IPA preserves BCD's original bundle identifier for runtime/JIT helper compatibility. Depending on the sideloader, it may replace an existing installation. Back up BCD's data before installing or use a separate signing identity if the sideloader supports it.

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

## Build an IPA (GitHub Actions)

Build 1025: the public export omits the original author's log intake worker, private log analysis tools and internal documentation. Build 1024 stopped on a test trying to read that absent worker (the native-touch check passed). The default workflow now runs a focused experimental host-test selection (native touch, related controls/input, catalog, system and packaging checks), rather than the entire unrelated upstream host regression suite. The additional publicly available regression checks are opt-in via `extended_public_checks`; known private-dependent checks run only if their private inputs are present. No private services or documents are fabricated. All compilation, embedded-runtime, binary, archive and IPA integrity steps remain mandatory, with their original failure behavior. This is not a full upstream release qualification. The upstream manual Send Log and Feedback client endpoints are unchanged; do not use them to submit fork-specific reports to the original developer.

Build 1026: preserves the original BCD licence headers at the beginning of all modified files (with the dated touch modification notice below). Build 1025 failed the in-game layer's exact header test; its remaining in-game checks, including the Swift preview build, passed. The native touch check now tests the licence prefixes too. Slower auto-tune checks run after UI/input preflight, and FEX/LLVM verification runs only if its build/cache stage was reached, preventing misleading missing-build errors after an earlier failure.

Build 1027: Build 1026 passed native touch, UI/controller and session validations and built/cached Wine host tools, GnuTLS, FFmpeg, OpenGL libraries and patched MoltenVK. It stopped at the WoW64 Vulkan check because two internal Markdown documents are absent in the public export. Their documentation assertions now run only when the files are present; the actual Vulkan code, compiler/harness and package assertions are unchanged and remain required. The optional KosmicKrisp stage now uses Homebrew LLVM 22 (the upstream SPIRV translator supports 21/22, not LLVM 23). If that optional stage still fails, the existing fallback omits KosmicKrisp.

Build 1028: Build 1027 built KosmicKrisp, ntdll-unix and wineserver successfully and passed the full WoW64 Vulkan check. It stopped on the upstream Vulkan FPS-cap real-time measurement: waits overshot on the shared runner, including an 8 ms synthetic workload averaging 40 ms per frame. For the experimental GitHub build, the same extracted production pacing function now runs against a deterministic Mach clock with a non-unit timebase, exact deadlines, competing caps, no-wait cases, and late-wakeup recovery. The original physical-clock timing test remains the default for local macOS runs; this is not on-device FPS validation. Patch/wiring checks remain required; production rendering code is unchanged.

Build 1029: Build 1028 passed the touch checks and compiled Wine, FEX, LLVM, DXGI/D3D11 and Metal shader headers. It stopped because the public export omits Apple's proprietary iOS Metal Shader Converter library. Before expensive compilation, the workflow now stages only the exact converter member from the official upstream v0.1.1023 IPA (release archive SHA-256 `1526944023f800c0ab8663c8cb4bfab2bc77e097cddb430fcb8793fc1f0cf9e2`). Upstream v0.1.1023 uses the same 4.0 beta 4 converter package, headers and original dylib pin. The official release member can differ from the original dylib because of signing; the complete release SHA-256 and member bytes are verified instead, and the iOS platform, arm64 architecture and required exported APIs are checked before the build. Original installer and vendored-header hash checks are preserved. The standalone library is neither committed nor cached/uploaded separately; the existing Apple notices accompany the built app. The actual release extraction and iOS validation must pass on the runner.

An update to this workflow on the native-windows-touch branch also triggers a focused build automatically.
Open **Actions → Build BCD Native Touch IPA (unsigned)**, choose **Run workflow**, select branch `native-windows-touch`, and dispatch. The build can take several hours on a cold runner; a run is not a successful IPA until its artifact is available. Download the `BCD-NativeTouch-*` artifact, extract the IPA, and sideload it with your own existing signing method (SideStore/AltStore/LiveContainer). The archive also contains the Win32 probe and SHA-256 checksums. Do not install an unsigned IPA directly from Files.

# Independent upstream recovery (build 1034)

The original BCD public repository and its release endpoint are unavailable.
The four runtime gitlinks remain unchanged; their URLs now point at verified
public mirrors. The build checks each pin after recursive checkout.

The proprietary iOS shader converter and unchanged native DXC are recovered
only from the exact previously successful fork build 1031, not unknown IPA
downloads. The full original artifact is pinned:

- Successful run: 50756514939; artifact: 17421481529
- Artifact filename locally: BCD-1031-artifact.zip
- SHA-256: 8d3bcbd294ef0585925e8e6ed6f7af2da9d7a22bf38e57ccd40f883d4317cae0
- Source commit: 427d2d5502a9314f636bad2d848754ae3d1b4812

The source build first recovers that verified artifact. If expired, it
downloads a same-repository BCD-1031-runtime-recovery archive and validates
the unchanged inner ZIP. The separate Linux preservation workflow can
refresh the verified archive, with retention requested at 90 days (repository
limits apply). Re-run preservation before its newest artifact expires.
Keep the owner's separately saved exact full archive as a permanent offline
backup; a GitHub Actions artifact is not permanent storage. Do not commit
standalone proprietary binaries or use unverified mirrors for them.

For an authorized local iOS 27 SDK build, restore the saved original ZIP and:

    python3 tools/recover-1031-runtime.py /path/to/BCD-1031-artifact.zip --verify-only
    python3 tools/stage-public-msc.py /path/to/BCD-verified-1031.ipa --recover-1031 /path/to/BCD-1031-artifact.zip
    python3 tools/stage-public-dxc.py /path/to/BCD-verified-1031.ipa

The recovery script accepts a locally restored ZIP at its requested output
path before contacting GitHub. The official release-download mode is retained
as a separate explicit legacy tool option, not a build dependency.

This does not remove the requirement for Xcode 27, or prove native touch on
an actual device; build and on-device tests still need to run.

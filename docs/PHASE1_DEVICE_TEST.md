# Phase 1 — physical Android verification record

**Template only: no device has been tested.** A real tester must replace every
`NOT RUN` with an observed result and supporting notes. Do not mark Phase 1
complete based on this document, desktop screenshots, or CI results alone.

## Build and device identity

- CI run / source commit: NOT RUN
- APK SHA-256: NOT RUN (compare the extracted APK, not the ZIP artifact)
- APK signature checked using Android SDK `apksigner verify`: NOT RUN
- Phone model / Android version / ABI: NOT RUN
- Screen size, resolution, refresh rate, cutout and navigation mode: NOT RUN
- GPU / graphics renderer, if available: NOT RUN
- Date, approximate room conditions and power mode: NOT RUN
- Tester / test session notes (no serial numbers or private account data): NOT RUN

### Optional identity prefill (no functional test)

With exactly one authorized phone connected, run this from the repository root.
It uses read-only ADB queries, compares the installed base APK bytes if
`--compare-apk` is supplied, and writes a new identity-only markdown file:

```sh
python3 scripts/check-android-device.py \
  --compare-apk path/to/extracted/vice-patrol-debug.apk \
  --markdown phase1-identity.md
```

The generated file records the source commit, APK hash, installed-byte match and
detected identity metadata. It intentionally leaves the CI run, signature check,
manual device fields and every functional or sustained-session observation as
`NOT RUN`; copy the relevant values into this checklist only after checking them.
The helper refuses to overwrite an existing file unless `--force` is supplied.
It does not install or launch the APK. ADB may start its local server, and an
installed-byte match does not establish build provenance or physical usability.
Set `ANDROID_SERIAL` if multiple authorized devices are attached; QEMU
emulators are not accepted as a physical phone. Run
`python3 scripts/check-android-device.py --help` for diagnostics and output
options; exit status 0 means readiness, 1 means not ready and 2 means bad local
arguments or an unreadable local APK.

For the current artifact, see the latest entry in `PROJECT_STATUS.md`. Download
only from the linked GitHub Actions run and check its APK hash if you have a
trusted hash tool. This is a development build, not a release. Every CI build
uses a different disposable signing key; Android may refuse an in-place update.
Uninstalling an older build can remove its saved data. Do not uninstall anything
without understanding that consequence. Use a test device/account; enabling
installation from outside an app store has security implications.

## Functional observations

For every row use PASS / FAIL / NOT RUN, and record details, screenshots or
reproduction steps where useful. PASS means observed on this device only.

| Check | Result | Notes / evidence |
| --- | --- | --- |
| Install, launch and remain running for 1 minute | NOT RUN | |
| Visible scene, character and legible controls; note obvious missing textures, clipping or errors | NOT RUN | |
| Drag move, drag look and hold RUN simultaneously; release in different orders | NOT RUN | |
| Start joystick at safe-area edges, drag outside, release; motion stops as expected | NOT RUN | |
| Pause with another finger held; resume without unintended movement | NOT RUN | |
| Android Back button or gesture: pause and resume; repeat | NOT RUN | |
| Change sensitivity and invert; restart app and check persistence | NOT RUN | |
| Background/foreground during movement and while paused; no stuck touches or drift | NOT RUN | |
| Interrupt touch with notification/system UI and return | NOT RUN | |
| Rotate to both landscape directions; repeat while paused, check cutout/navigation insets | NOT RUN | |
| Walk into a wall and alongside it; check idle/walk/run animation and collision | NOT RUN | |
| Camera approaching and leaving wall; look controls and pitch limits | NOT RUN | |
| Controls, UI and scene remain visible and usable across tested orientations | NOT RUN | |

## Sustained-session observations

This is a repeatable starting protocol, not an established performance target or
proof of GPU frame presentation. Record whether the device is charging and
whether a case is on; avoid deliberately overheating it and stop if it becomes
uncomfortably hot or the system issues a warning. Start from a cool device,
launch the build, enable **FRAME MONITOR** in pause and resume, then move/look
around the scene for up to 15 minutes. Record screenshots or manually copy both
monitor lines at approximately 1, 5, 10 and 15 minutes. Note interruptions,
backgrounding and duration. The session elapsed excludes paused/background
intervals; the rolling p95 covers at most the last 600 intervals, not the whole
session. The counter measures main-thread process intervals and adds overhead;
it is not GPU/presentation timing. Supplement with platform tools when
available. The roadmap's 30 FPS is an unconfirmed hypothesis, not a proven gate.

For a sanitized Android-reported snapshot, connect one authorized physical
phone, leave the game running and moving/looking, then run:

```sh
python3 scripts/capture-android-frame-pacing.py \
  --output phase1-frames-1min.json --min-frames 30
```

Repeat at the observation times with different filenames. The helper refuses
QEMU, requires at least the requested usable frame count, and reads
`dumpsys gfxinfo org.vicepatrol.mobile framestats` without resetting counters or
controlling the app. It writes aggregate frame count, flagged/invalid row counts,
p50/p90/p95/p99/max milliseconds, device identity and source commit, but no
serial or raw timestamps. It uses Android's recent `FrameCompleted` minus
`IntendedVsync` samples and excludes rows with non-zero `Flags`; the window and
available history are device/OS dependent. To additionally count frames over a
known refresh budget, pass `--budget-ms 16.67` for a verified 60 Hz mode (or the
appropriate value for another mode). This is not independent GPU/presentation
timing and a short snapshot does not replace the sustained manual observations.
See the [Android framestats documentation](https://developer.android.com/training/testing/performance)
for the platform format.

| Time | Session FPS / sampled seconds / slow count / max ms | Rolling FPS / p95 / max ms | Battery % / temperature or thermal state / notes |
| --- | --- | --- | --- |
| 1 min | NOT RUN | NOT RUN | NOT RUN |
| 5 min | NOT RUN | NOT RUN | NOT RUN |
| 10 min | NOT RUN | NOT RUN | NOT RUN |
| 15 min | NOT RUN | NOT RUN | NOT RUN |

Memory peak and method: NOT RUN. Device/OS thermal warnings, throttling,
crashes, visible stutters, battery changes and reproduction details: NOT RUN.
Attach/cite evidence only if the tester consents; screenshots can contain private
notifications. A missing measurement stays NOT RUN, not PASS. Review results,
fix failures and retest on representative hardware before declaring Phase 1
complete; this single-device template does not define the future device matrix.

## Validate the filled report (completeness only)

Keep the original template for future devices and validate a filled copy:

```sh
python3 scripts/check-phase1-report.py path/to/filled-device-test.md --json
```

Exit status 0 requires every identity field and required functional/sustained
row to be present, all functional results to be PASS, and the session notes to
be recorded. Status 1 means the report is incomplete, has a FAIL/invalid result
or still contains a required `NOT RUN`; status 2 means the file could not be
read. The validator does not verify that observations were made on a real
phone, judge evidence quality, or mark Phase 1 complete. Review the results and
retained evidence separately before making that decision.

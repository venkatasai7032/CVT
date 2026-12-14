# Remaining work and incomplete-item register

Updated 2026-12-14 on branch `arena/65663cd0-cvt`. This is the concise
continuation register; `PROJECT_STATUS.md` retains chronological evidence and
`MOBILE_ROADMAP.md` defines the phase gates.

## Current truth

- **12 phases total; 0 complete.** Work remains on Phase 1. Later phases must
  not be presented as started-and-completed or substituted for Phase 1.
- The native Godot software foundation, Android debug export pipeline, emulator
  smoke, physical-test helpers and report validator exist.
- No representative physical Android phone has been tested. Emulator and
  headless results are not physical-device evidence.
- Latest verified debug-build CI run: [`49291958642`](https://github.com/venkatasai7032/CVT/actions/runs/49291958642),
  source commit `6c0e4e4`, APK SHA-256
  `74de8e9480e7ed24bb15f6f45f482cb76542089be1789938f281b0238e599fd4`.
  The workflow verified its disposable debug signature. Fresh CI keys mean
  builds are not byte-reproducible or reliably update-compatible.
- Latest native CI run: [`49291958670`](https://github.com/venkatasai7032/CVT/actions/runs/49291958670).
  Discovery-based Python verification runs 115 tests, including 75 emulator
  smoke tests; native Godot tests, isolated PCK and desktop smoke also passed.

## Phase 1 — the remaining gate

All of the following remain **NOT RUN on a physical phone**:

- Device/build identity: model, Android version, ABI, screen/refresh/cutout/
  navigation mode, GPU/renderer, test conditions and the exact APK hash/source.
- Local `apksigner verify` of the downloaded APK. CI verification does not
  replace checking the copy actually used by the tester.
- Install, launch and one minute of stable running; visible scene, character,
  textures and legible controls.
- Simultaneous move/look/RUN touch, release ordering, safe-area-edge drag and
  interruption by system UI.
- Pause with another finger held, Android Back/gesture, settings persistence,
  background/foreground while moving and while paused, and stuck-touch checks.
- Both landscape directions, rotation while paused, cutout/navigation insets,
  collision/animation and camera collision/pitch behavior.
- Sustained sessions at approximately 1, 5, 10 and 15 minutes, including the
  debug frame monitor and Android-reported frame snapshots where available.
- Memory peak/method, battery/temperature/thermal warnings, throttling,
  stutters and crash/reproduction notes.
- Review of any failures, fixes and retest on representative hardware. One
  passing phone does not establish a future device matrix.

Use `docs/PHASE1_DEVICE_TEST.md` for the fillable record and
`docs/PHASE1_DEVICE_TEST.md` validation command. The validator checks only
completeness/all-PASS structure; it cannot prove phone use, honest reporting or
evidence quality. Do not change `NOT RUN` to PASS without an observation.

### Known unresolved or limited items

1. **Android `CONFIG_ASSETS_PATHS` relaunch:** an emulator failure destroyed
   the activity and started a second Godot native initialization in the same
   process, followed by `SIGILL`. In controlled manual samples, 0-second
   post-install launches failed twice in three attempts; 5-second and 15-second
   samples passed. This is a small non-randomized sample, not a safe-delay
   threshold. The 15-second QEMU-only delay is an experiment, not a product fix.
   Relevant runs: `49274835932` and `49280115493` failed; `49275833800`,
   `49275837955`, `49280119738` and `49280123778` passed.
   A source audit in `docs/ANDROID_ASSET_PATH_RELAUNCH.md` found that Godot
   4.4.1's standard template uses compile SDK 34 and cannot normally declare
   the API-36-public `assetsPaths` token. A custom Android build with an
   API-36-capable toolchain is a possible future experiment, not a proven fix;
   ordinary export-preset changes and Godot upgrades alone are not a
   demonstrated mitigation.
2. **Intermittent `Parameter "t" is null`:** one Android run emitted 119 lines
   (`47500765556`) before source-context diagnostics were available. It has not
   recurred in later passing runs. The cause is unknown and no fix is claimed.
   Stage counts and bounded source/stack context must be inspected if it returns.
3. **Emulator cutout limitation:** the API 34 overlay left app-visible safe area
   at `(0, 0, 1280, 720)`, so the smoke explicitly skips that inset check. Real
   cutout/navigation-inset usability remains unverified.
4. **Notification shade:** this emulator does not auto-pause for the shade, so
   the interruption assertion skips. This is not physical system-UI evidence.
5. **Frame pacing:** the debug monitor measures main-thread callback intervals.
   `capture-android-frame-pacing.py` reads Android `gfxinfo framestats`.
   Neither is independent GPU/presentation timing or a sustained benchmark.
6. **Adaptive layout limits:** extremely small controls can be illegible, and
   controls can still overlap if no suitable region below PAUSE exists.
7. **iOS:** no build/device pipeline has been run; suitable macOS/Xcode
   hardware is required. Android remains the first target.

## Phases 2–12 — not complete

| Phase | Work still required |
| --- | --- |
| 2. City foundation and streaming | Original connected map/districts/landmarks, chunk streaming, navigation and memory budgets; current roads/props are an unstreamed blockout. |
| 3. Visual-quality vertical slice | Production mobile-optimized art, coherent materials/lighting, LODs/shadows, asset licenses and measured visual-quality review; current visuals are placeholders. |
| 4. Character and player controls | Final rig/animation state machine, interactions, accessibility and polished physical touch/obstruction testing. |
| 5. Vehicles and driving | Native enter/exit, touch driving, handling/collision, traffic/sirens and camera; legacy browser driving is reference only. |
| 6. Weapons and combat | Original guns/knife, aiming/reload/ammo, melee, damage/reactions, animation/audio and safety/rating review. |
| 7. Police, thief and civilian AI | Navigation, theft, awareness, pursuit/evasion, arrest, backup and non-scripted playtests. |
| 8. Missions, theft and economy | Multiple native end-to-end missions, police response, loot recovery, rewards, fail/retry and persistence. |
| 9. Open-world systems and progression | Activities, map/navigation, dispatch, progression, world/save persistence and meaningful exploration. |
| 10. Audio, UX, accessibility and localization | Original/licensed soundscape, voice, menus, accessible controls/UI and Telugu/English localization on devices. |
| 11. Optimization, QA and production content | Final assets, streaming/scalability, memory/thermal/battery profiling, crash recovery, compatibility and the measured device matrix. The 30 FPS figure remains a hypothesis. |
| 12. Release preparation and handoff | Release signing, privacy/security, ratings, store assets/licensing, release-candidate verification and maintenance; no store publication is implied. |

## Legacy web reference

The Vite/Three.js app remains reference only, not the mobile product. After
`npm install`, all 54 JavaScript tests pass and `npm run build` succeeds. Its
large-chunk warning and unbenchmarked browser behavior do not validate the
Godot game. `node_modules/` and `dist/` are generated locally and are not part of
the deliverable.

## Next action

Connect one authorized representative physical Android phone with ADB,
download the exact CI APK, follow `docs/PHASE1_DEVICE_TEST.md`, retain only
consented/non-private evidence, and validate a filled copy with:

```sh
python3 scripts/check-phase1-report.py path/to/filled-device-test.md --json
```

If the phone is unavailable, software/tooling can be maintained, but Phase 1
cannot honestly be marked complete.

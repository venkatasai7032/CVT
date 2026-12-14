# Android `CONFIG_ASSETS_PATHS` relaunch: source audit and mitigation boundary

Audit date: 2026-12-14. Scope: determine whether the current Godot 4.4.1
standard Android export offers a practical, supported way to avoid the
intermittent activity recreation that causes same-process Godot
reinitialization. **Conclusion: not through an ordinary export-preset change.**
A custom Android build/toolchain is a possible future experiment, but it is not
a proven product fix and has not been adopted for the Phase 1 debug pipeline.

## Observed failure

Runs `47305148646`, `49274835932` and `49280115493` recorded Android relaunch
mask `0x80000000` (`CONFIG_ASSETS_PATHS`). Android destroys the activity, then
Godot native initialization starts again in the surviving process, producing
singleton failures and `SIGILL`. Runs `49275833800`, `49275837955`,
`49280119738` and `49280123778` passed with the same signature absent or not
reproduced. The sample does not identify the trigger or prove a safe launch
delay. It is separate from the earlier `Parameter "t" is null` occurrences.

`CONFIG_ASSETS_PATHS` is a configuration-diff category, not proof that a game
file such as a GLB caused the event. Android's `Configuration.updateFrom()`
sets it when the hidden `assetsSeq` value changes. Android documents runtime
resource overlays and split APKs as uses of this mechanism. In this project it
has only been observed around disposable-emulator installation/startup. The
specific emulator subsystem and timing that changed `assetsSeq` remain unknown.

## What the Godot 4.4.1 source shows

- The standard app template's `GodotApp` declares
  `layoutDirection|locale|orientation|keyboardHidden|screenSize|smallestScreenSize|density|keyboard|navigation|screenLayout|uiMode`,
  but not `assetsPaths`: [Godot 4.4.1 `AndroidManifest.xml`, line 49](https://github.com/godotengine/godot/blob/49a5bc7b616bd04689a2c89e89bda41f50241464/platform/android/java/app/AndroidManifest.xml#L49).
- The same template uses compile SDK 34, target SDK 34 and build-tools 34.0.0:
  [`app/config.gradle`, lines 2–9](https://github.com/godotengine/godot/blob/49a5bc7b616bd04689a2c89e89bda41f50241464/platform/android/java/app/config.gradle#L2-L9).
- Android's public manifest-token definition for `assetsPaths` is present in
  the Android 16 source:
  [`attrs_manifest.xml`, line 1080](https://github.com/aosp-mirror/platform_frameworks_base/blob/99b01a65cc4c104933788b3143285ab6bae65827/core/res/res/values/attrs_manifest.xml#L1078-L1080).
  It is absent from the Android 14/15 copies inspected. Thus the Godot 4.4.1
  compile-SDK-34 standard template cannot be given that token using its normal
  public manifest vocabulary. This is a **compile-time availability** fact;
  it does not by itself prove the runtime bit is ignored on Android 14.
- AOSP 14 defines `CONFIG_ASSETS_PATHS = 0x80000000` as a hidden constant and
  `ActivityRecord.shouldRelaunchLocked()` compares changed bits with
  `ActivityInfo.getRealConfigChanged()`:
  [`ActivityInfo.java`, lines 955–961](https://github.com/aosp-mirror/platform_frameworks_base/blob/299fe6f5d6fc6f1af7c3411dcf4e5efdf7217368/core/java/android/content/pm/ActivityInfo.java#L955-L961)
  and [`ActivityRecord.java`, lines 9689–9710](https://github.com/aosp-mirror/platform_frameworks_base/blob/299fe6f5d6fc6f1af7c3411dcf4e5efdf7217368/services/core/java/com/android/server/wm/ActivityRecord.java#L9689-L9710).
  Therefore a correctly encoded bit may be honored on API 34, but this must be
  demonstrated with an actual custom APK and merged-manifest read-back; it is
  not established here.
- A scan of Godot 4.4.1 `platform/android` found no `addAssetPath` or
  `assetsSeq` call. `FileAccessAndroid::setup()` obtains the app's existing
  `AssetManager` with `AAssetManager_fromJava()`:
  [`file_access_android.cpp`, lines 173–176](https://github.com/godotengine/godot/blob/49a5bc7b616bd04689a2c89e89bda41f50241464/platform/android/file_access_android.cpp#L173-L176).
  There is no project call to remove as a fix.

## Practical decision

1. **Keep the current standard export unchanged for the Phase 1 phone gate.**
   `gradle_build/use_gradle_build=false` stays. `project.godot`, GDScript and
   ordinary export preset options cannot add an activity `configChanges` bit.
2. **Do not use binary-manifest patching as the default build.** It would
   invalidate the APK signature, depend on internal Android details, and need
   independent validation on every build. That is not a production-quality
   substitute for an Android build.
3. **A possible future experiment is a custom Godot Android Gradle build** with
   an API-36-capable compile/build toolchain and an explicit `assetsPaths`
   declaration. Before adoption it must: read back the merged binary manifest
   to prove `0x80000000` is present; build/sign reproducibly; pass native and
   emulator checks; and demonstrate overlay/asset-sequence behavior on API 34
   and a physical phone. Switching `use_gradle_build=true` alone is insufficient
   without installing and modifying the Android build template.
4. **Lifecycle safety remains necessary even if that experiment passes.** Other
   unhandled configuration changes or system actions can still recreate an
   activity. A Godot Android app must not initialize the engine twice in one
   process. Handling that robustly would also require custom Android code and
   a defined fresh-process/user-state policy.
5. The QEMU-only post-install wait remains a test-harness mitigation only. A
   delay cannot prevent later runtime-overlay changes and is not a product
   repair. No physical-phone reliability claim follows from this source audit.

## What would change this decision

A maintained Godot release/template that explicitly supports the required
`configChanges` bit and safe activity recreation would remove much of the
custom-build burden. Verify the actual release template rather than assuming a
version number is enough. Until then, the physical checklist remains the
authoritative Phase 1 gate.

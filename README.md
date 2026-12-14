# Vice Patrol — native mobile open-world project

The primary product is now the Godot 4 native mobile game in [`mobile/`](mobile/README.md), targeting Android first and iOS later. The large original cops-and-thieves open-world game is planned in **12 phases**; phase 1 is in progress and none are complete. See [`docs/MOBILE_ROADMAP.md`](docs/MOBILE_ROADMAP.md) for phase gates and the new-chat prompt, [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md) for current evidence, and [`docs/REMAINING_WORK.md`](docs/REMAINING_WORK.md) for the incomplete-item register. GitHub Actions has built and signature-verified disposable-key debug APKs, but no physical-phone test has occurred and no APK is a release build.

The section below documents the earlier browser prototype, retained as reference. It is not the mobile app or the finished game.

---

# Vice Patrol: The Getaway

A work-in-progress browser-based 3D cops-and-thief prototype inspired by the atmosphere of early 2000s open-world games. Select a jewelry, cash or valuables dispatch and arrest the thief. If he reaches his getaway car, pursue and disable it before he escapes. The city is procedurally assembled and the characters use CC0 retro-style placeholder models with rigged animations; this is not a full GTA-quality game or a recreation of GTA assets.

## Run locally

Requires Node.js 18 or newer.

```sh
npm install
npm run dev
```

Open the URL printed by Vite in a browser with WebGL support. Use a keyboard: **WASD** or **arrow keys** to move, **Shift** to sprint, and **Space** to arrest when close to the suspect or brake while driving, **E** to enter or exit the patrol car, **V** to toggle the siren while driving, and **P** to pause or resume. Use WASD/arrows to drive; release the accelerator and slow down before exiting. Arrests are on foot only. The pink marker and minimap indicate the suspect's location.

Closed cases, protected value and best times are stored in browser local storage when available. The three dispatches use the same mission mechanics. Build for production with `npm run build`.

## City visual pass

The Ocean Drive scene includes three original AI-generated facade textures, a jewelry storefront, cafe terraces, four extended connected cross streets with neighboring blocks and additional three-dimensional facade trim, procedural road and sidewalk surfaces, instanced palm trees, street furniture, traffic lights, a gradient sky, atmospheric fog, and shadows. Distant building groups are hidden based on the player’s position and their static meshes are batched by material. These optimizations have not yet been benchmarked. Choose **Explore the City** on the opening screen to walk around without a mission timer; press **Escape** to return to the menu. The scene remains a work-in-progress rather than a finished photorealistic city.

## Project handoff and next steps

See [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md) for the user’s vision, completed work, verification, limitations, and ordered roadmap. Read it when continuing in a new chat. Run `npm test` for the mission state tests.

## Third-party character assets

Three rigged placeholder character models are from Scitizia: people (CC0). See [attribution and source](public/models/scitizia/ATTRIBUTION.md) and the included license. A procedural fallback is used if loading fails.

## Patrol-car prototype

The police car can be driven on the boulevard in either mission or exploration mode. Steering, acceleration, reverse, a simple follow camera and basic circular collisions against cars are implemented; these are not realistic vehicle physics. Vehicle placeholders are from Quaternius (CC0); see [vehicle attribution](public/models/quaternius/ATTRIBUTION.md).

## Getaway chase

The suspect first runs to the getaway car. If he gets in, follow the pink marker and ram the moving car twice at speed to disable it. At the fourth intersection the car picks the side street away from the officer; the minimap shows the cross streets. Brake with Space, exit with E, then use Space to arrest the suspect on foot. After the getaway is disabled, the officer exits on the accessible side closest to the suspect. The mission ends if the suspect reaches the end of the road or the dispatch timer expires. These interactions are arcade-style, and their in-browser balance still needs playtesting.

## Browser smoke test

Start the Vite server, then run `CHROMIUM_PATH=/path/to/chromium npm run test:browser`. The test requires a compatible Chromium and its operating-system libraries; it uses Playwright and software WebGL. It covers case selection, pause, exploration, driving, siren toggle, on-foot arrest and progress persistence. The test also walks onto a side street. For a staged vehicle pursuit, two impacts, braking, foot arrest, and cash escape path, run `CHROMIUM_PATH=/path/to/chromium npm run test:chase`. This test uses a developer-only fixture that starts partway through the chase; it is not a complete human playthrough or a performance benchmark. Target-device performance and complete unassisted playthroughs still need testing.

## Living city and walking collision

Traffic follows lanes, slows for nearby cars and shifts toward the curb for a patrol car with its siren on. Pedestrians walk the sidewalks and briefly move away from nearby chases or sirens. On-foot movement has approximate collision against selected street furniture and cars. These are lightweight arcade behaviors, not full traffic or pedestrian simulation.

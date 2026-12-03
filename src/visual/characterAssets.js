import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { clone } from 'three/addons/utils/SkeletonUtils.js';

// Each GLB is downloaded once; each actor gets its own skeleton and mixer.
const loader = new GLTFLoader();
const cache = new Map();
const requiredClips = ['parado', 'andar', 'correr'];

function loadSource(name) {
  if (!cache.has(name)) {
    const url = `${import.meta.env.BASE_URL}models/scitizia/${name}.glb`;
    // Remove rejected entries so a subsequent request can retry.
    const pending = loader.loadAsync(url).catch(error => { cache.delete(name); throw error; });
    cache.set(name, pending);
  }
  return cache.get(name);
}

export async function attachAnimatedCharacter(actor, name) {
  try {
    const source = await loadSource(name);
    if (!requiredClips.every(name => source.animations.some(clip => clip.name === name))) {
      throw new Error(`Missing locomotion clips in ${name}`);
    }
    const visual = clone(source.scene);
    // Source characters face +Z and use meters; this world's people face -Z and are ~3.6 units tall.
    visual.scale.setScalar(2);
    visual.rotation.y = Math.PI;
    visual.traverse(object => {
      if (object.isMesh) { object.castShadow = true; object.receiveShadow = true; object.frustumCulled = false; }
    });
    const mixer = new THREE.AnimationMixer(visual);
    const actions = Object.fromEntries(requiredClips.map(clipName => [clipName, mixer.clipAction(source.animations.find(clip => clip.name === clipName))]));
    actor.add(visual);
    // Preserve the procedural fallback until the new asset and animations are ready.
    for (const object of actor.userData.fallbackParts) object.visible = false;
    actor.userData.rig = { mixer, actions, current: 'parado', visual };
    actions.parado.play();
    return true;
  } catch (error) {
    console.warn(`Character asset ${name} unavailable; using procedural fallback.`, error);
    return false;
  }
}

export function updateAnimatedCharacter(actor, dt, clip) {
  const rig = actor.userData.rig;
  if (!rig) return false;
  if (rig.current !== clip) {
    const next = rig.actions[clip];
    next.reset().setEffectiveWeight(1).setEffectiveTimeScale(1).play();
    rig.actions[rig.current].crossFadeTo(next, .18, false);
    rig.current = clip;
  }
  rig.mixer.update(dt);
  return true;
}

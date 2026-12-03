import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

const loader = new GLTFLoader();
const cache = new Map();
export async function attachVehicleAsset(vehicle, name) {
 try {
  if (!cache.has(name)) {
   const path = `${import.meta.env.BASE_URL}models/quaternius/${name}.glb`;
   cache.set(name, loader.loadAsync(path).catch(error => { cache.delete(name); throw error; }));
  }
  const source = await cache.get(name);
  const model = source.scene.clone(true);
  // Pack faces +Z; the game's vehicles face -Z. Scale to the existing street.
  model.rotation.y = Math.PI;
  model.scale.setScalar(1.55);
  model.traverse(child => { if (child.isMesh) { child.castShadow = true; child.receiveShadow = true; } });
  vehicle.add(model);
  for (const part of vehicle.userData.fallbackParts) part.visible = false;
  return true;
 } catch (error) {
  console.warn(`Vehicle asset ${name} unavailable; using procedural fallback.`, error);
  return false;
 }
}

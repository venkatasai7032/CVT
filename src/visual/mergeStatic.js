import { Mesh } from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';

// Merge only direct, static meshes with identical materials and shadow settings.
// Clones are transformed: original geometries may be shared elsewhere in the scene.
export function mergeStaticMeshes(group){
 const batches=new Map();
 for(const mesh of [...group.children]){
  if(!mesh.isMesh||Array.isArray(mesh.material))continue;
  let settings=batches.get(mesh.material);if(!settings)batches.set(mesh.material,settings=new Map());
  const key=`${mesh.castShadow},${mesh.receiveShadow}`;
  if(!settings.has(key))settings.set(key,[]);
  mesh.updateMatrix();const clone=mesh.geometry.clone();clone.applyMatrix4(mesh.matrix);settings.get(key).push({clone,mesh});
 }
 for(const [material,settings] of batches)for(const entries of settings.values()){
  if(entries.length<2){entries[0].clone.dispose();continue;}
  const geometry=mergeGeometries(entries.map(e=>e.clone));
  entries.forEach(e=>e.clone.dispose());
  if(!geometry)continue;
  const merged=new Mesh(geometry,material);merged.castShadow=entries[0].mesh.castShadow;merged.receiveShadow=entries[0].mesh.receiveShadow;
  entries.forEach(e=>group.remove(e.mesh));group.add(merged);
 }
}

import * as THREE from 'three';

function frondGeometry(length) {
  const positions = [], indices = [], segments = 11;
  for (let i=0; i<=segments; i++) {
    const t=i/segments, x=t*length, y=Math.sin(t*Math.PI)*1.15-t*t*2.2, width=Math.sin(t*Math.PI)*.9;
    positions.push(x,y,-width,x,y+.1,0,x,y,width);
    if (i<segments) { const a=i*3; indices.push(a,a+3,a+1,a+1,a+3,a+4,a+1,a+4,a+2,a+2,a+4,a+5); }
  }
  const geometry=new THREE.BufferGeometry();
  geometry.setAttribute('position',new THREE.Float32BufferAttribute(positions,3));
  geometry.setIndex(indices); geometry.computeVertexNormals();
  return geometry;
}

// One instanced trunk mesh and three instanced frond meshes replace hundreds of meshes.
export function createPalmTrees(scene, locations, trunkMaterial, leafMaterials) {
  const trunk=new THREE.InstancedMesh(new THREE.CylinderGeometry(.28,.66,11,10),trunkMaterial,locations.length);
  trunk.castShadow=true; trunk.receiveShadow=true;
  const counts=[0,0,0];
  for (const _ of locations) for (let i=0;i<11;i++) counts[i%3]++;
  const fronds=counts.map((count,index)=>new THREE.InstancedMesh(frondGeometry(5.5+index*.55),leafMaterials[index],count));
  const cursor=[0,0,0], base=new THREE.Object3D(), part=new THREE.Object3D();
  locations.forEach(({x,z,scale},index)=>{
    base.position.set(x,0,z);base.scale.setScalar(scale);base.updateMatrix();
    part.position.set(0,5.5,0);part.rotation.set(0,0,.045);part.scale.set(1,1,1);part.updateMatrix();
    trunk.setMatrixAt(index,new THREE.Matrix4().multiplyMatrices(base.matrix,part.matrix));
    for(let i=0;i<11;i++){
      part.position.set(-.25,10.8+(i%2)*.25,0);part.rotation.set(0,i*Math.PI*2/11,(i%3)*.12);part.updateMatrix();
      fronds[i%3].setMatrixAt(cursor[i%3]++,new THREE.Matrix4().multiplyMatrices(base.matrix,part.matrix));
    }
  });
  const group=new THREE.Group();group.add(trunk,...fronds);scene.add(group);
  for(const mesh of [trunk,...fronds]) { mesh.instanceMatrix.needsUpdate=true; mesh.computeBoundingSphere(); }
  return { group, trunk, fronds };
}

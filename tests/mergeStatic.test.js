import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {mergeStaticMeshes} from '../src/visual/mergeStatic.js';

test('static batching preserves transforms, materials and shadow settings',()=>{
 const group=new THREE.Group(),geo=new THREE.BoxGeometry(1,1,1),mat=new THREE.MeshBasicMaterial();
 for(const x of [0,5]){const mesh=new THREE.Mesh(geo,mat);mesh.position.x=x;mesh.castShadow=true;group.add(mesh);}
 const other=new THREE.Mesh(geo,new THREE.MeshBasicMaterial());other.position.x=10;group.add(other);
 mergeStaticMeshes(group);assert.equal(group.children.length,2);
 const merged=group.children.find(child=>child.material===mat);assert.equal(merged.castShadow,true);
 merged.geometry.computeBoundingBox();assert.equal(merged.geometry.boundingBox.min.x,-.5);assert.equal(merged.geometry.boundingBox.max.x,5.5);
 assert.equal(geo.getAttribute('position').count,24);
});

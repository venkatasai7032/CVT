import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import { DistrictVisibility } from '../src/world/districtVisibility.js';
import { createPalmTrees } from '../src/visual/palmTrees.js';

test('district visibility follows the player and restores blocks when returning', () => {
 const near={visible:true},far={visible:true};const culler=new DistrictVisibility({ahead:100,behind:50});
 culler.add(near,-20);culler.add(far,-150);culler.update(0);
 assert.equal(near.visible,true);assert.equal(far.visible,false);
 culler.update(-150);assert.equal(near.visible,false);assert.equal(far.visible,true);
 culler.update(0);assert.equal(near.visible,true);assert.equal(far.visible,false);
});
test('palm instancing builds one trunk and three frond batches with correct counts', () => {
 const scene=new THREE.Scene(),material=new THREE.MeshBasicMaterial();
 const trees=createPalmTrees(scene,[{x:2,z:-4,scale:1},{x:-2,z:-10,scale:.9}],material,[material,material,material]);
 assert.equal(trees.group.children.length,4);assert.equal(trees.trunk.count,2);
 assert.equal(trees.fronds.reduce((sum,b)=>sum+b.count,0),22);
 const matrix=new THREE.Matrix4();trees.trunk.getMatrixAt(0,matrix);
 const position=new THREE.Vector3().setFromMatrixPosition(matrix);
 assert.deepEqual(position.toArray(),[2,5.5,-4]);
 assert.ok(trees.trunk.boundingSphere.radius>0);
});

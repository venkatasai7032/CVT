import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

for (const name of ['multidao_01', 'tiao', 'lu']) {
  test(`${name} is a valid GLB container with a skin and locomotion clips`, () => {
    const file = readFileSync(new URL(`../public/models/scitizia/${name}.glb`, import.meta.url));
    assert.equal(file.readUInt32LE(0), 0x46546c67); // glTF magic
    assert.equal(file.readUInt32LE(4), 2);
    assert.equal(file.readUInt32LE(8), file.length);
    assert.equal(file.readUInt32LE(16), 0x4e4f534a); // JSON chunk
    const data = JSON.parse(file.subarray(20, 20 + file.readUInt32LE(12)).toString());
    assert.ok(data.skins?.length > 0);
    const animations = data.animations.map(a => a.name);
    for (const clip of ['parado', 'andar', 'correr']) assert.ok(animations.includes(clip));
  });
}

for (const name of ['q-cars-cop', 'q-cars-normalcar1', 'q-cars-normalcar2', 'q-cars-taxi', 'q-cars-suv']) {
  test(`${name} is a GLB with mesh geometry`, () => {
    const file = readFileSync(new URL(`../public/models/quaternius/${name}.glb`, import.meta.url));
    assert.equal(file.readUInt32LE(0), 0x46546c67);
    assert.equal(file.readUInt32LE(4), 2);
    assert.equal(file.readUInt32LE(8), file.length);
    const data = JSON.parse(file.subarray(20, 20 + file.readUInt32LE(12)).toString());
    assert.ok(data.meshes?.length > 0);
  });
}

test('Three.js GLTFLoader can parse the vehicle assets', async () => {
  const { GLTFLoader } = await import('three/addons/loaders/GLTFLoader.js');
  const loader = new GLTFLoader();
  for (const name of ['q-cars-cop', 'q-cars-normalcar1', 'q-cars-normalcar2', 'q-cars-taxi', 'q-cars-suv']) {
    const file = readFileSync(new URL(`../public/models/quaternius/${name}.glb`, import.meta.url));
    const data = file.buffer.slice(file.byteOffset, file.byteOffset + file.byteLength);
    const gltf = await loader.parseAsync(data, '');
    let meshCount = 0;
    gltf.scene.traverse(node => { if (node.isMesh) meshCount++; });
    assert.ok(meshCount > 0);
  }
});

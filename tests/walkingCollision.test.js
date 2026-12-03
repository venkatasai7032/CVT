import test from 'node:test';
import assert from 'node:assert/strict';
import { resolveWalkingMove } from '../src/game/walkingCollision.js';

test('walking stops before a vehicle or piece of street furniture',()=>{
 const p=resolveWalkingMove({x:0,z:0},{x:1,z:0},[{x:2,z:0,radius:1.5}]);
 assert.equal(p.x,0);assert.equal(p.z,0);assert.equal(p.blocked,true);
});
test('a diagonal walk slides along an obstacle when one axis is free',()=>{
 const p=resolveWalkingMove({x:0,z:0},{x:1,z:1},[{x:2,z:1,radius:1.5}]);
 assert.equal(p.x,0);assert.equal(p.z,1);assert.equal(p.blocked,true);
});
test('a player starting inside an obstacle can move out',()=>{
 const p=resolveWalkingMove({x:0,z:0},{x:1,z:0},[{x:0,z:0,radius:2}]);
 assert.equal(p.x,1);assert.equal(p.blocked,false);
});

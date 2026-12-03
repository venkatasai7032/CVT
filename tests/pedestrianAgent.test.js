import test from 'node:test';
import assert from 'node:assert/strict';
import { PedestrianAgent } from '../src/game/pedestrianAgent.js';

test('pedestrians walk in the indicated direction and turn at the city boundary',()=>{
 const p=new PedestrianAgent({x:16,z:24.8,direction:1});p.update(1);
 assert.equal(p.z,25);assert.equal(p.direction,-1);assert.equal(p.heading,0);
});
test('nearby hazards cause a temporary flee toward the sidewalk edge',()=>{
 const p=new PedestrianAgent({x:16,z:0,direction:-1});p.update(.5,[{x:15,z:-2}]);
 assert.ok(p.fear>0);assert.ok(p.x>16);assert.equal(p.direction,1);
 p.update(3,[]);assert.equal(p.fear,0);assert.equal(p.x,16);
});
test('distant hazards do not cause panic and reset restores the pedestrian',()=>{
 const p=new PedestrianAgent({x:-16,z:-20,direction:-1});p.update(1,[{x:0,z:20}]);assert.equal(p.fear,0);
 p.reset();assert.equal(p.z,-20);assert.equal(p.x,-16);assert.equal(p.direction,-1);
});

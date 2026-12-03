import test from 'node:test';
import assert from 'node:assert/strict';
import { PatrolVehicle, PATROL_START } from '../src/game/patrolVehicle.js';

test('patrol vehicle requires proximity to enter', () => {
 const v = new PatrolVehicle();
 assert.equal(v.canEnter({ x: -9, z: 12 }), true);
 assert.equal(v.canEnter({ x: 0, z: 12 }), false);
});
test('accelerates, steers and coasts; exit requires a stop', () => {
 const v = new PatrolVehicle();
 for (let i=0;i<10;i++) v.update(.05,{forward:true});
 assert.ok(v.z < PATROL_START.z);assert.ok(v.speed > 0);assert.equal(v.canExit(),false);
 let x=v.x; v.update(.1,{forward:true,right:true}); assert.ok(v.x>x);
 for(let i=0;i<100;i++) v.update(.05,{});
 assert.equal(v.speed,0);assert.equal(v.canExit(),true);
});
test('reverse steers in the opposite direction', () => {
 const v = new PatrolVehicle(); for(let i=0;i<10;i++) v.update(.05,{reverse:true,right:true});
 assert.ok(v.z > PATROL_START.z);assert.ok(v.heading > 0);
});
test('world bounds stop the car and reset restores it', () => {
 const v = new PatrolVehicle({x:11.9,z:0,heading:-Math.PI/2});
 for(let i=0;i<20;i++) v.update(.05,{forward:true});
 assert.ok(Math.abs(v.x-12)<1e-7);assert.equal(v.speed,0);
 v.reset();assert.equal(v.x,11.9);assert.equal(v.z,0);assert.equal(v.speed,0);
});
test('exit position stays inside pedestrian limits', () => {
 const v = new PatrolVehicle({x:12,z:-450,heading:Math.PI/2});
 const p=v.exitPosition();assert.ok(p.x>=-20&&p.x<=20);assert.ok(p.z>=-450&&p.z<=35);
});

test('brake stops forward and reverse motion without changing direction',()=>{
 const v=new PatrolVehicle();v.speed=15;v.update(.5,{forward:true,brake:true});assert.equal(v.speed,0);
 v.speed=-6;v.update(.3,{reverse:true,brake:true});assert.equal(v.speed,0);
});
test('exit selects an accessible door nearest the fleeing suspect when supplied',()=>{
 const v=new PatrolVehicle({x:0,z:0,heading:0});
 assert.deepEqual(v.exitPosition({x:-10,z:0}),{x:-4,z:0});
 assert.deepEqual(v.exitPosition(),{x:4,z:0});
});

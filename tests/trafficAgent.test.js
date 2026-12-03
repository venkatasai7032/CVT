import test from 'node:test';
import assert from 'node:assert/strict';
import { TrafficAgent } from '../src/game/trafficAgent.js';

test('traffic moves in its lane and has the proper heading',()=>{
 const t=new TrafficAgent({x:6,z:0,direction:-1});t.update(1);assert.ok(t.z<0);assert.equal(t.heading,0);
 const reverse=new TrafficAgent({x:-6,z:0,direction:1});reverse.update(1);assert.ok(reverse.z>0);assert.equal(reverse.heading,Math.PI);
});
test('traffic slows for an obstacle ahead but not behind',()=>{
 const ahead=new TrafficAgent({x:6,z:0,direction:-1});ahead.update(.5,[{x:6,z:-8}]);assert.ok(ahead.speed<7);
 const behind=new TrafficAgent({x:6,z:0,direction:-1});behind.update(.5,[{x:6,z:8}]);assert.equal(behind.speed,7);
});
test('traffic yields toward the curb when an emergency car approaches from behind',()=>{
 const t=new TrafficAgent({x:-6,z:0,direction:1});t.update(.5,[],{x:-6,z:-10});assert.ok(t.x< -6);
 t.update(1,[],null);assert.equal(t.x,-6);
});
test('recycling and reset preserve lane state',()=>{
 const t=new TrafficAgent({x:6,z:50,direction:1});t.recycle(0);assert.equal(t.z,-180);
 t.x=8;t.speed=2;t.reset();assert.equal(t.x,6);assert.equal(t.z,50);assert.equal(t.speed,7);
});

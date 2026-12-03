import test from 'node:test';
import assert from 'node:assert/strict';
import { CROSS_STREETS, isAccessible, constrainMove, streetName } from '../src/world/roadNetwork.js';
import { PatrolVehicle } from '../src/game/patrolVehicle.js';

test('cross streets connect to the boulevard for vehicles and pedestrians',()=>{
 for(const z of CROSS_STREETS){assert.equal(isAccessible(80,z,'vehicle'),true);assert.equal(isAccessible(-80,z+8,'foot'),true);}
 assert.equal(isAccessible(80,0,'vehicle'),false);assert.equal(isAccessible(80,-48+6,'vehicle'),false);
});
test('movement stops at a road edge and can traverse the intersection',()=>{
 const restricted=constrainMove({x:11,z:0},{x:15,z:0},'vehicle');assert.ok(Math.abs(restricted.x-12)<1e-6);assert.equal(restricted.blocked,true);
 const open=constrainMove({x:11,z:-48},{x:50,z:-48},'vehicle');assert.equal(open.x,50);assert.equal(open.blocked,false);
 const offStreet=constrainMove({x:50,z:-48},{x:50,z:-38},'vehicle');assert.ok(Math.abs(offStreet.z+43.5)<1e-6);
});
test('patrol can drive and exit on a cross street',()=>{
 const v=new PatrolVehicle({x:16,z:-48,heading:-Math.PI/2});
 for(let i=0;i<30;i++)v.update(.05,{forward:true});
 assert.ok(v.x>20);assert.ok(isAccessible(v.x,v.z,'vehicle'));
 const exit=v.exitPosition();assert.ok(isAccessible(exit.x,exit.z,'foot'));
});


test('street labels identify the crossing and side streets',()=>{
 assert.equal(streetName(0,0),'OCEAN DRIVE');assert.equal(streetName(0,-48),'1ST STREET CROSSING');
 assert.equal(streetName(-40,-48),'WEST 1ST STREET');assert.equal(streetName(40,-336),'EAST 4TH STREET');
});

test('extended side streets are connected up to the city boundary',()=>{
 for(const z of CROSS_STREETS){assert.equal(isAccessible(145,z,'vehicle'),true);assert.equal(isAccessible(-145,z+8,'foot'),true);}
 assert.equal(isAccessible(151,-48,'vehicle'),false);
});

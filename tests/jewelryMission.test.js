import test from 'node:test';
import assert from 'node:assert/strict';
import { JewelryMission, JEWELRY_MISSION } from '../src/game/jewelryMission.js';

test('robbery transitions into a moving pursuit', () => {
  const mission = new JewelryMission();
  mission.update(3);
  assert.equal(mission.phase, 'robbery');
  assert.deepEqual(mission.suspect, JEWELRY_MISSION.suspectStart);
  mission.update(4);
  assert.equal(mission.phase, 'pursuit');
  assert.ok(mission.suspect.x < JEWELRY_MISSION.suspectStart.x);
  assert.equal(mission.remaining, 68);
});

test('arrest requires proximity and locks the outcome', () => {
  const mission = new JewelryMission();
  assert.equal(mission.arrest({ x: 0, z: 0 }), false);
  assert.equal(mission.arrest({ x: 19, z: -18 }), true);
  mission.update(100);
  assert.equal(mission.phase, 'arrested');
});

test('suspect reaches the getaway and cannot be arrested afterwards', () => {
  const mission = new JewelryMission();
  mission.update(74);
  assert.equal(mission.phase, 'escaped');
  assert.equal(mission.arrest(mission.suspect), false);
});

test('deadline causes escape and reset restores the mission', () => {
  const config = { ...JEWELRY_MISSION, duration: 7, suspectSpeed: 0 };
  const mission = new JewelryMission(config);
  mission.update(7);
  assert.equal(mission.phase, 'escaped');
  mission.reset();
  assert.equal(mission.phase, 'robbery');
  assert.equal(mission.remaining, 7);
  assert.deepEqual(mission.suspect, config.suspectStart);
});

test('large steps and small steps produce the same suspect location', () => {
  const a = new JewelryMission(), b = new JewelryMission();
  a.update(15);
  for (let i = 0; i < 150; i++) b.update(.1);
  assert.equal(a.phase, b.phase);
  assert.ok(Math.abs(a.suspect.x - b.suspect.x) < 1e-6);
  assert.ok(Math.abs(a.suspect.z - b.suspect.z) < 1e-6);
});

test('thief enters the getaway car and drives until intercepted or escaped', () => {
 const mission = new JewelryMission();
 mission.update(30);
 assert.equal(mission.phase, 'vehicle');
 assert.equal(mission.canArrest(mission.suspect), false);
 const z = mission.car.z;
 mission.update(1);
 assert.ok(mission.car.z < z);
 assert.equal(mission.suspect.z, mission.car.z);
});

test('two hard separate impacts disable the getaway and allow an arrest', () => {
 const mission = new JewelryMission(); mission.update(30);
 assert.equal(mission.impactCar(2), false);
 assert.equal(mission.impactCar(12), true); assert.equal(mission.car.health, 50);
 assert.equal(mission.impactCar(12), false); // impact cooldown
 mission.update(1.3);
 assert.equal(mission.impactCar(12), true); assert.equal(mission.phase, 'disabled');
 assert.equal(mission.car.speed, 0); assert.equal(mission.arrest(mission.suspect), true);
});

test('getaway phase has consistent motion across time step sizes', () => {
 const a=new JewelryMission(),b=new JewelryMission();a.update(32);
 for(let i=0;i<320;i++)b.update(.1);
 assert.equal(a.phase,'vehicle');assert.equal(b.phase,a.phase);
 assert.ok(Math.abs(a.car.z-b.car.z)<1e-6);
});

test('getaway chooses the cross street away from the officer', () => {
 const left=new JewelryMission(),right=new JewelryMission();
 left.update(42,{x:20,z:-336});right.update(42,{x:-20,z:-336});
 assert.equal(left.phase,'vehicle');assert.equal(right.phase,'vehicle');
 assert.equal(left.turnSide,-1);assert.equal(right.turnSide,1);
 assert.ok(left.car.x<9);assert.ok(right.car.x>9);
 assert.ok(Math.abs(left.car.z+336)<1e-6);
});

test('disabled suspect exits and continues along a side road', () => {
 const mission=new JewelryMission();mission.update(42,{x:20,z:-336});
 assert.equal(mission.carStage,1);mission.impactCar(20);mission.update(1.3,{x:20,z:-336});mission.impactCar(20);
 assert.equal(mission.phase,'disabled');const x=mission.suspect.x;mission.update(1);
 assert.ok(mission.suspect.x<x);assert.ok(Math.abs(mission.suspect.z+336)<=13);
});

test('cross-street turn is consistent across large and small steps', () => {
 const a=new JewelryMission(),b=new JewelryMission(),officer={x:20,z:-330};
 a.update(43,officer);for(let i=0;i<430;i++)b.update(.1,officer);
 assert.equal(a.phase,b.phase);assert.equal(a.turnSide,b.turnSide);
 assert.ok(Math.abs(a.car.x-b.car.x)<1e-5);assert.ok(Math.abs(a.car.z-b.car.z)<1e-5);
});

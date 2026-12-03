import test from 'node:test';
import assert from 'node:assert/strict';
import { collidePatrol } from '../src/game/collisions.js';

test('car collision separates overlapping cars and stops the patrol', () => {
 const patrol={x:0,z:0,speed:12}; const obj={x:0,z:-3,id:'traffic'};
 const hit=collidePatrol(patrol,[obj]);
 assert.equal(hit.obstacle.id,'traffic');assert.equal(hit.speed,12);assert.equal(patrol.speed,0);
 assert.ok(Math.hypot(patrol.x-obj.x,patrol.z-obj.z)>=4.4-1e-6);
});
test('non-overlapping obstacles do not affect the car', () => {
 const patrol={x:0,z:0,speed:12};assert.equal(collidePatrol(patrol,[{x:8,z:0}]),null);assert.equal(patrol.speed,12);
});
test('exact overlap is resolved without invalid coordinates', () => {
 const patrol={x:0,z:0,speed:4};collidePatrol(patrol,[{x:0,z:0}]);
 assert.ok(Number.isFinite(patrol.x)&&Number.isFinite(patrol.z));assert.equal(patrol.speed,0);
});

test('a pursuing patrol can disable the moving getaway car', async () => {
 const { JewelryMission } = await import('../src/game/jewelryMission.js');
 const { PatrolVehicle } = await import('../src/game/patrolVehicle.js');
 const mission=new JewelryMission();mission.update(30);
 const patrol=new PatrolVehicle({x:9,z:mission.car.z+8,heading:0});patrol.speed=28;
 for(let i=0;i<200&&mission.phase==='vehicle';i++){
  patrol.update(.05,{forward:true});
  const hit=collidePatrol(patrol,[{x:mission.car.x,z:mission.car.z}]);
  if(hit&&Math.abs(hit.speed)>=6)mission.impactCar(Math.abs(-Math.cos(patrol.heading)*hit.speed+mission.car.speed));
  mission.update(.05);
 }
 assert.equal(mission.phase,'disabled');
 assert.equal(mission.arrest(mission.suspect),true);
});

test('patrol can disable a getaway car after it turns onto a cross street', async () => {
 const { JewelryMission } = await import('../src/game/jewelryMission.js');
 const { PatrolVehicle } = await import('../src/game/patrolVehicle.js');
 const { isAccessible } = await import('../src/world/roadNetwork.js');
 const mission=new JewelryMission();mission.update(42,{x:20,z:-336});
 assert.equal(mission.turnSide,-1);
 const patrol=new PatrolVehicle({x:mission.car.x+8,z:mission.car.z,heading:Math.PI/2});patrol.speed=28;
 for(let i=0;i<200&&mission.phase==='vehicle';i++){
  patrol.update(.05,{forward:true});
  const hit=collidePatrol(patrol,[{x:mission.car.x,z:mission.car.z}]);
  if(hit&&Math.abs(hit.speed)>=6){
   const vx=-Math.sin(patrol.heading)*hit.speed,vz=-Math.cos(patrol.heading)*hit.speed;
   const cvx=-Math.sin(mission.car.heading)*mission.car.speed,cvz=-Math.cos(mission.car.heading)*mission.car.speed;
   mission.impactCar(Math.hypot(vx-cvx,vz-cvz));
  }
  mission.update(.05,patrol);
 }
 assert.equal(mission.phase,'disabled');assert.ok(isAccessible(patrol.x,patrol.z,'vehicle'));
 assert.ok(isAccessible(mission.suspect.x,mission.suspect.z,'foot'));assert.equal(mission.arrest(mission.suspect),true);
});

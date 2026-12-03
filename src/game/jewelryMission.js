import { isAccessible } from '../world/roadNetwork.js';

// Deterministic mission simulation. Rendering and input live outside this module.
export const JEWELRY_MISSION = Object.freeze({
  duration: 75,
  robberyDuration: 6,
  suspectSpeed: 6.5,
  arrestDistance: 4.5,
  suspectStart: { x: 19, z: -18 },
  route: [
    { x: 8, z: -21 }, { x: 4, z: -52 }, { x: -5, z: -88 },
    { x: 6, z: -125 }, { x: 9, z: -150 },
  ],
  getawaySpeed: 16,
  turnZ: -336,
  getawayEndX: 147,
  disabledFootSpeed: 4,
  footEscapeZ: -445,
});

export class JewelryMission {
  constructor(config = JEWELRY_MISSION) { this.config = config; this.reset(); }
  reset() {
    this.phase = 'robbery';
    this.remaining = this.config.duration;
    this.robberyRemaining = this.config.robberyDuration;
    this.suspect = { ...this.config.suspectStart };
    this.routeIndex = 0;
    this.heading = 0;
    this.car = { ...this.config.route.at(-1), health: 100, speed: 0, heading: 0 };
    this.carStage=0;this.turnSide=0;
    this.impactCooldown = 0;
  }
  update(dt, officer = {x:0,z:0}) {
    if (!Number.isFinite(dt) || dt <= 0 || this.phase === 'arrested' || this.phase === 'escaped') return;
    let step = Math.min(dt, this.remaining);
    this.remaining = Math.max(0, this.remaining - dt);
    this.impactCooldown = Math.max(0, this.impactCooldown - step);
    if (this.phase === 'robbery') {
      const used = Math.min(step, this.robberyRemaining);
      this.robberyRemaining -= used; step -= used;
      if (this.robberyRemaining <= 0) this.phase = 'pursuit';
    }
    if (this.phase === 'pursuit') {
      let distance = step * this.config.suspectSpeed;
      while (distance > 0 && this.routeIndex < this.config.route.length) {
        const target = this.config.route[this.routeIndex];
        const dx = target.x - this.suspect.x, dz = target.z - this.suspect.z;
        const length = Math.hypot(dx, dz);
        if (length < 1e-8) { this.routeIndex++; continue; }
        this.heading = Math.atan2(-dx, -dz);
        const travel = Math.min(distance, length);
        this.suspect.x += dx / length * travel; this.suspect.z += dz / length * travel;
        distance -= travel;
        if (travel >= length - 1e-8) this.routeIndex++;
      }
      if (this.routeIndex >= this.config.route.length) {
        this.phase = 'vehicle'; this.car.speed = this.config.getawaySpeed;
        step = this.config.suspectSpeed > 0 ? distance / this.config.suspectSpeed : 0;
      } else step = 0;
    }
    if (this.phase === 'vehicle') {
      let distance=this.car.speed*step;
      while(distance>0&&this.phase==='vehicle'){
        const target=this.carStage===0?{x:this.car.x,z:this.config.turnZ}:{x:this.turnSide*this.config.getawayEndX,z:this.config.turnZ};
        const dx=target.x-this.car.x,dz=target.z-this.car.z,length=Math.hypot(dx,dz);
        if(length>1e-8){
          this.car.heading=Math.atan2(-dx,-dz);
          const travel=Math.min(distance,length);this.car.x+=dx/length*travel;this.car.z+=dz/length*travel;distance-=travel;
          if(travel<length-1e-8)break;
        }
        if(this.carStage===0){this.carStage=1;this.turnSide=officer.x<this.car.x?1:-1;}
        else this.phase='escaped';
      }
      this.suspect.x=this.car.x;this.suspect.z=this.car.z;
    } else if (this.phase === 'disabled') {
      this.suspect.x-=Math.sin(this.heading)*this.config.disabledFootSpeed*step;
      this.suspect.z-=Math.cos(this.heading)*this.config.disabledFootSpeed*step;
      if(this.suspect.z<=this.config.footEscapeZ||Math.abs(this.suspect.x)>=this.config.getawayEndX)this.phase='escaped';
    }
    if (this.remaining === 0 && this.phase !== 'arrested') this.phase = 'escaped';
  }
  impactCar(impactSpeed) {
    if (this.phase !== 'vehicle' || this.impactCooldown > 0 || !Number.isFinite(impactSpeed) || impactSpeed < 8) return false;
    this.impactCooldown = 1.2;
    this.car.health = Math.max(0, this.car.health - 50);
    if (this.car.health === 0) {
      this.phase = 'disabled'; this.car.speed = 0;this.heading=this.car.heading;
      const side={x:Math.cos(this.heading)*4,z:-Math.sin(this.heading)*4};
      const first={x:this.car.x-side.x,z:this.car.z-side.z};
      const second={x:this.car.x+side.x,z:this.car.z+side.z};
      const position=isAccessible(first.x,first.z,'foot')?first:isAccessible(second.x,second.z,'foot')?second:{x:this.car.x,z:this.car.z};
      this.suspect.x=position.x;this.suspect.z=position.z;
    }
    return true;
  }
  distanceFrom(position) { return Math.hypot(position.x - this.suspect.x, position.z - this.suspect.z); }
  canArrest(position) {
    return ['robbery', 'pursuit', 'disabled'].includes(this.phase) && this.distanceFrom(position) <= this.config.arrestDistance;
  }
  arrest(position) { if (!this.canArrest(position)) return false; this.phase = 'arrested'; return true; }
}

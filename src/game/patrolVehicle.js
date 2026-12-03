import { constrainMove, isAccessible } from '../world/roadNetwork.js';

// Small kinematic vehicle controller, independent of rendering and input.
export const PATROL_START = Object.freeze({ x: -9, z: 9, heading: 0 });
export class PatrolVehicle {
  constructor(start = PATROL_START) { this.start = start; this.reset(); }
  reset() { this.x = this.start.x; this.z = this.start.z; this.heading = this.start.heading; this.speed = 0; }
  distanceFrom(position) { return Math.hypot(position.x - this.x, position.z - this.z); }
  canEnter(position) { return this.distanceFrom(position) <= 5; }
  canExit() { return Math.abs(this.speed) < 1.2; }
  update(dt, input = {}) {
    if (!Number.isFinite(dt) || dt <= 0) return;
    const forward = !!input.forward, reverse = !!input.reverse;
    if (input.brake) {
      const remaining = Math.max(0, Math.abs(this.speed) - 30 * dt);
      this.speed = remaining ? Math.sign(this.speed) * remaining : 0;
    } else if (forward !== reverse) {
      const direction = forward ? 1 : -1;
      const acceleration = this.speed * direction < 0 ? 24 : direction > 0 ? 14 : 10;
      this.speed += direction * acceleration * dt;
    } else {
      const resistance = 5 * dt;
      this.speed = Math.sign(this.speed) * Math.max(0, Math.abs(this.speed) - resistance);
    }
    this.speed = Math.max(-10, Math.min(28, this.speed));
    const steering = (input.right ? 1 : 0) - (input.left ? 1 : 0);
    if (Math.abs(this.speed) > .2) {
      const steeringFactor = Math.min(1, Math.abs(this.speed) / 5);
      this.heading -= steering * Math.sign(this.speed) * 1.25 * steeringFactor * dt;
    }
    const newX = this.x - Math.sin(this.heading) * this.speed * dt;
    const newZ = this.z - Math.cos(this.heading) * this.speed * dt;
    const next=constrainMove({x:this.x,z:this.z},{x:newX,z:newZ},'vehicle');
    this.x=next.x;this.z=next.z;
    if (next.blocked) this.speed = 0;
  }
  exitPosition(target = null) {
    // Try both doors, then front/back, without placing the officer outside walkable space.
    const right={x:Math.cos(this.heading)*4,z:-Math.sin(this.heading)*4};
    const forward={x:-Math.sin(this.heading)*4,z:-Math.cos(this.heading)*4};
    const positions=[right,{x:-right.x,z:-right.z},forward,{x:-forward.x,z:-forward.z}]
      .map(offset=>({x:this.x+offset.x,z:this.z+offset.z})).filter(p=>isAccessible(p.x,p.z,'foot'));
    if(target&&Number.isFinite(target.x)&&Number.isFinite(target.z))positions.sort((a,b)=>Math.hypot(a.x-target.x,a.z-target.z)-Math.hypot(b.x-target.x,b.z-target.z));
    if(positions.length)return positions[0];
    return {x:this.x,z:this.z};
  }
}

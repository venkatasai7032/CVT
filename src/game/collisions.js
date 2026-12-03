import { constrainMove } from '../world/roadNetwork.js';

// Lightweight planar arcade collision, not a full vehicle physics simulation.
// Returns the first obstacle hit and separates the moving car from it.
export function collidePatrol(patrol, obstacles, radius = 4.4) {
  for (const obstacle of obstacles) {
    const dx = patrol.x - obstacle.x, dz = patrol.z - obstacle.z;
    const distance = Math.hypot(dx, dz);
    if (distance >= radius) continue;
    const nx = distance > 1e-6 ? dx / distance : 0;
    const nz = distance > 1e-6 ? dz / distance : 1;
    const separated=constrainMove({x:patrol.x,z:patrol.z},{x:obstacle.x+nx*radius,z:obstacle.z+nz*radius},'vehicle');
    patrol.x=separated.x;patrol.z=separated.z;
    const speed = patrol.speed;
    patrol.speed = 0;
    return { obstacle, speed };
  }
  return null;
}

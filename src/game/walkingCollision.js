// Circle-based walking collision for vehicles and selected street furniture.
// Starting overlaps can always be exited; blocked diagonal moves try sliding along an axis.
export function resolveWalkingMove(from,to,obstacles){
 const allowed=point=>obstacles.every(obstacle=>{
  const before=Math.hypot(from.x-obstacle.x,from.z-obstacle.z);
  const after=Math.hypot(point.x-obstacle.x,point.z-obstacle.z);
  return after>=obstacle.radius || (before<obstacle.radius && after>before+1e-8);
 });
 if(allowed(to))return {...to,blocked:false};
 const options=[{x:to.x,z:from.z},{x:from.x,z:to.z}].filter(allowed);
 if(options.length){
  options.sort((a,b)=>Math.hypot(a.x-to.x,a.z-to.z)-Math.hypot(b.x-to.x,b.z-to.z));
  return {...options[0],blocked:true};
 }
 return {x:from.x,z:from.z,blocked:true};
}

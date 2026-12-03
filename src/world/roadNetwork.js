// The drivable/playable surface is a union of the boulevard and four cross streets.
// Geometry and AI use these same coordinates to prevent invisible boundaries.
export const CROSS_STREETS=Object.freeze([-48,-144,-240,-336]);
export const WORLD_LIMITS=Object.freeze({minZ:-450,maxZ:35,maxX:150});

export function isAccessible(x,z,kind='foot') {
 if(!Number.isFinite(x)||!Number.isFinite(z))return false;
 if(z<WORLD_LIMITS.minZ||z>WORLD_LIMITS.maxZ||Math.abs(x)>WORLD_LIMITS.maxX)return false;
 const mainHalf=kind==='vehicle'?12:20;
 const crossHalf=kind==='vehicle'?4.5:13;
 return Math.abs(x)<=mainHalf || CROSS_STREETS.some(center=>Math.abs(z-center)<=crossHalf);
}

// Resolve an attempted move along X and Z separately, allowing sliding at road edges.
export function constrainMove(from,to,kind='foot') {
 let x=from.x,z=from.z;
 function moveAxis(axis,target){
  const start=axis==='x'?x:z;
  const valid=value=>axis==='x'?isAccessible(value,z,kind):isAccessible(x,value,kind);
  if(valid(target)){if(axis==='x')x=target;else z=target;return;}
  let good=start,bad=target;
  for(let i=0;i<30;i++){const mid=(good+bad)/2;if(valid(mid))good=mid;else bad=mid;}
  if(axis==='x')x=good;else z=good;
 }
 if(isAccessible(to.x,to.z,kind))return {x:to.x,z:to.z,blocked:false};
 moveAxis('x',to.x);moveAxis('z',to.z);
 return {x,z,blocked:Math.abs(x-to.x)>1e-7||Math.abs(z-to.z)>1e-7};
}

export function streetName(x,z) {
 const index=CROSS_STREETS.findIndex(center=>Math.abs(z-center)<=5);
 if(index<0)return 'OCEAN DRIVE';
 const ordinal=['1ST','2ND','3RD','4TH'][index];
 if(Math.abs(x)<=20)return `${ordinal} STREET CROSSING`;
 return `${x<0?'WEST':'EAST'} ${ordinal} STREET`;
}

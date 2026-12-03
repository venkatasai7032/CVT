import { JEWELRY_MISSION } from './jewelryMission.js';

// Three dispatches share the same pursuit mechanics but use different locations and routes.
export const CASES = Object.freeze([
  {
    id:'jewels', name:'JEWELRY HEIST', location:'Ocean Jewels', loot:'JEWELRY', value:50000,
    playerStart:{x:0,z:12}, patrolStart:{x:-9,z:9,heading:0},
    config:JEWELRY_MISSION,
  },
  {
    id:'cash', name:'CASH ROBBERY', location:'Coast Bank', loot:'CASH', value:75000,
    playerStart:{x:0,z:-64}, patrolStart:{x:-9,z:-67,heading:0},
    config:{...JEWELRY_MISSION, duration:75, suspectStart:{x:19,z:-95},
      route:[{x:8,z:-98},{x:4,z:-130},{x:-5,z:-165},{x:6,z:-200},{x:9,z:-220}]},
  },
  {
    id:'pawn', name:'PAWN SHOP RAID', location:'Palm Exchange', loot:'VALUABLES', value:35000,
    playerStart:{x:0,z:-158}, patrolStart:{x:-9,z:-161,heading:0},
    config:{...JEWELRY_MISSION, duration:75, suspectStart:{x:19,z:-190},
      route:[{x:8,z:-193},{x:4,z:-220},{x:-5,z:-245},{x:6,z:-260},{x:9,z:-275}],
      getawaySpeed:14},
  },
]);

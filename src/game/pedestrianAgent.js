// Ambient sidewalk movement and a limited flee reaction for nearby incidents.
export class PedestrianAgent {
  constructor({x,z,direction}){this.start={x,z,direction};this.reset();}
  reset(){Object.assign(this,this.start);this.side=Math.sign(this.start.x)||1;this.fear=0;}
  update(dt,hazards=[]){
    if(!Number.isFinite(dt)||dt<=0)return;
    this.fear=Math.max(0,this.fear-dt);
    for(const hazard of hazards){
      if(Math.hypot(hazard.x-this.x,hazard.z-this.z)<10){
        this.fear=2.5;
        if(Math.abs(this.z-hazard.z)>.1)this.direction=this.z>hazard.z?1:-1;
        break;
      }
    }
    const targetX=this.side*(this.fear>0?19:16),moveX=2*dt;
    this.x+=Math.max(-moveX,Math.min(moveX,targetX-this.x));
    this.z+=this.direction*(this.fear>0?2.2:.8)*dt;
    if(this.z>25){this.z=25;this.direction=-1;}
    if(this.z< -430){this.z=-430;this.direction=1;}
  }
  get heading(){return this.direction<0?0:Math.PI;}
}

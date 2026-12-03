// Lightweight lane-following traffic. It is deliberately not full road-network AI.
export class TrafficAgent {
  constructor({x,z,direction,cruiseSpeed=7}){
    this.start={x,z,direction,cruiseSpeed};this.reset();
  }
  reset(){Object.assign(this,this.start);this.laneX=this.start.x;this.speed=this.cruiseSpeed;}
  update(dt, obstacles=[], emergency=null){
    if(!Number.isFinite(dt)||dt<=0)return;
    let targetSpeed=this.cruiseSpeed;
    for(const other of obstacles){
      const forward=(other.z-this.z)*this.direction;
      if(Math.abs(other.x-this.x)<3.5&&forward>0&&forward<18){
        targetSpeed=Math.min(targetSpeed,this.cruiseSpeed*Math.max(0,Math.min(1,(forward-6)/12)));
      }
    }
    let targetX=this.laneX;
    if(emergency){
      const behind=(emergency.z-this.z)*this.direction;
      if(Math.abs(emergency.x-this.x)<5&&behind<0&&behind>-24){targetX=this.laneX+(this.laneX<0?-2:2);}
    }
    const xStep=3*dt;this.x+=Math.max(-xStep,Math.min(xStep,targetX-this.x));
    const speedStep=8*dt;this.speed+=Math.max(-speedStep,Math.min(speedStep,targetSpeed-this.speed));
    this.z+=this.direction*this.speed*dt;
  }
  recycle(focusZ){
    // Keep ambient cars in a bounded band around the player, without using timers.
    if(this.z>focusZ+40)this.z=focusZ-180;
    if(this.z<focusZ-220)this.z=focusZ+30;
  }
  get heading(){return this.direction<0?0:Math.PI;}
}

// Synthesized local siren, created only after a user key press to respect autoplay rules.
export class Siren {
  constructor() { this.enabled=false; this.context=null; this.oscillator=null; this.gain=null; }
  async toggle() {
    if(this.enabled){this.enabled=false;this.update(0,false);return false;}
    try {
      if(!this.context){
        const AudioContextClass=globalThis.AudioContext||globalThis.webkitAudioContext;
        if(!AudioContextClass)return false;
        this.context=new AudioContextClass();this.oscillator=this.context.createOscillator();this.gain=this.context.createGain();
        this.oscillator.type='triangle';this.gain.gain.value=0;
        this.oscillator.connect(this.gain);this.gain.connect(this.context.destination);this.oscillator.start();
      }
      if(this.context.state!=='running')await this.context.resume();
      this.enabled=this.context.state==='running';
    } catch(error){console.warn('Siren unavailable:',error);this.enabled=false;}
    return this.enabled;
  }
  update(time,active){
    if(!this.context||!this.gain||!this.oscillator)return;
    const now=this.context.currentTime;
    this.gain.gain.setTargetAtTime(this.enabled&&active?.035:0,now,.08);
    if(this.enabled&&active)this.oscillator.frequency.setTargetAtTime(570+Math.sin(time*3.1)*170,now,.08);
  }
}

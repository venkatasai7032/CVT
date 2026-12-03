import test from 'node:test';
import assert from 'node:assert/strict';
import { Siren } from '../src/audio/siren.js';

test('siren is silent until a user toggles it and mutes when inactive', async () => {
 const original=globalThis.AudioContext;let created=0,lastGain=0,lastFrequency=0;
 class FakeContext {
  constructor(){created++;this.currentTime=0;this.state='running';this.destination={};}
  createOscillator(){return {type:'',frequency:{setTargetAtTime:v=>{lastFrequency=v;}},connect(){},start(){}};}
  createGain(){return {gain:{value:0,setTargetAtTime:v=>{lastGain=v;}},connect(){}};}
 }
 globalThis.AudioContext=FakeContext;
 try {
  const siren=new Siren();siren.update(1,true);assert.equal(created,0);
  assert.equal(await siren.toggle(),true);siren.update(1,true);assert.equal(lastGain,.035);assert.ok(lastFrequency>0);
  siren.update(1,false);assert.equal(lastGain,0);assert.equal(await siren.toggle(),false);
 } finally {if(original===undefined)delete globalThis.AudioContext;else globalThis.AudioContext=original;}
});

import test from 'node:test';
import assert from 'node:assert/strict';
import { CASES } from '../src/game/cases.js';
import { JewelryMission } from '../src/game/jewelryMission.js';
import { emptyProgress,loadProgress,saveProgress,recordVictory } from '../src/game/progress.js';

test('every dispatch can progress from robbery to getaway and escape', () => {
 assert.equal(new Set(CASES.map(c=>c.id)).size,CASES.length);
 for(const entry of CASES){
  const m=new JewelryMission(entry.config);m.update(entry.config.robberyDuration+1);
  assert.equal(m.phase,'pursuit',entry.id);m.update(60);
  assert.equal(m.phase,'escaped',entry.id);
 }
});
test('victories accumulate and keep the best time per case', () => {
 let p=recordVictory(emptyProgress(),'cash',30.5,75000);
 p=recordVictory(p,'cash',40,75000);p=recordVictory(p,'jewels',25,50000);
 assert.equal(p.casesClosed,3);assert.equal(p.valueProtected,200000);assert.equal(p.bestTimes.cash,30.5);assert.equal(p.bestTimes.jewels,25);
});
test('storage persists progress and handles unavailable/corrupt storage', () => {
 let data='';const storage={setItem:(k,v)=>data=v,getItem:()=>data};const p=recordVictory(emptyProgress(),'jewels',10,50000);
 assert.equal(saveProgress(storage,p),true);assert.deepEqual(loadProgress(storage),p);
 assert.deepEqual(loadProgress({getItem:()=>'{'}),emptyProgress());
 const broken={getItem:()=>{throw Error('denied')},setItem:()=>{throw Error('denied')}};
 assert.deepEqual(loadProgress(broken),emptyProgress());assert.equal(saveProgress(broken,p),false);
});

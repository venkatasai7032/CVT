// A staged dev-only scenario still uses real keyboard inputs, collisions and mission logic.
import assert from 'node:assert/strict';
import { chromium } from 'playwright-core';
if(!process.env.CHROMIUM_PATH)throw Error('Set CHROMIUM_PATH to Chromium.');
const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH,headless:true,args:['--no-sandbox','--disable-dev-shm-usage','--enable-webgl','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader']});
const page=await browser.newPage({viewport:{width:640,height:400}});const errors=[];
page.on('pageerror',e=>errors.push(e.message));
try{
 const url=new URL(process.env.GAME_URL||'http://127.0.0.1:5173/');url.searchParams.set('debug','1');url.searchParams.set('fixture','chase');
 await page.goto(url.toString(),{waitUntil:'load'});await page.click('#start');
 assert.equal((await page.evaluate(()=>window.__vicePatrolDebug())).phase,'vehicle');
 await page.keyboard.down('w');
 await page.waitForFunction(()=>window.__vicePatrolDebug().car.health===50,null,{timeout:90000});
 assert.match(await page.locator('#getawayStatus small').innerText(),/1 \/ 2/);
 await page.waitForFunction(()=>window.__vicePatrolDebug().phase==='disabled',null,{timeout:90000});
 await page.keyboard.up('w');await page.keyboard.down('Space');
 await page.waitForFunction(()=>Math.abs(window.__vicePatrolDebug().patrol.speed)<1.2,null,{timeout:90000});
 await page.keyboard.up('Space');await page.keyboard.press('e');assert.equal((await page.evaluate(()=>window.__vicePatrolDebug())).driving,false);
 // Track the suspect with ordinary key events, no teleportation or direct mission calls.
 await page.evaluate(()=>{let pressed=new Set();const set=(code,on)=>{if(pressed.has(code)===on)return;on?pressed.add(code):pressed.delete(code);window.dispatchEvent(new KeyboardEvent(on?'keydown':'keyup',{code,bubbles:true}));};
  const loop=()=>{const d=window.__vicePatrolDebug();if(d.state!=='playing')return;const dx=d.suspect.x-d.player.x,dz=d.suspect.z-d.player.z;
   if(Math.hypot(dx,dz)<4){for(const key of pressed)set(key,false);window.dispatchEvent(new KeyboardEvent('keydown',{code:'Space',bubbles:true}));return;}
   set('ShiftLeft',true);set('KeyD',dx>1);set('KeyA',dx< -1);set('KeyS',dz>1);set('KeyW',dz< -1);requestAnimationFrame(loop);
  };requestAnimationFrame(loop);
 });
 await page.waitForFunction(()=>window.__vicePatrolDebug().state==='result',null,{timeout:120000});
 console.log('Final state:',JSON.stringify(await page.evaluate(()=>window.__vicePatrolDebug())));
 assert.equal(await page.locator('#resultTitle').innerText(),'BUSTED.');
 assert.equal((await page.evaluate(()=>JSON.parse(localStorage.getItem('vice-patrol-progress-v1')))).casesClosed,1);
 assert.deepEqual(errors,[]);console.log('Staged browser chase passed: two real impacts, braking, exit and foot arrest.');
 // A second dispatch is left unattended to exercise escape and verify that losses do not count as wins.
 await page.click('#resultMenu');await page.locator('[data-case="cash"]').click();await page.click('#start');
 await page.waitForFunction(()=>window.__vicePatrolDebug().state==='result',null,{timeout:150000});
 assert.equal(await page.locator('#resultTitle').innerText(),'GOT AWAY.');
 assert.equal((await page.evaluate(()=>JSON.parse(localStorage.getItem('vice-patrol-progress-v1')))).casesClosed,1);
 await page.click('#resultMenu');await page.setViewportSize({width:1024,height:768});assert.ok(await page.locator('#start').isVisible());
 await page.setViewportSize({width:640,height:400});assert.ok(await page.locator('#start').isVisible());
 assert.deepEqual(errors,[]);console.log('Staged cash escape, progress and desktop/small resize passed.');
}finally{await browser.close();}

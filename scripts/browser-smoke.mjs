// Run against an already running Vite server with CHROMIUM_PATH set.
// In minimal Linux containers Chromium may also need NSS/NSPR on LD_LIBRARY_PATH.
import assert from 'node:assert/strict';
import { chromium } from 'playwright-core';
const executablePath=process.env.CHROMIUM_PATH;
if(!executablePath) throw new Error('Set CHROMIUM_PATH to a compatible Chromium executable.');
const browser=await chromium.launch({executablePath,headless:true,args:['--no-sandbox','--disable-dev-shm-usage','--enable-webgl','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader']});
const page=await browser.newPage({viewport:{width:800,height:500}});
const errors=[],warnings=[];
page.on('pageerror',error=>errors.push(error.message));
page.on('console',message=>{if(message.type()==='error')errors.push(message.text());if(message.type()==='warning')warnings.push(message.text());});
try {
 const target=new URL(process.env.GAME_URL||'http://127.0.0.1:5173/');target.searchParams.set('debug','1');
 await page.goto(target.toString(),{waitUntil:'load',timeout:60000});
 assert.equal(await page.locator('#casePicker button').count(),3);
 await page.locator('[data-case="cash"]').click();
 assert.equal(await page.locator('#caseLocation').innerText(),'Coast Bank');
 await page.click('#start');
 assert.equal(await page.locator('.mission h2').innerText(),'CASH ROBBERY');
 assert.equal(await page.locator('#lootValue').innerText(),'$75,000');
 await page.keyboard.press('p');assert.equal(await page.locator('#pause').isVisible(),true);
 const pausedTime=await page.locator('#timer').innerText();
 await page.waitForTimeout(1000);assert.equal(await page.locator('#timer').innerText(),pausedTime);
 await page.keyboard.press('p');assert.equal(await page.locator('#pause').isHidden(),true);
 await page.keyboard.press('Escape');await page.locator('[data-case="jewels"]').click();await page.click('#explore');
 assert.equal(await page.locator('.mission h2').innerText(),'CITY EXPLORATION');
 await page.keyboard.down('Shift');await page.keyboard.down('a');
 await page.waitForFunction(()=>document.querySelector('#prompt').textContent.includes('ENTER PATROL CAR'),null,{timeout:90000});
 await page.keyboard.up('a');await page.keyboard.up('Shift');await page.keyboard.press('e');
 assert.equal(await page.locator('#speedometer').isVisible(),true);
 await page.keyboard.press('v');await page.waitForFunction(()=>document.querySelector('#sirenState').textContent==='SIREN ON',{},{timeout:30000});
 await page.keyboard.press('v');await page.waitForFunction(()=>document.querySelector('#sirenState').textContent==='SIREN OFF',{},{timeout:30000});
 await page.keyboard.down('w');
 await page.waitForFunction(()=>Number(document.querySelector('#speedValue').textContent)>1,null,{timeout:90000});
 await page.keyboard.up('w');
 await page.waitForFunction(()=>document.querySelector('#prompt').textContent.includes('EXIT PATROL CAR'),null,{timeout:90000});
 await page.keyboard.press('e');assert.equal(await page.locator('#speedometer').isHidden(),true);
 await page.keyboard.press('Escape');assert.equal(await page.locator('#intro').isVisible(),true);
 // Complete the initial foot chase and verify the persisted result after a reload.
 await page.click('#start');
 await page.keyboard.down('Shift');await page.keyboard.down('w');
 await page.waitForFunction(()=>window.__vicePatrolDebug().player.z<=-8,null,{timeout:90000});
 await page.keyboard.up('w');await page.keyboard.down('d');
 await page.waitForFunction(()=>window.__vicePatrolDebug().player.x>=15,null,{timeout:90000});
 await page.keyboard.up('d');await page.keyboard.down('w');
 await page.waitForFunction(()=>document.querySelector('#prompt').textContent.includes('SPACE TO ARREST'),null,{timeout:90000});
 await page.keyboard.up('w');await page.keyboard.up('Shift');await page.keyboard.press('Space');
 assert.equal(await page.locator('#resultTitle').innerText(),'BUSTED.');
 const saved=await page.evaluate(()=>JSON.parse(localStorage.getItem('vice-patrol-progress-v1')));
 assert.equal(saved.casesClosed,1);assert.equal(saved.valueProtected,50000);
 await page.click('#resultMenu');await page.reload({waitUntil:'load'});
 assert.match(await page.locator('#caseStats').innerText(),/1 CASES CLOSED/);
 // Walk to the first intersection, turn left and confirm the side-street HUD updates.
 await page.click('#explore');await page.keyboard.down('Shift');await page.keyboard.down('w');
 await page.waitForFunction(()=>window.__vicePatrolDebug().player.z<=-48,null,{timeout:90000});
 await page.keyboard.up('w');await page.keyboard.down('a');
 await page.waitForFunction(()=>document.querySelector('.map-label strong').textContent==='WEST 1ST STREET',null,{timeout:90000});
 await page.keyboard.up('a');await page.keyboard.up('Shift');
 if(process.env.SCREENSHOT_PATH) await page.screenshot({path:process.env.SCREENSHOT_PATH});
 assert.deepEqual(errors,[]);assert.ok(!warnings.some(w=>w.includes('using procedural fallback')),warnings.join('\n'));
 console.log('Browser smoke test passed: cases, pause, explore, car entry/drive/exit, siren, arrest, persistence, cross-street exploration and asset loading.');
} finally { await browser.close(); }

import * as THREE from 'three';
import { JewelryMission } from './game/jewelryMission.js';
import { PatrolVehicle } from './game/patrolVehicle.js';
import { TrafficAgent } from './game/trafficAgent.js';
import { PedestrianAgent } from './game/pedestrianAgent.js';
import { CASES } from './game/cases.js';
import { loadProgress, saveProgress, recordVictory } from './game/progress.js';
import { Siren } from './audio/siren.js';
import { collidePatrol } from './game/collisions.js';
import { resolveWalkingMove } from './game/walkingCollision.js';
import { attachVehicleAsset } from './visual/vehicleAssets.js';
import { attachAnimatedCharacter, updateAnimatedCharacter } from './visual/characterAssets.js';
import { DistrictVisibility } from './world/districtVisibility.js';
import { CROSS_STREETS, constrainMove, streetName } from './world/roadNetwork.js';
import { createPalmTrees } from './visual/palmTrees.js';
import { mergeStaticMeshes } from './visual/mergeStatic.js';
import '@fontsource/barlow-condensed/latin-500.css';
import '@fontsource/barlow-condensed/latin-600.css';
import '@fontsource/barlow-condensed/latin-700.css';
import '@fontsource/barlow-condensed/latin-800.css';
import '@fontsource/barlow-condensed/latin-900.css';
import '@fontsource/dm-sans/latin-400.css';
import '@fontsource/dm-sans/latin-500.css';
import '@fontsource/dm-sans/latin-600.css';
import '@fontsource/dm-sans/latin-700.css';
import './style.css';

const game = document.querySelector('#game');
const scene = new THREE.Scene();
scene.background = new THREE.Color(0xe9ae94);
scene.fog = new THREE.FogExp2(0xd9b19f, 0.0042);
const camera = new THREE.PerspectiveCamera(52, innerWidth / innerHeight, .1, 700);
const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setSize(innerWidth, innerHeight); renderer.setPixelRatio(Math.min(devicePixelRatio, 1.7));
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.outputColorSpace = THREE.SRGBColorSpace; renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.18;
game.appendChild(renderer.domElement);
scene.add(new THREE.HemisphereLight(0xffd5b0, 0x526475, 2));
const sunLight = new THREE.DirectionalLight(0xffc09b, 2.5); sunLight.position.set(-35, 75, 45); sunLight.castShadow = true; sunLight.shadow.mapSize.set(2048, 2048); Object.assign(sunLight.shadow.camera, {left:-75,right:75,top:75,bottom:-75,near:1,far:220}); sunLight.shadow.bias = -.0003; scene.add(sunLight); scene.add(sunLight.target);

const mat = (color, extra={}) => new THREE.MeshStandardMaterial({color, roughness:.82, ...extra});
// Repeatable, generated-in-code street textures keep the world self-contained.
function streetTexture(kind, repeatX, repeatY) {
 const canvas=document.createElement('canvas'); canvas.width=canvas.height=512;
 const c=canvas.getContext('2d'); let seed=kind==='road'?473:927;
 const rand=()=>{seed=(seed*1664525+1013904223)>>>0;return seed/4294967296;};
 c.fillStyle=kind==='road'?'#696664':'#c5b3a4'; c.fillRect(0,0,512,512);
 for(let i=0;i<22000;i++){const shade=Math.floor(rand()*55);c.fillStyle=kind==='road'?`rgba(${shade},${shade},${shade},${rand()*.12})`:`rgba(90,75,65,${rand()*.10})`;const size=rand()*2+0.4;c.fillRect(rand()*512,rand()*512,size,size);}
 if(kind==='pavement'){c.strokeStyle='rgba(75,62,56,.22)';c.lineWidth=2;for(let i=0;i<=512;i+=128){c.beginPath();c.moveTo(i,0);c.lineTo(i,512);c.moveTo(0,i);c.lineTo(512,i);c.stroke();}}
 const t=new THREE.CanvasTexture(canvas);t.wrapS=t.wrapT=THREE.RepeatWrapping;t.repeat.set(repeatX,repeatY);t.colorSpace=THREE.SRGBColorSpace;t.anisotropy=renderer.capabilities.getMaxAnisotropy();return t;
}
const roadTexture=streetTexture('road',3,55), pavementTexture=streetTexture('pavement',2,60);
const textureLoader=new THREE.TextureLoader();
function loadFacade(name, topCrop=0){
 const texture=textureLoader.load(`${import.meta.env.BASE_URL}textures/${name}.png`);
 texture.colorSpace=THREE.SRGBColorSpace;texture.anisotropy=renderer.capabilities.getMaxAnisotropy();
 texture.repeat.y=1-topCrop;return texture;
}
const facadeTextures=[loadFacade('art-deco-facade'),loadFacade('hotel-facade',.1),loadFacade('residential-facade')];
const mats = {road:mat(0xffffff,{map:roadTexture}), pavement:mat(0xffffff,{map:pavementTexture}), curb:mat(0xd1beb0), white:mat(0xf5e8cb), dark:mat(0x293238), glass:mat(0x516b70,{roughness:.35,metalness:.2}), pink:mat(0xf17b9c,{emissive:0xa82d5b,emissiveIntensity:.35}), trunk:mat(0x785d48), leaf:mat(0x4c7556,{side:THREE.DoubleSide}), yellow:mat(0xe5c36f), bag:mat(0x3c3030)};
const staticWalkObstacles=[];
const boxGeometries = new Map();
function box(w,h,d, material, x=0,y=0,z=0, parent=scene, shadow=true){const key=`${w},${h},${d}`;if(!boxGeometries.has(key))boxGeometries.set(key,new THREE.BoxGeometry(w,h,d));const m = new THREE.Mesh(boxGeometries.get(key), material); m.position.set(x,y,z); m.castShadow=shadow; m.receiveShadow=true; parent.add(m); return m;}
function cylinder(rt,rb,h,material,x,y,z,parent=scene,segments=8){const m=new THREE.Mesh(new THREE.CylinderGeometry(rt,rb,h,segments),material);m.position.set(x,y,z);m.castShadow=true;m.receiveShadow=true;parent.add(m);return m;}
// A warm atmospheric sky instead of a flat background.
const sky = new THREE.Mesh(new THREE.SphereGeometry(500,32,16),new THREE.ShaderMaterial({
 side:THREE.BackSide,depthWrite:false,fog:false,
 uniforms:{top:{value:new THREE.Color(0x7197ac)},horizon:{value:new THREE.Color(0xf4c1a1)},bottom:{value:new THREE.Color(0xe7aa90)}},
 vertexShader:'varying vec3 vWorld; void main(){ vec4 world = modelMatrix * vec4(position, 1.0); vWorld = normalize(position); gl_Position = projectionMatrix * viewMatrix * world; }',
 fragmentShader:'uniform vec3 top; uniform vec3 horizon; uniform vec3 bottom; varying vec3 vWorld; void main(){ float h = vWorld.y; vec3 color = mix(horizon, top, smoothstep(0.0, 0.65, h)); color = mix(bottom, color, smoothstep(-0.2, 0.02, h)); gl_FragColor = vec4(color, 1.0); }'
}));scene.add(sky);
// Ocean and the long, sun-washed boulevard.
box(480,.2,800,mat(0x6eaaa7),-210,-.23,-150,scene,false);
box(110,.3,800,mat(0xd6ba98),0,-.12,-150,scene,false);
box(27,.12,800,mats.road,0,.04,-150,scene,false);
box(7,.25,800,mats.pavement,-17,.12,-150,scene,false);box(7,.25,800,mats.pavement,17,.12,-150,scene,false);
box(.35,.32,800,mats.curb,-13.6,.16,-150);box(.35,.32,800,mats.curb,13.6,.16,-150);
for(let z=40;z>-500;z-=11){box(.16,.02,5,mats.yellow,-.35,.12,z,scene,false);box(.16,.02,5,mats.yellow,.35,.12,z,scene,false);}
for(let z=40;z>-500;z-=24){for(let x of [-10.7,10.7])box(.12,.02,3,mats.white,x,.12,z,scene,false);}
// Cross streets are connected, drivable corridors with sidewalks and crosswalks.
for(const z of CROSS_STREETS){
 box(310,.2,42,mat(0xc8b49f),0,-.1,z,scene,false);
 box(310,.14,12,mats.road,0,.15,z,scene,false);
 for(const side of [-1,1]){
  box(138,.25,7,mats.pavement,side*82.5,.12,z-9.5,scene,false);
  box(138,.25,7,mats.pavement,side*82.5,.12,z+9.5,scene,false);
 }
 for(const end of [-1,1])for(let x=-12;x<=12;x+=3)box(1.4,.03,4.5,mats.white,x,.24,z+end*8,scene,false);
 for(const end of [-1,1])for(let dz=-4;dz<=4;dz+=2.5)box(4.5,.03,1.25,mats.white,end*17,.24,z+dz,scene,false);
 for(let x=-145;x<150;x+=12){if(Math.abs(x)>17){box(5,.03,.15,mats.yellow,x,.24,z-.3,scene,false);box(5,.03,.15,mats.yellow,x,.24,z+.3,scene,false);}}
}
const facadeColors=[0xffe9db,0xffdccd,0xd8f0e8,0xffe7d4,0xffd4d6,0xd8e7dc,0xffe7d7];
const facadeMaterials=facadeColors.map((color,i)=>mat(color,{map:facadeTextures[i%facadeTextures.length],roughness:.95}));
const districtVisibility=new DistrictVisibility();
const accents=[mat(0xd68088),mat(0x76a9a2),mat(0xe4af83),mat(0x8a9aaf)];
function makeBuilding(side,z,i){
 const width=15+(i%3)*2, depth=19+(i%2)*4, h=17+(i%4)*4; const x=side*(23+width/2); const group=new THREE.Group();group.position.set(x,0,z);scene.add(group);districtVisibility.add(group,z);
 // The facade image is an original generated texture, rather than an imitation of a game asset.
 const wall=facadeMaterials[i%facadeMaterials.length], accent=accents[i%accents.length];
 box(width,h,depth,wall,0,h/2,0,group);box(width+.8,.55,depth+.8,mats.white,0,h+.25,0,group);
 const faceX=-side*(width/2+.04);
 // A separate shopfront, canopy, structural columns and roofline give the facade depth.
 box(.25,3.5,depth-1,mats.glass,faceX-side*.04,2.1,0,group);
 box(.35,.28,depth+.5,accent,faceX-side*.18,4.2,0,group);
 for(let zz=-depth/2+1.5;zz<depth/2;zz+=4){box(.48,3.8,.25,mats.white,faceX-side*.18,2.05,zz,group);}
 box(2.3,.18,depth-1,accent,faceX-side*1.1,4.15,0,group);
 box(.18,.23,depth-1,mats.pink,faceX-side*2.25,4.04,0,group);
 box(width*.48,1.2,depth*.65,wall,side*width*.1,h+.85,0,group);
 // Raised art-deco cornices, pilasters and inset balcony rails break up flat walls.
 for(let zz of [-depth/2+.6,depth/2-.6])box(.45,h-4,.45,mats.white,faceX-side*.12,(h+4)/2,zz,group);
 for(let floor=7;floor<h-2;floor+=5){
  box(.32,.16,depth-.7,accent,faceX-side*.25,floor,0,group);
  if(i%3!==1)for(let zz=-depth/2+2.2;zz<depth/2-1;zz+=5){
   box(1,.13,3.1,mats.white,faceX-side*.52,floor-.45,zz,group);
   box(.09,.75,3,mats.dark,faceX-side*.96,floor-.02,zz,group);
  }
 }
 if(i%3===0){box(width*.65,.55,depth*.82,accent,0,h+.55,0,group);box(width*.32,1.2,depth*.48,mats.white,0,h+1.3,0,group);}
 mergeStaticMeshes(group);return group;
}
for(let i=0;i<18;i++){let z=22-i*27; if(Math.abs((z+48)%96)<13)z-=12;makeBuilding(-1,z,i);makeBuilding(1,z,i+3);}
// Small neighboring blocks face the cross streets rather than repeating the boulevard face.
function makeSideBuilding(x,z,face,i){
 const width=19,h=13+(i%3)*4,depth=15;const group=new THREE.Group();group.position.set(x,0,z);scene.add(group);districtVisibility.add(group,z);
 const wall=facadeMaterials[i%facadeMaterials.length],accent=accents[i%accents.length];
 box(width,h,depth,wall,0,h/2,0,group);box(width+.6,.45,depth+.6,mats.white,0,h+.2,0,group);
 const front=face*(depth/2+.05);box(width-1,3.4,.2,mats.glass,0,2.1,front,group);
 box(width+.2,.3,.35,accent,0,4.15,front+face*.1,group);
 for(let px=-width/2+2;px<width/2;px+=4)box(.22,3.8,.4,mats.white,px,2,front+face*.1,group);
 box(width-1,.18,1.8,accent,0,4.1,front+face*.85,group);
 for(let floor=7;floor<h-2;floor+=5){
  box(width-.7,.16,.25,accent,0,floor,front+face*.15,group);
  if(i%2===0)for(let px=-6;px<=6;px+=6){
   box(3,.13,.85,mats.white,px,floor-.4,front+face*.45,group);
   box(3,.65,.08,mats.dark,px,floor,front+face*.85,group);
  }
 }
 if(i%3===0)box(width*.55,.65,depth*.7,accent,0,h+.55,0,group);
 mergeStaticMeshes(group);
}
for(let j=0;j<CROSS_STREETS.length;j++)for(const side of [-1,1])for(const x of [-137,-115,-93,-71,-49,-27,27,49,71,93,115,137]){
 const z=CROSS_STREETS[j]+side*21;makeSideBuilding(x,z,-side,j+Math.abs(x));
}

// Palms share geometry and are drawn in four instanced batches.
const palmLeafMaterials=[mat(0x456d4e,{side:THREE.DoubleSide}),mat(0x66885a,{side:THREE.DoubleSide}),mat(0x365e49,{side:THREE.DoubleSide})];
const palmLocations=[];
for(let z=30;z>-450;z-=24){palmLocations.push({x:-17,z,scale:.9+(Math.abs(z)%3)*.05},{x:17,z:z-12,scale:1});staticWalkObstacles.push({x:-17,z,radius:1.0},{x:17,z:z-12,radius:1.0});}
createPalmTrees(scene,palmLocations,mats.trunk,palmLeafMaterials);
function lamp(x,z){staticWalkObstacles.push({x,z,radius:.65});cylinder(.12,.16,8,mat(0x454443),x,4,z);box(1.5,.16,.16,mats.dark,x+(x<0? .7:-.7),7.9,z);box(.5,.15,.7,mat(0xffd9a0,{emissive:0xff9b59,emissiveIntensity:.8}),x+(x<0?1.4:-1.4),7.85,z);}
for(let z=22;z>-400;z-=38){lamp(-13,z);lamp(13,z-19);}
// Sidewalk details make the boulevard feel lived-in.
const metal=mat(0x666b66,{metalness:.45,roughness:.55}), planter=mat(0xb48e77), shrub=mat(0x59765b);
function streetDetails(side,z){
 const x=side*19;
 staticWalkObstacles.push({x,z,radius:1.6},{x:x-side*1.3,z:z+8,radius:1.3},{x:side*14.8,z:z+12,radius:.9});
 // planter and layered foliage
 box(2.1,.65,2.1,planter,x,.45,z);for(let i=0;i<4;i++){const bush=new THREE.Mesh(new THREE.IcosahedronGeometry(.75,1),shrub);bush.position.set(x+(i%2-.5)*.75,1.15+(i%2)*.18,z+(Math.floor(i/2)-.5)*.7);bush.castShadow=true;scene.add(bush);}
 // bench and waste bin
 box(.7,.14,2.5,mat(0x87634b),x-side*1.3,.7,z+8);box(.12,.65,.12,metal,x-side*1.3,.35,z+7);box(.12,.65,.12,metal,x-side*1.3,.35,z+9);
 cylinder(.45,.4,1,metal,side*14.8,.55,z+12,scene,10);
}
for(let z=10;z>-400;z-=54){streetDetails(-1,z);streetDetails(1,z-24);}
function trafficSignal(side,z){const x=side*13; cylinder(.12,.16,7.4,metal,x,3.7,z);box(1.4,.17,.17,metal,x-side*.6,7.3,z);box(.5,1.35,.4,mats.dark,x-side*1.25,6.8,z);for(let i=0;i<3;i++){const colors=[0xe94a49,0xe9b958,0x83a672];const bulb=new THREE.Mesh(new THREE.SphereGeometry(.13,8,6),new THREE.MeshBasicMaterial({color:colors[i]}));bulb.position.set(x-side*1.25,7.2-i*.38,z+.22);scene.add(bulb);}}
for(let z=-48;z>-400;z-=96){trafficSignal(-1,z+9);trafficSignal(1,z-9);}
// Road patches, drains and manhole covers.
for(let z=20;z>-400;z-=35){const cover=cylinder(1,1,.025,metal,3,.15,z,scene,20);cover.receiveShadow=true;for(let x of [-12.5,12.5])box(.65,.025,1.4,metal,x,.2,z-12,scene,false);}
// A sign marks the scene of the crime.
function textSign(text,x,y,z,rotation=0){const c=document.createElement('canvas');c.width=512;c.height=128;const ctx=c.getContext('2d');ctx.fillStyle='#29414a';ctx.fillRect(0,0,512,128);ctx.strokeStyle='#ff9bb2';ctx.lineWidth=7;ctx.strokeRect(4,4,504,120);ctx.fillStyle='#ffe0d1';ctx.font='bold 55px Arial';ctx.textAlign='center';ctx.fillText(text,256,82);const tex=new THREE.CanvasTexture(c);tex.colorSpace=THREE.SRGBColorSpace;const m=new THREE.Mesh(new THREE.PlaneGeometry(10,2.5),new THREE.MeshBasicMaterial({map:tex,side:THREE.DoubleSide}));m.position.set(x,y,z);m.rotation.y=rotation;scene.add(m);}
// A bespoke, readable crime-scene storefront instead of a sign floating in a gap.
function makeJewelryStore(){
 const g=new THREE.Group();g.position.set(30,0,-18);scene.add(g);districtVisibility.add(g,-18);
 const stone=mat(0xe6c9a9),trim=mat(0x9e7775),display=mat(0x4b696b,{metalness:.15,roughness:.35});
 box(14,11,12,stone,0,5.5,0,g);box(14.5,.45,12.5,mats.white,0,11.2,0,g);
 box(.18,3.6,11.2,display,-7.05,2.05,0,g);box(.28,.3,12.1,trim,-7.15,4.1,0,g);
 for(let z of [-5.5,-2.2,2.2,5.5])box(.35,3.8,.22,mats.white,-7.17,2,z,g);
 // Warm-lit display cases and a recessed central entrance.
 for(let z of [-3.8,3.8]){box(.55,.7,2,mat(0xc6a572),-7.3,.8,z,g);box(.08,.7,1.8,mats.glass,-7.61,1.5,z,g);}
 box(.2,3,2.1,mats.dark,-7.27,1.7,0,g);box(.24,2.6,1.7,mats.glass,-7.4,1.8,0,g);
 box(2,.18,11.8,trim,-8,4.25,0,g);box(.12,.16,11.8,mats.pink,-9,4.15,0,g);
 const warm=new THREE.PointLight(0xffc993,12,12,2);warm.position.set(-8,3,0);g.add(warm);
}
makeJewelryStore();
textSign('OCEAN JEWELS',22.8,6,-18,-Math.PI/2);
textSign('SUNSET HOTEL',22.8,6,-59,-Math.PI/2);
textSign('COAST BANK',22.8,6,-95,-Math.PI/2);
textSign('PALM EXCHANGE',22.8,6,-190,-Math.PI/2);
textSign('COASTAL CAFE',-22.8,6,-113,Math.PI/2);
textSign('PALM COURT',22.8,6,-194,-Math.PI/2);
// Small cafe terraces add scale and detail to the sidewalk.
const terraceMetal=mat(0x555951,{metalness:.2}),terraceTop=mat(0xdcc3a0),umbrellas=[mat(0xd28782,{side:THREE.DoubleSide}),mat(0x7fa8a1,{side:THREE.DoubleSide})];
function cafeTerrace(side,z,index){
 const g=new THREE.Group();g.position.set(side*19,0,z);scene.add(g);districtVisibility.add(g,z);
 cylinder(.08,.12,2.8,terraceMetal,0,1.4,0,g);cylinder(1.15,1.15,.12,terraceTop,0,1.15,0,g,16);
 const umbrella=new THREE.Mesh(new THREE.ConeGeometry(2.2,.55,12),umbrellas[index%2]);umbrella.position.y=2.95;umbrella.castShadow=true;g.add(umbrella);
 for(const dz of [-2,2]){box(.7,.13,.7,terraceTop,0,.68,dz,g);for(const dx of [-.25,.25])box(.08,.65,.08,terraceMetal,dx,.34,dz,g);box(.7,.8,.1,terraceTop,0,1.05,dz+(dz>0?.3:-.3),g);}
}
cafeTerrace(-1,5,0);cafeTerrace(-1,-108,1);cafeTerrace(1,-205,0);
// Low-poly cars, with a GTA-era silhouette.
function car(color,x,z,police=false){const g=new THREE.Group();g.position.set(x,0,z);scene.add(g);const body=mat(color,{metalness:.25,roughness:.5});box(3.1,1,5.8,body,0,1.05,0,g);box(2.7,.9,2.8,body,0,1.95,-.15,g);box(2.5,.65,.06,mats.glass,0,2,-1.58,g);box(2.5,.65,.06,mats.glass,0,2,1.28,g);for(let side of [-1,1]){box(.06,.55,2.5,mats.glass,side*1.36,2,-.15,g);for(let zz of [-1.8,1.8]){let wheel=cylinder(.58,.58,.35,mats.dark,side*1.58,.65,zz,g,12);wheel.rotation.z=Math.PI/2;}}for(let xx of [-1,1]){box(.55,.25,.08,mats.white,xx,1.15,-2.93,g);box(.5,.2,.08,mats.pink,xx,1.15,2.93,g);}if(police){box(1.5,.22,.55,mats.white,0,2.5,0,g);box(.7,.25,.55,mat(0xee4863,{emissive:0xbd2340}),-.4,2.65,0,g);box(.7,.25,.55,mat(0x4a85da,{emissive:0x234abf}),.4,2.65,0,g);}g.userData.fallbackParts=[...g.children];return g;}
const policeCar=car(0x304e58,-9,9,true);
// Beacon lights supplement the optional synthesized siren.
const redBeacon=new THREE.PointLight(0xff315a,0,12,2),blueBeacon=new THREE.PointLight(0x347fff,0,12,2);
redBeacon.position.set(-.6,2.5,0);blueBeacon.position.set(.6,2.5,0);policeCar.add(redBeacon,blueBeacon);
const parkedCars=[car(0x7f4341,9,-29),car(0xdbc47c,-9,-84),car(0x487e83,9,-125)];
// The getaway car is the suspect's final destination.
const getawayCar=car(0x6f3640,9,-150);
attachVehicleAsset(policeCar,'q-cars-cop');
attachVehicleAsset(getawayCar,'q-cars-normalcar1');
const carMarker=new THREE.Mesh(new THREE.OctahedronGeometry(.55),new THREE.MeshBasicMaterial({color:0xff769f}));carMarker.position.y=5;carMarker.visible=false;getawayCar.add(carMarker);
const traffic=[car(0xd1b076,6,-65),car(0x9b5553,-6,-120),car(0x6d8e82,6,-200)];
const trafficAgents=[new TrafficAgent({x:6,z:-65,direction:-1,cruiseSpeed:7}),new TrafficAgent({x:-6,z:-120,direction:1,cruiseSpeed:6}),new TrafficAgent({x:6,z:-200,direction:-1,cruiseSpeed:8})];
traffic.forEach((vehicle,i)=>attachVehicleAsset(vehicle,['q-cars-taxi','q-cars-normalcar2','q-cars-suv'][i]));
parkedCars.forEach((vehicle,i)=>attachVehicleAsset(vehicle,['q-cars-normalcar2','q-cars-taxi','q-cars-suv'][i]));
// Articulated placeholder humans: limb pivots allow feet and hands to move with the body.
// These remain procedural stand-ins until licensed rigged characters are integrated.
const sharedHuman = {
 skin: new THREE.SphereGeometry(.39,16,12),
 torso: new THREE.CapsuleGeometry(.46,.65,4,12),
 limb: new THREE.CapsuleGeometry(.19,.65,4,10),
 hand: new THREE.SphereGeometry(.18,10,8),
};
function humanPart(geometry, material, parent, x, y, z, scale=[1,1,1]) {
 const mesh=new THREE.Mesh(geometry,material);mesh.position.set(x,y,z);mesh.scale.set(...scale);mesh.castShadow=true;mesh.receiveShadow=true;parent.add(mesh);return mesh;
}
const policeLabel=(()=>{const c=document.createElement('canvas');c.width=256;c.height=64;const cx=c.getContext('2d');cx.fillStyle='#142b3d';cx.fillRect(0,0,256,64);cx.fillStyle='#e4e9dd';cx.font='bold 40px Arial';cx.textAlign='center';cx.fillText('POLICE',128,46);const t=new THREE.CanvasTexture(c);t.colorSpace=THREE.SRGBColorSpace;return new THREE.MeshBasicMaterial({map:t});})();
function person(shirt,pants,skin=0xc28e70,cap=false){
 const g=new THREE.Group();const shirtMat=mat(shirt),pantsMat=mat(pants),skinMat=mat(skin),shoeMat=mat(0x222a2b),hairMat=mat(0x302720);
 humanPart(sharedHuman.torso,shirtMat,g,0,2.05,0,[1.24,1,0.78]);
 humanPart(sharedHuman.skin,skinMat,g,0,3.18,0,[.95,1.13,.9]);
 // Ears, nose and hair make the head read as a human silhouette.
 humanPart(sharedHuman.hand,skinMat,g,-.36,3.17,0,[.55,.85,.55]);humanPart(sharedHuman.hand,skinMat,g,.36,3.17,0,[.55,.85,.55]);
 humanPart(sharedHuman.hand,skinMat,g,0,3.14,-.35,[.55,.55,.6]);
 humanPart(sharedHuman.skin,hairMat,g,0,3.48,.02,[.95,.3,.9]);
 if(cap){cylinder(.4,.42,.2,mats.dark,0,3.58,0,g,16);box(.68,.08,.32,mats.dark,0,3.55,-.35,g);box(1,.55,.08,policeLabel,0,2.2,.38,g,false);}
 // Belt and holster / bag strap details.
 box(.95,.13,.68,mats.dark,0,1.48,0,g);if(cap)box(.2,.55,.28,mats.dark,.55,1.33,.05,g);
 function limb(x,y,material,isLeg){const pivot=new THREE.Group();pivot.position.set(x,y,0);g.add(pivot);humanPart(sharedHuman.limb,material,pivot,0,-.49,0,isLeg?[1.12,1,1]:[.88,1,.88]);if(isLeg){box(.4,.2,.65,shoeMat,0,-1.04,-.12,pivot);}else{humanPart(sharedHuman.hand,skinMat,pivot,0,-1.02,0);}return pivot;}
 const leftArm=limb(-.72,2.57,shirtMat,false),rightArm=limb(.72,2.57,shirtMat,false);
 const leftLeg=limb(-.27,1.28,pantsMat,true),rightLeg=limb(.27,1.28,pantsMat,true);
 g.userData={leftArm,rightArm,leftLeg,rightLeg,fallbackParts:[...g.children]};scene.add(g);return g;
}
const player=person(0x304f62,0x273b4c,0xb9876c,true);const thief=person(0x7b4845,0x454344,0xc79872);box(.75,.85,.65,mats.bag,.9,1.35,.15,thief);const marker=new THREE.Group();thief.add(marker);const diamond=new THREE.Mesh(new THREE.OctahedronGeometry(.55),new THREE.MeshBasicMaterial({color:0xff769f}));diamond.position.y=5;marker.add(diamond);
const pedestrians=[],pedestrianAgents=[];
for(let i=0;i<12;i++){
 const agent=new PedestrianAgent({x:i%2?16:-16,z:-i*20-5,direction:i%2?1:-1});
 const p=person([0xe6d0b5,0x698b85,0xc07976,0xd5ae70][i%4],0x535a60,0xbb8d74);
 p.position.set(agent.x,0,agent.z);p.rotation.y=agent.heading;pedestrians.push(p);pedestrianAgents.push(agent);
}
// The three rigged assets are independent CC0 placeholder characters. If a download
// fails, the existing procedural people remain visible and playable.
attachAnimatedCharacter(player,'multidao_01').then(loaded=>{
 if(!loaded)return;
 const visual=player.userData.rig.visual;
 const head=visual.getObjectByName('Cabeca'),chest=visual.getObjectByName('Peito');
 if(head){cylinder(.16,.17,.08,mats.dark,0,.2,0,head,16);box(.3,.025,.13,mats.dark,0,.18,.14,head);}
 if(chest){const patch=new THREE.Mesh(new THREE.PlaneGeometry(.36,.1),policeLabel);patch.position.set(0,.17,-.125);patch.rotation.y=Math.PI;chest.add(patch);}
});
attachAnimatedCharacter(thief,'tiao');
pedestrians.forEach((p,i)=>attachAnimatedCharacter(p,i%2?'lu':'multidao_01'));
let frameDt=0;
function animatePerson(p,t,moving=true,running=false){
 if(updateAnimatedCharacter(p,frameDt,moving?(running?'correr':'andar'):'parado'))return;
 const a=moving?Math.sin(t*(running?12:8))*.5:0;p.userData.leftLeg.rotation.x=a;p.userData.rightLeg.rotation.x=-a;p.userData.leftArm.rotation.x=-a;p.userData.rightArm.rotation.x=a;
}
const $=s=>document.querySelector(s);const keys={};let state='intro', mode='mission', elapsed=0, last=performance.now();
let selectedCase=CASES[0], mission=new JewelryMission(selectedCase.config), patrol=new PatrolVehicle(selectedCase.patrolStart);
let driving=false;
const siren=new Siren();
let storage=null;try{storage=window.localStorage;}catch{}let progress=loadProgress(storage);
const formatMoney=value=>`$${value.toLocaleString('en-US')}`;
function showCaseInfo(){
 $('#caseLocation').textContent=selectedCase.location;
 $('#caseLoot').textContent=`${selectedCase.loot} · ${formatMoney(selectedCase.value)}`;
 $('#brief').textContent=`A robbery at ${selectedCase.location}. The thief is on the run, and you're the closest officer.`;
 $('#caseStats').textContent=`${progress.casesClosed} CASES CLOSED · ${formatMoney(progress.valueProtected)} PROTECTED`;
 for(const button of document.querySelectorAll('[data-case]')){const active=button.dataset.case===selectedCase.id;button.classList.toggle('active',active);button.setAttribute('aria-pressed',String(active));}
}
for(const entry of CASES){const button=document.createElement('button');button.type='button';button.dataset.case=entry.id;button.textContent=entry.name;button.addEventListener('click',()=>{selectedCase=entry;reset();showCaseInfo();});$('#casePicker').appendChild(button);}showCaseInfo();
const map=$('#minimap'),ctx=map.getContext('2d');
function reset(){driving=false;player.visible=true;patrol=new PatrolVehicle(selectedCase.patrolStart);mission=new JewelryMission(selectedCase.config);trafficAgents.forEach((agent,i)=>{agent.reset();traffic[i].position.set(agent.x,0,agent.z);traffic[i].rotation.y=agent.heading;});pedestrianAgents.forEach((agent,i)=>{agent.reset();pedestrians[i].position.set(agent.x,0,agent.z);pedestrians[i].rotation.y=agent.heading;});policeCar.position.set(patrol.x,0,patrol.z);policeCar.rotation.y=patrol.heading;$('#speedometer').classList.add('hidden');player.position.set(selectedCase.playerStart.x,0,selectedCase.playerStart.z);player.rotation.y=0;getawayCar.position.set(mission.car.x,0,mission.car.z);getawayCar.rotation.y=0;carMarker.visible=false;$('#getawayStatus').classList.add('hidden');thief.position.set(mission.suspect.x,0,mission.suspect.z);thief.rotation.y=0;elapsed=0;Object.keys(keys).forEach(k=>delete keys[k]);$('#prompt').classList.add('hidden');}
function start(selectedMode='mission'){reset();mode=selectedMode;state='playing';
 $('#intro').classList.add('hidden');$('#result').classList.add('hidden');$('#hud').classList.remove('hidden');
 $('.timer').classList.toggle('hidden',mode==='explore');$('.status').classList.toggle('hidden',mode==='explore');
 $('.mission h2').textContent=mode==='explore'?'CITY EXPLORATION':selectedCase.name;
 $('#lootValue').textContent=formatMoney(selectedCase.value);
 $('.mission p').textContent=mode==='explore'?'Take a walk around Ocean Drive.':'Stop the robbery. Recover the jewelry.';
 $('#objectiveText').textContent=mode==='explore'?'Explore the neighborhood':'Respond to the robbery';
 thief.visible=mode!=='explore';$('#pause').classList.add('hidden');
 // Deterministic developer-only chase fixture, for browser QA without altering production gameplay.
 if(import.meta.env.DEV&&mode==='mission'&&new URLSearchParams(location.search).get('fixture')==='chase'){
  mission.update(30,player.position);
  patrol.x=mission.car.x;patrol.z=mission.car.z+13;patrol.heading=0;patrol.speed=28;
  driving=true;player.visible=false;player.position.set(patrol.x,0,patrol.z);policeCar.position.copy(player.position);policeCar.rotation.y=0;
  $('#speedometer').classList.remove('hidden');
  trafficAgents.forEach((agent,i)=>{agent.z=patrol.z+60+i*20;traffic[i].position.z=agent.z;});
 }
}
function returnToMenu(){state='intro';reset();thief.visible=true;$('#hud').classList.add('hidden');$('#result').classList.add('hidden');$('#pause').classList.add('hidden');$('#intro').classList.remove('hidden');showCaseInfo();}
function pauseGame(){if(state!=='playing')return;state='paused';Object.keys(keys).forEach(k=>delete keys[k]);$('#pause').classList.remove('hidden');}
function resumeGame(){if(state!=='paused')return;state='playing';last=performance.now();$('#pause').classList.add('hidden');}
$('#resume').addEventListener('click',resumeGame);$('#pauseMenu').addEventListener('click',returnToMenu);$('#resultMenu').addEventListener('click',returnToMenu);
document.addEventListener('visibilitychange',()=>{if(document.hidden)pauseGame();});
function finish(win){state='result';$('#hud').classList.add('hidden');$('#result').classList.remove('hidden');$('#resultTag').textContent=win?'MISSION COMPLETE':'MISSION FAILED';$('#resultTitle').textContent=win?'BUSTED.':'GOT AWAY.';$('#resultTitle').style.color=win?'#ff83a9':'#fff';
 if(win){const duration=selectedCase.config.duration-mission.remaining;progress=recordVictory(progress,selectedCase.id,duration,selectedCase.value);saveProgress(storage,progress);$('#resultText').textContent=`${selectedCase.loot} secured. ${formatMoney(selectedCase.value)} protected in ${Math.round(duration)} seconds.`;}
 else $('#resultText').textContent=`The suspect escaped from ${selectedCase.location}. The city needs you back out there.`;
}
$('#start').addEventListener('click',()=>start('mission'));$('#explore').addEventListener('click',()=>start('explore'));$('#restart').addEventListener('click',()=>start('mission'));
window.addEventListener('keydown',e=>{
 if(['Space','ArrowUp','ArrowDown','ArrowLeft','ArrowRight'].includes(e.code))e.preventDefault();
 keys[e.code]=true;
 if(e.code==='Escape'&&state!=='intro'){returnToMenu();return;}
 if(e.code==='KeyP'&&!e.repeat){if(state==='playing')pauseGame();else if(state==='paused')resumeGame();return;}
 if(state!=='playing'||e.repeat)return;
 if(e.code==='KeyV'&&driving){siren.toggle().then(enabled=>{$('#sirenState').textContent=enabled?'SIREN ON':'SIREN OFF';});}
 if(e.code==='KeyE'){
  if(!driving&&patrol.canEnter(player.position)){driving=true;player.visible=false;player.position.set(patrol.x,0,patrol.z);$('#speedometer').classList.remove('hidden');}
  else if(driving&&patrol.canExit()){const pos=patrol.exitPosition(mode==='mission'&&mission.phase==='disabled'?mission.suspect:null);driving=false;patrol.speed=0;player.visible=true;player.position.set(pos.x,0,pos.z);$('#speedometer').classList.add('hidden');}
 }
 if(e.code==='Space'&&!driving&&mode==='mission'&&mission.arrest(player.position))finish(true);
});window.addEventListener('keyup',e=>keys[e.code]=false);window.addEventListener('blur',()=>Object.keys(keys).forEach(k=>delete keys[k]));
function drawMap(){
 ctx.fillStyle='#263640';ctx.fillRect(0,0,180,180);
 const x=90-player.position.x*2;
 ctx.fillStyle='#b9aa92';ctx.fillRect(x-40,0,80,180);
 for(const street of CROSS_STREETS){const y=90+(street-player.position.z)*1.5;ctx.fillRect(0,y-20,180,40);}
 ctx.fillStyle='#5f6765';ctx.fillRect(x-27,0,54,180);
 for(const street of CROSS_STREETS){const y=90+(street-player.position.z)*1.5;ctx.fillRect(0,y-9,180,18);}
 ctx.strokeStyle='#d8c79a';ctx.setLineDash([9,8]);ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,180);ctx.stroke();ctx.setLineDash([]);
 let tz=90+(thief.position.z-player.position.z)*1.5,tx=90+(thief.position.x-player.position.x)*2;tz=Math.max(10,Math.min(170,tz));tx=Math.max(10,Math.min(170,tx));
 if(mode==='mission'){ctx.fillStyle='#ff79a5';ctx.beginPath();ctx.arc(tx,tz,6,0,Math.PI*2);ctx.fill();}
 ctx.save();ctx.translate(90,90);ctx.rotate(-(driving?patrol.heading:player.rotation.y));ctx.fillStyle='white';ctx.beginPath();ctx.moveTo(0,-9);ctx.lineTo(-6,7);ctx.lineTo(6,7);ctx.closePath();ctx.fill();ctx.restore();
}
function update(dt){if(state==='paused')return;elapsed+=dt;if(state==='playing'){
 let dx=(keys.KeyD||keys.ArrowRight?1:0)-(keys.KeyA||keys.ArrowLeft?1:0);let dz=(keys.KeyS||keys.ArrowDown?1:0)-(keys.KeyW||keys.ArrowUp?1:0);
 if(driving){
  patrol.update(dt,{forward:!!(keys.KeyW||keys.ArrowUp),reverse:!!(keys.KeyS||keys.ArrowDown),left:!!(keys.KeyA||keys.ArrowLeft),right:!!(keys.KeyD||keys.ArrowRight),brake:!!keys.Space});
  const obstacles=[...parkedCars,...traffic].map(car=>({x:car.position.x,z:car.position.z,type:'traffic'}));
  obstacles.unshift({x:mission.car.x,z:mission.car.z,type:'getaway'});
  const impact=collidePatrol(patrol,obstacles);
  if(impact?.obstacle.type==='getaway'&&mission.phase==='vehicle'&&Math.abs(impact.speed)>=6){
   const vx=-Math.sin(patrol.heading)*impact.speed,vz=-Math.cos(patrol.heading)*impact.speed;
   const carVx=-Math.sin(mission.car.heading)*mission.car.speed,carVz=-Math.cos(mission.car.heading)*mission.car.speed;
   mission.impactCar(Math.hypot(vx-carVx,vz-carVz));
  }
  policeCar.position.set(patrol.x,0,patrol.z);policeCar.rotation.y=patrol.heading;player.position.copy(policeCar.position);
  $('#speedValue').textContent=Math.round(Math.abs(patrol.speed));
 }else{
  let len=Math.hypot(dx,dz);if(len){dx/=len;dz/=len;let speed=(keys.ShiftLeft||keys.ShiftRight)?14:8;const next=constrainMove(player.position,{x:player.position.x+dx*speed*dt,z:player.position.z+dz*speed*dt},'foot');
   const vehicles=[policeCar,getawayCar,...parkedCars,...traffic].map(vehicle=>({x:vehicle.position.x,z:vehicle.position.z,radius:2.6}));
   const walking=resolveWalkingMove(player.position,next,[...staticWalkObstacles,...vehicles]);player.position.x=walking.x;player.position.z=walking.z;player.rotation.y=Math.atan2(-dx,-dz);}animatePerson(player,elapsed,!!len,!!(keys.ShiftLeft||keys.ShiftRight));
 }
 if(mode==='mission'){
 mission.update(dt,player.position);
 thief.position.set(mission.suspect.x,0,mission.suspect.z);
 thief.rotation.y=mission.heading;
 thief.visible=mission.phase!=='vehicle';
 getawayCar.position.set(mission.car.x,0,mission.car.z);getawayCar.rotation.y=mission.car.heading;
 carMarker.visible=mission.phase==='vehicle';
 $('#getawayStatus').classList.toggle('hidden',mission.phase!=='vehicle');
 $('#getawayHealth').style.width=`${mission.car.health}%`;
 $('#getawayStatus small').textContent=mission.car.health===100?'RAM TO DISABLE · 0 / 2':`RAM TO DISABLE · ${2-mission.car.health/50} / 2`;
 animatePerson(thief,elapsed,mission.phase==='pursuit'||mission.phase==='disabled',true);
 if(mission.phase==='escaped'){finish(false);return;}
 const dist=mission.distanceFrom(player.position);
 $('#distance').innerHTML=`${Math.round(dist)} <small>m</small>`;
 const canArrest=!driving&&mission.canArrest(player.position);
 $('#objectiveText').textContent=canArrest?'Arrest the suspect!':mission.phase==='robbery'?'Respond to the robbery':mission.phase==='vehicle'?'Disable the getaway car':mission.phase==='disabled'?'Arrest the fleeing suspect':'Stop the getaway';
 $('.mission p').textContent=mission.phase==='robbery'?`Robbery in progress at ${selectedCase.location}.`:mission.phase==='vehicle'?'Ram the getaway car twice, then arrest the thief.':mission.phase==='disabled'?'Get out and arrest the suspect.':'The thief is heading for the getaway car.';
 $('#timer').textContent=`${String(Math.floor(mission.remaining/60)).padStart(2,'0')}:${String(Math.floor(mission.remaining%60)).padStart(2,'0')}`;
 $('#timerBar').style.width=`${mission.remaining/selectedCase.config.duration*100}%`;
 }
 const prompt=$('#prompt');let promptText='';
 if(driving)promptText=patrol.canExit()?'PRESS E TO EXIT PATROL CAR':'SLOW DOWN TO EXIT';
 else if(mode==='mission'&&mission.canArrest(player.position))promptText='PRESS SPACE TO ARREST';
 else if(patrol.canEnter(player.position))promptText='PRESS E TO ENTER PATROL CAR';
 prompt.textContent=promptText;prompt.classList.toggle('hidden',!promptText);
 $('.map-label strong').textContent=streetName(player.position.x,player.position.z);
 drawMap();
 }else{animatePerson(player,elapsed,false);animatePerson(thief,elapsed,false);}
 marker.position.y=Math.sin(elapsed*3)*.2;marker.rotation.y+=dt*2;carMarker.position.y=5+Math.sin(elapsed*3)*.2;carMarker.rotation.y+=dt*2;
 redBeacon.intensity=state==='playing'&&driving&&Math.sin(elapsed*8)>0?25:0;blueBeacon.intensity=state==='playing'&&driving&&Math.sin(elapsed*8)<=0?25:0;
 traffic.forEach((c,i)=>{
  const agent=trafficAgents[i];const others=[...parkedCars.map(car=>({x:car.position.x,z:car.position.z})),...trafficAgents.filter((_,j)=>j!==i).map(t=>({x:t.x,z:t.z}))];
  if(mode==='mission'&&mission.phase==='vehicle')others.push({x:mission.car.x,z:mission.car.z});
  agent.update(dt,others,driving&&siren.enabled?patrol:null);agent.recycle(player.position.z);
  c.position.set(agent.x,0,agent.z);c.rotation.y=agent.heading;
 });
 pedestrians.forEach((p,i)=>{
  const hazards=[];if(state==='playing'&&mode==='mission'&&(mission.phase==='pursuit'||mission.phase==='disabled'))hazards.push(mission.suspect);
  if(state==='playing'&&driving&&siren.enabled)hazards.push(patrol);
  const agent=pedestrianAgents[i];agent.update(dt,hazards);p.position.set(agent.x,0,agent.z);p.rotation.y=agent.heading;animatePerson(p,elapsed+i,true,agent.fear>0);
 });
 const target=driving?new THREE.Vector3(patrol.x+Math.sin(patrol.heading)*18,10,patrol.z+Math.cos(patrol.heading)*18):new THREE.Vector3(player.position.x+Math.sin(player.rotation.y)*17,8.7,player.position.z+Math.cos(player.rotation.y)*17);
 camera.position.lerp(target,1-Math.exp(-dt*3));
 if(driving)camera.lookAt(patrol.x-Math.sin(patrol.heading)*7,2,patrol.z-Math.cos(patrol.heading)*7);
 else camera.lookAt(player.position.x-Math.sin(player.rotation.y)*8,2.5,player.position.z-Math.cos(player.rotation.y)*8);
 districtVisibility.update(player.position.z);
 sky.position.copy(camera.position);
 sunLight.position.set(player.position.x-35,75,player.position.z+45);sunLight.target.position.set(player.position.x,0,player.position.z-15);sunLight.target.updateMatrixWorld();
}
// Read-only diagnostics used by the local browser smoke test; absent from production builds.
if(import.meta.env.DEV&&new URLSearchParams(location.search).has('debug')){
 window.__vicePatrolDebug=()=>({state,mode,driving,player:{x:player.position.x,z:player.position.z},suspect:{x:mission.suspect.x,z:mission.suspect.z},phase:mission.phase,remaining:mission.remaining,patrol:{x:patrol.x,z:patrol.z,heading:patrol.heading,speed:patrol.speed},car:{...mission.car},turnSide:mission.turnSide,render:{calls:renderer.info.render.calls,triangles:renderer.info.render.triangles}});
}
reset();camera.position.set(0,9,29);camera.lookAt(0,2,-5);
function frame(now){
 let remaining=Math.min(Math.max((now-last)/1000,0),.25);last=now;
 while(remaining>0){const dt=Math.min(remaining,.05);frameDt=dt;update(dt);remaining-=dt;}
 siren.update(now/1000,state==='playing'&&driving);
 renderer.render(scene,camera);requestAnimationFrame(frame);
}requestAnimationFrame(frame);
window.addEventListener('resize',()=>{camera.aspect=innerWidth/innerHeight;camera.updateProjectionMatrix();renderer.setSize(innerWidth,innerHeight);});

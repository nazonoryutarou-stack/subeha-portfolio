import assert from 'node:assert/strict';
import {wrapAngle,rotatePoint,maskToCanvas,canvasToMask,maskDrag,maskHandle} from '../mask-geometry.mjs';
const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-8);
const box={x:300,y:400,w:200,h:100,rotation:35};
const g={x:.4,y:.6,width:.7,height:.8,angle:25,invert:false};
for(const p of [{x:0,y:0},{x:1,y:1},{x:.21,y:.72}]){
 const q=canvasToMask(maskToCanvas(p,box),box);
 near(q.x,p.x);near(q.y,p.y);
}
const from=maskToCanvas({x:.4,y:.6},box),to=maskToCanvas({x:.6,y:.5},box);
const moved=maskDrag(g,box,'move',from,to);
near(moved.x,.6);near(moved.y,.5);near(moved.width,g.width);
const h=maskHandle(g,box,1,1);
const enlarged={...g,width:1.1,height:1.2};
const h2=maskHandle(enlarged,box,1,1);
const resized=maskDrag(g,box,'resize',h,h2);
near(resized.width,1.1);near(resized.height,1.2);
const turned=maskDrag(g,box,'rotate',maskHandle(g,box,0,-1),maskHandle({...g,angle:115},box,0,-1));
near(turned.angle,115);
assert.equal(wrapAngle(181),-179);
assert.equal(wrapAngle(-181),179);
const q=rotatePoint({x:2,y:3},90);near(q.x,-3);near(q.y,2);
const limited=maskDrag(g,box,'move',from,maskToCanvas({x:3,y:-4},box));
assert.equal(limited.x,1);assert.equal(limited.y,0);
assert.equal(g.width,.7);assert.equal(g.angle,25);
console.log('direct mask geometry tests PASS');

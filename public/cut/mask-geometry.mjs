/* Mask geometry lives in source-normalized coordinates, never in screen pixels. */
const clamp=(x,a,b)=>Math.min(b,Math.max(a,x));
const rad=a=>a*Math.PI/180;
export const wrapAngle=a=>((a+180)%360+360)%360-180;
export function rotatePoint(p,a){const c=Math.cos(rad(a)),s=Math.sin(rad(a));return {x:p.x*c-p.y*s,y:p.x*s+p.y*c};}
export function maskToCanvas(p,b){const q=rotatePoint({x:(p.x-.5)*b.w,y:(p.y-.5)*b.h},b.rotation);return {x:b.x+q.x,y:b.y+q.y};}
export function canvasToMask(p,b){const q=rotatePoint({x:p.x-b.x,y:p.y-b.y},-b.rotation);return {x:q.x/b.w+.5,y:q.y/b.h+.5};}
export function maskDrag(g,b,mode,from,to){
 const a=canvasToMask(from,b),z=canvasToMask(to,b);
 if(mode==='move')return {...g,x:clamp(g.x+z.x-a.x,0,1),y:clamp(g.y+z.y-a.y,0,1)};
 const local=p=>rotatePoint({x:(p.x-g.x)*b.w,y:(p.y-g.y)*b.h},-g.angle);
 const p=local(a),q=local(z);
 if(mode==='resize')return {...g,width:clamp(g.width+2*(q.x-p.x)/b.w,.05,2),height:clamp(g.height+2*(q.y-p.y)/b.h,.05,2)};
 if(mode==='rotate')return {...g,angle:wrapAngle(g.angle+(Math.atan2(q.y,q.x)-Math.atan2(p.y,p.x))*180/Math.PI)};
 return {...g};
}
export function maskHandle(g,b,x,y){
 const q=rotatePoint({x:x*g.width*b.w/2,y:y*g.height*b.h/2},g.angle);
 return maskToCanvas({x:g.x+q.x/b.w,y:g.y+q.y/b.h},b);
}

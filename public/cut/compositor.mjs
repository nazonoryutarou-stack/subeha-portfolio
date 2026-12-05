/* Pure, browser-independent pixel operations. No cloud or third-party assets. */
export const bound=(v,min,max)=>Math.max(min,Math.min(max,Number(v)||0));
export function hexRGB(hex){
  const v=/^#?([0-9a-f]{6})$/i.exec(String(hex||''));
  const h=v?v[1]:'00ff00';
  return [parseInt(h.slice(0,2),16),parseInt(h.slice(2,4),16),parseInt(h.slice(4,6),16)];
}
export function smoothstep(edge0,edge1,x){
  if(edge0===edge1)return x>=edge1?1:0;
  const t=bound((x-edge0)/(edge1-edge0),0,1);
  return t*t*(3-2*t);
}
export function chromaPixels(imageData, settings={}){
  const data=imageData.data, [kr,kg,kb]=hexRGB(settings.color||'#00ff00');
  const similarity=bound(settings.similarity??0.23,0,1), softness=bound(settings.softness??0.12,.001,1);
  const spill=bound(settings.spill??0.4,0,1);
  const edge0=similarity-softness*.5,edge1=similarity+softness*.5;
  const greenDominant=kg>kr*1.15&&kg>kb*1.15;
  const blueDominant=kb>kr*1.15&&kb>kg*1.15;
  for(let i=0;i<data.length;i+=4){
    const r=data[i],g=data[i+1],b=data[i+2];
    let distance;
    if(settings.mode==='chroma'){
      // Chroma difference discounts illumination, while retaining some luma distance.
      const dr=r-kr,dg=g-kg,db=b-kb,l=.2126*dr+.7152*dg+.0722*db;
      distance=Math.min(1,Math.sqrt((dr-l)**2+(dg-l)**2+(db-l)**2+.18*l*l)/(255*Math.sqrt(2)));
    }else distance=Math.hypot(r-kr,g-kg,b-kb)/(255*Math.sqrt(3));
    const alpha=smoothstep(edge0,edge1,distance);
    data[i+3]=Math.round(data[i+3]*alpha);
    // Spill suppression is restricted to edge pixels, not the subject interior.
    if(alpha>.02&&alpha<.98){
      if(greenDominant)data[i+1]=Math.round(g-spill*(1-alpha)*Math.max(0,g-(r+b)/2));
      if(blueDominant)data[i+2]=Math.round(b-spill*(1-alpha)*Math.max(0,b-(r+g)/2));
    }
  }
  return imageData;
}
export function pointInPolygon(x,y,points){
  if(!Array.isArray(points)||points.length<3)return false;
  let inside=false;
  for(let i=0,j=points.length-1;i<points.length;j=i++){
    const a=points[i],b=points[j];
    if((a.y>y)!==(b.y>y) && x<(b.x-a.x)*(y-a.y)/(b.y-a.y)+a.x)inside=!inside;
  }
  return inside;
}
export function trackingPosition(tracking,time){
  const points=tracking?.points;if(!Array.isArray(points)||!points.length)return null;
  const sorted=[...points].sort((a,b)=>a.time-b.time);
  if(time<=sorted[0].time)return {x:sorted[0].x,y:sorted[0].y};
  if(time>=sorted[sorted.length-1].time)return {x:sorted.at(-1).x,y:sorted.at(-1).y};
  for(let i=1;i<sorted.length;i++){const a=sorted[i-1],b=sorted[i];if(time<=b.time){const v=bound((time-a.time)/(b.time-a.time),0,1);return {x:a.x+(b.x-a.x)*v,y:a.y+(b.y-a.y)*v};}}
  return null;
}

export function normalizeChroma(raw={}){
 const o=raw||{},color='#'+hexRGB(o.color).map(v=>v.toString(16).padStart(2,'0')).join('');
 return {enabled:!!o.enabled,color,similarity:bound(o.similarity??.23,0,.8),softness:bound(o.softness??.12,.005,.5),spill:bound(o.spill??.4,0,1),mode:o.mode==='chroma'?'chroma':'rgb'};
}
export function sampleKeyColor(frame,x,y,radius=2){
 const {width:w,height:h,data}=frame||{};
 if(!Number.isInteger(w)||!Number.isInteger(h)||w<1||h<1||data?.length!==w*h*4)return null;
 const cx=Math.round(bound(x,0,1)*(w-1)),cy=Math.round(bound(y,0,1)*(h-1)),r=Math.round(bound(radius,0,8));
 const colors=[[],[],[]];
 for(let j=Math.max(0,cy-r);j<=Math.min(h-1,cy+r);j++)for(let i=Math.max(0,cx-r);i<=Math.min(w-1,cx+r);i++){
  const p=(j*w+i)*4;if(data[p+3]<128)continue;
  for(let k=0;k<3;k++)colors[k].push(data[p+k]);
 }
 if(!colors[0].length)return null;
 return '#'+colors.map(c=>c.sort((a,b)=>a-b)[Math.floor(c.length/2)].toString(16).padStart(2,'0')).join('');
}
export function maskSettings(layer={}){
 const m=layer.maskGeometry||{},finite=(v,d)=>Number.isFinite(Number(v))&&v!==null?Number(v):d;
 return {x:bound(finite(m.x,.5),0,1),y:bound(finite(m.y,.5),0,1),width:bound(finite(m.width,.98),.05,2),height:bound(finite(m.height,.98),.05,2),angle:bound(finite(m.angle,0),-180,180),invert:!!m.invert,feather:bound(finite(layer.feather,layer.mask==='soft'?.12:0),0,.25)};
}
export function layerNeedsProcessing(layer){
 return !!(layer.chroma?.enabled||layer.videoRetouch?.enabled!==false&&layer.videoRetouch||layer.mask&&layer.mask!=='rect');
}

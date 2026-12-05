/* Editing geometry independent of DOM; all source ranges are in source seconds. */
export const clamp = (value,low,high)=>Math.max(low,Math.min(high,Number(value)||0));
export const timelineScroll = (seconds,pixelsPerSecond)=>Math.max(0,Number(seconds)||0)*pixelsPerSecond;
export const timelineTime = (scrollLeft,pixelsPerSecond,total)=>clamp(scrollLeft/Math.max(1,pixelsPerSecond),0,total);
export function rulerStep(pps){return pps>=100?.5:([1,2,5,10,15,30,60,120,300].find(step=>step*pps>=54)||300);}
export function clipTrim(clip,edge,deltaPx,pps,assetSeconds=Infinity,{minimum=.12}={}){
  const rate=Math.max(.01,Number(clip.speed)||1);
  const delta=deltaPx/Math.max(1,pps)*rate;
  const sourceMin=Math.max(0,Number(clip.start)||0), sourceMax=Number(clip.end)||0;
  const minSource=Math.max(.02,minimum*rate);
  const limit=Number.isFinite(assetSeconds)?Math.max(sourceMax,assetSeconds):Infinity;
  const reverse=!!clip.reverse;
  const output={...clip};
  // Left edge is the first *displayed* frame, even during reverse playback.
  if(edge==='left'){
    if(reverse)output.end=clamp(sourceMax-delta,sourceMin+minSource,limit);
    else output.start=clamp(sourceMin+delta,0,sourceMax-minSource);
  }else if(edge==='right'){
    if(reverse)output.start=clamp(sourceMin-delta,0,sourceMax-minSource);
    else output.end=clamp(sourceMax+delta,sourceMin+minSource,limit);
  }
  return output;
}
export function moveClip(clips,id,targetIndex){
  const oldIndex=clips.findIndex(c=>c.id===id);
  if(oldIndex<0||targetIndex<0||targetIndex>=clips.length||oldIndex===targetIndex)return [...clips];
  const result=[...clips];const [item]=result.splice(oldIndex,1);result.splice(targetIndex,0,item);
  // A transition belongs to a particular pair, not the moved clip alone.
  // Reset transitions at changed pair boundaries, preserving unaffected pairs.
  for(let i=1;i<result.length;i++){
    const prev=result[i-1],next=result[i];
    const originallyAdjacent=clips.some((c,j)=>c.id===prev.id&&clips[j+1]?.id===next.id);
    if(!originallyAdjacent)result[i]={...next,transitionIn:{type:'none',duration:0}};
  }
  return result;
}
export function applyOverlayTransform(layer,second,patch){
  const changed={...layer};
  const local=clamp(second-(Number(layer.start)||0),0,Number(layer.duration)||0);
  const keys=Array.isArray(layer.keyframes)?layer.keyframes:[];
  if(!keys.length){Object.assign(changed,patch);return changed;}
  const copy=keys.map(k=>({...k}));const existing=copy.find(k=>Math.abs(k.time-local)<.04);
  if(existing){Object.assign(existing,patch,{time:local});}
  else copy.push({time:local,x:layer.x??.5,y:layer.y??.5,scale:layer.scale??.5,rotation:layer.rotation??0,opacity:layer.opacity??1,...patch});
  changed.keyframes=copy.sort((a,b)=>a.time-b.time);return changed;
}

/* Project-time editing for independent tracks. Media offset is in source seconds.
 * Changes are pure until the pointer is released. */
export function timedRange(row,kind){
 const start=Math.max(0,Number(row.start)||0);
 const end=kind==='caption'?Math.max(start,Number(row.end)||start):start+Math.max(0,Number(row.duration)||0);
 return {start,end};
}
export function editTimedRange(row,kind,mode,delta,total,sourceDuration=Infinity,snapPoints=[],tolerance=0){
 const {start,end}=timedRange(row,kind),length=end-start;
 const limit=Math.max(0,Number(total)||0),min=Math.min(.08,length||.08,limit);
 const offset=Math.max(0,Number(row.offset)||0);
 const sourceBound=Number.isFinite(sourceDuration)&&sourceDuration>0;
 const snap=(v)=>{let best=v,dist=Math.max(0,tolerance);for(const point of snapPoints){const d=Math.abs(point-v);if(Number.isFinite(point)&&d<dist){best=point;dist=d;}}return best;};
 let a=start,b=end,o=offset;
 if(mode==='move'){
  const target=start+delta;
  let best=target,dist=Math.max(0,tolerance);
  for(const p of snapPoints){if(!Number.isFinite(p))continue;for(const candidate of [p,p-length]){const d=Math.abs(candidate-target);if(d<dist){best=candidate;dist=d;}}}
  a=clamp(best,0,Math.max(0,limit-length));
  b=a+length;
 }else if(mode==='left'){
  // Expanding media to the left requires unused source frames.
  const lower=sourceBound?Math.max(0,start-offset):0;
  a=clamp(snap(start+delta),lower,Math.max(lower,end-min));
  if(sourceBound)o=offset+a-start;
 }else if(mode==='right'){
  const sourceUpper=sourceBound?start+Math.max(0,sourceDuration-offset):Infinity;
  const upper=Math.max(start,Math.min(Math.max(limit,start+min),sourceUpper));
  b=clamp(snap(end+delta),Math.min(upper,start+min),upper);
 }
 const patch=kind==='caption'?{start:a,end:b}:{start:a,duration:Math.max(0,b-a)};
 if(sourceBound&&mode==='left')patch.offset=Math.max(0,o);
 return patch;
}

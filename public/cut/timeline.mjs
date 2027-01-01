import {cutSpeedRamp} from './speed-ramp.mjs';
import {clipSeconds,totalDuration,locateSpan,spans as timeSpans} from './transitions.mjs';
import {clipTransform} from './keyframes.mjs';
export function newID() {
  if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID();
  const bytes = new Uint8Array(16);
  if (globalThis.crypto?.getRandomValues) globalThis.crypto.getRandomValues(bytes);
  else for (let i=0;i<16;i++) bytes[i] = Math.floor(Math.random()*256);
  bytes[6]=(bytes[6]&15)|64;bytes[8]=(bytes[8]&63)|128;
  const s=Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('');
  return [s.slice(0,8),s.slice(8,12),s.slice(12,16),s.slice(16,20),s.slice(20)].join('-');
}
export const RATIOS = Object.freeze({
  '9:16': [720,1280],
  '7:10': [840,1200],
  '5:7': [800,1120],
  '16:9': [1280,720],
  '1:1': [960,960],
  '4:5': [960,1200],
  '3:4': [960,1280],
  '21:9': [1260,540],
});
export function clipLength(clip) { return clipSeconds(clip); }
export function duration(clips) { return totalDuration(clips); }
export function locate(clips, seconds) { return locateSpan(clips, seconds); }
export function splitAt(clips,seconds) {
  const at=locate(clips,seconds);
  // A transition is a two-source region; avoid ambiguous destructive splits.
  if (!at || at.transition || at.local<0.07 || at.length-at.local<0.07) return null;
  // Reverse playback walks from source end toward source start. The leading
  // segment therefore owns [cut,end], not [start,cut].
  const reverse=!!at.clip.reverse;
  const first={...structuredClone(at.clip),id:newID(),...(reverse?{start:at.mediaTime}:{end:at.mediaTime})};
  const second={...structuredClone(at.clip),id:newID(),...(reverse?{end:at.mediaTime}:{start:at.mediaTime}),transitionIn:{type:'none',duration:0}};
  if(at.clip.speedRamp){
    const source=Math.max(0,Number(at.clip.end)-Number(at.clip.start));
    const progress=source>0?(reverse?Number(at.clip.end)-at.mediaTime:at.mediaTime-Number(at.clip.start))/source:0;
    const [left,right]=cutSpeedRamp(at.clip.speedRamp,progress);
    first.speedRamp=left;second.speedRamp=right;
  }
  if((at.clip.keyframes||[]).length){
    const boundary={...clipTransform(at.clip,at.local),time:at.local};
    first.keyframes=[...at.clip.keyframes.filter(k=>k.time<at.local).map(k=>structuredClone(k)),boundary];
    second.keyframes=[{...boundary,time:0},...at.clip.keyframes.filter(k=>k.time>at.local).map(k=>({...structuredClone(k),time:k.time-at.local}))];
  }
  const result=[...clips]; result.splice(at.index,1,first,second);
  return {clips:result,first,second};
}
export function clampTime(t,clips){return Math.max(0,Math.min(duration(clips),Number(t)||0));}
export function formatClock(seconds){
  if(!Number.isFinite(seconds)) return '00:00';
  const n=Math.max(0,Math.floor(seconds));
  return `${String(Math.floor(n/60)).padStart(2,'0')}:${String(n%60).padStart(2,'0')}`;
}
export function safeName(s){return String(s||'untitled').replace(/[\\/:*?"<>|\u0000-\u001F]/g,'_').slice(0,70)||'untitled';}

// Equal on-screen time for stills. Preserve video trims, speed curves and overlap.
export function fitStills(clips,seconds){
 if(!Number.isFinite(seconds)||seconds<=0)throw Error('曲の長さを取得できません');
 const images=clips.filter(c=>c.type==='image');
 if(!images.length)throw Error('先に静止画を追加してください');
 const rates=new Map(images.map(c=>[c,clipLength({...c,start:0,end:1})]));
 const resize=t=>clips.map(c=>rates.has(c)?{...c,start:0,end:t/rates.get(c)}:c);
 // Transition overlap is capped by the shorter adjacent clip, so solve on the actual timeline.
 let lo=.12,hi=seconds+6;
 if(duration(resize(lo))>seconds)throw Error('動画を短くするか、静止画の枚数を減らしてください');
 for(let i=0;i<42;i++){
  const mid=(lo+hi)/2;
  if(duration(resize(mid))<seconds)lo=mid;else hi=mid;
 }
 const result=resize(hi);
 if(Math.abs(duration(result)-seconds)>.0001)throw Error('静止画の尺を調整できませんでした');
 return result;
}
// Cut stills on the beat: each still ends where the next marker is. Videos keep their trims;
// stills after the last usable marker keep their length. Handles transition overlap.
export function fitStillsToMarkers(clips,markers,{minimum=.12}={}){
 const times=[...new Set((markers||[]).map(m=>Number(typeof m==='object'?m.time:m)).filter(t=>Number.isFinite(t)&&t>0).map(t=>+t.toFixed(3)))].sort((a,b)=>a-b);
 if(!times.length)throw Error('先に目印を打ってください');
 if(!clips.some(c=>c.type==='image'))throw Error('先に静止画を追加してください');
 let result=clips.map(c=>({...c}));let matched=0,skipped=0;
 const rate=c=>clipLength({...c,start:0,end:1})||1;
 for(let i=0;i<result.length;i++){
  const c=result[i];if(c.type!=='image')continue;
  const start=timeSpans(result)[i].start;
  const target=times.find(t=>t>=start+minimum);
  if(target===undefined){skipped++;continue;}
  // Next clip's start = this end minus the incoming transition; iterate because the overlap depends on length.
  let len=target-start;
  for(let k=0;k<6;k++){
   result[i]={...result[i],start:0,end:Math.max(minimum,len)/rate(c)};
   const rows=timeSpans(result),next=rows[i+1]?rows[i+1].start:rows[i].end;
   const err=target-next;if(Math.abs(err)<.0005)break;len+=err;
  }
  matched++;
 }
 return {clips:result,matched,skipped,markers:times.length};
}

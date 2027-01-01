/* SUBEHA CUT: tap markers on the beat, auto-find beats in the song, cut stills on the markers. */
import {normalizeMarkers,rmsWindows,detectBeats,MAX_ANALYSIS_SECONDS} from './feature-lab-core.mjs';
import {fitStillsToMarkers,formatClock} from './timeline.mjs';

const api=window.__subehaCut;
const $=id=>document.getElementById(id);
const MAX_MARKERS=256;

export function thinBeats(times,every=1,offset=0){
 const n=Math.max(1,Math.round(every)||1);
 return times.filter((_,i)=>i>=offset&&(i-offset)%n===0);
}

function markers(){return api.state.project.analysisMarkers||[];}
function setMarkers(list){api.state.project.analysisMarkers=normalizeMarkers(list,{max:MAX_MARKERS});api.save();window.dispatchEvent(new Event('subeha-cut-change'));updateBadge();}
function updateBadge(){const b=$('cut-mark-count');if(b)b.textContent=String(markers().length);}

function addAtPlayhead(){
 if(api.state.recording)return;
 const t=api.state.current;
 if(!api.state.project.clips.length){api.toast('先に素材を読み込んでください');return;}
 // A second tap within 80ms of an existing marker is a double tap, not a new beat.
 if(markers().some(m=>Math.abs(m.time-t)<.08))return;
 if(markers().length>=MAX_MARKERS){api.toast('目印は'+MAX_MARKERS+'個までです');return;}
 setMarkers([...markers(),{time:t,kind:'cue',label:'目印'}]);
 const b=$('cut-mark-add');if(b){b.classList.remove('cut-mark-flash');void b.offsetWidth;b.classList.add('cut-mark-flash');}
}

function songSource(){
 const p=api.state.project;
 const track=(p.audioTracks||[]).find(t=>!t.muted&&(t.role||'music')==='music')||(p.audioTracks||[])[0];
 if(track){const a=api.state.assets.get(track.assetId);if(a)return {asset:a,start:Number(track.start)||0,offset:Number(track.offset)||0,length:Number(track.duration)||a.duration};}
 if(p.music){const a=api.state.assets.get(p.music.assetId);if(a)return {asset:a,start:0,offset:Number(p.music.offset)||0,length:a.duration};}
 return null;
}

async function findBeats(sensitivity){
 const src=songSource();if(!src)throw Error('先に曲（音声トラック）を追加してください');
 const AC=window.AudioContext||window.webkitAudioContext;if(!AC)throw Error('このブラウザは音声解析に対応していません');
 const ctx=new AC();let buffer;
 try{buffer=await ctx.decodeAudioData(await src.asset.blob.arrayBuffer());}
 catch{throw Error('曲を読み込めませんでした。MP3・M4A・WAVで試してください');}
 finally{ctx.close?.().catch(()=>{});}
 const from=src.offset,to=Math.min(buffer.duration,src.offset+src.length);
 const windows=[];
 for(let t=from;t<to;t+=MAX_ANALYSIS_SECONDS)windows.push(...rmsWindows(buffer,{startSeconds:t,maxSeconds:Math.min(MAX_ANALYSIS_SECONDS,to-t)}));
 // Window times are window starts; the onset sits about half a window (20ms) later.
 return detectBeats(windows,{sensitivity}).map(t=>src.start+(t-from)+.02).filter(t=>t>=0);
}

function sheet(){
 let d=$('cut-markers');if(d)return d;
 d=document.createElement('dialog');d.id='cut-markers';d.className='cut-confirm cut-markers';
 d.innerHTML=`<form method="dialog">
  <header class="cut-markers-head"><strong>目印 <span id="cut-markers-total"></span></strong><button value="close" aria-label="閉じる">×</button></header>
  <p class="cut-markers-tip">曲を再生しながら「◆」をタップすると、その位置に目印が付きます。「静止画を目印に合わせる」で、各静止画が「その静止画の始まりより後ろにある、いちばん近い目印」で終わるようにそろいます。動画の長さは変えないので、動画の区間にある目印は使われません。</p>
  <div class="button-row"><button type="button" id="cut-markers-fit" class="primary-button">静止画を目印に合わせる</button></div>
  <fieldset class="cut-markers-auto"><legend>曲から拍を自動で探す</legend>
   <label>感度 <input id="cut-markers-sens" type="range" min="0.5" max="1.9" step="0.1" value="1.2"><output id="cut-markers-sens-v">1.2</output></label>
   <label>間引き <select id="cut-markers-every"><option value="1">毎拍</option><option value="2" selected>2拍ごと</option><option value="4">4拍ごと</option><option value="8">8拍ごと</option></select></label>
   <div class="button-row"><button type="button" id="cut-markers-auto">拍を探して目印にする</button></div>
   <p id="cut-markers-status" class="cut-markers-tip" aria-live="polite"></p>
  </fieldset>
  <div id="cut-markers-list" class="cut-markers-list"></div>
  <div class="button-row"><button type="button" id="cut-markers-clear" class="danger">目印をすべて消す</button></div>
 </form>`;
 document.body.append(d);
 $('cut-markers-sens').oninput=e=>$('cut-markers-sens-v').textContent=e.target.value;
 $('cut-markers-fit').onclick=()=>{
  if(api.state.recording)return;
  try{
   const r=fitStillsToMarkers(api.state.project.clips,markers());
   api.state.project.clips=r.clips;api.save();api.refreshAll();
   api.toast(r.matched?`静止画${r.matched}枚の切れ目を目印にそろえました`+(r.skipped?`（残り${r.skipped}枚は、始まりより後ろに目印がないのでそのまま）`:''):`そろえた静止画はありません。静止画の始まりより後ろに目印を打ってください`);
   d.close();
  }catch(e){api.toast(e.message);}
 };
 $('cut-markers-auto').onclick=async()=>{
  const status=$('cut-markers-status'),btn=$('cut-markers-auto');
  btn.disabled=true;status.textContent='曲を解析しています…（端末内で処理します）';
  try{
   const beats=thinBeats(await findBeats(Number($('cut-markers-sens').value)),Number($('cut-markers-every').value));
   if(!beats.length)throw Error('拍が見つかりませんでした。感度を上げて試してください');
   const kept=markers().filter(m=>m.kind!=='beat');
   setMarkers([...kept,...beats.map(t=>({time:t,kind:'beat',label:'拍'}))]);
   status.textContent=`拍の目印を${Math.min(beats.length,MAX_MARKERS)}個付けました（前の自動の目印は置き換え、手で打った目印は残しています）。`;
   renderList();
  }catch(e){status.textContent=e.message||String(e);}finally{btn.disabled=false;}
 };
 $('cut-markers-clear').onclick=async()=>{
  if(!markers().length)return;
  const ok=window.__subehaConfirm?await window.__subehaConfirm('目印をすべて消しますか？','素材や文字は変わりません。','すべて消す'):true;
  if(!ok){d.showModal?.();return;}
  setMarkers([]);renderList();
 };
 return d;
}

function renderList(){
 const list=$('cut-markers-list');if(!list)return;list.replaceChildren();
 $('cut-markers-total').textContent=markers().length+'個';
 if(!markers().length){const p=document.createElement('p');p.className='cut-markers-tip';p.textContent='まだ目印はありません。';list.append(p);return;}
 markers().forEach((m,i)=>{
  const row=document.createElement('div');row.className='cut-markers-row';
  const go=document.createElement('button');go.type='button';go.textContent=`${m.kind==='beat'?'♪':'◆'} ${formatClock(m.time)} (${m.time.toFixed(2)}s)`;go.onclick=()=>{api.seek(m.time);};
  const del=document.createElement('button');del.type='button';del.className='danger';del.textContent='×';del.setAttribute('aria-label',m.time.toFixed(2)+'秒の目印を消す');
  del.onclick=()=>{setMarkers(markers().filter((_,j)=>j!==i));renderList();};
  row.append(go,del);list.append(row);
 });
}

function openSheet(){const d=sheet();renderList();$('cut-markers-status').textContent='';d.showModal?d.showModal():d.setAttribute('open','');}

function mount(tries=0){
 if($('cut-mark-add'))return;
 const host=document.querySelector('.leap-midtools')||$('cut-actions');
 if(!host){if(tries<30)requestAnimationFrame(()=>mount(tries+1));return;}
 const add=document.createElement('button');add.type='button';add.id='cut-mark-add';add.className='cut-mark-add';add.textContent='◆';
 add.title='再生位置に目印を打つ（再生しながらタップ）';add.setAttribute('aria-label','再生位置に目印を打つ');
 add.addEventListener('pointerdown',e=>{e.preventDefault();addAtPlayhead();});   // pointerdown: on-beat timing, no click delay
 add.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();addAtPlayhead();}});
 const open=document.createElement('button');open.type='button';open.id='cut-mark-open';open.className='cut-mark-open';
 open.innerHTML='目印 <b id="cut-mark-count">0</b>';open.setAttribute('aria-label','目印の一覧と、静止画を目印に合わせる');open.onclick=openSheet;
 const anchor=$('cut-layer-stack-open');
 if(anchor&&anchor.parentElement===host)host.insertBefore(add,anchor);else host.append(add);
 host.insertBefore(open,add.nextSibling);
 updateBadge();window.addEventListener('subeha-cut-change',updateBadge);
 window.__subehaMarkers={add:addAtPlayhead,open:openSheet,findBeats};
}
api?.mountExtension('目印',()=>mount());

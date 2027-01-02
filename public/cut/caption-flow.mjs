/* SUBEHA CUT: clip caption workflow — internal SRT -> clip window -> proofread -> style -> burn-in.
   Everything runs on the device. No speech recognition, no upload. */
import {parseSubtitleFile,exportSRT,parseTimestamp} from './subtitles.mjs';
import {formatClock} from './timeline.mjs';

const api=window.__subehaCut;
const $=id=>document.getElementById(id);
export function hms(t){if(!Number.isFinite(t))return '最後';const h=Math.floor(t/3600),m=Math.floor(t%3600/60),sec=Math.floor(t%60);return (h?h+':'+String(m).padStart(2,'0'):String(m))+':'+String(sec).padStart(2,'0');}
const uid=()=>globalThis.crypto?.randomUUID?.()||'cue-'+Math.random().toString(36).slice(2);

// ---------- pure helpers (unit-tested) ----------
export function parseClock(value){
 const s=String(value??'').trim();if(!s)return 0;
 const t=parseTimestamp(s);
 return Number.isFinite(t)?t:NaN;
}
// Cut a stream-length cue list down to a clip: [from, to) in stream time becomes [0, to-from).
export function windowCues(cues,from=0,to=Infinity){
 const len=to-from;
 return (cues||[]).map(c=>({...c,start:c.start-from,end:c.end-from}))
  .filter(c=>c.end>.05&&c.start<len-.05)
  .map(c=>({...c,start:Math.max(0,+c.start.toFixed(3)),end:+Math.min(len,c.end).toFixed(3)}))
  .filter(c=>c.end-c.start>=.05)
  .sort((a,b)=>a.start-b.start);
}
// Remove speaker labels such as "[SPEAKER_01]", "【りゅう】", "話者1:", "SPEAKER_00:" at the start of a cue.
const SPEAKER=/^\s*(?:\[[^\]\n]{1,16}\]|【[^】\n]{1,16}】|(?:SPEAKER_?\d{1,2}|話者\s?\d{1,2}|Speaker\s?\d{1,2})\s*[:：])\s*/i;
export function stripSpeaker(text){let t=String(text||''),prev;do{prev=t;t=t.replace(SPEAKER,'');}while(t!==prev);return t.trim();}
export function replaceAll(cues,find,replacement){
 if(!find)return {cues,count:0};let count=0;
 const out=cues.map(c=>{const parts=c.text.split(find);if(parts.length>1){count+=parts.length-1;return {...c,text:parts.join(replacement)};}return c;});
 return {cues:out,count};
}
export function mergeWithNext(cues,index){
 if(index<0||index>=cues.length-1)return cues;
 const a=cues[index],b=cues[index+1];
 return [...cues.slice(0,index),{...a,end:Math.max(a.end,b.end),text:(a.text+' '+b.text).replace(/\s+/g,' ').trim()},...cues.slice(index+2)];
}
// Split at a character position; time is divided in proportion to the characters on each side.
export function splitCue(cues,index,at,idFactory=uid){
 const c=cues[index];if(!c)return cues;
 const chars=Array.from(c.text),pos=Math.max(1,Math.min(chars.length-1,at));
 if(chars.length<2)return cues;
 const left=chars.slice(0,pos).join('').trim(),right=chars.slice(pos).join('').trim();
 if(!left||!right)return cues;
 const mid=+(c.start+(c.end-c.start)*pos/chars.length).toFixed(3);
 return [...cues.slice(0,index),{...c,end:mid,text:left},{...c,id:idFactory(),start:mid,text:right},...cues.slice(index+1)];
}
export function shiftCues(cues,delta){
 return cues.map(c=>({...c,start:+Math.max(0,c.start+delta).toFixed(3),end:+Math.max(.05,c.end+delta).toFixed(3)})).filter(c=>c.end>c.start);
}
export const CAPTION_PRESETS=Object.freeze({
 clip:{label:'切り抜き白（黒フチ）',style:{color:'#ffffff',outlineColor:'#000000',outlineWidth:.2,background:false,shadow:true,size:46,y:.78,weight:900}},
 yellow:{label:'黄色テロップ',style:{color:'#ffe14d',outlineColor:'#000000',outlineWidth:.22,background:false,shadow:true,size:48,y:.78,weight:900}},
 band:{label:'黒帯に白',style:{color:'#ffffff',outlineWidth:0,background:true,boxOpacity:.72,shadow:false,size:42,y:.82,weight:800}},
 pink:{label:'ピンク（ブランド）',style:{color:'#ffffff',outlineColor:'#ff526d',outlineWidth:.22,background:false,shadow:true,size:46,y:.78,weight:900}}
});

// ---------- UI ----------
let filter='';
function cues(){return api.state.project.captions||[];}
function setCues(list,{seekTo}={}){
 api.state.project.captions=list.slice().sort((a,b)=>a.start-b.start);
 if(list.length)api.state.project.captionEnabled=api.state.project.captionEnabled!==false;
 api.save();api.draw();window.dispatchEvent(new Event('subeha-cut-change'));
 if(seekTo!==undefined)api.seek(seekTo);
 renderList();
}

function sheet(){
 let d=$('cut-capflow');if(d)return d;
 d=document.createElement('dialog');d.id='cut-capflow';d.className='cut-confirm cut-markers cut-capflow';
 d.innerHTML=`<form method="dialog">
 <header class="cut-markers-head"><strong>字幕（切り抜き用）</strong><button value="close" aria-label="閉じる">×</button></header>
 <nav class="cut-capflow-tabs" role="tablist"><button type="button" data-cf-tab="import" role="tab">① 読み込み</button><button type="button" data-cf-tab="proof" role="tab">② 校正</button><button type="button" data-cf-tab="style" role="tab">③ 見た目</button></nav>
 <section data-cf-pane="import">
  <p class="cut-markers-tip">配信全体の文字起こし（SRT・VTT・WhisperのJSON）から、切り抜いた区間の字幕だけを取り出します。端末の中だけで処理し、どこにも送りません。<b>相談のパートは切り抜き区間に入れないでください。</b></p>
  <label class="cut-cf-row">切り抜きの開始（配信の中の時刻）<input id="cut-cf-from" inputmode="decimal" placeholder="例 1:23:45 または 5025"></label>
  <label class="cut-cf-row">切り抜きの終了（空欄なら動画の長さ分）<input id="cut-cf-to" inputmode="decimal" placeholder="例 1:25:10"></label>
  <label class="cut-lyrics-opt"><input type="checkbox" id="cut-cf-speaker" checked> 話者名（[SPEAKER_01]、【名前】、話者1: など）を消す</label>
  <label class="cut-lyrics-opt"><input type="checkbox" id="cut-cf-replace-all" checked> 今ある字幕を置き換える（外すと追加）</label>
  <div class="button-row"><button type="button" id="cut-cf-file" class="primary-button">字幕ファイルを選ぶ</button></div>
  <input type="file" id="cut-cf-picker" accept=".srt,.vtt,.json,text/plain,application/json" hidden>
  <p id="cut-cf-import-status" class="cut-markers-tip" aria-live="polite"></p>
 </section>
 <section data-cf-pane="proof" hidden>
  <div class="cut-cf-tools">
   <input id="cut-cf-find" placeholder="まちがい（例：例能）"><input id="cut-cf-with" placeholder="正しい字（例：霊能）"><button type="button" id="cut-cf-replace">すべて置換</button>
  </div>
  <div class="cut-cf-tools"><span class="cut-cf-label">全体の時刻</span><button type="button" data-cf-shift="-0.5">−0.5s</button><button type="button" data-cf-shift="-0.1">−0.1s</button><button type="button" data-cf-shift="0.1">+0.1s</button><button type="button" data-cf-shift="0.5">+0.5s</button>
   <label class="cut-cf-filter"><input type="checkbox" id="cut-cf-long"> 長い行だけ</label></div>
  <p id="cut-cf-proof-status" class="cut-markers-tip" aria-live="polite"></p>
  <div id="cut-cf-list" class="cut-cf-list"></div>
  <div class="button-row"><button type="button" id="cut-cf-export">SRTを書き出す</button></div>
 </section>
 <section data-cf-pane="style" hidden>
  <div id="cut-cf-presets" class="cut-cf-presets"></div>
  <label class="cut-cf-row">文字サイズ <input type="range" id="cut-cf-size" min="24" max="80" step="1"><output id="cut-cf-size-v"></output></label>
  <label class="cut-cf-row">縦位置 <input type="range" id="cut-cf-y" min="0.3" max="0.95" step="0.01"><output id="cut-cf-y-v"></output></label>
  <label class="cut-lyrics-opt"><input type="checkbox" id="cut-cf-burn"> 字幕を映像に焼き込む（書き出しに入れる）</label>
  <p class="cut-markers-tip">見た目はプレビューでそのまま確認できます。書き出しはプレビューと同じ描画です。</p>
 </section>
 </form>`;
 document.body.append(d);
 d.querySelectorAll('[data-cf-tab]').forEach(b=>b.onclick=()=>showTab(b.dataset.cfTab));
 $('cut-cf-file').onclick=()=>$('cut-cf-picker').click();
 $('cut-cf-picker').onchange=async e=>{const f=e.target.files[0];e.target.value='';if(f)await importFile(f);};
 $('cut-cf-replace').onclick=()=>{
  const find=$('cut-cf-find').value;if(!find){status('proof','まちがいの字を入れてください');return;}
  const r=replaceAll(cues(),find,$('cut-cf-with').value);setCues(r.cues);status('proof',`${r.count}か所を置換しました`);
 };
 d.querySelectorAll('[data-cf-shift]').forEach(b=>b.onclick=()=>{setCues(shiftCues(cues(),Number(b.dataset.cfShift)));status('proof',`全体を${b.dataset.cfShift}秒ずらしました`);});
 $('cut-cf-long').onchange=e=>{filter=e.target.checked?'long':'';renderList();};
 $('cut-cf-export').onclick=()=>{if(!cues().length)return api.toast('字幕がありません');
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([exportSRT(cues())],{type:'text/plain;charset=utf-8'}));a.download='subeha-clip-captions.srt';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),4000);};
 const presets=$('cut-cf-presets');
 for(const [key,p] of Object.entries(CAPTION_PRESETS)){const b=document.createElement('button');b.type='button';b.dataset.cfPreset=key;b.textContent=p.label;
  b.onclick=()=>{api.state.project.captionStyle={...(api.state.project.captionStyle||{}),...p.style,preset:key};api.state.project.captionEnabled=true;api.save();api.draw();syncStyle();};presets.append(b);}
 for(const [id,key] of [['cut-cf-size','size'],['cut-cf-y','y']])$(id).oninput=e=>{api.state.project.captionStyle={...(api.state.project.captionStyle||{}),[key]:Number(e.target.value)};api.save();api.draw();syncStyle();};
 $('cut-cf-burn').onchange=e=>{api.state.project.captionEnabled=e.target.checked;api.save();api.draw();};
 return d;
}
function status(which,msg){const el=$(which==='proof'?'cut-cf-proof-status':'cut-cf-import-status');if(el)el.textContent=msg;}
function showTab(tab){
 const d=sheet();d.querySelectorAll('[data-cf-pane]').forEach(p=>p.hidden=p.dataset.cfPane!==tab);
 d.querySelectorAll('[data-cf-tab]').forEach(b=>b.setAttribute('aria-selected',String(b.dataset.cfTab===tab)));
 if(tab==='proof')renderList();if(tab==='style')syncStyle();
}
function syncStyle(){
 const st={size:42,y:.82,...(api.state.project.captionStyle||{})};
 $('cut-cf-size').value=st.size;$('cut-cf-size-v').textContent=st.size;$('cut-cf-y').value=st.y;$('cut-cf-y-v').textContent=Math.round(st.y*100)+'%';
 $('cut-cf-burn').checked=api.state.project.captionEnabled!==false;
 document.querySelectorAll('[data-cf-preset]').forEach(b=>b.classList.toggle('cut-cf-on',b.dataset.cfPreset===st.preset));
}
async function importFile(file){
 try{
  const from=parseClock($('cut-cf-from').value);
  const toRaw=$('cut-cf-to').value.trim();
  const clipLen=api.duration(api.state.project.clips)||0;
  const to=toRaw?parseClock(toRaw):(clipLen?from+clipLen:Infinity);
  if(!Number.isFinite(from)||from<0)throw Error('開始時刻を 1:23:45 か 秒数で入れてください');
  if(!(to>from))throw Error('終了は開始より後にしてください');
  let list=parseSubtitleFile(await file.text(),file.name);
  const total=list.length;
  list=windowCues(list,from,to);
  if($('cut-cf-speaker').checked)list=list.map(c=>({...c,text:stripSpeaker(c.text)})).filter(c=>c.text);
  if(!list.length)throw Error(`ファイルの${total}件のうち、${hms(from)}〜${hms(to)}に入る字幕がありませんでした。時刻を確かめてください`);
  const keep=$('cut-cf-replace-all').checked?[]:cues();
  api.state.project.captionEnabled=true;
  setCues([...keep,...list],{seekTo:0});
  status('import',`${total}件のうち、区間内の${list.length}件を読み込みました（${hms(from)}〜${hms(to)} → 0:00〜）。次は②校正へ。`);
  showTab('proof');
 }catch(e){status('import',e.message||String(e));}
}
function charsPerLine(){
 const st={size:42,...(api.state.project.captionStyle||{})};
 const W=api.canvas.width,size=st.size*W/720;return Math.max(4,Math.floor((W*.91-size*.5)/size));
}
function renderList(){
 const list=$('cut-cf-list');if(!list||list.closest('[hidden]'))return;
 const all=cues(),per=charsPerLine();list.replaceChildren();
 let shown=0;
 all.forEach((c,i)=>{
  const long=Array.from(c.text.replace(/\n/g,'')).length>per*2;
  if(filter==='long'&&!long)return;if(++shown>400)return;
  const row=document.createElement('div');row.className='cut-cf-item'+(long?' cut-cf-long':'');row.dataset.cueId=c.id;
  const time=document.createElement('button');time.type='button';time.className='cut-cf-time';time.textContent=`${formatClock(c.start)}–${formatClock(c.end)}`;time.title='ここから再生';
  time.onclick=()=>{api.seek(c.start+.01);if(!api.state.playing)$('play')?.click();};
  const ta=document.createElement('textarea');ta.value=c.text;ta.rows=Math.min(3,Math.max(1,Math.ceil(Array.from(c.text).length/per)));ta.setAttribute('aria-label',formatClock(c.start)+'の字幕');
  ta.onchange=()=>{const v=ta.value.trim().slice(0,500);if(!v)return;setCues(all.map(x=>x.id===c.id?{...x,text:v}:x));};
  const tools=document.createElement('div');tools.className='cut-cf-rowtools';
  const mk=(label,title,fn)=>{const b=document.createElement('button');b.type='button';b.textContent=label;b.title=title;b.setAttribute('aria-label',title);b.onclick=fn;tools.append(b);};
  mk('✂','カーソルの位置で2つに分ける',()=>{const at=Array.from(ta.value.slice(0,ta.selectionStart)).length;const cur=all.map(x=>x.id===c.id?{...x,text:ta.value.trim()}:x);setCues(splitCue(cur,i,at));});
  mk('⤓','次の字幕とつなげる',()=>setCues(mergeWithNext(all,i)));
  mk('−','開始を0.1秒早める',()=>setCues(all.map(x=>x.id===c.id?{...x,start:Math.max(0,+(x.start-.1).toFixed(3))}:x)));
  mk('+','終了を0.1秒のばす',()=>setCues(all.map(x=>x.id===c.id?{...x,end:+(x.end+.1).toFixed(3)}:x)));
  mk('×','この字幕を消す',()=>setCues(all.filter(x=>x.id!==c.id)));
  row.append(time,ta,tools);
  if(long){const w=document.createElement('small');w.className='cut-cf-warn';w.textContent=`長い：画面で3行以上になります（1行 約${per}字）。✂で分けると読みやすくなります`;row.append(w);}
  list.append(row);
 });
 const longCount=all.filter(c=>Array.from(c.text.replace(/\n/g,'')).length>per*2).length;
 if(!all.length){const p=document.createElement('p');p.className='cut-markers-tip';p.textContent='字幕はまだありません。①読み込みから始めてください。';list.append(p);}
 const head=$('cut-cf-proof-status');if(head&&!head.dataset.keep)head.textContent=`${all.length}件${longCount?`（長い行 ${longCount}件）`:''}`;
}
function highlightCurrent(){
 const list=$('cut-cf-list');if(!list||!$('cut-capflow')?.open)return;
 const t=api.state.current,cur=cues().find(c=>t>=c.start&&t<c.end);
 list.querySelectorAll('.cut-cf-item').forEach(r=>r.classList.toggle('cut-cf-now',r.dataset.cueId===cur?.id));
}
function open(tab){const d=sheet();showTab(tab||(cues().length?'proof':'import'));d.showModal?d.showModal():d.setAttribute('open','');}

function mount(tries=0){
 if($('cut-cf-open'))return;
 // Entry points: a button at the top of the captions drawer, and window.__subehaCaptionFlow.open().
 const drawer=$('pro-drawer');
 if(!drawer){if(tries<30)requestAnimationFrame(()=>mount(tries+1));return;}
 const obs=new MutationObserver(()=>{
  const title=$('pro-title')?.textContent||'';
  if(!/字幕/.test(title)||$('cut-cf-open'))return;
  const b=document.createElement('button');b.type='button';b.id='cut-cf-open';b.className='pro-primary cut-cf-entry';b.textContent='切り抜き字幕：読み込み→校正→見た目';b.onclick=()=>open();
  $('pro-content')?.prepend(b);
 });
 obs.observe(drawer,{childList:true,subtree:true});
 setInterval(()=>{if($('cut-capflow')?.open)highlightCurrent();},250);
 window.__subehaCaptionFlow={open};
}
api?.mountExtension('切り抜き字幕',()=>mount());

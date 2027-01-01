/* SUBEHA CUT: lyric timing — paste lines, play the song, tap to time each line as a text block. */
import {newID,formatClock} from './timeline.mjs';

const api=window.__subehaCut;
const $=id=>document.getElementById(id);
const MAX_LINES=200;
const STYLE_KEYS=['size','x','y','color','fontFamily','weight','outlineColor','outlineWidth','box','motion','width','letterSpacing','shadowBlur','shadowX','shadowY','preset'];

export function parseLyrics(text){
 return String(text||'').split(/\r\n|[\r\n\u2028\u2029\u0085]/).map(s=>s.trim()).filter(Boolean).slice(0,MAX_LINES);
}
// taps: [{line, start, end}] in project seconds -> text blocks. Zero/negative lengths get a minimum.
export function buildTextBlocks(taps,template={},{minimum=.2,idFactory=newID}={}){
 const style={size:62,x:.5,y:.8,color:'#ffffff'};
 for(const k of STYLE_KEYS)if(template[k]!==undefined)style[k]=template[k];
 return taps.filter(t=>t.line&&Number.isFinite(t.start)).map(t=>{
  const start=Math.max(0,t.start),end=Number.isFinite(t.end)?t.end:start+3;
  return {...structuredClone(style),id:idFactory(),text:t.line,start:+start.toFixed(3),duration:+Math.max(minimum,end-start).toFixed(3)};
 });
}

let session=null;

function sheet(){
 let d=$('cut-lyrics');if(d)return d;
 d=document.createElement('dialog');d.id='cut-lyrics';d.className='cut-confirm cut-markers';
 d.innerHTML=`<form method="dialog">
  <header class="cut-markers-head"><strong>歌詞タイミング</strong><button value="close" aria-label="閉じる">×</button></header>
  <p class="cut-markers-tip">歌詞を1行ずつ貼り付けて「タップで打ち始める」を押すと、今の再生位置から曲が流れます。歌い出しに合わせてタップすると、その行が表示され、次のタップで次の行に切り替わります。</p>
  <textarea id="cut-lyrics-text" rows="7" placeholder="1行目の歌詞&#10;2行目の歌詞&#10;…" style="display:block;width:100%;font:16px/1.6 inherit;color:#fff;background:#141418;border:1px solid #565663;border-radius:8px;padding:8px"></textarea>
  <p id="cut-lyrics-count" class="cut-markers-tip"></p>
  <label class="cut-lyrics-opt"><input type="radio" name="cut-lyrics-mode" value="chain" checked> 連続（タップで次の行へ。行と行の間は空けない）</label>
  <label class="cut-lyrics-opt"><input type="radio" name="cut-lyrics-mode" value="hold"> 押している間だけ表示（離すと消える）</label>
  <label class="cut-lyrics-opt"><input type="checkbox" id="cut-lyrics-style" checked> 選んでいる文字ブロックの見た目（色・大きさ・位置）を使う</label>
  <div class="button-row"><button type="button" id="cut-lyrics-start" class="primary-button">タップで打ち始める</button></div>
 </form>`;
 document.body.append(d);
 const count=()=>{$('cut-lyrics-count').textContent=parseLyrics($('cut-lyrics-text').value).length+'行';};
 // Keep line breaks from any source: some apps put lyrics on the clipboard as HTML <br>/<p> or with
 // Unicode line separators, which a plain paste can flatten.
 $('cut-lyrics-text').addEventListener('paste',e=>{
  const dt=e.clipboardData;if(!dt)return;
  let text=dt.getData('text/plain');
  const html=dt.getData('text/html');
  if(html&&parseLyrics(text).length<=1){const doc=new DOMParser().parseFromString(html.replace(/<br\s*\/?>/gi,'\n').replace(/<\/(p|div|li|h\d)>/gi,'\n'),'text/html');const fromHtml=doc.body.textContent||'';if(parseLyrics(fromHtml).length>parseLyrics(text).length)text=fromHtml;}
  if(!text)return;
  e.preventDefault();
  const ta=e.target,norm=text.replace(/\r\n|[\r\u2028\u2029\u0085]/g,'\n');
  ta.setRangeText(norm,ta.selectionStart,ta.selectionEnd,'end');ta.dispatchEvent(new Event('input'));
 });
 $('cut-lyrics-text').addEventListener('input',count);count();
 $('cut-lyrics-start').onclick=()=>{
  const lines=parseLyrics($('cut-lyrics-text').value);
  if(!lines.length){api.toast('歌詞を1行以上入れてください');return;}
  if(!api.state.project.clips.length){api.toast('先に素材と曲を入れてください');return;}
  const mode=d.querySelector('[name=cut-lyrics-mode]:checked').value;
  const sel=api.state.project.texts.find(t=>t.id===api.state.selectedText);
  const template=$('cut-lyrics-style').checked&&sel?sel:{};
  try{localStorage.setItem('subeha-cut-lyrics',$('cut-lyrics-text').value);}catch{}
  d.close();start(lines,mode,template);
 };
 return d;
}

function pad(){
 let p=$('cut-lyrics-pad');if(p)return p;
 p=document.createElement('section');p.id='cut-lyrics-pad';p.className='cut-lyrics-pad';p.hidden=true;
 p.innerHTML=`<div class="cut-lyrics-now"><small id="cut-lyrics-progress"></small><strong id="cut-lyrics-current">　</strong><span id="cut-lyrics-next"></span></div>
  <button type="button" id="cut-lyrics-tap" class="cut-lyrics-tap">タップ</button>
  <div class="button-row"><button type="button" id="cut-lyrics-undo">1つ戻す</button><button type="button" id="cut-lyrics-cancel" class="danger">やめる</button><button type="button" id="cut-lyrics-done" class="primary-button">完了</button></div>`;
 document.getElementById('app').append(p);
 const tap=$('cut-lyrics-tap');
 tap.addEventListener('pointerdown',e=>{e.preventDefault();try{tap.setPointerCapture(e.pointerId);}catch{}press();});
 tap.addEventListener('pointerup',e=>{e.preventDefault();release();});
 tap.addEventListener('pointercancel',()=>release());
 tap.addEventListener('keydown',e=>{if((e.key===' '||e.key==='Enter')&&!e.repeat){e.preventDefault();press();}});
 tap.addEventListener('keyup',e=>{if(e.key===' '||e.key==='Enter'){e.preventDefault();release();}});
 $('cut-lyrics-undo').onclick=undo;$('cut-lyrics-cancel').onclick=()=>stop(false);$('cut-lyrics-done').onclick=()=>stop(true);
 return p;
}

function now(){return api.state.current;}
function play(on){if(!!api.state.playing!==on)$('play')?.click();}

function start(lines,mode,template){
 session={lines,mode,template,taps:[],index:0,held:false};
 const p=pad();p.hidden=false;document.body.classList.add('cut-lyrics-active');
 render();play(true);
}
function press(){
 const s=session;if(!s)return;
 const t=now();
 if(s.mode==='chain'){
  const open=s.taps.at(-1);if(open&&open.end===undefined)open.end=t;
  if(s.index<s.lines.length){s.taps.push({line:s.lines[s.index],start:t});s.index++;}
  else if(open){stop(true);return;}
 }else{
  if(s.index>=s.lines.length)return;
  s.taps.push({line:s.lines[s.index],start:t});s.held=true;
 }
 render();
}
function release(){
 const s=session;if(!s||s.mode!=='hold'||!s.held)return;
 const open=s.taps.at(-1);if(open)open.end=Math.max(open.start+.2,now());
 s.held=false;s.index++;render();
 if(s.index>=s.lines.length)stop(true);
}
function undo(){
 const s=session;if(!s||!s.taps.length)return;
 const last=s.taps.pop();s.held=false;s.index=s.taps.length;
 if(s.mode==='chain'){const prev=s.taps.at(-1);if(prev)prev.end=undefined;}
 // Rewind a little before the undone line and keep playing, so it can be tapped again.
 play(false);api.seek(Math.max(0,last.start-2));render();play(true);
}
function render(){
 const s=session;if(!s)return;
 const open=s.taps.at(-1),showing=open&&(open.end===undefined||s.held)?open.line:'';
 $('cut-lyrics-current').textContent=showing||'　';
 const next=s.lines[s.index];
 $('cut-lyrics-next').textContent=next?'次：'+next:'（最後の行です。次のタップで終わり）';
 $('cut-lyrics-progress').textContent=`${s.taps.length}/${s.lines.length}行 · ${formatClock(now())}`;
 $('cut-lyrics-tap').textContent=s.mode==='hold'?'押している間だけ表示':(s.index<s.lines.length?'タップで次の行':'タップで最後の行を終わる');
}
function stop(commit){
 const s=session;if(!s)return;
 play(false);
 if(commit){
  const open=s.taps.at(-1);if(open&&open.end===undefined)open.end=Math.max(open.start+.2,now());
  const blocks=buildTextBlocks(s.taps,s.template);
  if(blocks.length){api.state.project.texts.push(...blocks);api.state.selectedText=blocks.at(-1).id;api.save();api.refreshAll();api.draw();}
  api.toast(blocks.length?`歌詞${blocks.length}行を文字ブロックにしました。タイムラインで微調整できます`:'歌詞は追加していません');
 }
 session=null;$('cut-lyrics-pad').hidden=true;document.body.classList.remove('cut-lyrics-active');
}
function openSheet(){
 const d=sheet();
 try{const saved=localStorage.getItem('subeha-cut-lyrics');if(saved&&!$('cut-lyrics-text').value){$('cut-lyrics-text').value=saved;$('cut-lyrics-text').dispatchEvent(new Event('input'));}}catch{}
 d.showModal?d.showModal():d.setAttribute('open','');
}

function mount(tries=0){
 if($('cut-lyrics-open'))return;
 const host=document.querySelector('#panel-text .button-row');
 if(!host){if(tries<30)requestAnimationFrame(()=>mount(tries+1));return;}
 const b=document.createElement('button');b.type='button';b.id='cut-lyrics-open';b.textContent='♪ 歌詞タイミングを打つ';b.onclick=openSheet;
 host.append(b);
 window.__subehaLyrics={open:openSheet,press,release,stop};
}
api?.mountExtension('歌詞タイミング',()=>mount());

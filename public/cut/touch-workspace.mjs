/* SUBEHA CUT v0.9: touch-first editing layer, independent of proprietary editor UI. */
import {spans,totalDuration} from './transitions.mjs';
import {layerSummary,moveOverlayOrder,stackTime,displayLayerEntries} from './layer-stack-core.mjs';
import {effectEntriesAtSpans} from './fx-timeline-core.mjs';
import {FX_LABELS} from './fx-lab-core.mjs';
import {createFilmstripCache} from './filmstrip-cache.mjs';
import {clamp,timelineScroll,timelineTime,rulerStep,clipTrim,moveClip,applyOverlayTransform,timedBounds,moveTimedItem,trimTimedItem} from './touch-edit.mjs';

const el=(tag,cls,text)=>{const x=document.createElement(tag);if(cls)x.className=cls;if(text!==undefined)x.textContent=text;return x;};
const clock=t=>`${String(Math.floor(Math.max(0,t)/60)).padStart(2,'0')}:${String(Math.floor(Math.max(0,t)%60)).padStart(2,'0')}`;
const number=(n)=>Number.isFinite(Number(n))?Number(n):0;
export const tickLabel=(t)=>Math.abs(t-Math.floor(t)-.5)<.001?'15f':clock(t);

export function mountTouchWorkspace({api,getZoom,setZoom,getLayer,getLayerProps,onSelectLayer,onSelectAudio,onSelectCaption,onOpenOverlay,getEditMode}){
 const {state,seek,save,draw,refreshAll}=api;
 const filmstrips=createFilmstripCache();
 const $=id=>document.getElementById(id);
 const host=document.querySelector('.timeline-shell');
 const controls=el('section','cut-touch-workspace');controls.id='cut-touch-workspace';
 controls.innerHTML=`
 <div class="cut-quick-actions"><span class="cut-selection" id="cut-selection">クリップを選択</span><div class="cut-actions" id="cut-actions"></div></div>
 <div class="cut-timeline-frame"><div class="cut-center-playhead" aria-hidden="true"><i></i></div>
   <div id="cut-timeline-scroll" class="cut-timeline-scroll" tabindex="0" aria-label="横スクロールで再生位置を動かすタイムライン">
    <div class="cut-timeline-content" id="cut-timeline-content">
     <div class="cut-time-ruler" id="cut-time-ruler"></div>
     <div class="cut-lane-title">動画・写真</div><div class="cut-lane cut-video-lane" id="cut-video-lane"></div>
     <div class="cut-lane-title">重ねた素材</div><div class="cut-lane cut-overlay-lane" id="cut-overlay-lane"></div>
     <div class="cut-lane-title">エフェクト</div><div class="cut-lane cut-effect-lane" id="cut-effect-lane"></div>
     <div class="cut-lane-title">音声</div><div class="cut-lane cut-audio-lane" id="cut-audio-lane"></div>
     <div class="cut-lane-title">文字・字幕</div><div class="cut-lane cut-caption-lane" id="cut-caption-lane"></div>
    </div>
   </div>
 </div>
 <div class="cut-workspace-foot"><span>左右に移動 · ピンチで拡大 · 長押しで削除</span><button id="cut-layer-stack-open" type="button" aria-label="すべての重ねた素材を確認">▤ レイヤー <b id="cut-layer-stack-count">0</b></button><div class="cut-scale-actions"><button type="button" id="cut-zoom-out" aria-label="タイムライン縮小">−</button><button type="button" id="cut-zoom-in" aria-label="タイムライン拡大">＋</button></div></div>`;
 host.querySelector('.section-label').after(controls);
 host.classList.add('cut-touch-enabled');
 const scroller=$('cut-timeline-scroll'),content=$('cut-timeline-content'),actions=$('cut-actions');
 const stage=$('preview-stage'),canvas=api.canvas;
 const box=el('div','cut-transform-frame');box.id='cut-transform-frame';box.hidden=true;
 box.innerHTML='<i class="cut-handle cut-handle-tl"></i><i class="cut-handle cut-handle-br"></i>';
 stage.append(box);
 const centerGuide=el('div','cut-center-guide');centerGuide.hidden=true;stage.append(centerGuide);
 const drawer=el('section','cut-layer-drawer');drawer.id='cut-layer-drawer';drawer.hidden=true;
 drawer.setAttribute('role','dialog');drawer.setAttribute('aria-label','レイヤー一覧');
 drawer.innerHTML='<header><div><strong>レイヤー</strong><small id="cut-layer-inventory-count"></small></div><button id="cut-layer-stack-close" type="button" aria-label="レイヤー一覧を閉じる">×</button></header><div id="cut-layer-inventory" class="cut-layer-inventory"></div><p class="cut-layer-hint">文字・字幕・素材の順に表示。↑↓で素材の重なり順を変更。音声は別枠。</p>';
 document.getElementById('app').append(drawer);
 const stackButton=$('cut-layer-stack-open');
 $('cut-layer-stack-close').onclick=()=>{drawer.hidden=true;stackButton.setAttribute('aria-expanded','false');};
 stackButton.setAttribute('aria-expanded','false');
 function toggleDrawer(force){
  const open=force===undefined?drawer.hidden:!!force;
  if(open){
   for(const id of ['cut-direct-sheet','leap-mini-sheet','leap-extras','cut-fx-lab']){
    const el=$(id);if(el)el.hidden=true;
   }
   document.body.classList.remove('pro-open');
   document.querySelector('.tools-shell')?.classList.remove('pro-visible');
  }
  drawer.hidden=!open;stackButton.setAttribute('aria-expanded',String(open));
  if(open)renderInventory();
 }
 window.addEventListener('keydown',e=>{if(e.key==='Escape'&&!drawer.hidden)toggleDrawer(false);});
 stackButton.onclick=()=>toggleDrawer();
 window.__subehaLayersOpen=()=>toggleDrawer(true);
 function renderInventory(){
  const found=layerSummary(state.project,state.assets,state.current),entries=displayLayerEntries(found.entries.filter(item=>item.kind!=='cg'));
  const summary={...found,entries,total:entries.length,active:entries.filter(item=>item.active).length},list=$('cut-layer-inventory');
  $('cut-layer-stack-count').textContent=String(summary.total);
  $('cut-layer-inventory-count').textContent=summary.total+'件 · 再生位置 '+summary.active+'件';
  list.replaceChildren();
  if(!summary.total){const empty=el('p','cut-layer-empty','重ねた素材はありません');list.append(empty);return;}
  const kindNames={layer:'素材',cg:'3D',text:'文字',caption:'字幕',audio:'音声'};
  let audioHeading=false;
  for(const item of summary.entries){
   if(item.kind==='audio'&&!audioHeading){list.append(el('p','cut-layer-hint','音声トラック'));audioHeading=true;}
   const row=el('div','cut-layer-entry'+(item.active?' is-active':'')+(item.visible?'':' is-hidden'));
   row.dataset.kind=item.kind;row.dataset.layerEntry=item.id;
   const focus=el('button','cut-layer-focus');focus.type='button';
   const icon=el('span','cut-layer-kind',kindNames[item.kind]||'層');
   const labels=el('span','cut-layer-labels');
   labels.append(el('strong','cut-layer-name',item.name));
   labels.append(el('small','cut-layer-time',stackTime(item.start)+' – '+stackTime(item.end)+(item.active?' · 再生中':'')));
   focus.append(icon,labels);focus.setAttribute('aria-label',item.name+'を選択');
   focus.onclick=()=>{
    const moment=item.active?state.current:Math.max(0,item.start+Math.min(.02,Math.max(0,item.end-item.start)/2));
    if(Math.abs(moment-state.current)>.01)seek(moment);
    if(item.kind==='layer'){
     if(!window.__subehaDirectSelect?.('layer',item.id)||!item.visible)onSelectLayer(item.id);
    }else if(item.kind==='text'){
     state.selectedText=item.id;
     if(!window.__subehaDirectSelect?.('text',item.id)){api.setPanel('text');}
    }else if(item.kind==='caption'){
     if(!window.__subehaDirectSelect?.('caption',item.id))onSelectCaption(item.id);
    }else if(item.kind==='audio')onSelectAudio(item.id);
    drawer.hidden=true;stackButton.setAttribute('aria-expanded','false');
    refreshAll();
   };
   row.append(focus);
   if(item.kind==='layer'){
    const toggle=el('button','cut-layer-visibility',item.visible?'●':'○');
    toggle.type='button';toggle.title=item.visible?'非表示にする':'表示する';
    toggle.setAttribute('aria-label',toggle.title);
    toggle.onclick=()=>{
     if(state.recording)return;
     const entry=state.project.overlays.find(o=>o.id===item.id);if(!entry)return;
     entry.visible=entry.visible===false;save();draw();render();renderInventory();
    };
    const front=el('button','cut-layer-reorder','↑');front.type='button';front.title='前面へ';
    const back=el('button','cut-layer-reorder','↓');back.type='button';back.title='背面へ';
    front.disabled=item.top;back.disabled=item.order===0;
    front.onclick=()=>changeLayerOrder(item.id,1);
    back.onclick=()=>changeLayerOrder(item.id,-1);
    row.append(toggle,front,back);
   }
   list.append(row);
  }
 }
 function changeLayerOrder(id,direction){
  if(state.recording)return;
  const before=state.project.overlays||[],after=moveOverlayOrder(before,id,direction);
  if(after.every((l,i)=>l.id===before[i]?.id))return;
  state.project.overlays=after;save();refreshAll();renderInventory();
 }

 let blockScroll=false,pinching=false,dragging=false,longTimer=null,rendering=false,renderFrame=0,dragData=null,gestureOrigin=null;
 let lastSelected='',lastSummary='',pendingHoldStart=null,suppressTapUntil=0,timedSelection=null,activePointer=null;
 const projectDuration=()=>totalDuration(state.project.clips);
 const timedRows=kind=>({audio:state.project.audioTracks,layer:state.project.overlays,text:state.project.texts,caption:state.project.captions})[kind]||[];
 const timedRow=(kind,id)=>timedRows(kind).find(x=>x.id===id);
 function selectTimed(kind,id){
  const row=timedRow(kind,id);if(!row)return;
  timedSelection={kind,id};
  const b=timedBounds(row,kind);
  if(state.current<b.start||state.current>=b.end)seek(Math.min(projectDuration(),b.start+Math.min(.01,b.duration/2)));
  if(kind==='layer'){if(!window.__subehaDirectSelect?.('layer',id)||row.visible===false)onSelectLayer(id);}
  else if(kind==='audio')onSelectAudio(id);
  else if(kind==='text'){state.selectedText=id;if(!window.__subehaDirectSelect?.('text',id))api.setPanel('text');}
  else if(kind==='caption'){if(!window.__subehaDirectSelect?.('caption',id))onSelectCaption(id);}
  render();
 }
 function setupTimedPill(pill,kind,id,rowIndex){
  pill.dataset.timedKind=kind;pill.dataset.timedId=id;
  pill.style.top=(rowIndex*29+2)+'px';
  if(timedSelection?.kind!==kind||timedSelection?.id!==id)return;
  pill.classList.add('cut-timed-selected');
  for(const edge of ['left','right']){
   const h=el('span','cut-timed-trim '+edge);h.dataset.timedTrim=edge;h.setAttribute('aria-label',edge==='left'?'開始を調整':'終了を調整');pill.append(h);
  }
 }
 function updateTimedPill(data){
  const b=timedBounds(data.row,data.kind);
  data.pill.style.left=(scroller.clientWidth/2+b.start*pps())+'px';data.pill.style.width=Math.max(7,b.duration*pps())+'px';
  $('cut-selection').textContent='開始 '+b.start.toFixed(2)+'秒 · 長さ '+b.duration.toFixed(2)+'秒';
  draw();
 }

 const pps=()=>getZoom();
 function setTimelineScale(value){
   const t=timelineTime(scroller.scrollLeft,pps(),projectDuration());
   setZoom(clamp(value,12,160));
   requestAnimationFrame(()=>{blockScroll=true;scroller.scrollLeft=timelineScroll(t,pps());blockScroll=false;});
 }
 $('cut-zoom-out').onclick=()=>setTimelineScale(pps()/1.45);
 $('cut-zoom-in').onclick=()=>setTimelineScale(pps()*1.45);
 const isEditable=target=>!!target?.closest('input,textarea,select,[contenteditable="true"]');
 const action=(label,handler,major=false)=>{const b=el('button',major?'cut-action-primary':'',label);b.type='button';b.onclick=handler;actions.append(b);};
 function selectClip(id,{jump=false}={}){
   if(!state.project.clips.some(c=>c.id===id))return;
   const span=spans(state.project.clips).find(row=>row.clip.id===id);
   timedSelection=null;state.selectedClip=id;
   api.setPanel('clips');
   // Selection and current preview must refer to the same clip when adding
   // effects or trimming. Preserve playhead position if already inside.
   if(span&&(jump||state.current<span.start||state.current>=span.end))seek(span.start);
   refreshAll();renderQuick();
 }
 function renderQuick(){
   const current=state.project.clips.find(c=>c.id===state.selectedClip);
   const msg=current?`${current.name.slice(0,24)} · ${((current.end-current.start)/(current.speed||1)).toFixed(1)}秒${current.muted?' · 消音':''}`:'素材を追加して編集開始';
   if(lastSummary===msg && lastSelected===state.selectedClip)return;
   lastSummary=msg;lastSelected=state.selectedClip;
   $('cut-selection').textContent=msg;actions.replaceChildren();
   if(!current){action('＋ 素材',()=>$('file-picker').click(),true);action('♫ 音声',()=>$('pro-audio-picker')?.click());return;}
   action('✂ 分割',()=>$('split-clip')?.click(),true);
   action('▧ 複製',()=>$('dup-clip')?.click());
   action('▧ 重ねる',onOpenOverlay);
   action(current.muted?'♫ 音を戻す':'♫ ミュート',()=>api.updateClip(c=>c.muted=!c.muted));
   action('🗑 削除',()=>$('delete-clip')?.click());
 }
 const addPill=(container,{left,width,cls,text,title,onclick})=>{
   const item=el('button','cut-timeline-pill '+cls,text);item.type='button';item.style.left=left+'px';item.style.width=Math.max(4,width)+'px';item.title=title||text;item.onclick=onclick;container.append(item);return item;
 };
 function render(){
   if(dragging || rendering)return;rendering=true;
   try{
     const width=scroller.clientWidth||window.innerWidth||360,pad=width/2;
     const d=projectDuration(),scale=pps();content.style.width=Math.max(width,Math.ceil(2*pad+d*scale))+'px';
     content.style.setProperty('--cut-pad',pad+'px');
     const ruler=$('cut-time-ruler');ruler.replaceChildren();
     const step=rulerStep(scale);for(let t=0;t<=d+.001;t+=step){const tick=el('span','cut-tick',tickLabel(t));tick.style.left=(pad+t*scale)+'px';ruler.append(tick);}
     const v=$('cut-video-lane');v.replaceChildren();
     for(const row of spans(state.project.clips)){
       const c=row.clip,a=state.assets.get(c.assetId);
       const x=pad+row.start*scale,w=row.length*scale;
       const card=addPill(v,{left:x,width:w,cls:'cut-video-card'+(state.selectedClip===c.id?' selected':''),text:'',title:c.name,onclick:()=>selectClip(c.id)});
       card.dataset.clipId=c.id;
       if(a?.thumb){card.style.backgroundImage=`linear-gradient(0deg,#090a12ba,#0001 80%), url(${JSON.stringify(a.thumb)})`;card.style.backgroundSize='cover';card.style.backgroundPosition='center';}
       if(a?.type==='video' && w>=35){
         const strip=el('div','cut-filmstrip');card.prepend(strip);
         filmstrips.request(a,c,w,frames=>{
           if(!card.isConnected)return;
           strip.replaceChildren();
           for(const source of frames){const tile=el('span','cut-filmstrip-tile');tile.style.backgroundImage='url('+JSON.stringify(source)+')';strip.append(tile);}
         });
       }
       const label=el('span','cut-video-label',c.name);card.append(label);
       const length=el('span','cut-video-time',row.length.toFixed(1)+'s');card.append(length);
       if(state.selectedClip===c.id){
         for(const edge of ['left','right']){
           const h=el('span','cut-trim-handle '+edge);h.role='slider';h.setAttribute('aria-label',edge==='left'?'クリップ開始位置':'クリップ終了位置');h.dataset.trimEdge=edge;
           card.append(h);
         }
       }
       if(row.index>0 && row.transition.duration>0){const mark=el('span','cut-transition-mark','⋈');mark.style.left=(x-10)+'px';v.append(mark);}
     }
     const overlay=$('cut-overlay-lane');overlay.replaceChildren();
     // Never overlap different assets in one visual row: every source has its own
     // height and retains its timeline timing. Frontmost source is on the first row.
     const overlayRows=(state.project.overlays||[]).slice().reverse().map(item=>({kind:'layer',item}));
     overlay.style.height=(overlayRows.length?overlayRows.length*29:0)+'px';
     for(const [rowIndex,record] of overlayRows.entries()){
      const l=record.item,x=pad+number(l.start)*scale,w=number(l.duration)*scale;
      const pill=addPill(overlay,{left:x,width:w,cls:'cut-overlay-pill'+(l.visible===false?' cut-layer-invisible':''),text:'▧ '+(state.assets.get(l.assetId)?.name||'レイヤー').slice(0,18),title:'この素材を選択',onclick:()=>selectTimed('layer',l.id)});
      pill.dataset.layerId=l.id;setupTimedPill(pill,'layer',l.id,rowIndex);
     }
     $('cut-layer-stack-count').textContent=String(layerSummary(state.project,state.assets,state.current).entries.filter(item=>item.kind!=='cg').length);
     // The purple effect strips belong to the same timeline, not a detached
     // settings dialog. Each overlapping effect remains individually selectable.
     const effectLane=$('cut-effect-lane');effectLane.replaceChildren();
     const fxEntries=effectEntriesAtSpans(spans(state.project.clips));
     effectLane.style.height=(fxEntries.length?fxEntries.length*27:0)+'px';
     for(const [rowIndex,fx] of fxEntries.entries()){
      const x=pad+fx.start*scale,w=(fx.end-fx.start)*scale,label=FX_LABELS[fx.type]||'エフェクト';
      const item=addPill(effectLane,{
       left:x,width:w,cls:'cut-effect-pill'+(fx.visible?'':' cut-layer-invisible'),
       text:'◈ '+label,title:label+'を編集',
       onclick:()=>{
        state.selectedClip=fx.clipId;
        seek(Math.min(fx.end-.01,Math.max(fx.start+.01,state.current)));
        window.__subehaFXFocus?.(fx.clipId,fx.id);
       }
      });
      item.style.top=(rowIndex*27+2)+'px';item.dataset.effectId=fx.id;item.dataset.effectClip=fx.clipId;
      if(w>=55){
       for(const edge of ['left','right']){
        const h=el('span','cut-fx-trim-handle '+edge);h.dataset.fxTrim=edge;
        h.setAttribute('role','slider');h.setAttribute('aria-label',edge==='left'?'効果の開始位置':'効果の終了位置');
        item.append(h);
       }
      }
     }
     if(!drawer.hidden)renderInventory();
     const audio=$('cut-audio-lane');audio.replaceChildren();
     const audioRows=state.project.audioTracks||[];audio.style.height=(audioRows.length*29)+'px';
     for(const [i,a] of audioRows.entries()){
       const pill=addPill(audio,{left:pad+number(a.start)*scale,width:number(a.duration)*scale,cls:'cut-audio-pill',text:'♫ '+(state.assets.get(a.assetId)?.name||'音声').slice(0,17),title:'音声を選択・移動',onclick:()=>selectTimed('audio',a.id)});
       pill.dataset.audioId=a.id;setupTimedPill(pill,'audio',a.id,i);
     }
     const sub=$('cut-caption-lane');sub.replaceChildren();
     const titles=[...(state.project.texts||[]).map(row=>({kind:'text',row})),...(state.project.captions||[]).map(row=>({kind:'caption',row}))];
     // Each title has its own lane; subtitles use packed non-overlapping lanes.
     const cueEnds=[];let titleCount=0;
     for(const {kind,row} of titles.sort((a,b)=>a.kind===b.kind?number(a.row.start)-number(b.row.start):a.kind==='text'?-1:1)){
       const b=timedBounds(row,kind);let index;
       if(kind==='text')index=titleCount++;
       else{let lane=cueEnds.findIndex(end=>end<=b.start);if(lane<0)lane=cueEnds.length;cueEnds[lane]=b.end;index=titleCount+lane;}
       const pill=addPill(sub,{left:pad+b.start*scale,width:Math.max(.08,b.duration)*scale,cls:kind==='text'?'cut-text-pill':'cut-caption-pill',text:(kind==='text'?'Ｔ ':'▤ ')+(row.text||'文字').slice(0,22),onclick:()=>selectTimed(kind,row.id)});
       pill.dataset[kind==='text'?'textId':'captionId']=row.id;setupTimedPill(pill,kind,row.id,index);
     }
     sub.style.height=((titleCount+cueEnds.length)*29)+'px';
     renderQuick();
   }finally{rendering=false;}
 }
 function tick(){
   if(state.playing&&!dragging&&!pinching&&document.visibilityState==='visible'){
     const target=timelineScroll(state.current,pps());
     if(Math.abs(scroller.scrollLeft-target)>.7){blockScroll=true;scroller.scrollLeft=target;blockScroll=false;}
   }
   renderTransformBox();
 }
 function updateFromScroll(){
   if(blockScroll||pinching||dragging||state.playing||state.recording)return;
   if(renderFrame)cancelAnimationFrame(renderFrame);
   renderFrame=requestAnimationFrame(()=>{
     renderFrame=0;const t=timelineTime(scroller.scrollLeft,pps(),projectDuration());
     if(Math.abs(t-state.current)>.018)seek(t);
   });
 }
 scroller.addEventListener('contextmenu',e=>{if(e.target.closest('[data-clip-id],[data-effect-id],[data-text-id],[data-caption-id],[data-layer-id],[data-audio-id]'))e.preventDefault();});
 scroller.addEventListener('scroll',updateFromScroll,{passive:true});
 scroller.addEventListener('click',e=>{
   if(!e.target.closest('.cut-time-ruler')||dragging||pinching)return;
   const rect=content.getBoundingClientRect(),pad=scroller.clientWidth/2;
   const t=clamp((e.clientX-rect.left-pad)/pps(),0,projectDuration());
   seek(t);blockScroll=true;scroller.scrollLeft=timelineScroll(t,pps());blockScroll=false;
 });
 scroller.addEventListener('click',e=>{if(performance.now()<suppressTapUntil){e.preventDefault();e.stopImmediatePropagation();}},true);
 scroller.addEventListener('pointerdown',e=>{
   if(state.recording||pinching||activePointer!==null)return;
   activePointer=e.pointerId;
   const timed=e.target.closest('[data-timed-id]');
   if(timed){
     const kind=timed.dataset.timedKind,id=timed.dataset.timedId,row=timedRow(kind,id);if(!row){activePointer=null;return;}
     const edge=e.target.closest('[data-timed-trim]')?.dataset.timedTrim;
     const asset=state.assets.get(row.assetId);
     const sourceDuration=kind==='audio'||(kind==='layer'&&asset?.type==='video')?asset?.duration:Infinity;
     dragData={mode:edge?'trim-timed':'move-timed',kind,id,row,pill:timed,edge,startX:e.clientX,startY:e.clientY,snapshot:{...row},sourceDuration,active:!!edge};
     if(edge){e.preventDefault();e.stopPropagation();dragging=true;scroller.setPointerCapture(e.pointerId);timed.classList.add('cut-dragging');}
     return;
   }
   const fxHandle=e.target.closest('[data-fx-trim]'),fxPill=e.target.closest('[data-effect-id]');
   if(fxHandle&&fxPill){
    const row=spans(state.project.clips).find(x=>x.clip.id===fxPill.dataset.effectClip);
    const fx=row?.clip?.fxStack?.find(x=>x.id===fxPill.dataset.effectId);if(!fx){activePointer=null;return;}
    e.preventDefault();e.stopPropagation();dragging=true;
    const start=Math.max(0,Number(fx.start)||0);
    const end=Number.isFinite(Number(fx.end))&&Number(fx.end)>start?Number(fx.end):row.length;
    dragData={mode:'trim-fx',fx,pill:fxPill,spanStart:row.start,edge:fxHandle.dataset.fxTrim,original:{start,end},originalEnd:fx.end,duration:row.length,startX:e.clientX};
    scroller.setPointerCapture(e.pointerId);fxPill.classList.add('cut-dragging');return;
   }
   const card=e.target.closest('[data-clip-id]');
   const handle=e.target.closest('[data-trim-edge]');
   if(handle&&card){
     const clip=state.project.clips.find(c=>c.id===card.dataset.clipId);if(!clip){activePointer=null;return;}
     e.preventDefault();e.stopPropagation();dragging=true;
     const snapshot={...clip},edge=handle.dataset.trimEdge,pointer=e.pointerId,startX=e.clientX,asset=state.assets.get(clip.assetId);
     scroller.setPointerCapture(pointer);dragData={mode:'trim',clip,snapshot,edge,startX,assetSeconds:asset?.type==='image'?180:asset?.duration||Infinity};
     card.classList.add('cut-dragging');
     return;
   }
   if(card){
     const id=card.dataset.clipId,startX=e.clientX,startY=e.clientY;pendingHoldStart={x:startX,y:startY};
     longTimer=setTimeout(()=>{longTimer=null;dragging=true;dragData={mode:'reorder',id,startX,startY,currentIndex:state.project.clips.findIndex(c=>c.id===id)};
       scroller.setPointerCapture(e.pointerId);card.classList.add('cut-dragging');
       window.__subehaTrash?.begin('clip',id,{clientX:startX,clientY:startY});
       navigator.vibrate?.(16);
     },420);
   }else if(e.target.closest('[data-audio-id],[data-layer-id]')){
     const pill=e.target.closest('[data-audio-id],[data-layer-id]');scroller.setPointerCapture(e.pointerId);dragData={mode:pill.dataset.audioId?'move-audio':'move-layer',id:pill.dataset.audioId||pill.dataset.layerId,startX:e.clientX,startY:e.clientY,original:null,active:false};
   }else {
     const pill=e.target.closest('[data-text-id],[data-caption-id],[data-cg-id]');
     if(pill){const kind=pill.dataset.textId?'text':pill.dataset.captionId?'caption':'cg';const id=pill.dataset.textId||pill.dataset.captionId||pill.dataset.cgId;const startX=e.clientX,startY=e.clientY;pendingHoldStart={x:startX,y:startY};
       longTimer=setTimeout(()=>{longTimer=null;dragging=true;dragData={mode:'discard',kind,id};scroller.setPointerCapture(e.pointerId);window.__subehaTrash?.begin(kind,id,{clientX:startX,clientY:startY});navigator.vibrate?.(16);},420);
     }
   }
 },true);
 scroller.addEventListener('pointermove',e=>{
   if(e.pointerId!==activePointer||pinching)return;
   if(longTimer && dragData?.mode!=='reorder'){
     // Allow normal scroll gestures to cancel the long-press.
     // On pointer moves the queued click will still work.
   }
   if(longTimer){
     const p=e.target.closest('[data-clip-id],[data-text-id],[data-caption-id],[data-cg-id]');
     // A scroll move cancels reordering before the 420ms threshold.
     if(!p || !pendingHoldStart || Math.hypot(e.clientX-pendingHoldStart.x,e.clientY-pendingHoldStart.y)>10){clearTimeout(longTimer);longTimer=null;pendingHoldStart=null;}
   }
   if(!dragData)return;
   if(dragData.mode==='trim-timed'||dragData.mode==='move-timed'){
     const data=dragData,dx=e.clientX-data.startX,dy=e.clientY-data.startY;
     if(!data.active){
      if(Math.abs(dx)<7||Math.abs(dy)>Math.abs(dx))return;
      data.active=true;dragging=true;scroller.setPointerCapture(e.pointerId);
      data.pill.classList.add('cut-dragging');window.__subehaTrash?.begin(data.kind,data.id,e);
     }
     e.preventDefault();
     const delta=dx/pps();
     Object.assign(data.row,data.mode==='trim-timed'?trimTimedItem(data.snapshot,data.kind,data.edge,delta,projectDuration(),data.sourceDuration):moveTimedItem(data.snapshot,data.kind,delta,projectDuration()));
     if(data.mode==='move-timed')window.__subehaTrash?.move(e);
     updateTimedPill(data);
   }else if(dragData.mode==='trim-fx'){
     e.preventDefault();
     const d=(e.clientX-dragData.startX)/pps();
     const {fx,edge,original,duration}=dragData;
     if(edge==='left')fx.start=clamp(original.start+d,0,Math.max(0,original.end-.08));
     else fx.end=clamp(original.end+d,Math.min(duration,original.start+.08),duration);
     const left=scroller.clientWidth/2+(dragData.spanStart+Math.max(0,Number(fx.start)||0))*pps();
     const end=Number.isFinite(Number(fx.end))&&Number(fx.end)>(Number(fx.start)||0)?Number(fx.end):dragData.duration;
     dragData.pill.style.left=left+'px';dragData.pill.style.width=Math.max(6,(end-(Number(fx.start)||0))*pps())+'px';
     $('cut-selection').textContent='エフェクト '+(edge==='left'?'開始 '+fx.start.toFixed(2):'終了 '+fx.end.toFixed(2))+'秒';
   }else if(dragData.mode==='trim'){
     e.preventDefault();
     const next=clipTrim(dragData.snapshot,dragData.edge,e.clientX-dragData.startX,pps(),dragData.assetSeconds);
     dragData.clip.start=next.start;dragData.clip.end=next.end;
     const seconds=(next.end-next.start)/(next.speed||1);
     $('cut-selection').textContent=`${next.name.slice(0,20)} · ${seconds.toFixed(2)}秒`;
   }else if(dragData.mode==='reorder'){
     e.preventDefault();window.__subehaTrash?.move(e);
     const cards=[...$('cut-video-lane').querySelectorAll('[data-clip-id]')];
     const nearest=cards.reduce((best,item,index)=>{
       const rect=item.getBoundingClientRect(),distance=Math.abs(e.clientX-(rect.left+rect.width/2));
       return distance<best.distance?{distance,index}:best;
     },{distance:Infinity,index:dragData.currentIndex});
     dragData.currentIndex=nearest.index;
     for(const [i,item] of cards.entries())item.classList.toggle('cut-drop-target',i===nearest.index);
   }else if(dragData.mode==='discard'){
     e.preventDefault();window.__subehaTrash?.move(e);
   }else if(dragData.mode==='move-audio'||dragData.mode==='move-layer'){
     const arr=dragData.mode==='move-audio'?state.project.audioTracks:state.project.overlays;
     const row=(arr||[]).find(x=>x.id===dragData.id);if(!row)return;
     if(Math.hypot(e.clientX-dragData.startX,e.clientY-dragData.startY)<6&&!dragData.active)return;
     if(!dragData.active){dragData.original=row.start;dragData.active=true;window.__subehaTrash?.begin(dragData.mode==='move-audio'?'audio':'layer',dragData.id,e);}
     window.__subehaTrash?.move(e);
     e.preventDefault();dragging=true;
     row.start=clamp(dragData.original+(e.clientX-dragData.startX)/pps(),0,projectDuration());
     $('cut-selection').textContent=`開始 ${row.start.toFixed(2)}s`;
   }
 });
 function finishDrag(e){
   if(e.pointerId!==activePointer)return;
   activePointer=null;
   if(longTimer){clearTimeout(longTimer);longTimer=null;}pendingHoldStart=null;
   if(!dragData)return;
   const data=dragData;dragData=null;
   const wasDragging=dragging;dragging=false;
   const removed=e.type==='pointerup'&&!['trim','trim-fx','trim-timed'].includes(data.mode)&&data.active!==false?window.__subehaTrash?.finish(e):false;
   window.__subehaTrash?.cancel();
   if(removed){suppressTapUntil=performance.now()+420;lastSelected='';lastSummary='';render();return;}
   if(data.mode==='trim-timed'||data.mode==='move-timed'){
     if(e.type!=='pointerup'){
      for(const key of ['start','end','duration','offset']){if(key in data.snapshot)data.row[key]=data.snapshot[key];else delete data.row[key];}
      draw();render();return;
     }
     if(data.active){
      if(data.kind==='caption')state.project.captions.sort((a,b)=>a.start-b.start);
      timedSelection={kind:data.kind,id:data.id};save();refreshAll();suppressTapUntil=performance.now()+300;
     }else if(Math.hypot(e.clientX-data.startX,e.clientY-data.startY)<7){selectTimed(data.kind,data.id);suppressTapUntil=performance.now()+300;}
   }else if(data.mode==='trim-fx'){
     if(e.type!=='pointerup'){data.fx.start=data.original.start;data.fx.end=data.originalEnd;render();return;}
     const after=data.edge==='left'?data.fx.start:data.fx.end;
     const before=data.edge==='left'?data.original.start:data.original.end;
     if(Math.abs(after-before)>.001){save();refreshAll();suppressTapUntil=performance.now()+300;}
   }else if(data.mode==='trim'){
     if(e.type!=='pointerup'){Object.assign(data.clip,data.snapshot);draw();render();return;}
     if(Math.abs(data.snapshot.start-data.clip.start)+Math.abs(data.snapshot.end-data.clip.end)>.001){save();refreshAll();const row=spans(state.project.clips).find(r=>r.clip.id===data.clip.id);seek((row?.start||0)+(data.edge==='right'?row?.length||0:0));}
   }else if(data.mode==='reorder'){
     if(e.type!=='pointerup'){render();return;}
     const next=moveClip(state.project.clips,data.id,data.currentIndex);
     if(next.some((c,i)=>c.id!==state.project.clips[i]?.id)){state.project.clips=next;save();refreshAll();api.toast('クリップを並べ替えました（変更箇所の転換は解除）');}
   }else if(wasDragging && (data.mode==='move-layer'||data.mode==='move-audio')){save();refreshAll();}
   render();
 }
 scroller.addEventListener('pointerup',finishDrag);
 scroller.addEventListener('pointercancel',finishDrag);
 scroller.addEventListener('lostpointercapture',e=>{if(e.target===scroller)finishDrag(e);});
 scroller.addEventListener('pointerleave',e=>{if(!dragging&&activePointer===e.pointerId)finishDrag({pointerId:e.pointerId,type:'pointercancel'});});
 document.addEventListener('visibilitychange',()=>{if(document.hidden&&activePointer!==null)finishDrag({pointerId:activePointer,type:'pointercancel'});});
 let previousTouchDistance=0,previousZoom=0;
 scroller.addEventListener('touchstart',e=>{
   if(e.touches.length===2){if(activePointer!==null)finishDrag({pointerId:activePointer,type:'pointercancel'});pinching=true;previousTouchDistance=Math.hypot(e.touches[0].clientX-e.touches[1].clientX,e.touches[0].clientY-e.touches[1].clientY);previousZoom=pps();}
 },{passive:true});
 scroller.addEventListener('touchmove',e=>{
   if(dragging&&dragData?.mode!=='trim'){e.preventDefault();return;}
   if(!pinching||e.touches.length!==2)return;
   e.preventDefault();
   const gap=Math.hypot(e.touches[0].clientX-e.touches[1].clientX,e.touches[0].clientY-e.touches[1].clientY);
   if(previousTouchDistance>4){setTimelineScale(previousZoom*gap/previousTouchDistance);}
 },{passive:false});
 for(const type of ['touchend','touchcancel'])scroller.addEventListener(type,e=>{if(e.touches.length<2)pinching=false;},{passive:true});
 function selectedText(){return state.project.texts.find(t=>t.id===state.selectedText);}
 function activeTransform(){
   if(getEditMode?.())return null;
   if(!window.__subehaDirectTextActive && document.body.classList.contains('pro-open') && /^レイヤー/.test($('pro-title')?.textContent||'')){
     const l=getLayer();if(l)return {kind:'layer',target:l};
   }
   if(document.querySelector('.tools-shell')?.classList.contains('pro-visible')&&state.panel==='text'){
     const t=selectedText();if(t&&!window.__subehaDirectTextActive)return {kind:'text',target:t};
   }
   return null;
 }
 function transformedProps(obj){return obj.kind==='layer'?getLayerProps(obj.target,state.current-obj.target.start):{x:obj.target.x,y:obj.target.y,scale:obj.target.size/80,rotation:0};}
 function renderTransformBox(){
   const obj=activeTransform();
   if(!obj||!state.project.clips.length){box.hidden=true;centerGuide.hidden=true;return;}
   const props=transformedProps(obj),rectangle=canvas.getBoundingClientRect(),parent=stage.getBoundingClientRect();
   const asset=state.assets.get(obj.target.assetId);
   const aspect=obj.kind==='layer'?(asset?.height||1)/(asset?.width||1):.3;
   const w=obj.kind==='layer'?rectangle.width*clamp(props.scale,.08,3.5):Math.max(70,Math.min(rectangle.width,160*(obj.target.size||60)/60));
   const h=obj.kind==='layer'?w*aspect:Math.max(28,obj.target.size||60);
   box.style.left=(rectangle.left-parent.left+rectangle.width*props.x)+'px';
   box.style.top=(rectangle.top-parent.top+rectangle.height*props.y)+'px';
   box.style.width=w+'px';box.style.height=h+'px';box.style.transform=`translate(-50%,-50%) rotate(${props.rotation||0}deg)`;
   box.hidden=false;
 }
 const fingers=new Map();let transform=null;
 function pointerPos(e){const rect=canvas.getBoundingClientRect();return {x:(e.clientX-rect.left)/rect.width,y:(e.clientY-rect.top)/rect.height};}
 const pointDistance=(a,b)=>Math.hypot(a.clientX-b.clientX,a.clientY-b.clientY);
 const pointAngle=(a,b)=>Math.atan2(b.clientY-a.clientY,b.clientX-a.clientX)*180/Math.PI;
 canvas.addEventListener('pointerdown',e=>{
   if(window.__subehaCGTouchActive)return;
   const obj=activeTransform();if(!obj)return;
   const point=pointerPos(e),props=transformedProps(obj);
   const allowed=fingers.size>0 || (Math.abs(point.x-props.x)<Math.max(.09,(props.scale||.4)*.65)&&Math.abs(point.y-props.y)<Math.max(.07,(props.scale||.4)*.65));
   if(!allowed)return;
   e.preventDefault();e.stopImmediatePropagation();
   canvas.setPointerCapture(e.pointerId);fingers.set(e.pointerId,e);
   if(fingers.size===1){transform={obj,origin:props,initial:point,mode:'move',changed:false};}
   else if(fingers.size===2){const [a,b]=[...fingers.values()];transform={obj,origin:transformedProps(obj),mode:'pinch',distance:pointDistance(a,b)||1,angle:pointAngle(a,b),changed:false};}
 },true);
 canvas.addEventListener('pointermove',e=>{
   if(!fingers.has(e.pointerId)||!transform)return;
   e.preventDefault();e.stopImmediatePropagation();fingers.set(e.pointerId,e);
   const data=transform;let patch;
   if(fingers.size===2){const [a,b]=[...fingers.values()];patch={scale:clamp((data.origin.scale||.5)*pointDistance(a,b)/data.distance,.08,3.5),rotation:(data.origin.rotation||0)+pointAngle(a,b)-data.angle};}
   else if(fingers.size===1 && data.mode==='move'){
     const current=pointerPos(e);const x=clamp(data.origin.x+current.x-data.initial.x,-.6,1.6),y=clamp(data.origin.y+current.y-data.initial.y,-.6,1.6);
     patch={x:Math.abs(x-.5)<.02?.5:x,y:Math.abs(y-.5)<.02?.5:y};
     centerGuide.hidden=!(patch.x===.5||patch.y===.5);
     centerGuide.classList.toggle('vertical',patch.x===.5);centerGuide.classList.toggle('horizontal',patch.y===.5);
   }else return;
   data.changed=true;
   if(data.obj.kind==='layer'){
     const next=applyOverlayTransform(data.obj.target,state.current,patch);
     Object.assign(data.obj.target,next);
     for(const [key,value] of Object.entries(patch)){const slider=$('pro-'+key),label=$('pro-'+key+'-value');if(slider)slider.value=value;if(label)label.textContent=Number(value).toFixed(key==='rotation'?0:2);}
   }else{
     if(patch.x!==undefined)data.obj.target.x=patch.x;
     if(patch.y!==undefined)data.obj.target.y=patch.y;
     if(patch.scale!==undefined)data.obj.target.size=clamp(patch.scale*80,16,120);
   }
   draw();renderTransformBox();
 },true);
 function releasePointer(e){if(!fingers.has(e.pointerId))return;
   e.preventDefault();e.stopImmediatePropagation();fingers.delete(e.pointerId);
   if(transform?.changed){save();render();}
   if(fingers.size===1){const remaining=[...fingers.values()][0],obj=activeTransform();if(obj)transform={obj,mode:'move',origin:transformedProps(obj),initial:pointerPos(remaining),changed:false};}
   else if(!fingers.size){transform=null;centerGuide.hidden=true;}
 }
 canvas.addEventListener('pointerup',releasePointer,true);canvas.addEventListener('pointercancel',releasePointer,true);
 window.addEventListener('keydown',e=>{
   if(e.defaultPrevented||isEditable(e.target)||e.altKey||e.metaKey)return;
   if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'){e.preventDefault();if(e.shiftKey)api.redo();else api.undo();return;}
   if(e.key===' '){e.preventDefault();$('play').click();}
   if(e.key==='ArrowRight'||e.key==='ArrowLeft'){e.preventDefault();seek(clamp(state.current+(e.key==='ArrowRight'?1:-1)*(e.shiftKey?.5:1/30),0,projectDuration()));}
   if((e.key==='Backspace'||e.key==='Delete')&&state.selectedClip){e.preventDefault();$('delete-clip')?.click();}
 });
 // Android Chrome may restore previous scroll position; explicitly center playhead on load.
 render();requestAnimationFrame(()=>{blockScroll=true;scroller.scrollLeft=timelineScroll(state.current,pps());blockScroll=false;});
 return {render,tick,zoom:setTimelineScale,refreshSelection:()=>{lastSelected='';renderQuick();}};
}

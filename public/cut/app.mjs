import {projectAssetIds,missingProjectAssets} from './project-archive.mjs';
import {drawAnimatedTitle} from './text-motion-render.mjs';
import {RATIOS,clipLength,duration,locate,splitAt,clampTime,formatClock,safeName,newID} from './timeline.mjs';
import {advanceTimeline} from './export-timing.mjs';
import {spans,transitionProgress} from './transitions.mjs';
import {drawIncomingTransition,outgoingTransitionAlpha} from './transition-visuals.mjs';
import {applyEffect} from './effects.mjs';
import {clipTransform} from './keyframes.mjs';
import {rampPlaybackRate} from './speed-ramp.mjs';
import {normalizeExportSettings,supportedRecorderTypes,exportSize} from './export-settings.mjs';
import {attachMixerTracks,stopExportTracks,activeExport,stopSessionRecorder,exportFrameGap,createExportRecorder} from './export-session.mjs';
import {styleForText} from './text-styles.mjs';
import {buildGradeFilter,fxAmountAt} from './fx-lab-core.mjs';
import {composedFilterStack} from './filter-stack.mjs';
import {inspectEncodedBlob,exportNotice,countVideoFrames} from './export-integrity.mjs';

const $ = (id) => document.getElementById(id);
const canvas=$('preview'),ctx=canvas.getContext('2d',{alpha:false});
const media=$('media-player'),bgm=$('bgm-player');
const transMedia=document.createElement('video');transMedia.playsInline=true;transMedia.preload='auto';transMedia.hidden=true;document.body.append(transMedia);
let outgoingClip=null,mainVolume=null,outgoingVolume=null;
const picker=$('file-picker'),musicPicker=$('music-picker');
const filters={none:{label:'ORIGINAL',style:'none'},mono:{label:'MONO',style:'grayscale(1) contrast(1.12)'},cinema:{label:'CINEMA',style:'contrast(1.15) saturate(.88) sepia(.15)'},vintage:{label:'VINTAGE',style:'sepia(.68) saturate(.7) contrast(1.06)'},dream:{label:'DREAM',style:'blur(1.2px) saturate(1.65) contrast(1.10)'},cold:{label:'COLD',style:'hue-rotate(160deg) saturate(.7) contrast(1.12)'},punch:{label:'PUNCH',style:'contrast(1.32) saturate(1.5)'},glitch:{label:'GLITCH',style:'contrast(1.2) saturate(1.6)'}};
const state={project:{name:'UNTITLED 01',ratio:'9:16',fit:'cover',backgroundColor:'#07080b',blurBackground:false,clips:[],texts:[],music:null,audioTracks:[],cgScenes:[],stockCredits:[],analysisMarkers:[],editBranches:[],exportSettings:{preset:'standard'}},assets:new Map(),selectedClip:null,selectedText:null,activeClip:null,current:0,playing:false,recording:false,panel:'clips',lastFrame:0,switching:false,pendingSave:null,recorder:null,wakeLock:null};
let db=null, audioCtx=null, mixer=null, videoNode=null, musicNode=null, toastTimer=null, drawPending=false, renderToken=0, raf=0;
const renderHooks=[];
const sourceFrameHooks=[];
const history={undo:[],redo:[],current:null};
let bootstrapped=false, saveRevision=0, exportSession=null, pendingSnapshot=null;
const unsavedAssets=new Set();

function toast(message){const box=$('snackbar');box.textContent=message;box.classList.add('visible');clearTimeout(toastTimer);toastTimer=setTimeout(()=>box.classList.remove('visible'),3200);}
function fail(error){console.error(error);toast(error?.message||String(error));}
function openDB(){return new Promise((resolve,reject)=>{if(!('indexedDB'in window))return reject(new Error('IndexedDB非対応'));const req=indexedDB.open('subeha-cut-assets',1);req.onupgradeneeded=()=>{const d=req.result;if(!d.objectStoreNames.contains('files'))d.createObjectStore('files');if(!d.objectStoreNames.contains('projects'))d.createObjectStore('projects');};req.onsuccess=()=>resolve(req.result);req.onerror=()=>reject(req.error);});}
function idbPut(store,key,value){if(!db)return Promise.reject(new Error('端末の保存領域が利用できません'));return new Promise((resolve,reject)=>{const tx=db.transaction(store,'readwrite');tx.objectStore(store).put(value,key);tx.oncomplete=()=>resolve();tx.onerror=tx.onabort=()=>reject(tx.error||new Error('保存処理が中断されました'));});}
function idbGet(store,key){if(!db)return Promise.resolve(null);return new Promise((resolve,reject)=>{const tx=db.transaction(store,'readonly');const req=tx.objectStore(store).get(key);req.onsuccess=()=>resolve(req.result||null);req.onerror=()=>reject(req.error);});}
function idbDelete(store,key){if(!db)return Promise.resolve();return new Promise((resolve,reject)=>{const tx=db.transaction(store,'readwrite');tx.objectStore(store).delete(key);tx.oncomplete=()=>resolve();tx.onerror=()=>reject(tx.error);});}
function saveIndicator(message,level='ok'){const el=$('save-indicator');if(el){el.textContent=message;el.dataset.state=level;}}
function save(){
 // The initial layout setup must never overwrite a project before IndexedDB restoration finishes.
 if(!bootstrapped)return;
 const snap=JSON.stringify(state.project);
 if(history.current!==null && snap!==history.current){history.undo.push(history.current);if(history.undo.length>60)history.undo.shift();history.redo=[];}
 history.current=snap;
 window.dispatchEvent(new Event('subeha-cut-change'));
 clearTimeout(state.pendingSave);
 pendingSnapshot={snap,revision:++saveRevision};
 saveIndicator('保存中…','pending');
 state.pendingSave=setTimeout(flushProjectSave,350);
}
async function flushProjectSave(){
 clearTimeout(state.pendingSave);state.pendingSave=null;
 const job=pendingSnapshot;if(!job)return;
 pendingSnapshot=null;
 try{
  await idbPut('projects','current',JSON.parse(job.snap));
  if(job.revision===saveRevision){const missing=missingProjectAssets(JSON.parse(job.snap),state.assets);const unsaved=projectAssetIds(JSON.parse(job.snap)).filter(id=>unsavedAssets.has(id));if(missing.length||unsaved.length)saveIndicator('素材未保存／不足','error');else saveIndicator('自動保存済み');}
 }catch(e){
  if(job.revision===saveRevision){pendingSnapshot=job;saveIndicator('保存失敗','error');toast('自動保存できません。素材を含めて保存してください。');}
  console.warn('autosave',e);
 }
}

const fileObjects=[];
function videoProbe(url){return new Promise((resolve,reject)=>{const v=document.createElement('video');v.preload='metadata';v.muted=true;v.onloadedmetadata=()=>{resolve({duration:Number.isFinite(v.duration)&&v.duration>0?v.duration:0,width:v.videoWidth,height:v.videoHeight});v.removeAttribute('src');v.load();};v.onerror=()=>reject(new Error('動画を開けませんでした。形式をご確認ください'));v.src=url;});}
function audioProbe(url){return new Promise((resolve,reject)=>{const a=new Audio();a.preload='metadata';a.onloadedmetadata=()=>{resolve({duration:Number.isFinite(a.duration)?a.duration:0});a.removeAttribute('src');a.load();};a.onerror=()=>reject(new Error('音声を読み込めませんでした'));a.src=url;});}
function loadImage(url){return new Promise((resolve,reject)=>{const img=new Image();img.onload=()=>resolve(img);img.onerror=()=>reject(new Error('画像を読み込めませんでした'));img.src=url;});}
async function makeThumb(asset){
 try{
   const c=document.createElement('canvas');c.width=180;c.height=108;const q=c.getContext('2d');
   if(asset.type==='image'){const img=asset.image||await loadImage(asset.url);asset.image=img;q.drawImage(img,0,0,c.width,c.height);return c.toDataURL('image/jpeg',.7);}
   const v=document.createElement('video');v.muted=true;v.preload='auto';v.playsInline=true;v.src=asset.url;
   await new Promise((res,rej)=>{v.onloadedmetadata=res;v.onerror=rej;});
   const time=Math.min(0.4,Math.max(0,v.duration/3));
   v.currentTime=time;
   await new Promise(res=>{let done=false;const finish=()=>{if(done)return;done=true;res();};v.addEventListener('seeked',finish,{once:true});setTimeout(finish,1300);});
   if(v.readyState>=2)q.drawImage(v,0,0,c.width,c.height);
   v.removeAttribute('src');v.load();return c.toDataURL('image/jpeg',.68);
 }catch(e){console.warn('thumbnail',e);return null;}
}
async function buildAsset(id,blob,type,name,quiet=false){
 if(state.assets.has(id))return state.assets.get(id);
 const url=URL.createObjectURL(blob);fileObjects.push(url);
 const asset={id,blob,url,type,name,duration:5,width:0,height:0,image:null,thumb:null};
 if(type==='image'){
   const img=await loadImage(url);asset.image=img;asset.width=img.naturalWidth;asset.height=img.naturalHeight;
 }else if(type==='video'){
   const meta=await videoProbe(url);asset.duration=meta.duration;asset.width=meta.width;asset.height=meta.height;
 }else if(type==='audio'){
   const meta=await audioProbe(url);asset.duration=meta.duration;
 }
 state.assets.set(id,asset);
 if(type==='video'||type==='image')makeThumb(asset).then(v=>{asset.thumb=v;refreshTimeline();});
 return asset;
}
async function importFiles(files,music=false){
 if(state.recording){toast('書き出し中は素材を追加できません');return;}
 let imported=0;
 for(const file of files){
   const type=file.type.startsWith('video/')?'video':file.type.startsWith('image/')?'image':file.type.startsWith('audio/')?'audio':null;
   if(!type || (music && type!=='audio') ||(!music&&type==='audio'))continue;
   const id=newID();
   try{
     const asset=await buildAsset(id,file,type,file.name);
     try{await idbPut('files',id,{blob:file,type,name:file.name});}
     catch(e){unsavedAssets.add(id);console.warn('quota',e);toast('容量不足：素材はこの画面内のみ保持されます');}
     if(music){state.project.music={assetId:id,volume:.6};bgm.pause();bgm.src=asset.url;bgm.loop=true;bgm.load();}
     else {if(asset.duration<=0){toast(`${file.name}: 再生時間を取得できません`);continue;}
       const clip={id:newID(),assetId:id,name:file.name,type,start:0,end:asset.duration,speed:1,filter:'none'};
       state.project.clips.push(clip);state.selectedClip=clip.id;
     }
     imported++;
   }catch(e){fail(e);}
 }
 save();refreshAll();await positionMedia();
 if(imported)toast(`${imported}件の素材を追加しました`);
}
async function restore(){
 try{
   db=await openDB(); const project=await idbGet('projects','current');
   if(project?.clips && Array.isArray(project.clips)){
     state.project={...project,name:project.name||'UNTITLED 01',ratio:RATIOS[project.ratio]?project.ratio:'9:16',fit:project.fit==='contain'?'contain':'cover',backgroundColor:project.backgroundColor||'#07080b',blurBackground:!!project.blurBackground,clips:[],texts:Array.isArray(project.texts)?project.texts:[],overlays:Array.isArray(project.overlays)?project.overlays:[],music:project.music||null,audioTracks:Array.isArray(project.audioTracks)?project.audioTracks:[],cgScenes:Array.isArray(project.cgScenes)?project.cgScenes:[],stockCredits:Array.isArray(project.stockCredits)?project.stockCredits:[],analysisMarkers:Array.isArray(project.analysisMarkers)?project.analysisMarkers:[],editBranches:Array.isArray(project.editBranches)?project.editBranches:[],voiceCredits:Array.isArray(project.voiceCredits)?project.voiceCredits:[],captions:Array.isArray(project.captions)?project.captions:[],captionStyle:project.captionStyle||null,captionEnabled:project.captionEnabled!==false,exportSettings:{preset:normalizeExportSettings(project.exportSettings).preset,format:normalizeExportSettings(project.exportSettings).format}};
     const ids=new Set(projectAssetIds(project));
     for(const id of ids){try{const item=await idbGet('files',id);if(item?.blob)await buildAsset(id,item.blob,item.type,item.name);}catch(e){console.warn('restore file',id,e);}}
     state.project.clips=project.clips;
     // Missing media must not silently delete edit decisions or branch snapshots.
     if(state.project.music&&state.assets.has(state.project.music.assetId)){bgm.src=state.assets.get(state.project.music.assetId).url;bgm.load();}
     state.selectedClip=state.project.clips[0]?.id||null;
   }
 }catch(e){console.warn('Project storage unavailable',e);toast('この環境では自動保存できません');}
 [canvas.width,canvas.height]=RATIOS[state.project.ratio]||RATIOS['9:16'];
 history.undo=[];history.redo=[];history.current=JSON.stringify(state.project);refreshAll();await positionMedia();const missing=missingProjectAssets(state.project,state.assets);saveIndicator(!db?'自動保存不可':missing.length?'素材不足 '+missing.length+'件':'自動保存済み',db&&!missing.length?'ok':'error');if(missing.length)toast('不足している素材が '+missing.length+'件あります。編集情報は保持しました。');
}
function selectedClip(){return state.project.clips.find(c=>c.id===state.selectedClip)||null;}
function selectedText(){return state.project.texts.find(t=>t.id===state.selectedText)||null;}
function assetOf(c){return c?state.assets.get(c.assetId):null;}
function setRatio(ratio){state.project.ratio=ratio;[canvas.width,canvas.height]=RATIOS[ratio];$('ratio-button').textContent=ratio+' ▾';save();draw();}
function setPanel(panel, show=true){
 if(show){
  if($('cut-fx-lab') && !$('cut-fx-lab').hidden)window.__subehaFXClose?.();
  $('cut-layer-stack-close')?.click();
  for(const id of ['cut-direct-sheet','leap-mini-sheet','leap-extras']){
   const el=$(id);if(el)el.hidden=true;
  }
  document.body.classList.remove('pro-open');
  const shell=document.querySelector('.tools-shell');
  shell.classList.add('pro-visible');
  shell.scrollTop=0;
 }
 state.panel=panel;document.querySelectorAll('.nav-tab').forEach(b=>b.classList.toggle('active',b.dataset.tab===panel));document.querySelectorAll('.tool-panel').forEach(n=>{n.hidden=n.dataset.panel!==panel;});$('tool-hint').textContent=({clips:'クリップを編集',look:'色彩・質感を編集',text:'文字を重ねる',audio:'音楽を追加',export:'作品を書き出す'})[panel];refreshPanels();}
function refreshTimeline(){
 const track=$('clip-track');track.replaceChildren();
 if(state.project.clips.length===0){const m=document.createElement('div');m.className='track-placeholder';m.textContent='＋ クリップを読み込むとここに表示';track.append(m);}
 for(const [index,c] of state.project.clips.entries()){if(index){const joint=document.createElement('button');joint.className='cut-transition-joint';joint.dataset.transitionTarget=c.id;joint.textContent=c.transitionIn?.type&&c.transitionIn.type!=='none'?'✣':'＋';joint.title='クリップ間のトランジション';track.append(joint);}const a=assetOf(c);const btn=document.createElement('button');btn.className='clip-card'+(state.selectedClip===c.id?' selected':'');btn.title=c.name;const image=a?.thumb?document.createElement('img'):document.createElement('span');if(a?.thumb){image.src=a.thumb;image.alt='';}else image.className='no-thumb';const caption=document.createElement('span');caption.className='clip-card-name';caption.textContent=c.name;const time=document.createElement('span');time.className='clip-card-length';time.textContent=formatClock(clipLength(c));btn.append(image,caption,time);btn.addEventListener('click',()=>{state.selectedClip=c.id;refreshAll();setPanel('clips');const loc=timelineOffset(c.id);seek(loc);});track.append(btn);}
 const m=state.project.music;$('music-track').querySelector('span').textContent=m?(state.assets.get(m.assetId)?.name||'AUDIO'):'音声トラックなし';
 $('text-track').querySelector('span').textContent=state.project.texts.length?`${state.project.texts.length} テキストレイヤー`:'字幕・テキストなし';
}
function timelineOffset(id){return spans(state.project.clips).find(row=>row.clip.id===id)?.start||0;}
function refreshPanels(){
 const c=selectedClip();$('clip-unselected').hidden=!!c;$('clip-editor').hidden=!c;
 if(c){const a=assetOf(c);
 if($('mv-seconds')){
  $('mv-seconds').parentElement.hidden=c.type!=='image';
  $('mv-seconds').value=clipLength(c).toFixed(2);
 }
 $('selected-title').textContent=c.name;$('selected-duration').textContent=formatClock(clipLength(c));
 for(const [el,value,max] of [['trim-in',c.start,c.type==='image'?c.end:a?.duration||c.end],['trim-out',c.end,c.type==='image'?Math.max(30,c.end):a?.duration||c.end]]){const i=$(el);i.min=0;i.max=max;i.value=value;i.step=.01;}
 $('in-label').textContent=Number(c.start).toFixed(2)+'s';$('out-label').textContent=Number(c.end).toFixed(2)+'s';for(const [id,v] of [['trim-in-num',c.start],['trim-out-num',c.end]]){const n=$(id);if(n&&document.activeElement!==n)n.value=Number(v).toFixed(2);}
 document.querySelectorAll('[data-speed]').forEach(b=>b.classList.toggle('active',Number(b.dataset.speed)===c.speed));
 }
 const f=c?.filter||'none';document.querySelectorAll('.filter-card').forEach(n=>n.classList.toggle('active',n.dataset.filter===f));
 const t=selectedText();$('text-editor').hidden=!t;
 if(t){$('text-content').value=t.text;$('text-size').value=t.size;if(document.activeElement!==$('text-length'))$('text-length').max=Math.max(15,Math.ceil(Number(t.duration)||0));$('text-length').value=t.duration;$('text-x').value=t.x;$('text-y').value=t.y;$('text-color').value=t.color;for(const [label,v] of [['text-size-label',t.size+'px'],['text-length-label',Number((+t.duration).toFixed(2))+'s'],['text-x-label',Math.round(t.x*100)+'%'],['text-y-label',Math.round(t.y*100)+'%']])$(label).textContent=v;}
 $('music-controls').hidden=!state.project.music;if(state.project.music){$('music-name').textContent=assetOf(state.project.music)?.name||state.assets.get(state.project.music.assetId)?.name;$('music-volume').value=state.project.music.volume;$('music-volume-label').textContent=Math.round(state.project.music.volume*100)+'%';}
 $('text-list').replaceChildren();for(const text of state.project.texts){const b=document.createElement('button');b.textContent=text.text||'(空のテキスト)';b.classList.toggle('active',text.id===state.selectedText);b.addEventListener('click',()=>{state.selectedText=text.id;refreshPanels();seek(text.start);});$('text-list').append(b);}
}
function refreshAll(){
 const d=duration(state.project.clips);window.dispatchEvent(new Event('subeha-cut-change'));$('project-label').textContent=state.project.name+' / EDIT 01';$('empty-overlay').hidden=state.project.clips.length>0;
 $('scrubber').max=String(d);$('scrubber').value=String(Math.min(state.current,d));$('ruler-right').textContent=formatClock(d);
 $('ratio-button').textContent=state.project.ratio+' ▾';$('preview-fit').textContent=state.project.fit==='cover'?'FILL':'FIT';
 refreshTimeline();refreshPanels();updateTimecode();draw();
}
function updateTimecode(){const d=duration(state.project.clips);$('timecode').innerHTML=`${formatClock(state.current)} <span>/ ${formatClock(d)}</span>`;$('scrubber').value=String(Math.min(state.current,d));$('play').textContent=state.playing?'Ⅱ':'▶';$('viewer-status').textContent=state.recording?'● REC':state.playing?'PLAYING':'READY';}
function clipVideo(url){if(media.dataset.asseturl===url)return;media.pause();media.dataset.asseturl=url;media.src=url;media.load();}
let lastReverseSeek=0,lastRampSeek=0;
const safePlaybackRate=(c,local)=>Math.max(.25,Math.min(8,rampPlaybackRate(c,local)));
function syncTransitionMedia(at){
 const trans=at?.transition;
 if(!trans){if(!transMedia.paused)transMedia.pause();outgoingClip=null;const volume=(at?.clip.muted||at?.clip.reverse)?0:(at?.clip.volume??1);if(mainVolume)mainVolume.gain.value=volume;else media.volume=volume;if(outgoingVolume)outgoingVolume.gain.value=0;return;}
 const from=trans.fromClip,asset=assetOf(from),progress=transitionProgress(at);
 const mainLevel=(at.clip.muted||at.clip.reverse)?0:(at.clip.volume??1)*progress;if(mainVolume)mainVolume.gain.value=mainLevel;else media.volume=mainLevel;
 if(outgoingVolume)outgoingVolume.gain.value=(from.reverse||from.muted)?0:(from.volume??1)*(1-progress);
 if(!asset||asset.type!=='video'){transMedia.pause();outgoingClip=from.id;return;}
 if(outgoingClip!==from.id || transMedia.dataset.asseturl!==asset.url){
   outgoingClip=from.id;transMedia.pause();transMedia.dataset.asseturl=asset.url;transMedia.src=asset.url;transMedia.load();
 }
 if(transMedia.readyState>=1){
   transMedia.playbackRate=safePlaybackRate(from,trans.fromLocal);
   if(Number.isFinite(trans.fromMediaTime)&&Math.abs((transMedia.currentTime||0)-trans.fromMediaTime)>(from.speedRamp?.16:.35))try{transMedia.currentTime=trans.fromMediaTime;}catch{}
   if(state.playing&&!from.reverse&&transMedia.paused)transMedia.play().catch(()=>{});
   if((!state.playing||from.reverse)&&!transMedia.paused)transMedia.pause();
 }
}
async function positionMedia(){
 const at=locate(state.project.clips,state.current);if(!at){media.pause();transMedia.pause();state.activeClip=null;draw();return;}
 const c=at.clip,a=assetOf(c);if(!a)return;
 if(state.activeClip!==c.id){
   const token=++renderToken;state.activeClip=c.id;
   if(a.type==='video'){
     clipVideo(a.url);
     if(media.readyState<1)await new Promise(res=>{const done=()=>res();media.addEventListener('loadedmetadata',done,{once:true});media.addEventListener('error',done,{once:true});setTimeout(done,1600);});
     if(token!==renderToken)return;
     media.playbackRate=safePlaybackRate(c,at.local);
     if(Number.isFinite(at.mediaTime))try{media.currentTime=c.reverse?Math.max(c.start,Math.min(c.end-.001,at.mediaTime)):at.mediaTime;}catch{}
     if(state.playing&&!c.reverse)media.play().catch(()=>{if(!state.recording)toast('再生を開始できませんでした。もう一度タップしてください。');});
   }else media.pause();
 }else if(a.type==='video'){
   media.playbackRate=safePlaybackRate(c,at.local);
   if(Number.isFinite(media.currentTime)&&Math.abs(media.currentTime-at.mediaTime)>(c.speedRamp?.16:.35)){try{media.currentTime=c.reverse?Math.max(c.start,Math.min(c.end-.001,at.mediaTime)):at.mediaTime;}catch{}}
   if(state.playing&&!c.reverse&&media.paused)media.play().catch(()=>{if(!state.recording)toast('動画の再生を開始できませんでした');});
   else if(!state.playing||c.reverse)media.pause();
 }
 syncTransitionMedia(at);draw();
}
function drawFrameWithAspect(image,w,h,crop=null){
 const W=canvas.width,H=canvas.height,fullW=w||W,fullH=h||H;
 if(!fullW||!fullH)return;
 const x=Math.max(0,Math.min(.99,Number(crop?.x)||0)),y=Math.max(0,Math.min(.99,Number(crop?.y)||0));
 const cw=Math.max(.01,Math.min(1-x,Number(crop?.w)||1)),ch=Math.max(.01,Math.min(1-y,Number(crop?.h)||1));
 const sx=fullW*x,sy=fullH*y,sw=fullW*cw,sh=fullH*ch;
 const scale=state.project.fit==='contain'?Math.min(W/sw,H/sh):Math.max(W/sw,H/sh);
 const dw=sw*scale,dh=sh*scale;
 ctx.drawImage(image,sx,sy,sw,sh,(W-dw)/2,(H-dh)/2,dw,dh);
}
function wrapText(text,maxWidth,size){const lines=[];for(const para of String(text).split('\n')){let line='';for(const char of para){if(ctx.measureText(line+char).width>maxWidth && line){lines.push(line);line=char;}else line+=char;}lines.push(line);}return lines.slice(0,10);}
function renderBaseClip(clip,view,asset,alpha=1,local=0){
 if(!view||!asset||alpha<=0)return;
 const W=canvas.width,H=canvas.height;
 ctx.save();ctx.globalAlpha=Math.max(0,Math.min(1,alpha));
 const adj=clip.adjust||{}, props=clipTransform(clip,local);
 const compareOriginal=window.__subehaCompareOriginal && !state.recording && window.__subehaCompareClipId===clip.id;
 ctx.filter=compareOriginal?'none':[filters[clip.filter]?.style==='none'?'':(filters[clip.filter]?.style||''),'brightness('+((adj.brightness??100)/100)+')','contrast('+((adj.contrast??100)/100)+')','saturate('+((adj.saturation??100)/100)+')','hue-rotate('+(adj.hue??0)+'deg)','blur('+(adj.blur??0)+'px)',buildGradeFilter(clip.grade)==='none'?'':buildGradeFilter(clip.grade),composedFilterStack(clip.filterStack)].filter(Boolean).join(' ');
 ctx.globalAlpha*=props.opacity;
 if(props.rotation||clip.flipX||clip.flipY||props.zoom||props.x!==.5||props.y!==.5){ctx.translate(W*props.x,H*props.y);ctx.rotate(props.rotation*Math.PI/180);ctx.scale((clip.flipX?-1:1)*props.zoom,(clip.flipY?-1:1)*props.zoom);ctx.translate(-W/2,-H/2);}
 let source=view,sourceW=asset.width||view.videoWidth,sourceH=asset.height||view.videoHeight;
 for(const hook of sourceFrameHooks){try{const ret=hook({clip,view:source,asset,local});if(ret?.source){source=ret.source;sourceW=ret.width;sourceH=ret.height;}}catch(e){console.warn('source frame hook',e);}}
 try{drawFrameWithAspect(source,sourceW,sourceH,clip.crop);}catch(e){console.warn('draw',e);}
 ctx.restore();
}
function draw(){
 const W=canvas.width,H=canvas.height;
 ctx.fillStyle=state.project.backgroundColor||'#07080b';ctx.fillRect(0,0,W,H);
 const at=locate(state.project.clips,state.current);
 if(!at){ctx.strokeStyle='#514c46';ctx.lineWidth=3;ctx.strokeRect(W*.35,H*.3,W*.3,H*.4);return;}
 const c=at.clip,a=assetOf(c);
 const ready=!!(a&&((a.type==='image'&&a.image)||(a.type==='video'&&state.activeClip===c.id&&media.readyState>=2)));
 const view=ready?(a.type==='image'?a.image:media):null;
 if(view && state.project.blurBackground && state.project.fit==='contain'){
   ctx.save();ctx.filter='blur(30px) brightness(.6)';const oldFit=state.project.fit;state.project.fit='cover';drawFrameWithAspect(view,a.width,a.height);state.project.fit=oldFit;ctx.restore();
 }
 const tr=at.transition,progress=transitionProgress(at);
 if(tr){
   const from=tr.fromClip,oldAsset=assetOf(from);
   const oldView=oldAsset?.type==='image'?oldAsset.image:(transMedia.readyState>=2?transMedia:null);
   if(oldView)renderBaseClip(from,oldView,oldAsset,outgoingTransitionAlpha(tr.type,progress),tr.fromLocal);
   if(ready)drawIncomingTransition(ctx,canvas,tr.type,progress,alpha=>renderBaseClip(c,view,a,alpha,at.local));
 }else if(ready)renderBaseClip(c,view,a,1,at.local);
 if(ready&&c.filter==='glitch'&&!tr && !(window.__subehaCompareOriginal && !state.recording && window.__subehaCompareClipId===c.id)){ctx.save();ctx.globalCompositeOperation='screen';ctx.globalAlpha=.18;ctx.filter='hue-rotate(150deg)';ctx.translate(Math.sin(state.current*18)*10,0);try{drawFrameWithAspect(view,a.width,a.height);}catch{}ctx.restore();}
 if(!(window.__subehaCompareOriginal && !state.recording && window.__subehaCompareClipId===c.id)){
 if(c.effect&&c.effect!=='none')applyEffect(ctx,canvas,c.effect,c.effectAmount??.5,state.current);
 for(const fx of (c.fxStack||[])){const amount=fxAmountAt(fx,at.local);if(amount>0)applyEffect(ctx,canvas,fx.type,amount,state.current,fx.optics||{});}
 }
 for(const hook of renderHooks){try{hook({canvas,ctx,state});}catch(e){console.warn('render hook',e);}}
 for(const t of state.project.texts){if(state.current<t.start||state.current>=t.start+t.duration||!t.text)continue;
  drawAnimatedTitle(ctx,canvas,t,state.current-t.start);
 }
}
function seek(value){if(state.recording)return;state.current=clampTime(value,state.project.clips);state.lastFrame=performance.now();positionMedia().catch(fail);syncMusic();updateTimecode();}
function syncMusic(){const m=state.project.music,a=m&&state.assets.get(m.assetId);if(!a){bgm.pause();return;}
 bgm.loop=true;
 bgm.volume=audioCtx?1:m.volume;
 if(musicNode)musicNode.gain.value=m.volume;
 const want=a.duration>0?state.current%a.duration:0;
 if(Number.isFinite(want)&&Math.abs((bgm.currentTime||0)-want)>.4){try{bgm.currentTime=want;}catch{}}
 if(state.playing&&bgm.paused)bgm.play().catch(()=>{});
 if(!state.playing&&!bgm.paused)bgm.pause();
}
function audioReady(){
 if(audioCtx)return;
 const AudioContext=window.AudioContext||window.webkitAudioContext;
 if(!AudioContext)return;
 audioCtx=new AudioContext();mixer=audioCtx.createMediaStreamDestination();
 try{const source=audioCtx.createMediaElementSource(media);const gain=audioCtx.createGain();source.connect(gain);gain.connect(audioCtx.destination);gain.connect(mixer);videoNode=gain;mainVolume=gain;}catch(e){console.warn('video audio route',e);}
 try{const source=audioCtx.createMediaElementSource(transMedia),gain=audioCtx.createGain();gain.gain.value=0;source.connect(gain);gain.connect(audioCtx.destination);gain.connect(mixer);outgoingVolume=gain;}catch(e){console.warn('transition audio route',e);}
 try{const source=audioCtx.createMediaElementSource(bgm),gain=audioCtx.createGain();source.connect(gain);gain.connect(audioCtx.destination);gain.connect(mixer);musicNode=gain;}catch(e){console.warn('bgm audio route',e);}
}
async function play(){
 if(state.recording && state.playing)return;
 if(!state.project.clips.length){picker.click();return;}
 if(state.playing){state.playing=false;media.pause();bgm.pause();transMedia.pause();updateTimecode();return;}
 if(state.current>=duration(state.project.clips)-.02)state.current=0;
 audioReady();if(audioCtx)await audioCtx.resume().catch(()=>{});
 state.playing=true;state.lastFrame=performance.now();await positionMedia();syncMusic();updateTimecode();
}
function animationLoop(timestamp){
 const lastFrame=state.lastFrame||timestamp;state.lastFrame=timestamp;
 if(state.playing){
   if(state.recording&&exportSession&&exportFrameGap(exportSession.lastFrame,timestamp)){abortExport('画面更新が長時間停止しました。動画は保存していません。');raf=requestAnimationFrame(animationLoop);return;}
   if(state.recording&&exportSession)exportSession.lastFrame=timestamp;
   state.current=advanceTimeline({current:state.current,lastTimestamp:lastFrame,timestamp,anchor:state.exportClockStart,recording:state.recording,duration:duration(state.project.clips)});
   if(state.current>=duration(state.project.clips)){
     state.current=duration(state.project.clips);state.playing=false;media.pause();bgm.pause();transMedia.pause();
     if(state.recording&&exportSession){const session=exportSession;session.stopTimer=setTimeout(()=>{if(activeExport(session,exportSession))try{session.completedTimeline=true;stopSessionRecorder(session);}catch(e){abortExport(e.message);}},100);}
   }else{
     const at=locate(state.project.clips,state.current);
     if(at && state.activeClip!==at.clip.id)positionMedia().catch(fail);else syncTransitionMedia(at);
      // Keep the source-frame clock aligned with each ramped output frame.
      if(at?.clip?.speedRamp && at.clip.type==='video' && !at.clip.reverse && media.readyState>=1){
       media.playbackRate=safePlaybackRate(at.clip,at.local);
       if(timestamp-lastRampSeek>95 && !media.seeking && Math.abs(media.currentTime-at.mediaTime)>.13){
        lastRampSeek=timestamp;try{media.currentTime=at.mediaTime;}catch{}
       }
      }
     if(at?.clip.reverse && at.clip.type==='video' && media.readyState>=1 && timestamp-lastReverseSeek>75){lastReverseSeek=timestamp;media.pause();const target=Math.max(at.clip.start,Math.min(at.clip.end-.001,at.mediaTime));if(Math.abs(media.currentTime-target)>.04&&!media.seeking)try{media.currentTime=target;}catch{}}
     if(at?.transition?.fromClip.reverse && transMedia.readyState>=1 && timestamp-lastReverseSeek>75){transMedia.pause();const target=Math.max(at.transition.fromClip.start,Math.min(at.transition.fromClip.end-.001,at.transition.fromMediaTime));if(Math.abs(transMedia.currentTime-target)>.04&&!transMedia.seeking)try{transMedia.currentTime=target;}catch{}}
   }
   draw();updateTimecode();
   if(state.recording){const ratio=Math.min(1,state.current/Math.max(0.1,duration(state.project.clips)));$('progress-bar').style.width=Math.round(ratio*100)+'%';$('progress-text').textContent='書き出し中 '+Math.round(ratio*100)+'%';}
 }
 raf=requestAnimationFrame(animationLoop);
}
// Read the real size/length of the saved file (MediaRecorder WebM can report Infinity until seeked).
function probeVideo(url){
 return new Promise(resolve=>{
  const v=document.createElement('video');v.muted=true;v.preload='metadata';let done=false;
  const end=r=>{if(done)return;done=true;v.removeAttribute('src');v.load();resolve(r);};
  const report=()=>end(v.videoWidth?{width:v.videoWidth,height:v.videoHeight,duration:Number.isFinite(v.duration)?v.duration:0}:null);
  v.onloadedmetadata=()=>{if(Number.isFinite(v.duration))report();else{v.ontimeupdate=()=>{v.ontimeupdate=null;report();};v.currentTime=1e7;}};
  v.onerror=()=>end(null);setTimeout(()=>end(null),4000);v.src=url;
 });
}
function finishExport(session){
 if(!session||session.finished)return;
 session.finished=true;clearTimeout(session.stopTimer);clearTimeout(session.abortTimer);
 stopExportTracks(session.stream);
 try{session.wakeLock?.release().catch(()=>{});}catch{}
 if(session.editSize){[canvas.width,canvas.height]=session.editSize;session.editSize=null;draw();}
 if(exportSession!==session)return;
 exportSession=null;state.recording=false;state.playing=false;state.exportClockStart=null;state.recorder=null;
 $('export-open').disabled=false;$('export-secondary').disabled=false;
 $('export-progress').hidden=true;
 media.pause();bgm.pause();transMedia.pause();
 state.current=clampTime(session.originalTime,state.project.clips);state.activeClip=null;
 updateTimecode();positionMedia().catch(fail);
}
function abortExport(reason='書き出しを中止しました。動画は保存していません。'){
 const session=exportSession;
 if(!session||session.finished)return;
 session.canceled=true;state.playing=false;
 media.pause();bgm.pause();transMedia.pause();
 $('progress-text').textContent='書き出しを中止しています…';$('export-cancel').disabled=true;
 $('export-last-report').textContent=reason;$('export-last-report').hidden=false;toast(reason);
 try{if(stopSessionRecorder(session)){session.abortTimer=setTimeout(()=>finishExport(session),2000);return;}}catch(e){console.warn('export abort',e);}
 finishExport(session);
}
function cancelExport(){abortExport();}
async function exportMovie(){
 if(state.recording)return;
 const d=duration(state.project.clips);
 if(!d){toast('先に動画または画像を取り込んでください');return;}
 const missing=missingProjectAssets({...state.project,editBranches:[]},state.assets);if(missing.length){toast('不足している素材が '+missing.length+'件あります。復元または削除してから書き出してください');return;}
 if(!Number.isFinite(d)||d<0){toast('素材の長さを確認してください');return;}
 if(document.hidden){toast('画面を表示した状態で書き出してください');return;}
 if(typeof MediaRecorder==='undefined'||!canvas.captureStream){toast('このブラウザは動画書き出しに非対応です');return;}
 const options=normalizeExportSettings(state.project.exportSettings);
 const types=supportedRecorderTypes(MediaRecorder,options.format);
 if(!types.length){toast('対応する動画形式がありません');return;}
 const session={canceled:false,failed:false,finished:false,stream:null,recorder:null,originalTime:state.current,lastFrame:null,wakeLock:null};
 exportSession=session;state.recording=true;
 $('export-progress').hidden=false;$('progress-text').textContent='動画を準備しています…';$('progress-bar').style.width='0%';
 $('export-cancel').disabled=false;$('export-open').disabled=true;$('export-secondary').disabled=true;
 $('export-last-report').hidden=true;
 setPanel('export');
 try{
  state.playing=false;media.pause();bgm.pause();transMedia.pause();
  if(navigator.wakeLock?.request){
   const lock=await navigator.wakeLock.request('screen').catch(()=>null);
   if(!activeExport(session,exportSession)){if(lock)await lock.release().catch(()=>{});return;}
   session.wakeLock=lock;
  }
  state.current=0;state.activeClip=null;await positionMedia();
  if(!activeExport(session,exportSession))return;
  const first=locate(state.project.clips,0),asset=assetOf(first?.clip);
  if(!asset)throw Error('最初の素材が見つかりません');
  if(asset.type==='video'){
   const deadline=performance.now()+7000;
   while((media.readyState<2||media.seeking)&&performance.now()<deadline){
    await new Promise(resolve=>setTimeout(resolve,50));
    if(!activeExport(session,exportSession))return;
   }
   if(media.readyState<2||media.seeking)throw Error('最初の動画フレームを準備できませんでした');
  }
  if(options.scale>1){session.editSize=[canvas.width,canvas.height];[canvas.width,canvas.height]=exportSize(canvas.width,canvas.height,options.resolution);}
  draw();audioReady();if(audioCtx)await audioCtx.resume();
  if(!activeExport(session,exportSession))return;
  const stream=canvas.captureStream(options.fps);session.stream=stream;
  attachMixerTracks(stream,mixer);
  const {recorder,type}=createExportRecorder(MediaRecorder,stream,types,{videoBitsPerSecond:options.videoBitsPerSecond,audioBitsPerSecond:options.audioBitsPerSecond});
  session.recorder=recorder;state.recorder=recorder;
  const chunks=[];
  recorder.ondataavailable=e=>{if(e.data?.size&&activeExport(session,exportSession))chunks.push(e.data);};
  recorder.onerror=e=>{console.error('MediaRecorder',e);if(exportSession===session&&!session.finished)abortExport('動画の記録に失敗しました。形式・画質・空き容量をご確認ください。');};
  recorder.onstop=async()=>{
   try{
    if(!activeExport(session,exportSession))return;
    if(!session.completedTimeline)throw Error('動画の記録が途中で終了しました。不完全なファイルは保存していません');
    if(!chunks.length)throw new Error('記録データが空です。別の画質または形式を試してください。');
    const blob=new Blob(chunks,{type:recorder.mimeType||type});
    const check=await inspectEncodedBlob(blob,recorder.mimeType||type);
    if(!activeExport(session,exportSession))return;
    if(!check.detectedContainer)throw Error('記録ファイルの形式を確認できませんでした');
    const ext=check.extension;
    const url=URL.createObjectURL(blob),link=document.createElement('a');
    link.href=url;link.download=safeName(state.project.name)+'-'+new Date().toISOString().replace(/[:.]/g,'-')+'.'+ext;
    document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),60000);
    const details=check.video+' / '+check.audio;
    const probe=await probeVideo(url);
    const shape=probe?` · ${probe.width}×${probe.height} · ${probe.duration.toFixed(2)}秒 · 平均${(blob.size*8/Math.max(.1,probe.duration)/1e6).toFixed(1)}Mbps`:'';
    const frames=await countVideoFrames(blob).catch(()=>null);
    const fps=frames&&probe?.duration?frames/probe.duration:null;
    const rate=fps?` · 実測${fps.toFixed(1)}fps（${frames}コマ／目標${options.fps}fps）${fps<options.fps*.85?'・コマ落ちあり':''}`:'';
    $('export-last-report').textContent=`保存: ${ext.toUpperCase()} (${(blob.size/1024/1024).toFixed(1)}MB)${shape}${rate} · 映像 ${check.video} · 音声 ${check.audio}。`+' '+exportNotice(check,options.format);
    $('export-last-report').hidden=false;toast('動画を保存しました。形式: '+ext.toUpperCase()+'／'+details);
   }catch(e){if(activeExport(session,exportSession)){fail(e);$('export-last-report').textContent='保存に失敗しました: '+e.message;$('export-last-report').hidden=false;}}
   finally{finishExport(session);}
  };
  recorder.start(500);
  state.current=0;state.playing=true;state.exportClockStart=performance.now();state.lastFrame=state.exportClockStart;session.lastFrame=state.exportClockStart;
  await positionMedia();if(!activeExport(session,exportSession))return;syncMusic();
  toast('動画を保存中です。画面を閉じないでください。');
 }catch(e){if(exportSession===session&&!session.finished)abortExport('書き出しに失敗しました: '+e.message);}
}
function exportProject(){const blob=new Blob([JSON.stringify({...state.project,note:'編集メタデータのみ。動画・画像・音声ファイルは含まれません。'},null,2)],{type:'application/json'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=safeName(state.project.name)+'-project.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),10000);toast('編集情報JSONを書き出しました（素材は含みません）');}
function updateClip(fn){const c=selectedClip();if(!c||state.recording)return;fn(c);state.current=clampTime(state.current,state.project.clips);save();refreshAll();positionMedia().catch(fail);}
function changeText(fn){const t=selectedText();if(!t)return;fn(t);save();refreshPanels();draw();refreshTimeline();}
function bind(){
 for(const event of ['loadeddata','seeked','canplay','timeupdate'])media.addEventListener(event,()=>{if(!state.playing)draw();});
 $('import-empty').addEventListener('click',()=>picker.click());$('add-media-small').addEventListener('click',()=>picker.click());
 picker.addEventListener('change',async()=>{await importFiles([...picker.files]);picker.value='';});
 $('add-music-small').addEventListener('click',()=>musicPicker.click());$('music-add').addEventListener('click',()=>musicPicker.click());
 musicPicker.addEventListener('change',async()=>{await importFiles([...musicPicker.files],true);musicPicker.value='';});
 $('play').addEventListener('click',()=>play().catch(fail));$('back-start').addEventListener('click',()=>seek(0));$('skip-forward').addEventListener('click',()=>seek(state.current+1));
 $('scrubber').addEventListener('input',e=>seek(Number(e.target.value)));
 $('ratio-button').addEventListener('click',()=>{const all=Object.keys(RATIOS);setRatio(all[(all.indexOf(state.project.ratio)+1)%all.length]);});
 $('preview-fit').addEventListener('click',()=>{state.project.fit=state.project.fit==='cover'?'contain':'cover';save();refreshAll();});
 document.querySelectorAll('.nav-tab').forEach(b=>b.addEventListener('click',()=>setPanel(b.dataset.tab)));
 const setTrim=(which,v)=>updateClip(c=>{if(!Number.isFinite(v))return;v=Math.max(0,v);if(which==='start')c.start=Math.min(v,c.end-.1);else c.end=Math.max(v,c.start+.1);const max=c.type==='image'?Infinity:assetOf(c)?.duration||c.end;c.end=Math.min(c.end,max);c.start=Math.min(c.start,c.end-.1);});
 for(const [id,which] of [['trim-in','start'],['trim-out','end']])$(id).addEventListener('input',e=>setTrim(which,Number(e.target.value)));
 for(const [id,which] of [['trim-in-num','start'],['trim-out-num','end']]){const n=$(id);if(!n)continue;let timer=0;
  // Same behavior for both fields: apply shortly after typing stops, and at once on Enter / leaving the field.
  n.addEventListener('input',()=>{clearTimeout(timer);timer=setTimeout(()=>{if(Number.isFinite(n.valueAsNumber))setTrim(which,n.valueAsNumber);},600);});
  n.addEventListener('change',()=>{clearTimeout(timer);setTrim(which,n.valueAsNumber);});}
 document.querySelectorAll('[data-trim-nudge]').forEach(b=>b.addEventListener('click',()=>{const c=selectedClip();if(!c)return;const which=b.closest('[data-edge]').dataset.edge;setTrim(which,Math.round((c[which]+Number(b.dataset.trimNudge))*100)/100);}));
 document.querySelectorAll('[data-speed]').forEach(b=>b.addEventListener('click',()=>updateClip(c=>c.speed=Number(b.dataset.speed))));
 $('split-clip').addEventListener('click',()=>{if(state.recording)return;const result=splitAt(state.project.clips,state.current);if(!result){toast('分割位置をクリップ内に移動してください');return;}state.project.clips=result.clips;state.selectedClip=result.second.id;state.activeClip=null;save();refreshAll();positionMedia().catch(fail);toast('クリップを分割しました');});
 $('dup-clip').addEventListener('click',()=>{const c=selectedClip();if(!c)return;const i=state.project.clips.indexOf(c);const copy={...structuredClone(c),id:newID(),transitionIn:{type:'none',duration:0}};state.project.clips.splice(i+1,0,copy);state.selectedClip=copy.id;save();refreshAll();});
 const move=dir=>{const c=selectedClip(),arr=state.project.clips;if(!c)return;const i=arr.indexOf(c),j=i+dir;if(j<0||j>=arr.length)return;[arr[i],arr[j]]=[arr[j],arr[i]];save();refreshAll();};
 $('move-left').addEventListener('click',()=>move(-1));$('move-right').addEventListener('click',()=>move(1));
 $('delete-clip').addEventListener('click',()=>{const i=state.project.clips.findIndex(c=>c.id===state.selectedClip);if(i<0)return;state.project.clips.splice(i,1);state.selectedClip=state.project.clips[Math.max(0,i-1)]?.id||null;state.activeClip=null;seek(0);save();refreshAll();});
 const box=$('filters');for(const [id,f] of Object.entries(filters)){const b=document.createElement('button');b.className='filter-card';b.dataset.filter=id;b.innerHTML='<span class="filter-swatch"></span><span></span>';b.lastElementChild.textContent=f.label;b.addEventListener('click',()=>{if(!selectedClip()){toast('クリップを先に選んでください');return;}updateClip(c=>c.filter=id);});box.append(b);}
 $('filter-clear').addEventListener('click',()=>updateClip(c=>c.filter='none'));
 $('mv-seconds')?.addEventListener('change',event=>{
  const seconds=event.target.valueAsNumber,clip=selectedClip();
  if(!clip||clip.type!=='image')return;
  if(!(seconds>=.12&&seconds<=600)){toast('0.12〜600秒で入力してください');refreshPanels();return;}
  updateClip(c=>{c.end=c.start+seconds/clipLength({...c,start:0,end:1});});
 });
 $('mv-clip')?.addEventListener('click',()=>{
  const at=locate(state.project.clips,state.current);
  if(at)changeText(t=>{t.start=at.offset;t.duration=at.length;});
  else toast('表示したいクリップに再生位置を合わせてください');
 });
 $('mv-full')?.addEventListener('click',()=>{const d=duration(state.project.clips);if(d)changeText(t=>{t.start=0;t.duration=d;});else toast('先に素材を追加してください');});
 for(const b of document.querySelectorAll('[data-mv-color]'))b.onclick=()=>changeText(t=>t.color=b.dataset.mvColor);
 const addText=()=>{const t={id:newID(),text:'ここに言葉を',start:state.current,duration:3,size:62,x:.5,y:.76,color:'#ffffff'};state.project.texts.push(t);state.selectedText=t.id;save();setPanel('text');refreshAll();$('text-content').focus();$('text-content').select();};
 $('add-text-small').addEventListener('click',addText);$('text-add').addEventListener('click',addText);
 for(const [id,key,transform] of [['text-content','text',String],['text-size','size',Number],['text-length','duration',Number],['text-x','x',Number],['text-y','y',Number],['text-color','color',String]])$(id).addEventListener('input',e=>changeText(t=>t[key]=transform(e.target.value)));
 $('delete-text').addEventListener('click',()=>{state.project.texts=state.project.texts.filter(t=>t.id!==state.selectedText);state.selectedText=null;save();refreshAll();});
 $('music-volume').addEventListener('input',e=>{if(!state.project.music)return;state.project.music.volume=Number(e.target.value);syncMusic();save();refreshPanels();});
 $('music-remove').addEventListener('click',()=>{bgm.pause();bgm.removeAttribute('src');bgm.load();state.project.music=null;save();refreshAll();});
 $('export-open').addEventListener('click',()=>setPanel('export'));
 $('export-secondary').addEventListener('click',exportMovie);$('export-cancel').addEventListener('click',cancelExport);$('backup-project').addEventListener('click',exportProject);$('project-save').addEventListener('click',exportProject);
 $('new-project').addEventListener('click',async()=>{if(!await askConfirm('新しいプロジェクトを始めますか？','今の編集内容（素材の並び・文字・音）は消えます。残したいときは、先に右上の保存ボタンで保存してください。','新しく始める'))return;state.playing=false;media.pause();bgm.pause();transMedia.pause();bgm.removeAttribute('src');bgm.load();state.project={name:'UNTITLED '+String(Math.floor(Math.random()*90+10)),ratio:'9:16',fit:'cover',backgroundColor:'#07080b',blurBackground:false,clips:[],texts:[],overlays:[],music:null,audioTracks:[],cgScenes:[],stockCredits:[],analysisMarkers:[],editBranches:[],captions:[],captionStyle:null,captionEnabled:true,exportSettings:{preset:'standard',format:'auto'}};state.selectedClip=null;state.selectedText=null;state.activeClip=null;state.current=0;setRatio('9:16');save();refreshAll();});
 // Block edits during real-time capture, but keep the cancel button usable.
 const lockEdit=e=>{
  if(!state.recording||e.target?.closest?.('#export-cancel'))return;
  e.preventDefault();e.stopImmediatePropagation();
 };
 for(const type of ['pointerdown','click','input','change','keydown','drop'])document.addEventListener(type,lockEdit,true);
 document.addEventListener('visibilitychange',()=>{if(document.hidden){flushProjectSave();if(state.recording)abortExport('画面が非表示になったため書き出しを中止しました。編集内容は保持されます。');}});
 window.addEventListener('pagehide',()=>{flushProjectSave();if(state.recording)abortExport('ページを閉じたため書き出しを中止しました。');});
}

// In-app confirm sheet: native confirm() can be suppressed (in-app browsers, automation) and looks out of place.
function askConfirm(title,body='',okLabel='OK'){
 return new Promise(resolve=>{
  let d=document.getElementById('cut-confirm');
  if(!d){d=document.createElement('dialog');d.id='cut-confirm';d.className='cut-confirm';
   d.innerHTML='<form method="dialog"><strong id="cut-confirm-title"></strong><p id="cut-confirm-body"></p><div class="button-row"><button value="cancel" type="submit">やめる</button><button value="ok" type="submit" class="primary-button" id="cut-confirm-ok"></button></div></form>';
   document.body.append(d);}
  d.querySelector('#cut-confirm-title').textContent=title;d.querySelector('#cut-confirm-body').textContent=body;d.querySelector('#cut-confirm-ok').textContent=okLabel;
  d.onclose=()=>resolve(d.returnValue==='ok');d.returnValue='cancel';
  if(typeof d.showModal==='function')d.showModal();else resolve(window.confirm(title+'\n'+body));
 });
}
window.__subehaConfirm=askConfirm;
function loadProjectSnapshot(snapshot){
 if(state.recording)throw Error('書き出し中は復元できません');
 const p=JSON.parse(JSON.stringify(snapshot));
 if(!Array.isArray(p.clips)||p.clips.some(c=>!state.assets.has(c.assetId)))throw Error('読み込む動画素材が不足しています');
 for(const name of ['overlays','audioTracks','texts','captions','cgScenes'])p[name]=Array.isArray(p[name])?p[name]:[];
 for(const row of [...p.overlays,...p.audioTracks])if(!state.assets.has(row.assetId))throw Error('レイヤー素材が不足しています');
 if(p.music&&!state.assets.has(p.music.assetId))throw Error('BGM素材が不足しています');for(const scene of p.cgScenes)if(!state.assets.has(scene.modelAssetId))throw Error('3Dモデル素材が不足しています');
 state.playing=false;media.pause();bgm.pause();transMedia.pause();
 state.project=p;state.selectedClip=p.clips[0]?.id||null;state.selectedText=null;state.activeClip=null;state.current=0;
 if(p.music){bgm.src=state.assets.get(p.music.assetId).url;bgm.load();}else{bgm.removeAttribute('src');bgm.load();}
 setRatio(RATIOS[p.ratio]?p.ratio:'9:16');save();refreshAll();seek(0);
}
function applyHistory(snapshot){state.playing=false;media.pause();bgm.pause();transMedia.pause();state.project=JSON.parse(snapshot);state.selectedClip=state.project.clips[0]?.id||null;state.selectedText=null;state.activeClip=null;state.current=0;state.project.overlays ||= [];state.project.audioTracks ||= [];state.project.cgScenes ||= [];[canvas.width,canvas.height]=RATIOS[state.project.ratio]||RATIOS['9:16'];if(state.project.music&&state.assets.has(state.project.music.assetId)){bgm.src=state.assets.get(state.project.music.assetId).url;bgm.load();}else {bgm.removeAttribute('src');bgm.load();}refreshAll();positionMedia().catch(fail);save();}
function undo(){if(state.recording)return;if(!history.undo.length)return toast('戻す操作がありません');history.redo.push(history.current);history.current=history.undo.pop();applyHistory(history.current);}
function redo(){if(state.recording)return;if(!history.redo.length)return toast('やり直す操作がありません');history.undo.push(history.current);history.current=history.redo.pop();applyHistory(history.current);}
window.__subehaSaveAsset=async(id,file,type,name)=>{try{await idbPut('files',id,{blob:file,type,name});unsavedAssets.delete(id);}catch(e){unsavedAssets.add(id);throw e;}};
// Module scripts register in document order. Restore can finish before or after any of them.
const extensions=new Set();
function mountExtension(name, mount){
 const run=()=>{
  if(extensions.has(name))return;
  extensions.add(name);
  try{mount();}catch(error){
   console.error('[CUT] '+name,error);
   toast(name+'を開始できませんでした。ページを再読み込みしてください');
  }
 };
 if(bootstrapped)run();
 else window.addEventListener('subeha-cut-ready',run,{once:true});
}
window.__subehaCut={get ready(){return bootstrapped;},mountExtension,state,canvas,ctx,buildAsset,seek,save,refreshAll,refreshTimeline,draw,selectedClip,updateClip,setPanel,renderHooks,sourceFrameHooks,toast,newID,assetOf,undo,redo,duration,locate,spans,renderBaseClip,getAudioGraph:()=>{audioReady();return {audioCtx,mixer};},loadProjectSnapshot,setRatio};
async function init(){
 bind();setRatio('9:16');setPanel('clips',false);
 const shell=document.querySelector('.tools-shell');
 shell.insertAdjacentHTML('afterbegin','<button type="button" id="pro-close-native" class="pro-close-native" aria-label="編集パネルを閉じる">×</button>');
 $('pro-close-native').onclick=()=>shell.classList.remove('pro-visible');
 if('serviceWorker' in navigator && (location.protocol==='https:'||location.hostname==='localhost')){
  navigator.serviceWorker.register('./sw.js',{updateViaCache:'none'}).catch(e=>console.warn('Service worker',e));
 }
 await restore();
 bootstrapped=true;
 window.dispatchEvent(new Event('subeha-cut-ready'));
 requestAnimationFrame(animationLoop);
}
init().catch(fail);

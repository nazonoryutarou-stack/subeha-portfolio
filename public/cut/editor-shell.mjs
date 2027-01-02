import {MAGIC_MODES,magicEdit} from './magic-edit.mjs';
import {RAMP_PRESETS,makeSpeedRamp,rampPoints,rampDuration} from './speed-ramp.mjs';
/* SUBEHA CUT 1.0 — compact, content-first editor shell. Uses existing editor actions, no copied assets. */
const $=id=>document.getElementById(id);
const ICONS={
 cube:'<path d="M12 2 21 7v10l-9 5-9-5V7zM3 7l9 5 9-5M12 12v10"/>',
 home:'<path d="M3 11 12 3l9 8v9h-6v-6H9v6H3z"/>',
 magic:'<rect x="3" y="7" width="18" height="14" rx="2"/><path d="m4 7-1-4 4-1 2 5M12 7l-1-5 4-1 1 6M5 11h14M16 14l1.2 2.8L20 18l-2.8 1.1L16 22l-1.2-2.9L12 18l2.8-1.2z"/>' ,
 help:'<circle cx="12" cy="12" r="9"/><path d="M9 9a3 3 0 0 1 6 0c0 2-3 2-3 5"/><path d="M12 18h.01"/>',
 undo:'<path d="M9 7 4 12l5 5"/><path d="M5 12h9a6 6 0 0 1 6 6"/>',
 redo:'<path d="m15 7 5 5-5 5"/><path d="M19 12h-9a6 6 0 0 0-6 6"/>',
 canvas:'<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M9 4v16"/>',
 overlay:'<rect x="3" y="3" width="13" height="13" rx="2"/><path d="M10 10h11v11H10z"/>',
 layers:'<path d="M4 6h16M4 12h16M4 18h16"/><rect x="5" y="3" width="14" height="4" rx="1"/><rect x="5" y="10" width="14" height="4" rx="1"/><rect x="5" y="17" width="14" height="4" rx="1"/>',
 text:'<path d="M4 6h16M12 6v13M8 19h8"/>',
 captions:'<rect x="2.5" y="5" width="19" height="14" rx="2"/><path d="M6 10h12M6 14h8"/>',
 audio:'<path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/>',
 filters:'<circle cx="12" cy="12" r="8"/><path d="M12 4a8 8 0 0 1 0 16 8 8 0 0 1 0-16Z"/><path d="M12 4c-2 5-2 11 0 16"/>',
 effect:'<path d="m12 2 1.8 6.2L20 10l-6.2 1.8L12 18l-1.8-6.2L4 10l6.2-1.8zM19 18l.7 2.3L22 21l-2.3.7L19 24l-.7-2.3L16 21l2.3-.7z"/>',
 template:'<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 10h18M10 10v11M3 6h.1M7 6h.1"/>',
 more:'<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>',
 split:'<circle cx="7" cy="18" r="3"/><circle cx="17" cy="18" r="3"/><path d="M9 15 20 4M15 15 4 4"/>',
 speed:'<path d="M5 17a9 9 0 1 1 14 0M12 13l4-5"/>',
 volume:'<path d="M4 10h4l5-4v12l-5-4H4zM16 9a5 5 0 0 1 0 6"/>',
 mute:'<path d="M4 10h4l5-4v12l-5-4H4zM16 10l5 5m0-5-5 5"/>',
 crop:'<path d="M6 2v15h15M2 6h15v15"/>',
 adjust:'<path d="M4 5h16M4 12h16M4 19h16"/><circle cx="9" cy="5" r="2.5"/><circle cx="15" cy="12" r="2.5"/><circle cx="10" cy="19" r="2.5"/>',
 transitions:'<rect x="2" y="7" width="8" height="10" rx="1"/><rect x="14" y="7" width="8" height="10" rx="1"/><path d="m12 6-2 3 2 3 2-3z"/>',
 delete:'<path d="M4 7h16M10 4h4M7 7l1 14h8l1-14M10 11v7m4-7v7"/>',
 back:'<path d="m15 4-8 8 8 8"/>',
 key:'<path d="m12 2 8 10-8 10L4 12z"/>',
 save:'<path d="M12 3v13m-5-5 5 5 5-5M5 20h14"/>',
 duplicate:'<rect x="8" y="8" width="13" height="13" rx="2"/><path d="M5 16H3V3h13v2"/>',
 freeze:'<path d="M7 4v16M17 4v16"/>',
 brush:'<path d="m19 3 2 2-9 9-3-3zM10 14c-3 0-6 2-6 6 4 0 6-3 6-6z"/>',
 track:'<circle cx="12" cy="12" r="4"/><circle cx="12" cy="12" r="9"/><path d="M12 1v5M12 18v5M1 12h5M18 12h5"/>',
};
const svg=(key)=>`<svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">${ICONS[key]||ICONS.more}</svg>`;

function installShell(){
 if(!window.__subehaCut || !$('cut-touch-workspace') || document.body.classList.contains('leap-layout'))return;
 document.body.classList.add('leap-layout');
 const {state,refreshAll}=window.__subehaCut;
 const navigation=document.querySelector('.bottomnav');
 const stage=$('preview-stage');
 const transport=document.querySelector('.transport');
 // Restyle without replacing the existing playback/editor controls or their event handlers.
 document.querySelector('.brand').textContent='動画編集';
 $('new-project').innerHTML=svg('home');
 $('new-project').title='新しいプロジェクト';
 $('export-open').innerHTML=svg('save')+'<span>書き出す</span>';
 const help=document.createElement('button');help.className='leap-head-help';help.innerHTML=svg('help');help.type='button';help.setAttribute('aria-label','操作ガイド');
 $('new-project').after(help);
 const timecode=$('timecode');transport.insertBefore(timecode,$('play'));
 transport.append($('pro-fullscreen'));
 $('pro-fullscreen').innerHTML='<svg aria-hidden="true" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 10V4h6M14 4h6v6M20 14v6h-6M10 20H4v-6"/></svg>';
 $('play').setAttribute('title','再生・一時停止');
 const workspace=$('cut-touch-workspace');
 const timeline=workspace.querySelector('.cut-timeline-frame');
 const laneContainer=$('cut-timeline-content');
 // Overlay tracks sit above the main filmstrip; unused tracks take no space.
 const videoLane=$('cut-video-lane'),overlayLane=$('cut-overlay-lane'),effectLane=$('cut-effect-lane');
 videoLane.before(overlayLane,effectLane);
 const plus=document.createElement('button');plus.id='leap-add-media';plus.type='button';plus.className='leap-add-media';plus.textContent='＋';plus.title='クリップを追加';plus.setAttribute('aria-label','クリップを追加');plus.onclick=()=>$('file-picker').click();
 timeline.append(plus);
 const editingBar=document.createElement('div');editingBar.className='leap-editing-bar';editingBar.innerHTML=
 `<div class="leap-history"><button id="leap-undo" aria-label="元に戻す">${svg('undo')}</button><button id="leap-redo" aria-label="やり直す">${svg('redo')}</button></div><div class="leap-midtools"><button id="leap-split" aria-label="再生ヘッドで分割">${svg('split')}</button><button id="leap-key" aria-label="キーフレームを設定">${svg('key')}</button></div><button id="leap-zoom" aria-label="タイムラインの拡大率を変更">${svg('adjust')}</button>`;
 workspace.after(editingBar);
 // The default Videoleap-like shell hides the old workspace footer.
 // Move the full inventory trigger into the existing toolbar, not a new row.
 const layerTrigger=$('cut-layer-stack-open');
 if(layerTrigger)editingBar.querySelector('.leap-midtools').append(layerTrigger);
 $('leap-undo').onclick=()=>$('pro-undo')?.click();
 $('leap-redo').onclick=()=>$('pro-redo')?.click();
 $('leap-split').onclick=()=>$('split-clip')?.click();
 $('leap-key').onclick=()=>openTool('transform');
 $('leap-zoom').onclick=()=>$('cut-zoom-in')?.click();
 const toolstrip=document.createElement('div');toolstrip.className='leap-toolstrip';toolstrip.id='leap-toolstrip';navigation.append(toolstrip);
 toolstrip.addEventListener('click',event=>{
  if(!event.target.closest('.leap-tool'))return;
  $('cut-direct-close')?.click();
  $('cut-layer-stack-close')?.click();
  $('pro-close-native')?.click();
  $('pro-close')?.click();
  mini.hidden=true;sheet.hidden=true;
 },true);
 const mini=document.createElement('div');mini.id='leap-mini-sheet';mini.className='leap-mini-sheet';mini.hidden=true;$('app').append(mini);
 const sheet=document.createElement('div');sheet.id='leap-extras';sheet.className='leap-extras';sheet.hidden=true;
 sheet.innerHTML='<div class="leap-extras-head"><strong>すべてのツール</strong><button id="leap-extras-close" aria-label="閉じる">×</button></div><div id="leap-extras-grid"></div>';
 $('app').append(sheet);
 $('leap-extras-close').onclick=()=>{sheet.hidden=true;};
 const modeState={mode:'main',lastSelected:null};
 const clickNative=(kind,name)=>{const b=navigation.querySelector(`.nav-tab[data-${kind}="${name}"]`);if(!b)return false;b.click();return true;};
 function openTool(name){window.__subehaFXClose?.();mini.hidden=true;sheet.hidden=true;const kind=['text','audio','look','export','clips'].includes(name)?'tab':'pro';if(!clickNative(kind,name)){
  if(name==='templates' || name==='retouch' || name==='videoRetouch'){
   const b=name==='templates'?navigation.querySelector('[data-retouch=template]'):name==='retouch'?navigation.querySelector('[data-retouch=image]'):[...navigation.querySelectorAll('button')].find(b=>b.getAttribute('aria-label')?.includes('動画背景切り抜き'));
   if(b)b.click();else window.__subehaCut.toast('このツールは現在利用できません');
  }
 }}
 const make=(label,icon,onClick,id='')=>({label,icon,onClick,id});
 const general=[
  make('マジック編集','magic',()=>openMagicEdit()),
  make('オーバーレイ','overlay',()=>openTool('overlay')),
  make('テキスト','text',()=>{openTool('text');if(state.selectedText){$('text-content').focus();$('text-content').select();}}),
  make('オーディオ','audio',()=>openTool('audio')),
  make('フィルタ','filters',()=>window.__subehaFXOpen ? window.__subehaFXOpen('filters') : openTool('look')),
  make('調整','adjust',()=>window.__subehaFXOpen ? window.__subehaFXOpen('grade') : openTool('adjust')),
  make('エフェクト','effect',()=>window.__subehaFXOpen ? window.__subehaFXOpen('effects') : openTool('effects')),
  make('キャンバス','canvas',()=>openTool('canvas')),
  make('字幕','captions',()=>openTool('captions')),
  make('すべて','more',()=>openExtras()),
 ];
 function openMagicEdit(){
  window.__subehaFXClose?.();sheet.hidden=true;document.querySelector('.tools-shell')?.classList.remove('pro-visible');document.body.classList.remove('pro-open');
  mini.innerHTML='<header><button id="leap-magic-close" aria-label="閉じる">‹</button><strong>マジック編集</strong><span>✦</span></header><div class="leap-magic-info">映像にまとめて色彩・効果・場面転換を設定します。動画を生成するAIではありません。元の素材や音声は保持されます。</div><div id="leap-magic-row" class="leap-magic-row"></div>';
  mini.hidden=false;mini.querySelector('#leap-magic-close').onclick=()=>mini.hidden=true;
  const desc={film:'柔らかなディゾルブ、映画風の色調と周辺減光',rhythm:'短いワイプ、鮮やかな色と軽い色収差',memory:'ゆったりしたフェード、古いフィルムの質感'};
  for(const [key,mode] of Object.entries(MAGIC_MODES)){
    const b=document.createElement('button');b.innerHTML='<strong>'+mode.label+'</strong><small>'+desc[key]+'</small>';
    b.onclick=()=>{if(!state.project.clips.length){window.__subehaCut.toast('先に素材を読み込んでください');return;}
      const edited=magicEdit(state.project,key);state.project.clips=edited.clips;window.__subehaCut.save();window.__subehaCut.refreshAll();mini.hidden=true;window.__subehaCut.toast(mode.label+'の編集を適用しました。あとから個別変更・元に戻すことができます。');
    };mini.querySelector('#leap-magic-row').append(b);
  }
 }

 function openExtras(){
  window.__subehaFXClose?.();mini.hidden=true;
  // Audited editing categories. Original CG, engine-hub and voice-lab tools removed.
  const options=[
   make('オーバーレイ','overlay',()=>openTool('overlay')),
   make('テキスト','text',()=>openTool('text')),
   make('字幕','captions',()=>openTool('captions')),
   make('オーディオ','audio',()=>openTool('audio')),
   make('フィルタ','filters',()=>window.__subehaFXOpen?.('filters')),
   make('調整','adjust',()=>window.__subehaFXOpen?.('grade')),
   make('エフェクト','effect',()=>window.__subehaFXOpen?.('effects')),
   make('キャンバス','canvas',()=>openTool('canvas')),
   make('レイヤー','layers',()=>{sheet.hidden=true;window.__subehaLayersOpen?.();}),
   make('素材を探す','template',()=>{sheet.hidden=true;window.__subehaStockOpen?.();}),
   make('切り抜き','crop',()=>openTool('crop')),
   make('クロマキー','filters',()=>openTool('chroma')),
   make('トラッキング','track',()=>openTool('tracking')),
   make('キーフレーム','key',()=>openTool('transform')),
   make('トランジション','transitions',()=>openTool('transitions')),
   make('静止','freeze',()=>openTool('freeze')),
   make('保存','save',()=>{$('project-save')?.click();sheet.hidden=true;}),
   make('読み込み','save',()=>openTool('project')),
   make('書き出す','save',()=>openTool('export'))
  ];
  const grid=$('leap-extras-grid');grid.replaceChildren();
  for(const item of options){const b=document.createElement('button');b.type='button';b.innerHTML=svg(item.icon)+`<span>${item.label}</span>`;b.onclick=item.onClick;grid.append(b);}sheet.hidden=false;
 }
 function openClipControl(kind){
  window.__subehaFXClose?.();const clip=state.project.clips.find(c=>c.id===state.selectedClip);if(!clip){window.__subehaCut.toast('クリップを選択してください');return;}
  sheet.hidden=true;document.body.classList.remove('pro-open');document.querySelector('.tools-shell')?.classList.remove('pro-visible');
  const title=kind==='speed'?'速度':'音量';
  mini.innerHTML=`<header><button id="leap-mini-back" aria-label="閉じる">‹</button><strong>${title}</strong><button id="leap-mini-done">✓</button></header><div id="leap-mini-body"></div>`;mini.hidden=false;
  mini.querySelector('#leap-mini-back').onclick=mini.querySelector('#leap-mini-done').onclick=()=>{mini.hidden=true;};
  const body=mini.querySelector('#leap-mini-body');
  if(kind==='speed'){
   const choices=[.25,.5,.75,1,1.5,2,3,4];
   const row=document.createElement('div');row.className='leap-mini-options';
   for(const speed of choices){const b=document.createElement('button');b.textContent=speed+'×';b.className=(Number(clip.speed||1)===speed?'selected':'');b.onclick=()=>{apiUpdate(c=>{c.speed=speed;c.speedRamp=null;});row.querySelectorAll('button').forEach(x=>x.classList.toggle('selected',x===b));};row.append(b);}body.append(row);
   const hint=document.createElement('p');hint.textContent='一定速度か、速度ランプ（途中で加速・減速）を選べます。';body.append(hint);
    const ramp=document.createElement('section');ramp.className='leap-speed-ramp';
    const heading=document.createElement('h4');heading.textContent='速度ランプ — 途中で加速・減速';ramp.append(heading);
    const presets=document.createElement('div');presets.className='leap-speed-presets';ramp.append(presets);
    const detail=document.createElement('div');detail.className='leap-speed-control-points';ramp.append(detail);
    const durationText=document.createElement('p');durationText.className='leap-speed-length';ramp.append(durationText);
    const controls=document.createElement('p');controls.textContent='以下の5点の速度を調節できます。元動画を破壊せず、プレビューと書き出しへ反映されます。';ramp.append(controls);
    function paintRamp(){
     const current=state.project.clips.find(c=>c.id===clip.id)||clip;
     presets.querySelectorAll('button').forEach(b=>b.classList.toggle('selected',(current.speedRamp?.preset||'flat')===b.dataset.preset));
     detail.replaceChildren();const pts=rampPoints(current.speedRamp);
     if(!current.speedRamp){controls.hidden=true;durationText.textContent='一定速度：'+rampDuration(current).toFixed(2)+'秒';return;}
     controls.hidden=false;
     durationText.textContent='素材上の速度変化 ／ 編集後 '+rampDuration(current).toFixed(2)+'秒';
     for(const [i,point] of pts.entries()){
      const label=document.createElement('label');label.className='leap-speed-point';
      const title=document.createElement('span');title.textContent=Math.round(point.at*100)+'%';const output=document.createElement('output');output.textContent=point.speed.toFixed(2)+'×';
      const input=document.createElement('input');input.type='range';input.min='.25';input.max='4';input.step='.05';input.value=String(point.speed);
      input.setAttribute('aria-label','クリップ'+Math.round(point.at*100)+'%の速度');
      input.oninput=()=>{const speed=Number(input.value);output.textContent=speed.toFixed(2)+'×';
       apiUpdate(c=>{if(!c.speedRamp)c.speedRamp=makeSpeedRamp('hero');
        const points=rampPoints(c.speedRamp);if(points[i])points[i].speed=speed;
        c.speedRamp={preset:'custom',points};c.speed=1;});
       durationText.textContent='編集後 '+rampDuration(state.project.clips.find(c=>c.id===clip.id)||clip).toFixed(2)+'秒';
      };
      label.append(title,input,output);detail.append(label);
     }
    }
    for(const [key,preset] of Object.entries(RAMP_PRESETS)){
     const b=document.createElement('button');b.type='button';b.dataset.preset=key;b.textContent=preset.label;
     b.onclick=()=>{apiUpdate(c=>{c.speedRamp=key==='flat'?null:makeSpeedRamp(key);c.speed=1;});paintRamp();};
     presets.append(b);
    }
    body.append(ramp);paintRamp();
  }else{
   const label=document.createElement('label');label.className='leap-mini-volume';label.textContent='クリップ音量';
   const output=document.createElement('output');output.textContent=Math.round((clip.volume??1)*100)+'%';label.append(output);
   const range=document.createElement('input');range.type='range';range.min='0';range.max='200';range.step='1';range.value=Math.round((clip.volume??1)*100);range.oninput=()=>{output.textContent=range.value+'%';apiUpdate(c=>{c.volume=Number(range.value)/100;c.muted=false;});};label.append(range);body.append(label);
   const mute=document.createElement('button');mute.className='leap-mini-mute';mute.textContent=clip.muted?'ミュート解除':'ミュート';mute.onclick=()=>{apiUpdate(c=>{c.muted=!c.muted;});mute.textContent=clip.muted?'ミュート解除':'ミュート';};body.append(mute);
  }
 }
 function apiUpdate(fn){window.__subehaCut.updateClip(fn);}
 const clipTools=()=>[
  make('‹','back',()=>{modeState.mode='main';state.selectedClip=null;refreshAll();renderToolbar();}),
  make('トリミング','crop',()=>openTool('clips')),
  make('分割','split',()=>$('split-clip')?.click()),
  make('速度','speed',()=>openClipControl('speed')),
  make('音量','volume',()=>openClipControl('volume')),
  make('音声を分離','volume',()=>window.__subehaExtractAudio?.()),
  make('フィルタ','filters',()=>window.__subehaFXOpen?.('filters')),
  make('調整','adjust',()=>window.__subehaFXOpen?.('grade')),
  make('エフェクト','effect',()=>window.__subehaFXOpen?.('effects')),
  make('切り抜き','crop',()=>openTool('crop')),
  make('変形','canvas',()=>openTool('transform')),
  make('トランジション','transitions',()=>openTool('transitions')),
  make('複製','duplicate',()=>$('dup-clip')?.click()),
  make('削除','delete',()=>$('delete-clip')?.click()),
 ];
 const layerTools=()=>[
  make('‹','back',()=>{modeState.mode='main';renderToolbar();}),
  make('編集','overlay',()=>openTool('overlay')),
  make('フィルタ','filters',()=>window.__subehaSelectedLayerFX?.('filters')),
  make('調整','adjust',()=>window.__subehaSelectedLayerFX?.('grade')),
  make('レイヤー','layers',()=>window.__subehaLayersOpen?.()),
  make('マスク','brush',()=>{window.__subehaFXClose?.();mini.hidden=true;sheet.hidden=true;window.__subehaMaskOpen?.();}),
  make('クロマキー','filters',()=>openTool('chroma')),
  make('トラッキング','track',()=>openTool('tracking')),
 ];
 function renderToolbar(){
  const arr=modeState.mode==='clip'&&state.selectedClip?clipTools():modeState.mode==='layer'?layerTools():general;
  const current=toolstrip.dataset.mode;
  const key=modeState.mode==='clip'&&state.selectedClip?'clip':modeState.mode==='layer'?'layer':'main';
  if(current===key && toolstrip.childElementCount===arr.length)return;
  toolstrip.dataset.mode=key;toolstrip.replaceChildren();
  for(const item of arr){const b=document.createElement('button');b.type='button';b.className='leap-tool';b.innerHTML=svg(item.icon)+`<span>${item.label}</span>`;b.setAttribute('aria-label',item.label);b.onclick=item.onClick;toolstrip.append(b);}
  toolstrip.scrollLeft=0;
 }
 let lastTextSelection=state.selectedText||null;
 function refreshMode(){
  // A newly selected text block (timeline or preview) must not leave the clip toolbar up:
  // its 削除 would remove the clip that is still selected underneath.
  if(state.selectedText&&state.selectedText!==lastTextSelection&&modeState.mode==='clip')modeState.mode='main';
  lastTextSelection=state.selectedText||null;
  if(modeState.mode==='clip'&&!state.selectedClip)modeState.mode='main';
  renderToolbar();
  const empty=!state.project.clips.length;
  $('leap-split').disabled=empty||!state.selectedClip;
  $('leap-key').disabled=empty||!state.selectedClip;
  plus.classList.toggle('leap-empty-add',empty);
 }
 timeline.addEventListener('click',e=>{
  if(e.target.closest('[data-clip-id]')){modeState.mode='clip';requestAnimationFrame(refreshMode);}
  else if(e.target.closest('[data-layer-id]')){modeState.mode='layer';requestAnimationFrame(refreshMode);}
  else if(e.target.closest('[data-effect-id]')){modeState.mode='clip';requestAnimationFrame(refreshMode);}
  else if(e.target.closest('[data-audio-id]')){modeState.mode='main';requestAnimationFrame(refreshMode);}
  else if(e.target.closest('[data-timed-kind]')){modeState.mode='main';requestAnimationFrame(refreshMode);}
 });
 window.addEventListener('subeha-cut-change',()=>requestAnimationFrame(refreshMode));
 help.onclick=()=>{sheet.hidden=false;const grid=$('leap-extras-grid');grid.innerHTML='<p class="leap-guide">動画を左右にスワイプして再生位置を動かせます。端を動かすと長さを変更できます。削除したい素材は長押ししてゴミ箱に入れます。2本指で時間軸を拡大できます。</p>';};
 document.addEventListener('keydown',e=>{if(e.key==='Escape'){mini.hidden=true;sheet.hidden=true;document.body.classList.remove('pro-open');document.querySelector('.tools-shell').classList.remove('pro-visible');}});
 renderToolbar();refreshMode();
}
window.__subehaCut.mountExtension('編集ツールバー',()=>{
 if(!$('cut-touch-workspace')||!$('pro-drawer'))return;
 installShell();
});

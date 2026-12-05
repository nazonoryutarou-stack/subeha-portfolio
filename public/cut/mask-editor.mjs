import {maskSettings} from './compositor.mjs';
import {canvasToMask,maskToCanvas,maskDrag,maskHandle} from './mask-geometry.mjs';
/* The SVG and its controls are editor-only. Project data changes only on confirm. */
export function mountMaskEditor({state,canvas,stage,getLayer,getBox,draw,commit,onClose,toast}){
 const ns='http://www.w3.org/2000/svg';
 const host=document.createElement('div');host.id='cut-mask-editor';host.hidden=true;
 const svg=document.createElementNS(ns,'svg');svg.setAttribute('aria-label','マスクの直接編集');
 const bar=document.createElement('div');bar.className='cut-mask-bar';
 bar.innerHTML='<button data-mask-action="cancel">取消</button><button data-mask-action="undo">1点戻す</button><button data-mask-action="clear">描き直す</button><span role="status"></span><button data-mask-action="done">✓ 確定</button>';
 host.append(svg,bar);stage.append(host);
 let session=null,gesture=null,lastLayout='';
 const button=k=>bar.querySelector('[data-mask-action="'+k+'"]');
 const status=bar.querySelector('[role="status"]');
 const node=(tag,attrs)=>{const el=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))el.setAttribute(k,String(v));svg.append(el);return el;};
 function valid(){return session&&getLayer()===session.layer&&!state.recording&&!state.playing&&state.current>=session.start&&state.current<=session.end;}
 function finish(ok,reopen=true){
  if(!session)return;
  if(ok&&session.draft.mask==='polygon'&&session.draft.points.length<3){toast('輪郭には3点以上必要です');return;}
  const s=session;session=null;gesture=null;host.hidden=true;
  if(ok&&getLayer()===s.layer&&!state.recording)commit(s.draft);
  draw();onClose(ok,reopen);
 }
 function layout(){
  if(!session)return;
  if(!valid()){finish(false,false);return;}
  const r=canvas.getBoundingClientRect(),parent=stage.getBoundingClientRect(),b=getBox(getLayer());
  if(!b||r.width<2||r.height<2)return;
  const signature=JSON.stringify([r.left,r.top,r.width,r.height,parent.left,parent.top,canvas.width,canvas.height,b,session.draft]);
  if(signature===lastLayout)return;lastLayout=signature;
  Object.assign(svg.style,{left:(r.left-parent.left)+'px',top:(r.top-parent.top)+'px',width:r.width+'px',height:r.height+'px'});
  svg.setAttribute('viewBox','0 0 '+canvas.width+' '+canvas.height);svg.replaceChildren();
  const unit=canvas.width/r.width,handleRadius=15*unit;
  if(session.draft.mask==='polygon'){
   const points=session.draft.points.map(p=>maskToCanvas(p,b));
   if(points.length)node(points.length>=3?'polygon':'polyline',{points:points.map(p=>p.x+','+p.y).join(' '),class:'cut-mask-outline'});
   for(const p of points)node('circle',{cx:p.x,cy:p.y,r:4*unit,class:'cut-mask-point'});
   status.textContent=points.length+'点';button('undo').hidden=false;button('clear').hidden=false;button('undo').disabled=!points.length;button('clear').disabled=!points.length;button('done').disabled=points.length<3;
  }else{
   const g=maskSettings(session.draft),c=maskToCanvas(g,b),angle=b.rotation+g.angle;
   const attrs={transform:'translate('+c.x+' '+c.y+') rotate('+angle+')',class:'cut-mask-outline','data-mask-mode':'move'};
   if(session.draft.mask==='box')node('rect',{...attrs,x:-g.width*b.w/2,y:-g.height*b.h/2,width:g.width*b.w,height:g.height*b.h});
   else node('ellipse',{...attrs,cx:0,cy:0,rx:g.width*b.w/2,ry:g.height*b.h/2});
   for(const [mode,x,y] of [['resize',1,1],['rotate',0,-1]]){
    const p=maskHandle(g,b,x,y);
    node('circle',{cx:p.x,cy:p.y,r:handleRadius,class:'cut-mask-handle','data-mask-mode':mode});
    node('text',{x:p.x,y:p.y+5*unit,'font-size':15*unit,'text-anchor':'middle',class:'cut-mask-symbol'},mode);
    svg.lastChild.textContent=mode==='resize'?'↘':'⟳';
   }
   status.textContent='指で移動・拡縮・回転';button('undo').hidden=true;button('clear').hidden=true;button('done').disabled=false;
  }
 }
 const pos=e=>{const r=svg.getBoundingClientRect();return {x:(e.clientX-r.left)*canvas.width/r.width,y:(e.clientY-r.top)*canvas.height/r.height};};
 svg.addEventListener('pointerdown',e=>{
  if(!valid()||!e.isPrimary||gesture)return;e.preventDefault();e.stopPropagation();
  const b=getBox(getLayer());if(!b)return;
  const p=pos(e);
  gesture={id:e.pointerId,mode:session.draft.mask==='polygon'?'point':e.target.dataset.maskMode||null,from:p,box:b,initial:maskSettings(session.draft),clientX:e.clientX,clientY:e.clientY};
  if(!gesture.mode){gesture=null;return;}svg.setPointerCapture(e.pointerId);
 });
 svg.addEventListener('pointermove',e=>{
  if(!gesture||gesture.id!==e.pointerId||gesture.mode==='point'||!valid())return;e.preventDefault();
  session.draft.maskGeometry=maskDrag(gesture.initial,gesture.box,gesture.mode,gesture.from,pos(e));draw();layout();
 });
 function release(e){
  if(!gesture||gesture.id!==e.pointerId)return;const g=gesture;gesture=null;
  if(!valid())return;
  if(e.type!=='pointerup'){if(g.mode!=='point')session.draft.maskGeometry=g.initial;}
  else if(g.mode==='point'&&Math.hypot(e.clientX-g.clientX,e.clientY-g.clientY)<12){
   const p=canvasToMask(pos(e),g.box);
   if(p.x>=0&&p.x<=1&&p.y>=0&&p.y<=1&&session.draft.points.length<128)session.draft.points.push(p);
  }
  draw();layout();
 }
 for(const type of ['pointerup','pointercancel','lostpointercapture'])svg.addEventListener(type,release);
 button('cancel').onclick=()=>finish(false);button('done').onclick=()=>finish(true);
 button('undo').onclick=()=>{session?.draft.points.pop();draw();layout();};
 button('clear').onclick=()=>{if(session){session.draft.points=[];draw();layout();}};
 window.addEventListener('keydown',e=>{if(session&&e.key==='Escape'){e.preventDefault();finish(false);}});
 document.addEventListener('visibilitychange',()=>{if(document.hidden&&session)finish(false,false);});
 return {start(layer,kind){
  if(session)finish(false,false);
  if(state.recording||state.playing||layer.visible===false||state.current<layer.start||state.current>layer.start+layer.duration){toast('素材が表示される位置で停止してから編集してください');return false;}
  if(!getBox(layer))return false;
  const draft={mask:kind,maskGeometry:{...maskSettings(layer)},points:kind==='polygon'?(layer.mask==='polygon'?(layer.points||[]).map(p=>({...p})):[]):[]};
  session={id:layer.id,layer,start:layer.start,end:layer.start+layer.duration,draft};lastLayout='';host.hidden=false;draw();layout();return true;
 },active:()=>!!session,preview:layer=>valid()&&session.layer===layer?{...layer,...session.draft,mask:session.draft.mask==='polygon'&&session.draft.points.length<3?'rect':session.draft.mask}:layer,tick:layout,cancel:()=>finish(false)};
}

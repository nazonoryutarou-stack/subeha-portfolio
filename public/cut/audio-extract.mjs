/* SUBEHA CUT: Extract — detach a video clip's sound into its own audio track (mute the clip). */
import {spans} from './transitions.mjs';
import {newID} from './timeline.mjs';

// Pure: returns {clips, track} or throws a user-facing message.
export function extractAudio(clips,clipId,{idFactory=newID,assetName=''}={}){
 const i=clips.findIndex(c=>c.id===clipId);const clip=clips[i];
 if(!clip)throw Error('先に動画クリップを選んでください');
 if(clip.type!=='video')throw Error('音声を分離できるのは動画クリップだけです');
 if(clip.reverse)throw Error('逆再生のクリップは音声を分離できません。逆再生を外してから試してください');
 if(clip.speedRamp||Math.abs((Number(clip.speed)||1)-1)>.001)throw Error('速度を変えたクリップは音声がずれるため分離できません。速度を1倍に戻してから試してください');
 if(clip.audioExtracted)throw Error('このクリップの音声はもう分離しています');
 const row=spans(clips)[i];
 const track={id:idFactory(),assetId:clip.assetId,start:+row.start.toFixed(3),duration:+(row.end-row.start).toFixed(3),offset:+(Number(clip.start)||0).toFixed(3),
  volume:Math.min(1,clip.muted?0.75:(clip.volume??1)),muted:false,fadeIn:0,fadeOut:0,role:'voice',fromClip:clip.id,label:'分離: '+(assetName||'動画の音声').slice(0,20)};
 const out=clips.map(c=>c.id===clipId?{...c,muted:true,audioExtracted:track.id}:c);
 return {clips:out,track};
}
const api=window.__subehaCut;
export function extractSelected(){
 if(!api)return;
 if(api.state.recording)return;
 try{
  const clip=api.selectedClip();
  const r=extractAudio(api.state.project.clips,clip?.id,{assetName:clip&&api.state.assets.get(clip.assetId)?.name});
  api.state.project.clips=r.clips;(api.state.project.audioTracks||=[]).push(r.track);
  api.save();api.refreshAll();window.dispatchEvent(new Event('subeha-cut-change'));
  api.toast('音声を別のトラックに分離しました。音声の段で、消す・動かす・差し替えができます');
  return r.track;
 }catch(e){api.toast(e.message);return null;}
}
if(api)window.__subehaExtractAudio=extractSelected;

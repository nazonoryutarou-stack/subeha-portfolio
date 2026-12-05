/* Export sessions own only their canvas and cloned mixer tracks. */
export function attachMixerTracks(stream,mixer){
 const clones=[];
 try{
  for(const track of mixer?.stream?.getAudioTracks()||[]){
   if(track.readyState==='ended')throw Error('音声ミキサーを再起動してください');
   const clone=track.clone();clones.push(clone);stream.addTrack(clone);
  }
  return clones;
 }catch(error){for(const t of clones)try{t.stop();}catch{}throw error;}
}
export function stopExportTracks(stream){
 for(const track of stream?.getTracks()||[])try{track.stop();}catch{}
}
export function activeExport(session,current){
 return !!session&&session===current&&!session.finished&&!session.canceled&&!session.failed;
}
export function stopSessionRecorder(session){
 const recorder=session?.recorder;
 if(recorder&&['recording','paused'].includes(recorder.state)){recorder.stop();return true;}
 return false;
}
export function exportFrameGap(previous,next,limit=2000){
 return Number.isFinite(previous)&&Number.isFinite(next)&&next-previous>limit;
}
export function createExportRecorder(Recorder,stream,types,options){
 let lastError;
 for(const type of types){
  try{return {recorder:new Recorder(stream,{...options,mimeType:type}),type};}
  catch(error){lastError=error;}
 }
 throw lastError||Error('利用できる動画形式がありません');
}

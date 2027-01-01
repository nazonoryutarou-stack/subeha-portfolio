/* Browser recorder settings. Frame rate and bitrate are requests, not hardware guarantees. */
export const EXPORT_PRESETS=Object.freeze({
  compact:{label:'軽量',fps:24,videoBitsPerSecond:1800000},
  standard:{label:'標準',fps:30,videoBitsPerSecond:4500000},
  high:{label:'高画質',fps:30,videoBitsPerSecond:9000000},
  smooth:{label:'滑らか',fps:60,videoBitsPerSecond:9000000}
});
// H.264/AAC first: plays on phones and uploads to SNS. 720x1280 needs level 3.1+, so try
// high/main profiles before baseline. A bare 'video/mp4' is last among MP4 types because
// Chrome may fill it with VP9/Opus, which many players and SNS reject.
// Output size relative to the editing canvas (720 wide for 9:16). Drawing code is proportional to canvas.width.
export const EXPORT_RESOLUTIONS=Object.freeze({
  hd:{label:'HD 720p',scale:1},
  fhd:{label:'フルHD 1080p',scale:1.5}
});
export function exportSize(width,height,resolution='hd'){
 const s=(EXPORT_RESOLUTIONS[resolution]||EXPORT_RESOLUTIONS.hd).scale;
 const even=v=>Math.max(2,Math.round(v*s/2)*2);
 return [even(width),even(height)];
}
export const RECORDER_TYPES=Object.freeze([
 'video/mp4;codecs="avc1.640028,mp4a.40.2"',
 'video/mp4;codecs="avc1.4D4028,mp4a.40.2"',
 'video/mp4;codecs="avc1.42E01F,mp4a.40.2"',
 'video/mp4;codecs="avc1.42E01E,mp4a.40.2"',
 'video/mp4;codecs=avc1,mp4a',
 'video/mp4;codecs=avc3,mp4a',
 'video/mp4',
 'video/webm;codecs=vp9,opus',
 'video/webm;codecs=vp8,opus',
 'video/webm'
]);
export function normalizeExportSettings(value={}){
 const key=value&&typeof value==='object'?value.preset:null;
 const preset=Object.hasOwn(EXPORT_PRESETS,key)?key:'standard';
 const resolution=Object.hasOwn(EXPORT_RESOLUTIONS,value?.resolution)?value.resolution:'hd';
 const scale=EXPORT_RESOLUTIONS[resolution].scale;
 // Keep quality per pixel: more pixels need more bits (capped for phone encoders).
 const videoBitsPerSecond=Math.min(20000000,Math.round(EXPORT_PRESETS[preset].videoBitsPerSecond*scale*scale));
 return {preset,...EXPORT_PRESETS[preset],videoBitsPerSecond,resolution,scale,format:['auto','mp4','webm'].includes(value?.format)?value.format:'auto',audioBitsPerSecond:128000};
}
export function supportedRecorderTypes(recorder,format='auto'){
 if(!recorder||typeof recorder.isTypeSupported!=='function')return [];
 const preferred=format==='webm'?[...RECORDER_TYPES.filter(t=>t.includes('webm')),...RECORDER_TYPES.filter(t=>t.includes('mp4'))]:RECORDER_TYPES;
 return preferred.filter(t=>{try{return recorder.isTypeSupported(t);}catch{return false;}});
}
export function supportedRecorderType(recorder,format='auto'){return supportedRecorderTypes(recorder,format)[0]||null;}
export function estimateBytes(seconds,settings){
 const s=normalizeExportSettings(settings);
 return Math.max(0,Number(seconds)||0)*(s.videoBitsPerSecond+s.audioBitsPerSecond)/8;
}
export function exportWarnings({seconds,clips=[],assets=[],fps=30,resolution='hd'}){
 const warnings=[];
 if(resolution==='fhd')warnings.push('フルHDは画面の約2.25倍の画素を描くため、端末によってはコマ落ちが増えます。書き出し後の報告でサイズと長さを確認してください');
 if(seconds>180)warnings.push('3分を超える動画はモバイルブラウザで書き出しが停止する恐れがあります');
 if(clips.some(c=>c.reverse))warnings.push('逆再生クリップは端末によりコマ落ち・重複フレームが起こります');
 if(clips.some(c=>c.transitionIn?.type&&c.transitionIn.type!=='none'))warnings.push('場面転換は2本同時デコードのため低速端末ではコマ落ちが起こります');
 if(fps===60)warnings.push('60fpsは要求値です。MediaRecorderが実際に60fpsを出力する保証はありません');
 if(assets.some(a=>a.type==='video'&&a.width*a.height>3840*2160))warnings.push('8K等の高解像度素材はメモリ不足の恐れがあります');
 return warnings;
}

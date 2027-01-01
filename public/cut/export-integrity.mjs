/* Inspect encoded output instead of trusting MediaRecorder's requested MIME.
 * This is a lightweight signature check, NOT full codec validation or transcoding.
 */
const letters = data => new TextDecoder('latin1').decode(data);
const EBML = [0x1a,0x45,0xdf,0xa3];
const formatFromBytes = bytes => {
 if(bytes.length >= 8 && letters(bytes.subarray(4,8)) === 'ftyp') return 'mp4';
 if(bytes.length >= 4 && EBML.every((b,i)=>bytes[i]===b))return 'webm';
 return null;
};
export function sniffEncodedBytes(firstBytes, extraBytes=new Uint8Array(), requestedMime=''){
 const first=firstBytes instanceof Uint8Array?firstBytes:new Uint8Array(firstBytes||[]);
 const end=extraBytes instanceof Uint8Array?extraBytes:new Uint8Array(extraBytes||[]);
 const container=formatFromBytes(first);
 const claimed=String(requestedMime).toLowerCase().includes('webm')?'webm':'mp4';
 const chosen=container||claimed;
 const text=(letters(first)+' '+letters(end));
 const matches=(keys)=>keys.some(k=>text.includes(k));
 let video='不明',audio='不明';
 if(matches(['avc1','avc3','V_MPEG4/ISO/AVC']))video='H.264';
 else if(matches(['hvc1','hev1','V_MPEGH/ISO/HEVC']))video='HEVC';
 else if(matches(['vp09','V_VP9','VP90']))video='VP9';
 else if(matches(['vp08','V_VP8','VP80']))video='VP8';
 else if(matches(['av01','V_AV1']))video='AV1';
 if(matches(['mp4a','A_AAC']))audio='AAC';
 else if(matches(['Opus','A_OPUS']))audio='Opus';
 else if(matches(['vorbis','A_VORBIS']))audio='Vorbis';
 return {
   container:chosen,detectedContainer:container,video,audio,extension:chosen,
   universallyCompatible:container==='mp4'&&video==='H.264'&&(audio==='AAC'||audio==='不明'),
   mimeMismatch:!!container&&container!==claimed,
 };
}
export async function inspectEncodedBlob(blob,recorderMime=''){
 if(!blob||typeof blob.slice!=='function')throw new Error('書き出したファイルがありません');
 const window=256*1024;
 const start=new Uint8Array(await blob.slice(0,Math.min(blob.size,window)).arrayBuffer());
 const end=blob.size>window?new Uint8Array(await blob.slice(Math.max(window,blob.size-window),blob.size).arrayBuffer()):new Uint8Array();
 return sniffEncodedBytes(start,end,recorderMime||blob.type);
}
export function exportNotice(info,requestedFormat='auto'){
 if(info.detectedContainer===null)return '動画の内部形式を確認できませんでした。再生できるか保存後に確かめてください。';
 if(info.container==='mp4'&&!info.universallyCompatible)return `MP4ファイルの中身は映像 ${info.video}／音声 ${info.audio}。端末やSNSによっては再生できません。`;
 if(info.container==='webm'&&requestedFormat==='mp4')return 'この端末ではMP4を書き出せずWebMで保存しました。';
 if(info.container==='webm')return 'WebM形式で保存しました。対応していないアプリでは再生できない場合があります。';
 return '動画の保存が完了しました。';
}

// Count the video frames actually written to the file (fragmented/regular MP4 or WebM).
// Reads only box/element headers with small slices, so large exports stay cheap on phones.
export async function countVideoFrames(blob){
 const read=async(pos,len)=>new Uint8Array(await blob.slice(pos,Math.min(blob.size,pos+len)).arrayBuffer());
 const head=await read(0,12);
 const isMp4=head.length>=8&&String.fromCharCode(...head.subarray(4,8))==='ftyp';
 const isWebm=head[0]===0x1a&&head[1]===0x45&&head[2]===0xdf&&head[3]===0xa3;
 if(isMp4)return countMp4(blob,read);
 if(isWebm)return countWebm(blob,read);
 return null;
}
const u32=(b,o)=>((b[o]<<24)>>>0)+(b[o+1]<<16)+(b[o+2]<<8)+b[o+3];
const fourcc=(b,o)=>String.fromCharCode(b[o],b[o+1],b[o+2],b[o+3]);
async function mp4Boxes(read,start,end){
 const out=[];let pos=start;
 while(pos+8<=end){
  const h=await read(pos,16);if(h.length<8)break;
  let size=u32(h,0),type=fourcc(h,4),hdr=8;
  if(size===1){size=u32(h,8)*4294967296+u32(h,12);hdr=16;}else if(size===0)size=end-pos;
  if(size<hdr)break;
  out.push({type,start:pos,body:pos+hdr,end:Math.min(end,pos+size)});pos+=size;
 }
 return out;
}
async function countMp4(blob,read){
 const top=await mp4Boxes(read,0,blob.size);
 let videoId=null,samples=0,fragmented=0;
 const moov=top.find(b=>b.type==='moov');
 if(moov)for(const trak of (await mp4Boxes(read,moov.body,moov.end)).filter(b=>b.type==='trak')){
  const kids=await mp4Boxes(read,trak.body,trak.end);
  const tkhd=kids.find(b=>b.type==='tkhd'),mdia=kids.find(b=>b.type==='mdia');if(!tkhd||!mdia)continue;
  const mk=await mp4Boxes(read,mdia.body,mdia.end),hdlr=mk.find(b=>b.type==='hdlr');if(!hdlr)continue;
  if(fourcc(await read(hdlr.body+8,4),0)!=='vide')continue;
  const t=await read(tkhd.body,24);videoId=t[0]===1?u32(t,20):u32(t,12);
  const minf=mk.find(b=>b.type==='minf');
  if(minf){const stbl=(await mp4Boxes(read,minf.body,minf.end)).find(b=>b.type==='stbl');
   if(stbl){const stsz=(await mp4Boxes(read,stbl.body,stbl.end)).find(b=>b.type==='stsz');if(stsz)samples=u32(await read(stsz.body+8,4),0);}}
 }
 for(const moof of top.filter(b=>b.type==='moof')){
  for(const traf of (await mp4Boxes(read,moof.body,moof.end)).filter(b=>b.type==='traf')){
   const kids=await mp4Boxes(read,traf.body,traf.end),tfhd=kids.find(b=>b.type==='tfhd');
   if(!tfhd||(videoId!==null&&u32(await read(tfhd.body+4,4),0)!==videoId))continue;
   for(const trun of kids.filter(b=>b.type==='trun'))fragmented+=u32(await read(trun.body+4,4),0);
  }
 }
 return fragmented||samples||null;
}
async function vint(read,pos,keepMarker=false){
 const b=await read(pos,8);if(!b.length)return null;
 let len=1,mask=0x80;while(len<=8&&!(b[0]&mask)){mask>>=1;len++;}
 if(len>8)return null;
 let v=keepMarker?b[0]:b[0]&(mask-1);for(let i=1;i<len;i++)v=v*256+b[i];
 const unknown=!keepMarker&&v===Math.pow(2,7*len)-1;
 return {value:v,len,unknown};
}
async function countWebm(blob,read){
 // EBML IDs: Segment 18538067, Tracks 1654AE6B, TrackEntry AE, TrackNumber D7, TrackType 83,
 // Cluster 1F43B675, SimpleBlock A3, BlockGroup A0, Block A1.
 const CONTAINERS=new Set([0x18538067,0x1654ae6b,0xae,0x1f43b675,0xa0]);
 let videoTrack=null,frames=0,entry={};const blocks=[];
 // Linear scan: step into containers (their children follow right away), skip leaf payloads.
 // This also copes with the unknown-size Segment/Cluster that live recorders write.
 let pos=0;
 while(pos<blob.size){
  const id=await vint(read,pos,true);if(!id)break;
  const size=await vint(read,pos+id.len);if(!size)break;
  const body=pos+id.len+size.len;
  if(CONTAINERS.has(id.value)){if(id.value===0xae)entry={};pos=body;continue;}
  if(size.unknown)break;
  if(id.value===0xd7||id.value===0x83){const b=await read(body,size.value);let v=0;for(const x of b)v=v*256+x;entry[id.value===0xd7?'n':'t']=v;if(entry.t===1&&entry.n)videoTrack=entry.n;}
  else if(id.value===0xa3||id.value===0xa1){const tn=await vint(read,body);if(tn)blocks.push(tn.value);}
  pos=body+size.value;
 }
 frames=videoTrack===null?blocks.length:blocks.filter(n=>n===videoTrack).length;
 return frames||null;
}

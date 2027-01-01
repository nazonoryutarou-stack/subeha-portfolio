import assert from 'node:assert/strict';
import {countVideoFrames} from '../export-integrity.mjs';
const box=(type,...kids)=>{const body=kids.reduce((a,k)=>[...a,...k],[]);const n=8+body.length;return [n>>>24&255,n>>16&255,n>>8&255,n&255,...[...type].map(c=>c.charCodeAt(0)),...body];};
const u32=v=>[v>>>24&255,v>>16&255,v>>8&255,v&255];
const full=(v=0)=>[v,0,0,0];
const tkhd=id=>box('tkhd',full(0),u32(0),u32(0),u32(id),u32(0),u32(0));
const hdlr=h=>box('hdlr',full(0),u32(0),[...h].map(c=>c.charCodeAt(0)),u32(0),u32(0),u32(0));
const trak=(id,h)=>box('trak',tkhd(id),box('mdia',hdlr(h)));
const traf=(id,n)=>box('traf',box('tfhd',full(0),u32(id)),box('trun',full(0),u32(n)));
const mp4=new Uint8Array([...box('ftyp',[...'isom'].map(c=>c.charCodeAt(0)),u32(0)),...box('moov',trak(1,'soun'),trak(2,'vide')),
 ...box('moof',traf(1,50),traf(2,30)),...box('mdat',u32(0)),...box('moof',traf(2,31),traf(1,40))]);
assert.equal(await countVideoFrames(new Blob([mp4])),61,'fragmented MP4: only the video track (id 2) is counted');
// WebM: EBML header, Segment(unknown size), Tracks{TrackEntry{TrackNumber 1,TrackType 1}}, Cluster(unknown){SimpleBlock x3 track1, x2 track2}
const el=(id,body)=>[...id,0x80|body.length,...body];
const sb=t=>el([0xa3],[0x80|t,0,0,0x80,1,2]);
const webm=new Uint8Array([...el([0x1a,0x45,0xdf,0xa3],[0x42,0x86,0x81,1]),0x18,0x53,0x80,0x67,0x01,0xff,0xff,0xff,0xff,0xff,0xff,0xff,
 ...el([0x16,0x54,0xae,0x6b],el([0xae],[...el([0xd7],[1]),...el([0x83],[1])])),0x1f,0x43,0xb6,0x75,0x01,0xff,0xff,0xff,0xff,0xff,0xff,0xff,
 ...sb(1),...sb(2),...sb(1),...sb(2),...sb(1)]);
assert.equal(await countVideoFrames(new Blob([webm])),3,'WebM with unknown-size segment/cluster');
assert.equal(await countVideoFrames(new Blob([new Uint8Array([1,2,3])])),null);
console.log('frame count tests PASS');

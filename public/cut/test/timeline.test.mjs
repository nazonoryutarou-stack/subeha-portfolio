import assert from 'node:assert/strict';
import {clipLength,duration,locate,splitAt,clampTime,RATIOS,formatClock,safeName} from '../timeline.mjs';
const clips=[{id:'1',start:2,end:10,speed:2},{id:'2',start:0,end:5,speed:1}];
assert.equal(clipLength(clips[0]),4);
assert.equal(duration(clips),9);
assert.equal(locate(clips,0).mediaTime,2);
assert.equal(locate(clips,1.5).mediaTime,5);
assert.equal(locate(clips,5).clip.id,'2');
assert.equal(locate(clips,5).mediaTime,1);
assert.equal(locate(clips,100).clip.id,'2');
assert.equal(locate([],1),null);
assert.equal(clampTime(999,clips),9);
assert.equal(formatClock(69.12),'01:09');
assert.equal(safeName('bad/name.mp4'),'bad_name.mp4');
assert.deepEqual(RATIOS['9:16'],[720,1280]);
assert.deepEqual(RATIOS['4:5'],[960,1200]);
assert.deepEqual(RATIOS['3:4'],[960,1280]);
assert.deepEqual(RATIOS['21:9'],[1260,540]);
const split=splitAt(clips,3);
assert.ok(split);
assert.equal(split.clips.length,3);
assert.equal(split.clips[0].end,8);
assert.equal(split.clips[1].start,8);
assert.equal(duration(split.clips),9);
assert.equal(splitAt(clips,0),null);
console.log('timeline tests: PASS');

{ // fitStillsToMarkers
 const {fitStillsToMarkers,duration:dur}=await import('../timeline.mjs');
 const {spans:sp}=await import('../transitions.mjs');
 const img=id=>({id,type:'image',start:0,end:3,speed:1});
 const vid={id:'v',type:'video',start:1,end:3,speed:1};
 const r=fitStillsToMarkers([img('a'),img('b'),vid,img('c')],[{time:1.5},{time:2.5},{time:9.0}]);
 const rows=sp(r.clips);
 assert.ok(Math.abs(rows[1].start-1.5)<.001,'b starts on marker 1');
 assert.ok(Math.abs(rows[2].start-2.5)<.001,'video starts on marker 2');
 assert.ok(Math.abs(rows[2].end-4.5)<.001,'video keeps its 2s trim');
 assert.ok(Math.abs(rows[3].end-9.0)<.001,'c ends on marker 3');
 assert.equal(r.matched,3);
 // transition overlap still lands the cut on the marker
 const t=[img('a'),{...img('b'),transitionIn:{type:'dissolve',duration:.5}}];
 const rt=sp(fitStillsToMarkers(t,[2]).clips);
 assert.ok(Math.abs(rt[1].start-2)<.001,'cut lands on marker with dissolve');
 // markers run out: later stills keep length
 const rk=fitStillsToMarkers([img('a'),img('b')],[1]);assert.equal(rk.skipped,1);assert.equal(rk.clips[1].end,3);
 assert.throws(()=>fitStillsToMarkers([img('a')],[]));
 assert.ok(dur(r.clips)>0);
 console.log('fitStillsToMarkers PASS');
}

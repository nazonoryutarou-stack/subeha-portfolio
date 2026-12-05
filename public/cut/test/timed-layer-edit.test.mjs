import assert from 'node:assert/strict';
import {timedRange,editTimedRange} from '../touch-edit.mjs';
const edit=(row,kind,mode,delta,total=10,source=Infinity,points=[],tol=0)=>editTimedRange(row,kind,mode,delta,total,source,points,tol);
const audio={start:2,duration:3,offset:1};
assert.deepEqual(edit(audio,'audio','left',1,10,8),{start:3,duration:2,offset:2});
assert.deepEqual(edit(audio,'layer','left',-3,10,8),{start:1,duration:4,offset:0});
assert.deepEqual(edit(audio,'audio','right',10,20,8),{start:2,duration:7});
assert.deepEqual(edit({start:2,end:4},'caption','move',10,8),{start:6,end:8});
assert.deepEqual(edit({start:2,duration:3},'text','move',-4),{start:0,duration:3});
assert.deepEqual(edit({start:2,end:4},'caption','left',1),{start:3,end:4});
assert.deepEqual(edit(audio,'audio','move',2,10,8),{start:4,duration:3});
assert.deepEqual(audio,{start:2,duration:3,offset:1});
assert.deepEqual(timedRange({start:1,end:3},'caption'),{start:1,end:3});
assert.deepEqual(timedRange({start:1,duration:3},'text'),{start:1,end:4});
const row={start:2,duration:3};
for(const [delta,points,expect] of [[.93,[3],3],[.94,[6],3],[.92,[3,5.94],2.94],[.9,[],2.9]]){
 assert.ok(Math.abs(edit(row,'text','move',delta,12,Infinity,points,.15).start-expect)<1e-8);
}
assert.ok(Math.abs(edit(row,'text','right',-100).duration-.08)<1e-8);
assert.equal(edit(row,'text','right',100,10).duration,8);
assert.equal(edit({start:0,duration:2,offset:0},'layer','left',-4,10,8).start,0);
console.log('timed layer range tests PASS');

assert.deepEqual(edit({start:12,end:14},'caption','right',-30,10),{start:12,end:12.08});
assert.deepEqual(edit({start:12,duration:2,offset:2},'audio','right',-30,10,2),{start:12,duration:0});

import assert from 'node:assert/strict';
globalThis.window=globalThis.window||{};
const {thinBeats}=await import('../beat-markers.mjs');
assert.deepEqual(thinBeats([1,2,3,4,5,6],2),[1,3,5]);
assert.deepEqual(thinBeats([1,2,3,4,5,6],4),[1,5]);
assert.deepEqual(thinBeats([1,2,3],1),[1,2,3]);
assert.deepEqual(thinBeats([1,2,3,4],2,1),[2,4]);
console.log('beat markers tests PASS');

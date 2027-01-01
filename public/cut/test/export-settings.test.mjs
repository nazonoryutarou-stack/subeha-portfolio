import assert from 'node:assert/strict';
import {normalizeExportSettings,supportedRecorderType,estimateBytes,exportWarnings} from '../export-settings.mjs';
assert.equal(normalizeExportSettings().fps,30);
assert.equal(normalizeExportSettings({preset:'smooth'}).fps,60);
assert.equal(normalizeExportSettings({preset:'unknown'}).preset,'standard');
assert.equal(supportedRecorderType({isTypeSupported:t=>t==='video/webm'}),'video/webm');
assert.equal(supportedRecorderType(null),null);
assert.ok(estimateBytes(10,{preset:'high'})>estimateBytes(10,{preset:'compact'}));
assert.ok(exportWarnings({seconds:200,clips:[{reverse:true},{transitionIn:{type:'dissolve'}}],fps:60}).length>=4);
// H.264 variants win over a bare video/mp4 (which Chrome may fill with VP9/Opus).
assert.equal(supportedRecorderType({isTypeSupported:t=>t==='video/mp4'||t==='video/mp4;codecs=avc1,mp4a'}),'video/mp4;codecs=avc1,mp4a');
assert.equal(supportedRecorderType({isTypeSupported:t=>t.includes('avc1.640028')||t==='video/mp4'}),'video/mp4;codecs="avc1.640028,mp4a.40.2"');
assert.equal(supportedRecorderType({isTypeSupported:t=>t==='video/mp4'}),'video/mp4');
console.log('export settings tests PASS');

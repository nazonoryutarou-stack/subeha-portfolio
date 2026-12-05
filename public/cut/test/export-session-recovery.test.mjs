import assert from 'node:assert/strict';
import {attachMixerTracks,stopExportTracks,activeExport,stopSessionRecorder,exportFrameGap,createExportRecorder} from '../export-session.mjs';
import {supportedRecorderTypes} from '../export-settings.mjs';
import {projectAssetIds,remapProjectAssets,missingProjectAssets} from '../project-archive.mjs';

const root={readyState:'live',stopped:false,stop(){this.stopped=true},clone(){return {stopped:false,stop(){this.stopped=true}}}};
const mixer={stream:{getAudioTracks:()=>[root]}};
const makeStream=()=>({tracks:[],getTracks(){return this.tracks},addTrack(t){this.tracks.push(t)}});
for(let i=0;i<2;i++){
 const stream=makeStream(),clones=attachMixerTracks(stream,mixer);
 stopExportTracks(stream);
 assert.equal(root.stopped,false);
 assert.equal(clones[0].stopped,true);
}
const session={};
assert.ok(activeExport(session,session));
assert.equal(activeExport(session,{}),false);
session.canceled=true;
assert.equal(activeExport(session,session),false);
let stopped=0;
session.recorder={state:'paused',stop(){stopped++;this.state='inactive'}};
assert.ok(stopSessionRecorder(session));
assert.equal(stopSessionRecorder(session),false);
assert.equal(stopped,1);
assert.ok(exportFrameGap(10,2500));
assert.equal(exportFrameGap(null,2500),false);
assert.equal(exportFrameGap(10,20),false);
class Recorder{constructor(stream,options){if(options.mimeType==='bad')throw Error('unsupported');this.type=options.mimeType}}
assert.equal(createExportRecorder(Recorder,makeStream(),['bad','good'],{}).type,'good');
assert.ok(supportedRecorderTypes({isTypeSupported:()=>true},'webm')[0].includes('webm'));

const project={clips:[{assetId:'a'}],cgScenes:[{modelAssetId:'m',lipSyncAssetId:'v'}],editBranches:[{snapshot:{clips:[{assetId:'b'}],music:{assetId:'v'},stockCredits:[{assetId:'old'}]}}]};
const ids=new Map([['a','A'],['b','B'],['m','M'],['v','V']]);
assert.deepEqual(projectAssetIds(project),['a','m','v','b']);
const restored=remapProjectAssets(project,ids);
assert.equal(restored.editBranches[0].snapshot.clips[0].assetId,'B');
assert.equal(restored.editBranches[0].snapshot.music.assetId,'V');
assert.equal(restored.cgScenes[0].lipSyncAssetId,'V');
assert.equal(restored.editBranches[0].snapshot.stockCredits[0].assetId,null);
assert.equal(project.clips[0].assetId,'a');
assert.deepEqual(missingProjectAssets(project,new Map([['a',{}]])),['m','v','b']);
assert.throws(()=>remapProjectAssets(project,new Map()),/素材/);
console.log('export and project recovery tests PASS');

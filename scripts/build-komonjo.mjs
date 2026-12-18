import {imageIndex} from './komonjo-images.mjs';
import {readFileSync, writeFileSync, mkdtempSync, rmSync, mkdirSync, existsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname, join, resolve} from 'node:path';
import {execFileSync} from 'node:child_process';
import {revision, norm, folder, findPages} from '../public/komonjo/corpus.mjs';

const read = path => JSON.parse(readFileSync(path,'utf8'));
const write = (path,data) => writeFileSync(path,JSON.stringify(data));
const target=process.argv[2] || 'public/komonjo/data.json';
const root=dirname(target);
const catalog=read(join(root,'catalog/index.json'));
const docs=catalog.parts.flatMap(name => read(join(root,'catalog',name)).documents);
if (docs.length!==catalog.documentCount || new Set(docs.map(d=>d.id)).size!==docs.length ||
    docs.reduce((sum,d)=>sum+d.pageCount,0)!==catalog.totalPages || read(target).documents.length) {
  throw Error('Unexpected catalog or non-catalog records. Check the publication policy.');
}
for (const d of docs) {
  if(!/^[a-zA-Z0-9_-]+$/.test(d.projectId) || !/^[a-f0-9]{32}$/i.test(d.id) ||
    !Number.isSafeInteger(d.pageCount) || d.pageCount<1) throw Error('Invalid catalog row: '+d.id);
}
// The two existing deploy jobs share a single corpus hosted on Pages.
// No deploy credentials, source checkout or private drafts go into the output.
const local=process.argv[3];
if (!local && !resolve(root).endsWith('/_site/komonjo')) {
  console.log('Catalog checked. Using the shared Pages index.', docs.length, catalog.totalPages);
  process.exit(0);
}
const temp=mkdtempSync(join(tmpdir(),'komonjo-'));
try {
  if (!local) {
    const git=(...args)=>execFileSync('git',args,{cwd:temp,timeout:180000,stdio:'inherit'});
    git('init','-q');
    git('fetch','-q','--depth=1','https://github.com/yuta1984/honkoku-data.git',revision);
    git('checkout','-q',revision,'--','v3');
  }
  const dest=join(root,folder);
  mkdirSync(dest,{recursive:true});
  imageIndex(docs,local||temp,dest);
  const index={revision, source:'https://github.com/yuta1984/honkoku-data/tree/'+revision+'/v3', attribution:'みんなで翻刻 contributors（頁別の翻刻をJSON化し、検索用に正規化・索引化）', license:'https://creativecommons.org/licenses/by-sa/4.0/', ids:docs.map(d=>d.id), offsets:[], packs:[], missing:[], empty:0, bytes:0};
  const buckets=Array.from({length:256},()=>new Map());
  let pos=0,pack=[],size=0;
  function flush() {
    index.packs.push(index.offsets.length-pack.length);
    write(join(dest,'p'+(index.packs.length-1)+'.json'),pack);
    size=0; pack=[];
  }
  const decoder=new TextDecoder('utf-8',{fatal:true});
  for(const d of docs) {
    for(let page=1;page<=d.pageCount;page++) {
      const file=join(local||temp,'v3',d.projectId,d.id,String(page).padStart(3,'0')+'.txt');
      const raw=existsSync(file)?decoder.decode(readFileSync(file)):null;
      if(raw===null) index.missing.push(index.offsets.length);
      else if(!raw.trim()) index.empty++;
      pack.push(raw);
      size+=Buffer.byteLength(raw||'');
      index.offsets.push(pos);
      for(const c of norm(raw||'')) {
        const bucket=buckets[c.codePointAt(0)%256];
        let row=bucket.get(c);
        if(!row) { row={last:0,bytes:[]}; bucket.set(c,row); }
        let delta=pos-row.last;
        row.last=pos++;
        while(delta>=128){row.bytes.push(128+delta%128);delta=Math.floor(delta/128);}
        row.bytes.push(delta);
      }
      pos++;
      if(size>=300000) flush();
    }
  }
  if(pack.length) flush();
  if(index.missing.length===index.offsets.length) throw Error('No corpus data');
  for(const [i,bucket] of buckets.entries()) {
    const out=Object.create(null);
    for (const [c,row] of bucket) out[c]=Buffer.from(row.bytes).toString('base64');
    write(join(dest,'i'+i+'.json'),out);
    bucket.clear();
  }
  for(const name of ['p','i']) {
    const count=name==='i'?256:index.packs.length;
    for(let i=0;i<count;i++) index.bytes+=readFileSync(join(dest,name+i+'.json')).length;
  }
  write(join(dest,'index.json'),index);
  const checks=['地','地震','大地震','年貢','米','江戸','奉申上候'];
  const expected=checks.map(()=>[]);
  for (const [i,start] of index.packs.entries()) {
    read(join(dest,'p'+i+'.json')).forEach((page,j)=>{
      const s=norm(page||'');
      checks.forEach((q,k)=>{ if(s.includes(q)) expected[k].push(start+j); });
    });
  }
  const hits={};
  for(const [k,q] of checks.entries()) {
    const pages=await findPages(q,index.offsets,name=>read(join(dest,name)));
    if (JSON.stringify(pages)!==JSON.stringify(expected[k])) throw Error('Search mismatch '+q);
    hits[q]=pages.length;
  }
  console.log('KOMONJO_QA',JSON.stringify({revision,documents:docs.length,pages:index.offsets.length,
    missing:index.missing.length,empty:index.empty,bytes:index.bytes,packs:index.packs.length,hits}));
  if (!local && process.env.GITHUB_ACTIONS && existsSync('/usr/bin/google-chrome')) {
    const {testLibrary}=await import('./test-komonjo.mjs');
    await testLibrary(root,temp);
  }
} finally { rmSync(temp,{recursive:true,force:true}); }

// Link to providers' images. Store only page references, never image bytes.
import {existsSync,readFileSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import assert from 'node:assert/strict';

function rows(file){
  if(!existsSync(file))return [];
  return readFileSync(file,'utf8').replace(/^\uFEFF/,'').trimEnd().split(/\r?\n/).map(s=>s.split('\t'));
}
function url(value){
  if(!/^https?:\/\//i.test(value))return '';
  try{
    const u=new URL(value);
    if(u.username||u.password||u.port)return '';
    u.protocol='https:';
    return u.href;
  }catch{return ''}
}

export function imageIndex(docs,source,dest){
  const projects=new Map(),shards=new Map();
  let total=0,linked=0,complete=0;
  for(const d of docs){
    const dir=join(source,'v3',d.projectId);
    if(!projects.has(dir)){
      const [header=[],...records]=rows(join(dir,'info.tsv'));
      const col=header.indexOf('thumbnail');
      projects.set(dir,new Map(records.map(row=>[row[0],url(row[col])])));
    }
    const pages=Array(d.pageCount).fill('');
    const [header=[],...files]=rows(join(dir,d.id,'info.tsv'));
    const col=header.indexOf('image');
    for(const row of files){
      const m=row[0].match(/^(\d+)\.txt$/);
      if(!m||+m[1]<1||+m[1]>d.pageCount)continue;
      const idx=+m[1]-1;
      if(pages[idx])throw Error('Duplicate page reference '+d.id);
      pages[idx]=url(row[col]);
    }
    total+=pages.length;linked+=pages.filter(Boolean).length;
    if(pages.every(Boolean))complete++;
    const name='images-'+d.id.slice(0,2).toLowerCase()+'.json';
    if(!shards.has(name))shards.set(name,{});
    shards.get(name)[d.id]={pages,preview:d.pageCount===1?projects.get(dir).get(d.id)||'':''};
  }
  for(const [name,chunk] of shards){
    writeFileSync(join(dest,name),JSON.stringify(chunk));
    assert.deepEqual(JSON.parse(readFileSync(join(dest,name),'utf8')),chunk);
  }
  console.log('KOMONJO_IMAGE_REFERENCES',JSON.stringify({documents:docs.length,complete,total,linked,shards:shards.size}));
}

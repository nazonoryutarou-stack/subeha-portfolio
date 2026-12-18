// Positions are Unicode code points in the normalized text, with one unused
// position between pages. The original transcription is never normalized in storage.
export const revision = '1784a45287e53f57bd8f5b38d7519f7d87cc95f1';
export const folder = 'texts-' + revision.slice(0,10) + '-1';
export const norm = value => String(value).normalize('NFKC').toLowerCase().replace(/\s/gu,'');
export const shard = c => 'i' + (c.codePointAt(0) % 256) + '.json';

export function positions(encoded) {
  const src = atob(encoded), result = new Uint32Array(src.length);
  let n=0, value=0, shift=0;
  for(let i=0;i<src.length;i++) {
    const b=src.charCodeAt(i);
    value += (b&127) * 2**shift;
    if (b&128) shift+=7;
    else { result[n++]=value; shift=0; }
  }
  if(shift) throw Error('incomplete posting');
  return result.subarray(0,n);
}

export async function findPages(query, offsets, read) {
  const chars=Array.from(norm(query));
  if (!chars.length) return [];
  let candidates;
  // Fetch each letter's postings in turn. Only matching starts survive.
  for(let i=0;i<chars.length;i++) {
    const list = positions((await read(shard(chars[i])))[chars[i]] || '');
    if(!i) candidates=list;
    else {
      let j=0,n=0;
      for(const v of candidates) {
        while(j<list.length && list[j]<v+i) j++;
        if(list[j]===v+i) candidates[n++]=v;
      }
      candidates=candidates.subarray(0,n);
    }
    if(!candidates.length) return [];
  }
  let page=0;
  const pages=[];
  for(const v of candidates) {
    while(offsets[page+1]<=v) page++;
    if(pages.at(-1)!==page) pages.push(page);
  }
  return pages;
}

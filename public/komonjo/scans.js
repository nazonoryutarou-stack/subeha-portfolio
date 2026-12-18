// Keep provider identifiers, canvas order and filename sequence distinct.
// Do not infer the next scan's identifier from the previous one.
export function address(input) {
  if(typeof input!=='string'||!/^https?:\/\//i.test(input))return '';
  try{
    const u=new URL(input);
    if(u.username||u.password||u.port)return '';
    u.protocol='https:';
    if(u.hostname==='kotenseki.nijl.ac.jp')u.hostname='kokusho.nijl.ac.jp';
    if(u.hostname==='www.dl.ndl.go.jp')u.hostname='dl.ndl.go.jp';
    return u.href;
  }catch{return ''}
}
const list=x=>[x??[]].flat();
const id=x=>address(x?.id??x?.['@id']??x);
const unique=items=>[...new Set(items.filter(Boolean))];

function imageLinks(value,service=false,width=1600,v3=false) {
  const src=address(value);
  if(!src)return [];
  const pattern=/\/(?:info\.json|full\/(?:full|max|\d+,|,\d+|!?\d+,\d+)\/0\/(?:default|native)\.(?:jpg|png))$/i;
  if(!service&&!pattern.test(src))return [src];
  const root=src.replace(pattern,'').replace(/\/$/,'');
  const rendition=size=>root+'/full/'+size+'/0/default.jpg';
  return unique([rendition(Math.min(1600,Number(width)||1600)+','),
    !service&&!src.endsWith('/info.json')&&src,
    rendition(v3?'max':'full'),rendition('800,')]);
}
function bodyLinks(body){
  if(!body)return [];
  if(body.type==='Choice'||body['@type']==='oa:Choice')return list(body.default||body.items||body.item).flatMap(bodyLinks);
  if(body.source||body.full)return bodyLinks(body.source||body.full);
  if(body.format&&!body.format.startsWith('image/'))return [];
  const services=list(body.service||body.services)
    .filter(s=>!s?.type||/ImageService/.test(s.type))
    .flatMap(s=>imageLinks(id(s),true,body.width,s.type==='ImageService3'));
  return unique([...services,...imageLinks(id(body))]);
}
export function canvases(m){
  return (m.sequences?.[0]?.canvases||m.items||[]).map(c=>{
    const annos=[...list(c?.images),...list(c?.items).flatMap(x=>list(x?.items))];
    const links=annos.flatMap(a=>list(a?.resource||a?.body).flatMap(bodyLinks));
    return unique(links);
  });
}
export function scanOptions(rows,manifest,i,preview=''){
  const linked=imageLinks(rows[i]);
  const live=manifest[i]||[];
  // Different page counts may indicate covers or inserts. A recorded
  // page-specific URL takes precedence over an ordinal match.
  const preferred=(manifest.length!==rows.length||!live.length)?linked:live;
  const alternate=preferred===linked?live:linked;
  return unique([preferred[0],alternate[0],preferred[1],alternate[1],...preferred,...alternate,
    i===0?address(preview):'']);
}

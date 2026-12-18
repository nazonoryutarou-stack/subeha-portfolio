import {revision,folder,norm,findPages} from './corpus.mjs';

const $ = id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const number=n=>n.toLocaleString('ja-JP');
const urlBase=location.hostname.endsWith('.neocities.org')?
  'https://nazonoryutarou-stack.github.io/subeha-portfolio/komonjo/':'./';
const corpusRoot=new URL(urlBase+folder+'/',location.href);
const memory=new Map();
const get=(key,fallback)=>{try{return JSON.parse(localStorage.getItem('kb-'+key))??fallback}catch{return fallback}};
function set(key,value){try{localStorage.setItem('kb-'+key,JSON.stringify(value));return true}catch{return false}}
async function request(url,asText=false){
  const ctrl=new AbortController(),t=setTimeout(()=>ctrl.abort(),16000);
  try{
    const r=await fetch(url,{signal:ctrl.signal,credentials:'omit'});
    if(!r.ok)throw Error('HTTP '+r.status);
    return asText?await r.text():await r.json();
  }finally{clearTimeout(t)}
}
async function part(name){
  const url=new URL(name,corpusRoot);
  if(memory.has(name))return memory.get(name);
  const task=(async()=>{
    let cache;
    try {cache=await caches.match(url,{cacheName:folder})} catch {}
    if(cache)return cache.json();
    return request(url);
  })();
  if(memory.size>=10)memory.delete(memory.keys().next().value);
  memory.set(name,task);
  try{return await task}catch(e){memory.delete(name);throw e}
}
let docs=[],results=[],mode='catalog',limit=24,byId=new Map(),scope=false,query='',hits=null,seq=0;
let manifest,marks=get('marks',{}),last=get('last',null);
const colors=['#274863','#936039','#596b50','#83433c','#3b5353','#594c61'];
const choices=['institution','period','type','author'], filters=[...choices,'from','to'];
const picks=['C39FA4E630F5F3CE32DFBDBD62284FBA','D29EFF95875AB4AE4E11DE69F6C15B75','9A41F987D103EE1EE1C1C30EDE23DC05','F75A793C4680D6545CBAE882CEDF20DC','2D87700329F276F8941AF930B1CA26AB','01b8b30272c02b6bc164fb67aadc30e1','1e68b16ca6da95c8bfc525bcd62a269f','C474C3B0F9B28AAFE9A05B5395E74A6A'];
const simpleName=s=>s.replace(/([一-龠ァ-ヿ])\s*(?:\/ )?[A-Z].*$/,'$1');
const dateInfo=d=>(d.dateDisplay||d.period||'')+(d.dateCertainty==='inferred'?'（推定）':'');
const termsFor=d=>norm([d.title,d.reading,d.author,d.summary,d.type,d.period,d.sourceInstitution,d.projectId,d.year,d.dateDisplay,...d.tags||[]].join('|'));
const buildUrl=(d,p)=>'#remote-'+d.projectId+'-'+d.id+'?page='+p;
const entry=(d,p)=>'https://app.honkoku.org/transcription/'+d.id+'/'+p;
const rawUrl=(d,p)=>'https://raw.githubusercontent.com/yuta1984/honkoku-data/'+revision+'/v3/'+d.projectId+'/'+d.id+'/'+String(p).padStart(3,'0')+'.txt';
async function index(){
  if(manifest)return manifest;
  const m=await part('index.json');
  if(m.revision!==revision||m.ids.length!==docs.length||docs.some((d,i)=>d.id!==m.ids[i])||
     m.offsets.length!==docs.at(-1).start+docs.at(-1).pageCount)throw Error('catalog mismatch');
  manifest=m;
  $('coverage').textContent='索引の対象は '+number(m.offsets.length-m.missing.length)+' 頁です。うち '+number(m.empty)+' 頁は空白です。';
  return m;
}
async function read(d,p){
  const n=d.start+p-1;
  try{
    const m=await index();
    const pack=m.packs.findLastIndex(start=>start<=n);
    const raw=(await part('p'+pack+'.json'))[n-m.packs[pack]];
    if(typeof raw==='string')return raw;
  }catch{}
  return request(rawUrl(d,p),true);
}
function updateFilters(){
  for(const k of choices){
    const current=$(k).value;
    const values=[...new Set(docs.map(d=>d[k]).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'ja'));
    $(k).replaceChildren(new Option('すべて',''),...values.map(v=>new Option(v,v)));
    $(k).value=current;
  }
}
function resume(){
  const d=byId.get(last?.id);
  $('resume').hidden=!d;
  if(d){
    $('resume').href=buildUrl(d,last.p);
    $('resume').textContent='続きから読む　'+d.title+'　'+last.p+'頁 →';
  }
}
function markKey(d,p){return d.id+'-'+p}
function toggle(d,p){
  const key=markKey(d,p);
  if(marks[key])delete marks[key];else marks[key]=Date.now();
  if(!set('marks',marks))alert('このブラウザでは、しおりは画面を閉じるまで有効です。');
  if(active)markButton();
  else render();
}
function markButton(){
  const has=!!marks[markKey(active,page)];
  $('save').setAttribute('aria-pressed',has);
  $('save').setAttribute('aria-label',has?'この頁のしおりを外す':'この頁にしおりを挟む');
  $('save').querySelector('span').textContent=has?'保存済み':'しおり';
}
function highlight(raw,term,clip=false){
  if(!term)return esc(raw);
  const needle=norm(term),text=norm(raw);
  let i=text.indexOf(needle);
  if(i<0||!needle)return esc(clip?raw.slice(0,72):raw);
  const starts=[],ends=[];
  // Preserve exact original glyphs and spacing, including combined kana.
  for(const m of raw.matchAll(/.\p{M}*/gsu)){
    for(let k=0;k<norm(m[0]).length;k++){starts.push(m.index);ends.push(m.index+m[0].length)}
  }
  let start=clip?Math.max(0,starts[i]-24):0,html=start?'…':'';
  while(i>=0){
    const a=starts[i],b=ends[i+needle.length-1];
    if(a>=start){html+=esc(raw.slice(start,a))+'<mark>'+esc(raw.slice(a,b))+'</mark>';start=b}
    if(clip)break;
    i=text.indexOf(needle,i+needle.length);
  }
  return html+esc(raw.slice(start,clip?start+36:undefined))+(clip&&raw.length>start+36?'…':'');
}
function showSnippet(el){
  const d=byId.get(el.dataset.doc),term=query;
  read(d,+el.dataset.p).then(s=>el.innerHTML=highlight(s,term,true)).catch(()=>el.textContent='本文を開く →');
}
const snippets=new IntersectionObserver(entries=>{
  for(const e of entries)if(e.isIntersecting){
    snippets.unobserve(e.target);
    showSnippet(e.target);
  }
});
function card({d,p},rank){
  const marked=!!marks[markKey(d,p)],label=Array.from(d.title.replace(/[（）【】［］\[\]「」\s/]/g,'')).slice(0,8).join('');
  const info=hits||scope?p+'頁目 ／ 全'+d.pageCount+'頁':(d.period?d.period+'　':'')+d.pageCount+'頁';
  return '<article class="card"><div class="volume" aria-hidden="true" style="--cover:'+colors[(d.pick<0?d.order:d.pick)%colors.length]+'"><span>'+esc(label)+'</span></div>'+
    '<div><div class="info">'+esc(info)+'</div><h3><a href="'+buildUrl(d,p)+'">'+esc(d.title)+'</a></h3>'+
    '<div class="byline">'+esc(d.institution)+'<br>市民翻刻・未校訂</div></div>'+
    '<button data-rank="'+rank+'" aria-pressed="'+marked+'" aria-label="'+esc(d.title)+' '+p+'頁のしおり"><svg><use href="#flag"/></svg></button>'+
    (hits?'<div class="snippet" data-doc="'+d.id+'" data-p="'+p+'">本文を読込中…</div>':'')+'</article>';
}
function append(start){
  $('grid').insertAdjacentHTML('beforeend',results.slice(start,limit).map((x,i)=>card(x,i+start)).join(''));
  $('more').hidden=results.length<=limit;
  if(hits)[...$('grid').children].slice(start).forEach((item,i)=>{
    const snippet=item.querySelector('.snippet');
    if(i<3)showSnippet(snippet);else snippets.observe(snippet);
  });
}
let busy=false,failed=false;
function render(){
  const a=norm($('from').value),b=norm($('to').value);
  const sort=$('sort').value,terms=mode==='catalog'?$('q').value.trim().split(/\s+/).map(norm):[];
  const invalid=(a&&!/^\d+$/.test(a))||(b&&!/^\d+$/.test(b))||(a&&b&&Number(a)>Number(b));
  const filtered=filters.some(k=>$(k).value);
  $('bookCount').textContent=Object.keys(marks).length||'';
  $('shelf').setAttribute('aria-pressed',scope);
  $('heading').textContent=scope?'しおり':hits?'本文検索':'資料一覧';
  $('clear').hidden=!(scope||filtered||$('q').value||hits||failed);
  $('filterBtn').style.color=filtered?'var(--red)':'';
  $('notice').textContent='';
  snippets.disconnect();$('grid').replaceChildren();results=[];
  if(!busy&&!failed&&!invalid){
    const saved=new Map();
    if(scope)for(const key in marks){
      const [id,p]=key.split('-');
      if(!saved.has(id))saved.set(id,[]);
      saved.get(id).push(+p);
    }
    for(const d of docs){
      if(choices.some(k=>$(k).value&&d[k]!==$(k).value)||a&&!(d.year>=+a&&d.year!=null)||b&&!(d.year<=+b&&d.year!=null)||terms.some(t=>!d.terms.includes(t)))continue;
      const pages=scope?saved.get(d.id)||[]:hits?hits.get(d.id)||[]:[1];
      for(const p of pages)if(!scope||!hits||hits.get(d.id)?.includes(p))results.push({d,p});
    }
    if(sort==='title')results.sort((x,y)=>x.d.title.localeCompare(y.d.title,'ja'));
    else if(sort==='year')results.sort((x,y)=>(x.d.year??Infinity)-(y.d.year??Infinity));
    else if(sort)results.sort((x,y)=>(x.d.pageCount-y.d.pageCount)*(sort==='short'?1:-1));
    else if(scope)results.sort((x,y)=>marks[markKey(y.d,y.p)]-marks[markKey(x.d,x.p)]);
    else results.sort((x,y)=>x.d.priority-y.d.priority);
  }
  $('random').disabled=!results.length;
  $('count').textContent=busy?'本文を検索中…':failed||invalid?'':hits||scope?number(new Set(results.map(r=>r.d.id)).size)+'点・'+number(results.length)+'頁':number(results.length)+'点';
  if(failed)$('notice').innerHTML='本文索引に接続できませんでした。 <button id="again">再試行</button> ／ <a target="_blank" rel="noopener" href="https://honkoku.dhii.jp/search/?url_key='+encodeURIComponent(query)+'&amp;url_var=1">みん翻検索で探す ↗</a>';
  else if(invalid)$('notice').textContent='西暦の数字で、開始年が終了年以前になるように指定してください。';
  else if(!busy&&!results.length)$('notice').textContent=scope&&!Object.keys(marks).length?'資料の右上でしおりを挟むと、この一覧から開けます。':'該当する資料がありません。条件を減らすか、別の言葉でお試しください。';
  else if(hits)$('notice').textContent='「'+query+'」の一致頁'+(manifest.missing.length?'（未取得 '+manifest.missing.length+'頁を除く）':'');
  append(0);
}
async function search(){
  const ticket=++seq;
  limit=24;query=$('q').value.trim();hits=null;failed=false;
  busy=mode==='body'&&!!norm(query);
  render();
  if(!busy)return;
  try{
    const m=await index();
    const pages=await findPages(query,m.offsets,name=>{
      if(ticket!==seq)throw Error('superseded');
      return part(name);
    });
    if(ticket!==seq)return;
    hits=new Map();
    let i=0;
    for(const n of pages){
      while(docs[i+1]?.start<=n)i++;
      const d=docs[i];
      if(!hits.has(d.id))hits.set(d.id,[]);
      hits.get(d.id).push(n-d.start+1);
    }
  }catch{if(ticket!==seq)return; failed=true}
  busy=false;render();
}
function choose(m){
  mode=m;
  document.querySelectorAll('[data-mode]').forEach(btn=>btn.setAttribute('aria-pressed',btn.dataset.mode===m));
  $('q').placeholder=m==='body'?'翻刻を1文字から検索':'資料名・人物・所蔵機関から探す';
  search();
}
function clear(){
  for(const id of [...filters,'q','sort'])$(id).value='';
  scope=false;choose('catalog');
}
function wire(){
  for(const btn of document.querySelectorAll('[data-mode]'))btn.onclick=()=>choose(btn.dataset.mode);
  $('form').onsubmit=e=>{e.preventDefault();search();$('q').blur()};
  $('q').oninput=()=>{
    if(mode==='catalog'||!$('q').value)search();
    else if(busy||hits||failed){seq++;busy=failed=false;hits=null;query='';render()}
  };
  $('filterBtn').onclick=()=>{$('filters').hidden=!$('filters').hidden;$('filterBtn').setAttribute('aria-expanded',!$('filters').hidden)};
  for(const id of [...filters,'sort'])$(id).oninput=()=>{limit=24;render()};
  $('clear').onclick=clear;
  $('shelf').onclick=()=>{const s=!scope;clear();scope=s;render();$('results').scrollIntoView()};
  $('random').onclick=()=>{const r=results[Math.floor(Math.random()*results.length)];if(r)location.hash=buildUrl(r.d,r.p)};
  $('more').onclick=()=>{limit+=24;append(limit-24)};
  $('grid').onclick=e=>{
    const btn=e.target.closest('button');
    if(btn){const {d,p}=results[+btn.dataset.rank];toggle(d,p)}
  };
  $('notice').onclick=e=>{if(e.target.id==='again')search()};
  for(const t of ['地震','書状','料理','病','漂流','百人一首']){
    const b=document.createElement('button');b.textContent=t;
    b.onclick=()=>{$('q').value=t;search()};
    $('topics').append(b);
  }
}

let active=null,page=1,images=[],offset=0,zoom=100,epoch=0,readId=0,font=Number(get('font',19)),loaded=false;
const safe=v=>/^https?:\/\//i.test(v)?String(v).replace(/^http:/i,'https:'):'';
function imageUrl(canvas){
  let body=canvas?.images?.[0]?.resource||canvas?.items?.[0]?.items?.[0]?.body;
  if(Array.isArray(body))body=body[0];
  if(body?.type==='Choice')body=body.items?.[0];
  let s=body?.service||body?.services;
  if(Array.isArray(s))s=s[0];
  const root=safe(s?.id||s?.['@id']);
  const direct=safe(body?.id||body?.['@id']);
  return [root&&root.replace(/\/$/,'')+'/full/'+Math.min(1600,body?.width||1600)+',/0/default.jpg',direct].filter(Boolean);
}
const value=x=>typeof x==='string'?x:Array.isArray(x)?value(x[0]):x?value(x.ja||x.none||x.en||x['@value']):'';
function enrich(d,m){
  if(d.year||d.dateCertainty&&d.dateCertainty!=='unknown')return;
  for(const row of m.metadata||[]){
    const label=value(row.label).trim(),v=value(row.value).trim();
    if(!/^(出版年|刊行年|成立年|作成年|書写年|制作年|年代|年月日|Date|issued)$/i.test(label))continue;
    const match=v.match(/^(\d{4})(?:年(?:\d{1,2}月(?:\d{1,2}日)?)?|[-/.]\d{1,2}(?:[-/.]\d{1,2})?)?$/);
    if(!match)continue;
    d.year=+match[1];d.dateDisplay=label+' '+v;d.terms=termsFor(d);
    const dates=get('dates',{});dates[d.id]={year:d.year,dateDisplay:d.dateDisplay};set('dates',dates);
    describe();break;
  }
}
function describe(){
  $('meta').textContent=[active.period,active.type,dateInfo(active),active.author,active.sourceInstitution].filter(Boolean).join('　／　');
}
function options(id,n,unit){
  const list=document.createDocumentFragment();
  for(let i=1;i<=n;i++)list.append(new Option(i+unit,i));
  $(id).replaceChildren(list);
}
function paint(){
  const i=page-1+offset,urls=images[i],stage=$('stage');
  $('canvas').value=i+1;
  $('canvas').hidden=!images.length;
  $('minus').disabled=!urls?.length||zoom<=50;
  $('plus').disabled=!urls?.length||zoom>=350;
  $('match').textContent=images.length?'翻刻 '+active.pageCount+' 頁 ／ 原画像 '+images.length+' コマ。位置がずれる場合は原画像のコマ番号を選んで調整できます。':'';
  stage.replaceChildren();
  function error(){
    stage.innerHTML='原画像を表示できません。翻刻はそのまま読めます。<br><a href="'+entry(active,page)+'" target="_blank" rel="noopener">みんなで翻刻で確認 ↗</a>';
  }
  if(!loaded){stage.textContent='原画像を読込中…';return}
  if(!urls?.length){error();return}
  const img=new Image();let step=0;
  img.alt=active.title+'　原画像 '+(i+1)+'コマ';
  img.style.width=zoom+'%';
  img.onerror=()=>{if(img.isConnected){if(urls[++step])img.src=urls[step];else error()}};
  stage.append(img);img.src=urls[0];stage.scrollTo(0,0);
}
async function openImages(d,ticket){
  try{
    if(!safe(d.manifestUrl))throw Error('image unavailable');
    const m=await request(safe(d.manifestUrl));
    if(ticket!==epoch)return;
    images=(m.sequences?.[0]?.canvases||m.items||[]).map(imageUrl);
    options('canvas',images.length,'コマ');
    enrich(d,m);
  }catch{if(ticket!==epoch)return;images=[]}
  loaded=true;paint();
}
async function showText(){
  const token=++readId,d=active,p=page;
  const el=$('text');
  el.style.fontSize=font+'px';el.textContent='翻刻を読込中…';
  try{
    const raw=await read(d,p);
    if(token!==readId)return;
    if(!raw.trim())el.textContent='この頁の翻刻は空白です。';
    else el.innerHTML=highlight(raw,hits?query:'');
    el.scrollTop=0;
    const mark=el.querySelector('mark');
    if(mark)el.scrollTop=mark.getBoundingClientRect().top-el.getBoundingClientRect().top-60;
  }catch{
    if(token===readId)el.innerHTML='この頁を読み込めませんでした。 <button id="retry">再試行</button>';
  }
}
function turn(p,first=false){
  if(!active||!Number.isInteger(p)||p<1||p>active.pageCount)return;
  page=p;
  last={id:active.id,p};set('last',last);
  $('page').value=p;
  $('total').textContent='／ '+active.pageCount+'頁';
  $('prev').disabled=p===1;$('next').disabled=p===active.pageCount;
  $('hitNext').hidden=!(hits?.get(active.id)?.length>1);
  $('share').textContent='リンクをコピー';
  $('sources').innerHTML='<a target="_blank" rel="noopener" href="'+entry(active,p)+'">みんなで翻刻 ↗</a>'+
    '<a target="_blank" rel="noopener" href="'+rawUrl(active,p)+'">翻刻テキスト ↗</a>'+
    '<a target="_blank" rel="noopener" href="'+esc(safe(active.manifestUrl))+'">IIIF ↗</a><br>'+
    '翻刻　みんなで翻刻 contributors ／ <a href="https://creativecommons.org/licenses/by-sa/4.0/deed.ja" target="_blank" rel="noopener">CC BY-SA 4.0</a>（頁ごとにJSON化・検索語を強調）';
  markButton();showText();paint();
  if(!first)history.replaceState(history.state,'',buildUrl(active,p));
}
function route(){
  const [key,param]=location.hash.slice(1).split('?');
  const d=byId.get(key.split('-').at(-1));
  if(!d||key!=='remote-'+d.projectId+'-'+d.id){
    if(active){
      epoch++;readId++;active=null;
      $('reader').close();resume();render();
    }
    return;
  }
  const p=Number(new URLSearchParams(param).get('page'));
  active=d;images=[];loaded=false;zoom=100;offset=0;
  $('title').textContent=d.title;describe();
  options('page',d.pageCount,'頁');
  if(!$('reader').open)$('reader').showModal();
  $('reader').scrollTop=0;
  turn(Number.isInteger(p)&&p>=1&&p<=d.pageCount?p:1,true);
  openImages(d,++epoch);
}
function closeReader(){
  if(history.state?.opened)history.back();
  else{history.replaceState(null,'',location.pathname+location.search);route()}
}
$('reader').oncancel=e=>{e.preventDefault();closeReader()};
$('close').onclick=closeReader;
$('prev').onclick=()=>turn(page-1);
$('next').onclick=()=>turn(page+1);
$('hitNext').onclick=()=>{const list=hits.get(active.id);turn(list.find(p=>p>page)||list[0])};
$('page').onchange=e=>turn(+e.target.value);
$('canvas').onchange=e=>{offset=+e.target.value-page;paint()};
$('save').onclick=()=>toggle(active,page);
$('share').onclick=async()=>{
  try{await navigator.clipboard.writeText(location.href);$('share').textContent='コピー済み'}
  catch{prompt('この頁のリンク',location.href)}
};
$('reader').onkeydown=e=>{
  if(e.target.tagName==='SELECT'||e.target.id==='stage'||e.altKey||e.metaKey)return;
  if(e.key==='ArrowRight'||e.key==='ArrowLeft'){e.preventDefault();turn(page+(e.key==='ArrowRight'?1:-1))}
};
$('text').onclick=e=>{if(e.target.id==='retry')showText()};
for(const [id,n] of [['plus',25],['minus',-25]])$(id).onclick=()=>{
  zoom=Math.max(50,Math.min(350,zoom+n));
  const img=$('stage').querySelector('img');if(img)img.style.width=zoom+'%';
  $('minus').disabled=zoom<=50;$('plus').disabled=zoom>=350;
};
for(const [id,n] of [['larger',2],['smaller',-2]])$(id).onclick=()=>{
  font=Math.max(15,Math.min(35,font+n));set('font',font);$('text').style.fontSize=font+'px';
};

let saving=false,stop=false;
$('download').onclick=async()=>{
  if(saving){stop=true;return}
  saving=true;stop=false;
  try{
    const m=await index();
    const cache=await caches.open(folder);
    if(!confirm('全文検索と閲覧用に最大約'+Math.ceil(m.bytes/1e6)+'MBをこの端末に保存します。原画像とページの再読込には通信が必要です。続けますか？'))return;
    $('download').textContent='停止';$('erase').hidden=true;
    const names=['index.json',...m.packs.map((_,i)=>'p'+i+'.json'),...Array.from({length:256},(_,i)=>'i'+i+'.json')];
    let done=0;
    const worker=async()=>{
      while(names.length&&!stop){
        const url=new URL(names.pop(),corpusRoot);
        if(!await cache.match(url))await cache.add(url);
        $('storage').textContent='保存中　'+(++done)+' ／ '+(m.packs.length+257);
      }
    };
    const result=await Promise.allSettled([worker(),worker(),worker()]);
    if(result.some(x=>x.status==='rejected'))throw Error('cache');
    $('storage').textContent=stop?'停止しました。次回は続きから保存できます。':'本文と索引を保存しました。ブラウザの空き容量によっては削除されます。';
  }catch{$('storage').textContent='保存できませんでした。通信環境とブラウザの空き容量をご確認ください。'}
  finally{saving=false;$('download').textContent='本文と索引を端末に保存';$('erase').hidden=false}
};
$('erase').onclick=async()=>{
  if(!confirm('端末に保存した本文と索引を削除します。しおりは残ります。'))return;
  try{await caches.delete(folder);$('storage').textContent='保存データを削除しました。';$('erase').hidden=true}
  catch{$('storage').textContent='保存データを削除できませんでした。'}
};
async function start(){
  $('random').disabled=true;
  const info=await request('catalog/index.json');
  const parts=await Promise.all(info.parts.map(path=>request('catalog/'+path)));
  let n=0;
  const dates=get('dates',{});
  docs=parts.flatMap(x=>x.documents);
  docs.forEach((d,i)=>{
    d.order=i;d.pick=picks.indexOf(d.id);d.priority=d.pick>=0?d.pick:100+i;
    d.start=n;n+=d.pageCount;
    d.institution=simpleName(d.sourceInstitution);
    if(!d.year&&dates[d.id]){d.year=dates[d.id].year;d.dateDisplay=dates[d.id].dateDisplay}
    d.terms=termsFor(d);byId.set(d.id,d);
  });
  if(byId.size!==info.documentCount||n!==info.totalPages)throw Error('incomplete catalog');
  $('stats').innerHTML='収録 <b>'+number(docs.length)+'</b> 点 <i></i> <b>'+number(n)+'</b> 頁';
  updateFilters();wire();resume();search();route();
  window.addEventListener('hashchange',()=>{
    if(!active&&location.hash.startsWith('#remote-'))history.replaceState({opened:true},'',location.href);
    route();
  });
  $('about').ontoggle=()=>{if($('about').open)index().catch(()=>{})};
  try{if(window.caches)caches.has(folder).then(yes=>$('erase').hidden=!yes).catch(()=>{})}catch{}
}
start().catch(()=>{
  $('stats').textContent='目録を取得できませんでした。';
  $('notice').innerHTML='通信環境をご確認ください。 <button id="reload">再読み込み</button>';
  $('reload').onclick=()=>location.reload();
});

// Exercise the generated site in Chrome on the Pages runner, with IIIF
// deliberately unavailable. The test harness is never written to the site.
import {createServer} from 'node:http';
import {readFileSync} from 'node:fs';
import {resolve,extname} from 'node:path';
import {spawn} from 'node:child_process';
import './test-komonjo-images.mjs';
import {once} from 'node:events';

async function probe(){
  const el=id=>document.getElementById(id);
  const assert=(v,info)=>{if(!v)throw Error(info)};
  async function until(test,name){
    for(let i=0;i<400;i++){
      if(test())return;
      await new Promise(r=>setTimeout(r,40));
    }
    throw Error(name);
  }
  function width(){
    assert(document.documentElement.scrollWidth<=innerWidth,'overflow');
    if(el('reader').open)assert(el('reader').scrollWidth<=el('reader').clientWidth,'reader overflow');
  }
  function input(id,v){
    el(id).value=v;el(id).dispatchEvent(new Event('input'));
  }
  try{
    await until(()=>el('grid').childElementCount,'load catalog');width();
    input('q','漂流一件上書');
    assert(el('grid').childElementCount>0,'title');
    el('grid').querySelector('a').click();
    await until(()=>el('reader').open,'reader');
    el('next').click();
    await until(()=>!el('text').textContent.includes('読込')&&!el('text').querySelector('button'),'page two');
    assert(location.hash.endsWith('page=2'),'page url');width();
    const mode=v=>document.querySelector('button[data-view="'+v+'"]').click();
    mode('text');
    assert(el('text').clientHeight>innerHeight*.66,'reading area');
    el('settings').click();input('direction','vertical');el('direction').dispatchEvent(new Event('change'));
    assert(getComputedStyle(el('text')).writingMode==='vertical-rl','vertical');width();
    el('larger').click();el('settings').click();
    mode('both');width();mode('image');width();
    await until(()=>el('tryScan'),'image recovery');
    mode('text');width();
    el('save').click();el('close').click();
    await until(()=>!el('reader').open,'close');
    el('shelf').click();
    assert(el('grid').querySelector('a').hash.endsWith('page=2'),'bookmark');width();
    el('clear').click();
    document.querySelector('[data-mode="body"]').click();
    input('q','地震');el('submit').click();
    await until(()=>el('grid').querySelector('.snippet'),'search results');
    el('grid').querySelector('.snippet').scrollIntoView({block:'center'});
    await until(()=>el('grid').querySelector('mark'),'search snippet');
    width();el('grid').querySelector('a').click();
    await until(()=>el('text').querySelector('mark'),'highlight');width();
    parent.document.body.dataset.qa='ok-'+innerWidth;
  }catch(e){parent.document.body.dataset.qa='failed-'+e.message+' '+el('count').textContent+' '+el('notice').textContent+' '+(el('grid').querySelector('.snippet')?.textContent||'').slice(0,20)}
  await fetch('/result?status='+encodeURIComponent(parent.document.body.dataset.qa));
}
export async function testLibrary(root,temp){
  let finish;
  const server=createServer((req,res)=>{
    const url=new URL(req.url,'http://localhost');
    if(url.pathname==='/result'){res.end('ok');finish(url.searchParams.get('status'));return}
    // Desktop Chrome can clamp the outer window to 500px. Measure a real
    // narrow viewport in a same-origin frame and require the exact innerWidth.
    if(url.pathname==='/probe'){
      const width=Number(url.searchParams.get('w'));
      res.setHeader('Content-Type','text/html; charset=utf-8');
      res.end('<!doctype html><body><iframe src="/index.html" width="'+width+'" height="820"></iframe></body>');
      return;
    }
    const path=resolve(root,'.'+url.pathname);
    if(!path.startsWith(resolve(root)+'/'))return res.writeHead(404).end();
    res.setHeader('Content-Security-Policy',"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'");
    try{
      const mime={'.js':'text/javascript','.mjs':'text/javascript','.css':'text/css','.json':'application/json','.svg':'image/svg+xml','.html':'text/html; charset=utf-8'};
      res.setHeader('Content-Type',mime[extname(path)]||'text/plain');
      const body=readFileSync(path);
      res.end(path.endsWith('/index.html')?body.toString().replace('</body>','<script>('+probe.toString()+')()</script></body>'):body);
    }catch{res.writeHead(404).end()}
  });
  server.listen(0,'127.0.0.1');
  await once(server,'listening');
  try{
    for(const w of [320,390,1320]){
      const report=new Promise(resolve=>{finish=resolve});
      const chrome=spawn('google-chrome',['--headless','--disable-gpu','--disable-dev-shm-usage',
        '--no-first-run','--disable-background-networking','--user-data-dir='+temp+'/chrome'+w,
        '--window-size=1400,920','http://127.0.0.1:'+server.address().port+'/probe?w='+w],{stdio:'ignore'});
      const done=once(chrome,'exit');
      const timeout=setTimeout(()=>finish('timeout'),45000);
      let result;
      try{result=await Promise.race([report,done.then(()=>'browser exit')])}
      finally{clearTimeout(timeout);chrome.kill();await done}
      console.log('KOMONJO_BROWSER',w,result||'no result');
      if(result!=='ok-'+w)throw Error('Browser check failed: '+result);
    }
  }finally{server.close()}
}

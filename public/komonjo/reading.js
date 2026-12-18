// Display-only formatting: the source view always uses the original text.
// Keep paragraph boundaries and short lines (headings, poetry and lists).
export function flowLines(raw) {
  const lines=raw.replace(/\r\n?/g,'\n').split('\n');
  let out='';
  for(let i=0;i<lines.length;i++){
    const line=lines[i].trim(), last=lines[i-1]?.trim()||'';
    if(i){
      const separate=!line||!last||/^[【〇○●◎・◆◇]|^《題：/.test(line)||
        /[。！？】]$/.test(last)||/^《題：.*》$/.test(last)||
        (lines[i-1].match(/^[　 \t]{2,}/)&&(!lines[i-2]?.trim()))||
        (!/^\s/.test(lines[i])&&[...last].length<=9);
      if(separate)out+='\n';
      else if(/[a-zA-Z0-9]$/.test(last)&&/^[a-zA-Z0-9]/.test(line))out+=' ';
    }
    out+=line;
  }
  return out;
}
// Only use readings explicitly present in a transcription. Process already
// escaped text nodes and never interpolate source characters into attributes.
export function typeset(escaped) {
  return escaped
    .replace(/／?([\p{Script=Han}々ヶ〆]{1,12})（([ぁ-ゖァ-ヺゝゞヽヾー〳〴〵]{1,30})）/gu,
      '<ruby>$1<rp>（</rp><rt>$2</rt><rp>）</rp></ruby>')
    .replace(/《割書：([^《》\n<>]+)》/gu,'<small class="warichu">〔$1〕</small>')
    .replace(/【([^【】\n<>]+)】/gu,'<span class="notation">【$1】</span>')
    .replace(/《題：([^《》\n]+)》/gu,(all,body)=>body.includes('<mark>')||body.includes('</mark>')?all:'<strong class="caption">'+body+'</strong>');
}

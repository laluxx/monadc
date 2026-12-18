import { MANUAL_ROOT,readerHref,normalizeManualPath } from './manual-api';
import {addManualCrossrefs} from './manual-crossrefs';
export interface ManualHeading {id:string;text:string;level:number}
export interface ParsedManual {title:string;html:string;headings:ManualHeading[]}
const BLOCKED='script,style,iframe,object,embed,form,button,input,select,textarea,base,meta,link,video,audio,canvas,svg,template';
const ASSET_EXT=/\.(?:svg|png|jpg|jpeg|gif|webp)$/i;
function slug(text:string):string {return text.toLocaleLowerCase().normalize('NFKD').replace(/[^\p{L}\p{N}]+/gu,'-').replace(/^-|-$/g,'').slice(0,90)||'section';}
/** Source HTML is untrusted, even when it comes from a local generator.
 * Strip executable content and reject cross-root paths before inserting it. */
export function parseManual(html:string,path:string):ParsedManual {
  const doc=new DOMParser().parseFromString(html,'text/html');
  const root=doc.querySelector('.document-main,.document .body,.document,main[role="main"],main,article');
  if(!root)throw new Error('This page has no readable document body');
  const content=root.cloneNode(true) as HTMLElement;
  content.querySelectorAll(BLOCKED+',.sphinxsidebar,.sphinxsidebarwrapper,.related,.footer,.headerlink').forEach(el=>el.remove());
  const base=new URL(MANUAL_ROOT+path,location.origin);
  for(const node of [content,...Array.from(content.querySelectorAll('*'))]){
    for(const {name} of Array.from(node.attributes)){
      if(!['id','class','title','alt','href','src','lang','dir','rowspan','colspan','scope','role','aria-label','aria-describedby','aria-hidden','start'].includes(name))node.removeAttribute(name);
    }
    if(node instanceof HTMLAnchorElement){
      const value=node.getAttribute('href')||'';
      if(!value){node.removeAttribute('href');continue;}
      if(value.startsWith('#'))continue;
      let url:URL;
      try{url=new URL(value,base);}catch{node.removeAttribute('href');continue;}
      if(url.origin===location.origin&&url.pathname.startsWith(MANUAL_ROOT)){
        const raw=url.pathname.slice(MANUAL_ROOT.length);
        const local=normalizeManualPath(raw);
        if(local)node.href=readerHref(local,url.hash?decodeURIComponent(url.hash.slice(1)):'');
        else node.removeAttribute('href');
      }else if(url.origin===location.origin&&url.pathname.startsWith('/documentation/')){
        // Source references and related site pages are local, not external.
        // Let the shared navigation router handle Source Desk split panes.
        node.href=url.pathname+url.search+url.hash;
      }else if(['https:','http:','mailto:'].includes(url.protocol)){
        node.href=url.href;node.rel='noopener noreferrer';node.target='_blank';
      }else node.removeAttribute('href');
    } else if(node instanceof HTMLImageElement){
      let url:URL;
      try{url=new URL(node.getAttribute('src')||'',base);}catch{node.remove();continue;}
      if(url.origin!==location.origin||!url.pathname.startsWith(MANUAL_ROOT)||!ASSET_EXT.test(url.pathname)){
        node.remove();continue;
      }
      node.src=url.pathname+'?__manual_raw=1';node.loading='lazy';node.decoding='async';
    }
  }
  const headings:Array<ManualHeading>=[];const seen=new Set<string>();
  content.querySelectorAll<HTMLHeadingElement>('h1,h2,h3,h4').forEach((heading,i)=>{
    let id=heading.id||heading.closest('section[id]')?.id||slug(heading.textContent||'section');
    if(seen.has(id))id=`${id}-${i+1}`;
    seen.add(id);heading.id=id;
    headings.push({id,text:(heading.textContent||'').trim(),level:Number(heading.tagName[1])});
  });
  // A deep link icon on every heading, including Sphinx sections. The button
  // is authored here so imported HTML cannot attach scripts or event handlers.
  content.querySelectorAll<HTMLHeadingElement>('h2,h3,h4').forEach(heading=>{
    const label=doc.createElement('a');label.className='manual-heading-link';
    label.href='#'+encodeURIComponent(heading.id);
    label.setAttribute('aria-label','Copy a link to '+(heading.textContent||'this section').trim());
    const icon=doc.createElement('span');icon.className='nytrix nytrix--link';
    icon.setAttribute('aria-hidden','true');label.append(icon);heading.append(label);
  });
  // Sphinx semantic callouts are upgraded with existing Nytrix masks. Keep
  // the original prose, role, and labels exactly as imported from upstream.
  content.querySelectorAll<HTMLElement>('.admonition').forEach((callout)=>{
    const title=callout.querySelector<HTMLElement>('.admonition-title');
    if(!title||title.querySelector('.nytrix'))return;
    const tone=callout.classList.contains('warning')||callout.classList.contains('danger')||callout.classList.contains('error')
      ?'alert':callout.classList.contains('hint')||callout.classList.contains('tip')?'zap':
       callout.classList.contains('important')||callout.classList.contains('caution')?'shield':'info';
    const icon=doc.createElement('span');icon.className=`nytrix nytrix--${tone}`;
    icon.setAttribute('aria-hidden','true');title.prepend(icon);
    callout.classList.add(`manual-callout--${tone}`);
  });
  // Keep real table markup intact, even for hundreds of columns, and let the
  // central reading surface scroll the table locally instead of overflowing.
  content.querySelectorAll('table').forEach(table=>{
    const wrapper=doc.createElement('div');wrapper.className='manual-table-scroll';
    table.parentElement?.insertBefore(wrapper,table);wrapper.append(table);
  });
  // Imported Sphinx fragments may already have Pygments spans. Only tokenize
  // plain-text code where no upstream highlighter exists. Never change bytes.
  const colorize=(element:HTMLElement)=>{
    if(element.querySelector('span,a,em,strong'))return;
    const text=element.textContent||'';
    if(!text||text.length>16000)return;
    const re=/(--[^\n]*|"(?:[^"\\]|\\.)*"|\b(?:module|where|import|open|data|record|Set|Type|postulate|rewrite|with|let|in|case|of|instance|private|abstract|mutual|field|pattern|forall|fun|inductive|def|theorem|opaque|quantity)\b|#[tf]\b|\b\d+(?:\.\d+)?\b|[→←∀λℕΣΠ⊥⊤≡∧∨↔↑↓⟨⟩]|\b[A-Z][\p{L}\p{N}_]*\b)/gu;
    let last=0;const fragment=doc.createDocumentFragment();
    for(const match of text.matchAll(re)){
      if(match.index>last)fragment.append(doc.createTextNode(text.slice(last,match.index)));
      const token=doc.createElement('span');token.textContent=match[0];
      token.className=match[0].startsWith('--')?'manual-token--comment':match[0].startsWith('"')?'manual-token--string':
       /^\d/.test(match[0])?'manual-token--number':/^#/.test(match[0])?'manual-token--bool':
       /^[→←∀λℕΣΠ⊥⊤≡∧∨↔↑↓⟨⟩]$/u.test(match[0])?'manual-token--operator':
       /^[A-Z]/u.test(match[0])?'manual-token--type':'manual-token--keyword';
      fragment.append(token);last=match.index+match[0].length;
    }
    if(!last)return;
    fragment.append(doc.createTextNode(text.slice(last)));
    element.replaceChildren(fragment);
  };
  content.querySelectorAll('pre').forEach(pre=>{
    const code=pre.querySelector<HTMLElement>('code')||pre;
    colorize(code);
    const lines=(code.textContent||'').replace(/\n$/,'').split('\n').length;
    const hint=pre.closest('.highlight-agda,.highlight-lagda')?'Agda':pre.closest('.highlight-monad')?'Monad':'Source';
    pre.classList.add('manual-codeblock');
    const label=doc.createElement('span');label.className='manual-code-label';
    label.textContent=`${hint.toUpperCase()} · ${lines} ${lines===1?'LINE':'LINES'}`;
    pre.append(label);
    const button=doc.createElement('button');button.className='manual-copy';
    button.type='button';button.setAttribute('aria-label','Copy code example');
    const copy=doc.createElement('span');copy.className='nytrix nytrix--copy';copy.setAttribute('aria-hidden','true');
    button.append(copy,doc.createTextNode('Copy'));pre.append(button);
    const wrap=doc.createElement('button');wrap.className='manual-code-wrap';wrap.type='button';
    wrap.setAttribute('aria-label','Toggle code line wrapping');wrap.setAttribute('aria-pressed','false');
    wrap.title='Wrap long code lines';const wrapIcon=doc.createElement('span');
    wrapIcon.className='nytrix nytrix--list';wrapIcon.setAttribute('aria-hidden','true');
    wrap.append(wrapIcon,doc.createTextNode('Wrap'));pre.append(wrap);
    if(lines>=10){const fold=doc.createElement('button');fold.type='button';fold.className='manual-code-fold';fold.setAttribute('aria-expanded','true');fold.title='Collapse this code example';const glyph=doc.createElement('span');glyph.className='nytrix nytrix--chevron';glyph.setAttribute('aria-hidden','true');fold.append(glyph,doc.createTextNode('Fold'));pre.append(fold);}
  });
  addManualCrossrefs(content,doc,path);
  const title=headings.find(item=>item.level===1)?.text||doc.title.replace(/\s+[—–-].*$/,'')||'Monad manual';
  return {html:content.innerHTML,headings,title};
}

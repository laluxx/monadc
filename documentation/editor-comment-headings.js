/* Source Desk's structured reading view.
 * The original textarea remains the single editable source of truth.
 * Expanding/folding or following a definition NEVER rewrites its contents.
 */
(() => {
  'use strict';
  const model=window.MonadSourceSections;
  const panel=document.getElementById('source-comment-headings');
  const list=document.getElementById('source-comment-headings-list');
  const source=document.getElementById('source-text');
  const surface=document.getElementById('source');
  if (!model||!panel||!list||!source||!surface) return;
  const E=(tag,cls='',text='')=>{const element=document.createElement(tag);if(cls)element.className=cls;if(text)element.textContent=text;return element;};
  const icon=name=>{const element=E('span',`nytrix nytrix--${name}`);element.setAttribute('aria-hidden','true');return element;};
  const label=(button,name,text)=>{button.replaceChildren(icon(name),E('span','',text));};
  const state={sections:[],path:'',raw:false,open:new Set(),filter:'',text:'',mode:'read',mounted:false};
  const toolbar=E('div','source-outline-controls');
  const expand=E('button','source-outline-control','Expand all');
  const collapse=E('button','source-outline-control','Fold all');
  const toggle=E('button','source-outline-control','Raw source');
  label(expand,'layers','Expand all');label(collapse,'list','Fold all');label(toggle,'code','Raw source');
  toggle.title='Switch between source text and the structured reading view. Folding never edits the file.';
  const filter=E('input','source-outline-filter');
  filter.type='search';filter.placeholder='Find a heading or symbol…';filter.autocomplete='off';filter.setAttribute('aria-label','Find headings or symbols');
  for(const element of [filter,expand,collapse,toggle])toolbar.append(element);
  panel.querySelector('.source-comment-headings-bar')?.append(toolbar);
  const reading=E('div','source-structured-view');
  reading.id='source-structured-view';reading.setAttribute('aria-label','Structured Monad source reading surface');
  reading.tabIndex=0;
  const intro=E('p','source-structured-intro','Sections are documentation, not source comments. Collapse without modifying the file. Use Reveal in source to edit.');
  const chapters=E('div','source-structured-chapters');
  reading.append(intro,chapters);
  surface.prepend(reading);
  const MAX_SOURCE=750_000;
  function goToLine(line){
    const original=source.value;
    let offset=0;
    for(let i=1;i<line&&offset<original.length;i++){
      const next=original.indexOf('\n',offset);
      if(next<0)break;
      offset=next+1;
    }
    setRaw(true);
    source.focus({preventScroll:true});source.setSelectionRange(offset,offset);
    source.dispatchEvent(new Event('select',{bubbles:true}));
    const lineHeight=parseFloat(getComputedStyle(source).lineHeight)||32;
    source.scrollTop=Math.max(0,(line-3)*lineHeight);
  }
  function setRaw(value) {
    state.raw=!!value;
    const structured=state.mode==='read'&&!state.raw&&state.sections.length>0;
    surface.classList.toggle('source-structured-active',structured);
    panel.classList.toggle('source-outline-raw',!structured);
    reading.hidden=!structured;
    label(toggle,structured?'code':'book',structured?'Raw source':'Structured view');
    toggle.setAttribute('aria-pressed',String(!structured));
  }
  function setAll(open){
    state.open=new Set(open?state.sections.map(x=>x.id):[]);
    render();
  }
  function showCode(target,code){
    if(!code.some(row=>row.text.trim()))return;
    const pre=E('pre','source-structured-code');
    pre.setAttribute('aria-label',`Monad source code lines ${code[0].line}–${code.at(-1).line}`);
    const text=code.map(row=>row.text).join('\n');
    if(text.length<=180_000&&window.MonadSyntax?.highlight){
      window.MonadSyntax.highlight(pre,text);
    }else{
      pre.textContent=text;
    }
    target.append(pre);
  }
  function showNotes(target,notes){
    if(!notes.length)return;
    const meta=notes.filter(row=>/^:[a-z][a-z-]*\s+/i.test(row.text));
    if(meta.length){
      const properties=E('dl','source-structured-properties');
      for(const row of meta){
        const match=/^:([a-z][a-z-]*)\s+(.+)$/i.exec(row.text);
        if(!match)continue;
        const property=E('div','source-structured-property');
        property.append(E('dt','',match[1].replace(/-/g,' ')),E('dd','',match[2]));
        properties.append(property);
      }
      target.append(properties);
    }
    const prose=E('div','source-structured-prose');
    let block=[];
    function flush(){
      if(!block.length)return;
      const lines=block.join('\n');
      const isEquation=block.some(s=>/[≔∀∃⇒→⊢∧∨]/u.test(s)|| /^\s{2,}\S/u.test(s));
      const node=E(isEquation?'pre':'p',isEquation?'source-structured-equation':'',lines);
      prose.append(node);block=[];
    }
    for(const row of notes){
      if(/^:[a-z][a-z-]*\s+/i.test(row.text))continue;
      if(!row.text.trim()){flush();continue;}
      block.push(row.text);
    }
    flush();
    if(prose.childElementCount)target.append(prose);
  }
  function chapter(section,index){
    const article=E('section','source-structured-chapter');
    article.dataset.section=section.id;
    const isOpen=state.open.has(section.id);
    const heading=E('button','source-structured-heading');heading.type='button';
    heading.setAttribute('aria-expanded',String(isOpen));
    heading.setAttribute('aria-controls',`${section.id}-body`);
    heading.append(E('span','source-chapter-index',String(index+1).padStart(2,'0')),
      E('span','source-chapter-title',section.title.replace(/^\S+\.(?:mon|wisp)\s+---\s+/i,'')),
      E('span','source-chapter-range',`L${section.startLine}–${section.endLine}`),
      icon('chevron'));
    heading.lastElementChild.classList.add('source-chapter-disclosure');
    const body=E('div','source-structured-body');body.id=`${section.id}-body`;body.hidden=!isOpen;
    if(isOpen){
      showNotes(body,section.notes);
      if(section.symbols.length){
        const nav=E('nav','source-symbols');nav.setAttribute('aria-label',`Definitions in ${section.title}`);
        nav.append(E('span','source-symbols-label','DEFINITIONS'));
        for(const symbol of section.symbols){
          const button=E('button','source-symbol-button');button.type='button';
          button.append(E('span','source-symbol-name',symbol.name),E('span','source-symbol-line',`L${symbol.line}`));
          button.title=symbol.signature||`Reveal ${symbol.name}`;
          button.addEventListener('click',()=>goToLine(symbol.line));nav.append(button);
        }
        body.append(nav);
      }
      showCode(body,section.code);
    }
    heading.addEventListener('click',()=>{
      if(state.open.has(section.id))state.open.delete(section.id);
      else state.open.add(section.id);
      render({restore:section.id});
    });
    article.append(heading,body);
    return article;
  }
  function render({restore=null}={}){
    const visible=model.search(state.sections,state.filter);
    list.replaceChildren();chapters.replaceChildren();
    for(const [i,section] of visible.entries()){
      const item=E('button','source-outline-entry');item.type='button';
      item.append(E('span','source-outline-number',String(i+1).padStart(2,'0')),
        E('span','source-outline-title',section.title));
      item.addEventListener('click',()=>{
        state.open.add(section.id);render({restore:section.id});
      });
      list.append(item);
      chapters.append(chapter(section,i));
    }
    if(!visible.length){
      chapters.append(E('p','source-structured-empty','No matching sections or definitions.'));
    }
    if(restore)chapters.querySelector(`[data-section="${CSS.escape(restore)}"]`)?.scrollIntoView({block:'nearest'});
    expand.disabled=!state.sections.length;collapse.disabled=!state.sections.length;
  }
  function sync({text=source.value,currentPath='',readMode=source.readOnly}={}){
    const path=currentPath||source.dataset.path||'';
    const eligible=/\.(?:mon|wisp|lisp|scm|ss)$/i.test(path)&&text.length<=MAX_SOURCE;
    if(path!==state.path)state.raw=false;
    const changed=path!==state.path||text!==state.text;
    if(changed){
      state.text=text;state.path=path;
      const previous=new Set(state.open);
      state.sections=eligible?model.parse(text).filter(s=>s.heading):[];
      state.open=new Set(state.sections.filter((s,i)=>previous.has(s.id)||(!previous.size&&i<3)).map(s=>s.id));
      render();
    }
    state.mode=readMode?'read':'edit';
    panel.hidden=!eligible||!state.sections.length;
    surface.classList.toggle('has-source-sections',!panel.hidden);
    if(panel.hidden){reading.hidden=true;surface.classList.remove('source-structured-active');return;}
    setRaw(state.raw);
  }
  filter.addEventListener('input',()=>{state.filter=filter.value;render();});
  expand.addEventListener('click',()=>setAll(true));
  collapse.addEventListener('click',()=>setAll(false));
  toggle.addEventListener('click',()=>setRaw(!state.raw));
  function commands(){
    const keys=window.MonadEmacsKeys;
    if(!keys)return;
    const bindings=[
      {key:'C-c C-f',command:'monad-fold-source-sections',description:'Fold every source commentary section (Monad extension).',run:()=>setAll(false),allowInText:true},
      {key:'C-c C-e',command:'monad-expand-source-sections',description:'Expand every source commentary section (Monad extension).',run:()=>setAll(true),allowInText:true},
      {key:'C-c C-o',command:'monad-source-structured-view',description:'Toggle structured source reading and raw text (Monad extension).',run:()=>setRaw(!state.raw),allowInText:true},
    ];
    keys.registerMap('global',bindings,{extend:true});
    keys.registerCommands('source-sections',bindings);
  }
  commands();
  window.MonadCommentHeadings=Object.freeze({sync,parseSections:model.parse,foldAll:()=>setAll(false),expandAll:()=>setAll(true),toggleRaw:()=>setRaw(!state.raw),revealLine:goToLine,
    status:()=>({path:state.path,sections:state.sections.length,open:state.open.size,raw:state.raw})});
  sync();
})();

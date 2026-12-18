/* Cycle 12 · Read-only source visiting in the existing Info window tree.
 * No iframe, remote runtime, alternative file API, or unsaved-draft copying.
 * A source buffer is an ordinary MonadBuffers temporary buffer: it can move
 * between split windows without losing its rendered content or scroll state.
 */
(function(root,factory) {
  const api=factory();
  if(typeof module==='object'&&module.exports)module.exports=api;
  if(root?.document) {
    root.MonadSourceInfo=api;
    if(root.document.readyState==='loading')root.document.addEventListener('DOMContentLoaded',api.install,{once:true});
    else api.install();
  }
})(typeof globalThis!=='undefined'?globalThis:null,function(){
  'use strict';
  const C=()=>window.MonadSourceInfoContract;
  const D=()=>window.MonadBuffers;
  const K=()=>window.MonadEmacsKeys;
  const create=(tag,cls='',text='')=>{const item=document.createElement(tag);if(cls)item.className=cls;item.textContent=text;return item;};
  const visible=new Map();let catalog=null,catalogPromise=null,dialog=null,previousFocus=null;
  let topChrome=null,modelineChrome=null;
  const message=text=>{const e=document.getElementById('info-status');if(e)e.textContent=String(text);};
  const activeView=()=>{
    const state=D()?.session?.();return state?.active?.kind==='source'?state.active:null;
  };
  function usable(path){return C()?.validPath(path)===true;}
  function updateChrome(){
    const view=activeView(),enabled=Boolean(view?.source?.path);
    document.body.classList.toggle('source-info-active',enabled);
    if(topChrome){topChrome.hidden=!enabled;}
    if(modelineChrome){modelineChrome.hidden=!enabled;}
    if(!enabled)return;
    const source=view.source;
    if(topChrome){
      const name=topChrome.querySelector('.source-info-top-path');
      if(name)name.textContent=source.path;
      const line=topChrome.querySelector('.source-info-top-line');
      if(line)line.textContent=`Ln ${source.currentLine||source.targetLine||1}`;
    }
    if(modelineChrome)modelineChrome.textContent=`*source* ${source.path} · Ln ${source.currentLine||source.targetLine||1}`;
  }
  function installChrome(){
    const toolbar=document.querySelector('.info-document-toolbar');
    const modeline=document.querySelector('.info-modeline');
    if(!toolbar||!modeline)return;
    topChrome=create('span','source-info-top-chrome');topChrome.hidden=true;
    const eyebrow=create('span','info-overline','SOURCE / READ-ONLY');
    const name=create('strong','source-info-top-path');
    const line=create('span','source-info-top-line');
    const back=create('button','source-info-top-back','← Info');
    back.type='button';back.title='Return to the previous buffer (q)';
    back.addEventListener('click',()=>D().previous());
    topChrome.append(eyebrow,name,line,back);toolbar.prepend(topChrome);
    modelineChrome=create('span','source-info-mode-chrome');modelineChrome.hidden=true;
    modeline.prepend(modelineChrome);
  }
  function displayElsewhere(){
    const info=window.MonadInfo;
    if(!info)return false;
    if(info.windowCount()<2){
      if(!info.splitWindow('row')){message('Unable to split another window.');return false;}
    }
    return info.otherWindow();
  }
  async function readCatalog(){
    if(catalog)return catalog;
    if(catalogPromise)return catalogPromise;
    catalogPromise=fetch('/__api/files',{cache:'no-store',headers:{Accept:'application/json'}})
      .then(async response=>{
        const value=await response.json();
        if(!response.ok)throw Error(value.error||`HTTP ${response.status}`);
        catalog=(Array.isArray(value.entries)?value.entries:[]).filter(row=>row.kind==='text'&&usable(row.path));
        return catalog;
      }).finally(()=>{catalogPromise=null;});
    return catalogPromise;
  }
  function goto(view,line,focus=false){
    if(!view?.source?.lines)return false;
    const source=view.source,contract=C();
    const number=contract.lineNumber(line,source.lines.length);
    source.targetLine=number;
    const requested=contract.pageFor(number,source.lines.length);
    if(requested.index!==source.pageIndex)renderPage(view,requested);
    const target=view.content.querySelector(`[data-source-line="${number}"]`);
    if(!target)return false;
    for(const previous of view.content.querySelectorAll('.source-info-target'))previous.classList.remove('source-info-target');
    target.classList.add('source-info-target');
    target.scrollIntoView({block:'center',behavior:'instant'});
    if(focus){target.tabIndex=0;target.focus({preventScroll:true});}
    source.currentLine=number;
    source.status.textContent=`Ln ${number} / ${source.lines.length} · read-only disk snapshot`;
    updateChrome();
    if(source.edit)source.edit.href=contract.sourceHref(source.path,number,'edit');
    return true;
  }
  function renderPage(view,request){
    const src=view.source,contract=C();
    if(!src?.lines)return;
    const page=request||contract.pageFor(src.currentLine||1,src.lines.length);
    src.pageIndex=page.index;
    const ol=create('ol','source-info-code');ol.start=page.start;
    ol.setAttribute('aria-label',`Source lines ${page.start} through ${page.end}`);
    const fragment=document.createDocumentFragment();
    for(let line=page.start;line<=page.end;line++){
      const li=create('li','source-info-line');
      li.dataset.sourceLine=String(line);
      const code=create('code','source-info-text',src.lines[line-1]||' ');
      code.setAttribute('data-line',String(line));
      const link=create('a','source-info-line-link',String(line));
      link.href=contract.sourceHref(src.path,line);
      link.title=`Open ${src.path}:${line} in Source Desk`;
      link.setAttribute('aria-label',`Edit line ${line} in Source Desk`);
      li.append(link,code);fragment.append(li);
    }
    ol.append(fragment);src.code.replaceChildren(ol);
    src.pageLabel.textContent=`${page.start}–${page.end} / ${src.lines.length}`;
    src.previous.disabled=page.index===0;
    src.next.disabled=page.end>=src.lines.length;
  }
  function renderSource(view,payload){
    const content=view.content,contract=C();
    content.replaceChildren();
    const heading=create('header','source-info-header');
    const overline=create('p','source-info-overline','LOCAL SOURCE · READ ONLY');
    const title=create('h1','source-info-title',payload.path.split('/').at(-1));
    const path=create('p','source-info-path',payload.path);
    const note=create('p','source-info-note','This is the saved repository version. Unsaved drafts in Source Desk are intentionally not mirrored.');
    const toolbar=create('nav','source-info-actions');toolbar.setAttribute('aria-label','Source file actions');
    const edit=create('a','source-info-primary','Edit in Source Desk ↗');
    edit.href=contract.sourceHref(payload.path,view.source.targetLine,'edit');
    edit.title='Open the editable file buffer in Source Desk';
    const copy=create('button','','Copy source link');copy.type='button';
    copy.addEventListener('click',()=>{
      const href=new URL(contract.infoHref(payload.path,view.source.currentLine),location.href).href;
      if(navigator.clipboard?.writeText){void navigator.clipboard.writeText(href).then(()=>message('Source location copied.')).catch(()=>message('Clipboard permission denied.'));}
      else message(href);
    });
    const jump=create('button','','Go to line');jump.type='button';jump.addEventListener('click',promptLine);
    const locate=create('button','','Another window');locate.type='button';locate.addEventListener('click',()=>void openFile(payload.path,{line:view.source.currentLine,otherWindow:true}));
    toolbar.append(edit,jump,locate,copy);
    const meta=create('p','source-info-revision',`SHA-256 ${payload.sha256?.slice(0,16)||'unknown'} · ${payload.lines||view.source.lines.length} lines · UTF-8`);
    heading.append(overline,title,path,note,toolbar,meta);
    const pagination=create('nav','source-info-pagination');pagination.setAttribute('aria-label','Source pagination');
    const previous=create('button','','← Earlier lines');const label=create('span','','');const next=create('button','','Later lines →');
    previous.type=next.type='button';pagination.append(previous,label,next);
    const code=create('section','source-info-code-region');code.setAttribute('aria-label','Source code, selectable and linkable by line');
    const status=create('p','source-info-status','');status.setAttribute('aria-live','polite');
    content.append(heading,pagination,code,status);
    Object.assign(view.source,{code,previous,next,pageLabel:label,status,edit,content,bufferName:view.label});
    previous.addEventListener('click',()=>goto(view,view.source.pageIndex*contract.PAGE_LINES||1,true));
    next.addEventListener('click',()=>goto(view,(view.source.pageIndex+1)*contract.PAGE_LINES+1,true));
    renderPage(view);
    goto(view,view.source.targetLine||1);
  }
  async function load(view){
    if(!view||!view.source)return false;
    view.abort?.abort();const controller=new AbortController();view.abort=controller;
    const id=++view.generation;
    view.pending=true;
    view.content.replaceChildren(create('p','monad-buffer-status',`Loading ${view.source.path} from the repository…`));
    try{
      const response=await fetch(`/__api/source?${new URLSearchParams({path:view.source.path})}`,{signal:controller.signal,cache:'no-store',headers:{Accept:'application/json'}});
      const data=await response.json();
      if(!response.ok)throw Error(data.error||`HTTP ${response.status}`);
      if(data.kind!=='text'||!usable(data.path)||data.path!==view.source.path)throw Error('Not a readable UTF-8 source file.');
      if(view.generation!==id)return false;
      view.pending=false;
      view.source.lines=C().splitLines(data.content);
      view.source.revision=data.sha256;
      view.source.payload=data;
      renderSource(view,data);
      return true;
    }catch(error){
      if(error.name==='AbortError'||view.generation!==id)return false;
      view.pending=false;
      view.content.replaceChildren(create('p','monad-buffer-error',error.message||'Cannot read source file.'));
      const retry=create('button','source-info-retry','Retry');retry.type='button';retry.addEventListener('click',()=>void load(view));view.content.append(retry);
      message(`Source: ${error.message}`);return false;
    }
  }
  async function openFile(path,{line=1,otherWindow=false}={}){
    if(!usable(path)){message('Choose a safe repository-relative file path.');return false;}
    if(otherWindow&&!displayElsewhere())return false;
    const wanted=C().lineNumber(line),old=visible.get(path);
    if(old&&D().bufferEntries().some(item=>item.id===old.id)&&D().switchToBuffer(old.id)){
      old.view.source.targetLine=wanted;
      if(old.view.source.lines)goto(old.view,wanted);
      else if(old.view.pending&&old.view.resume)void old.view.resume();
      return true;
    }
    const view=D()?.openSourceView?.(C().sourceBufferName(path));
    if(!view){message('The shared buffer workspace is unavailable.');return false;}
    view.source={path,targetLine:wanted,currentLine:wanted,pageIndex:-1,lines:null};
    updateChrome();
    visible.set(path,{id:view.id,view});
    view.resume=()=>load(view);
    void load(view);
    return true;
  }
  function closeDialog(){
    if(!dialog)return;
    const popup=dialog;dialog=null;
    if(popup.open)popup.close();popup.remove();
    previousFocus?.isConnected&&previousFocus.focus({preventScroll:true});previousFocus=null;
  }
  function picker({otherWindow=false}={}){
    closeDialog();previousFocus=document.activeElement;
    const popup=create('dialog','source-info-picker');dialog=popup;
    const title=create('h2','','Find source file');
    const description=create('p','','C-x C-r · Read a repository file in this window, without modifying Source Desk drafts.');
    const input=create('input');input.type='search';input.autocomplete='off';input.spellcheck=false;
    input.placeholder='documentation/README.org · src/main.c';input.setAttribute('aria-label','Repository-relative file path');
    input.setAttribute('role','combobox');input.setAttribute('aria-autocomplete','list');input.setAttribute('aria-expanded','true');
    const results=create('div','source-info-picker-results');results.id='source-info-picker-results';results.setAttribute('role','listbox');input.setAttribute('aria-controls',results.id);
    const status=create('p','source-info-picker-status','Loading local file catalog…');status.setAttribute('role','status');
    let items=[],selection=0;
    function update(){
      const value=input.value.trim();
      items=(window.MonadCompletion?.rank(catalog.map(row=>({label:row.path,detail:row.suffix||''})),value,12)
        || catalog.filter(row=>row.path.toLowerCase().includes(value.toLowerCase())).slice(0,12).map(row=>({label:row.path})));
      selection=Math.min(selection,Math.max(0,items.length-1));results.replaceChildren();
      items.forEach((row,i)=>{
        const button=create('button','source-info-choice',row.label);button.type='button';
        button.setAttribute('role','option');button.setAttribute('aria-selected',String(i===selection));
        button.id=`source-info-candidate-${i}`;button.addEventListener('click',()=>choose(row.label));
        results.append(button);
      });
      if(items.length)input.setAttribute('aria-activedescendant',`source-info-candidate-${selection}`);
      else input.removeAttribute('aria-activedescendant');
      status.textContent=items.length?`${items.length} local matches · Tab completes · Enter opens`:'Enter a repository-relative path. Exact paths are accepted.';
    }
    function choose(value){if(!usable(value)){status.textContent='Invalid repository-relative path.';return;}
      closeDialog();void openFile(value,{otherWindow});
    }
    input.addEventListener('input',()=>{selection=0;update();});
    input.addEventListener('keydown',event=>{
      if(event.key==='Escape'||event.ctrlKey&&event.key.toLowerCase()==='g'){event.preventDefault();closeDialog();}
      else if(event.key==='ArrowDown'||event.key==='ArrowUp'||event.ctrlKey&&['n','p'].includes(event.key.toLowerCase())){
        event.preventDefault();if(items.length){selection=(selection+(event.key==='ArrowDown'||event.key.toLowerCase()==='n'?1:-1)+items.length)%items.length;update();}
      }else if(event.key==='Tab'){
        event.preventDefault();if(items[selection]){input.value=items[selection].label;update();}
      }else if(event.key==='Enter'){
        event.preventDefault();choose(items.find(row=>row.label===input.value.trim())?.label||input.value.trim()||items[selection]?.label||'');
      }
    });
    popup.addEventListener('cancel',event=>{event.preventDefault();closeDialog();});
    const cancel=create('button','source-info-picker-cancel','Cancel');cancel.type='button';cancel.addEventListener('click',closeDialog);
    popup.append(title,description,input,results,status,cancel);document.body.append(popup);popup.showModal();input.focus();
    if(catalog){update();return;}
    void readCatalog().then(()=>{if(dialog===popup)update();}).catch(error=>{
      if(dialog!==popup)return;catalog=[];status.textContent=`Catalog unavailable: ${error.message}. You can still enter an exact path.`;
    });
  }
  function promptLine(){
    const view=activeView();if(!view?.source?.lines)return false;
    const requested=window.prompt?.(`Go to line (1–${view.source.lines.length})`,String(view.source.currentLine||1));
    if(requested!==null&&requested!=='')goto(view,C().lineNumber(requested,view.source.lines.length),true);
    return true;
  }
  function findInSource(reverse=false){
    const view=activeView();if(!view?.source?.lines)return false;
    const term=window.prompt?.('Find text in saved source file',view.source.search||'');
    if(!term)return false;view.source.search=term;
    const lines=view.source.lines,lower=term.toLocaleLowerCase();
    const start=view.source.currentLine||1;
    for(let k=0;k<lines.length;k++){
      const i=(start-1+(reverse?-(k+1):k+1)+lines.length*2)%lines.length;
      if(lines[i].toLocaleLowerCase().includes(lower)){goto(view,i+1,true);message(`Source match: ${term} · Ln ${i+1}`);return true;}
    }
    message(`No source match for ${term}`);return false;
  }
  function symbolAtPoint(){
    const view=activeView();if(!view?.source?.lines)return '';
    const selected=window.getSelection?.()?.toString().trim();
    if(selected&&/^[\p{L}\p{N}_]{1,128}$/u.test(selected))return selected;
    const focused=document.activeElement?.closest?.('[data-source-line]');
    if(!focused)return '';
    const code=focused.querySelector('code')?.textContent||'';
    const match=code.match(/\b[\p{L}_][\p{L}\p{N}_]*/u);
    return match?.[0]||'';
  }
  function localDefinition(){
    const view=activeView();if(!view?.source?.lines)return false;
    const symbol=symbolAtPoint()||window.prompt?.('Local identifier (no cross-file index available)');
    if(!symbol||!/^[\p{L}_][\p{L}\p{N}_]{0,127}$/u.test(symbol))return false;
    const escaped=symbol.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
    const rx=new RegExp(`^\\s*(?:(?:def|function|class|type|pattern|module|const|let)\\s+)?${escaped}(?:\\s*(?::|=|\\(|\\{|\\s+where)|\\s*$)`,'u');
    const match=view.source.lines.findIndex(line=>rx.test(line));
    if(match<0){message(`No local definition of ${symbol} in ${view.source.path}. Use Source Desk for project-wide navigation.`);return false;}
    view.source.defReturn=view.source.currentLine;
    goto(view,match+1,true);message(`Local definition: ${symbol} · Ln ${match+1}`);return true;
  }
  function returnDefinition(){const view=activeView();if(!view?.source?.defReturn)return false;
    const n=view.source.defReturn;view.source.defReturn=null;return goto(view,n,true);
  }
  function install(){
    if(!document.getElementById('info-window-host')||!C()||!D()||!K())return;
    const keys=K();installChrome();
    const entries=[
      {key:'C-x C-r',command:'find-file-read-only',description:'Visit a saved local source file read-only in the selected window.',run:()=>picker()},
      {key:'C-x 4 r',command:'find-file-read-only-other-window',description:'Read a saved source file in a different Emacs window.',run:()=>picker({otherWindow:true})},
      {key:'C-c s',command:'monad-open-source-buffer',description:'Open a local source file in the Info workspace.',run:()=>picker()},
    ];
    keys.registerMap('info',entries,{extend:true});
    const sourceCommands=[
      {key:'q',command:'quit-window',description:'Return from the source buffer without killing it.',run:()=>D().previous()},
      {key:'C-x C-r',command:'find-file-read-only',description:'Visit another local source file read-only.',run:()=>picker()},
      {key:'C-x 4 r',command:'find-file-read-only-other-window',description:'Visit a saved source file in another window.',run:()=>picker({otherWindow:true})},
      {key:'M-g g',command:'goto-line',description:'Go to a line in this source buffer.',run:promptLine},
      {key:'C-s',command:'isearch-forward',description:'Find the next matching line in this saved file.',run:()=>findInSource()},
      {key:'C-r',command:'isearch-backward',description:'Find the previous matching line in this saved file.',run:()=>findInSource(true)},
      {key:'M-.',command:'source-find-local-definition',description:'Find a definition in this file only (not project-wide xref).',run:localDefinition},
      {key:'M-,',command:'xref-go-back',description:'Return to the previous source position after local definition lookup.',run:returnDefinition},
      {key:'C-v',command:'scroll-up-command',description:'Scroll this source buffer forward.',run:()=>activeView()?.content.scrollBy({top:activeView().content.clientHeight*.78,behavior:'instant'})},
      {key:'M-v',command:'scroll-down-command',description:'Scroll this source buffer backward.',run:()=>activeView()?.content.scrollBy({top:-activeView().content.clientHeight*.78,behavior:'instant'})},
      {key:'M-<',command:'beginning-of-buffer',description:'Go to the first source line.',run:()=>{const v=activeView();if(v?.source?.lines)goto(v,1,true);}},
      {key:'M->',command:'end-of-buffer',description:'Go to the final source line.',run:()=>{const v=activeView();if(v?.source?.lines)goto(v,v.source.lines.length,true);}},
    ];
    const shared=new Set(['C-x 2','C-x 3','C-x 0','C-x 1','C-x o','C-x +','C-x ^','C-x -','C-x {','C-x }',
      'C-x b','C-x 4 b','C-x C-b','C-x k','C-h k','C-h c','C-h b','C-h m','C-h f','C-h w',
      'C-g','M-x','C-c <left>','C-c <right>']);
    for(const record of keys.effectiveBindings()){
      if(shared.has(record.key))sourceCommands.push({...record});
    }
    keys.registerMap('source-read',sourceCommands);
    keys.registerCommands('source-info',[
      ...entries,{command:'monad-source-open-file',description:'Select a repository file to read beside GNU Info.',run:()=>picker()},
      {command:'monad-source-other-window',description:'Select a repository file in another reading window.',run:()=>picker({otherWindow:true})},
      {command:'monad-source-open-editor',description:'Open the current source file for editing in Source Desk.',run:()=>{
        const v=activeView();if(v?.source?.path)location.assign(C().sourceHref(v.source.path,v.source.currentLine,'edit'));
      }},
      {command:'monad-source-goto-line',description:'Go to a source line in the selected source buffer.',run:promptLine},
      {command:'monad-source-local-definition',description:'Search the open source file for a local definition.',run:localDefinition},
      {command:'monad-source-return',description:'Return from a source buffer to the previously displayed buffer.',run:()=>D().previous()},
    ]);
    document.addEventListener('focusin',()=>{
      const current=D()?.current?.();
      if(current==='source')keys.setActive('source-read');
      else if(!document.querySelector('dialog[open]'))keys.setActive('info');
      updateChrome();
    });
    const url=new URLSearchParams(location.search),path=url.get('source');
    if(path){
      if(usable(path))void openFile(path,{line:url.get('line')||1,otherWindow:url.get('split')==='right'});
      else message('The source link contains an invalid repository path.');
    }
  }
  return Object.freeze({install,openFile,picker,readCatalog,goto,findInSource,localDefinition});
});

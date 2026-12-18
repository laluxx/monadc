/* Real web buffers: preserve the native DOM and replace the *selected* window.
 * Wiki and Org buffers never live in a permanent second/right-hand panel.
 * A buffer has its own cursor, scroll, history and cancellable operations.
 */
(function(root,factory){
  const lib=factory();
  if(typeof module==='object' && module.exports)module.exports=lib;
  if(root?.document)root.MonadBuffers=lib;
})(typeof globalThis!=='undefined'?globalThis:null,function(){
  'use strict';
  const sessions=new WeakMap();
  // A buffer belongs to the browser tab, NOT to a specific display window.
  // Window-local stacks record display history only. An undisplayed buffer
  // retains its real DOM/editor state and can be selected by name elsewhere.
  const registry=new Map();
  let accessClock=0;
  // Buffers are durable until killed, not merely a stack of page overlays.
  // A window chooses which buffer to display; opening Help does not destroy
  // the Org or Wikipedia buffer it replaces. Browser-tab scope is explicit.
  let nextBufferId=0;
  let switchDialog=null;
  let switchOrigin=null;
  const E=(tag,cls='',text='')=>{const item=document.createElement(tag);item.className=cls;item.textContent=text;return item;};
  function host(){
    const pane=window.MonadInfo?.selectedWindow?.();
    if(pane)return {node:pane.shell,kind:'info',native:pane.reader};
    // Source Desk's workspace is a real editor window. Keep the project
    // explorer and outer shell visible while replacing only its contents.
    const source=document.body?.dataset?.page==='editor' || document.querySelector('#source-text');
    const target=source ? document.querySelector('#workspace') : null;
    return {node:target||document.querySelector('main')||document.querySelector('#wiki-reader-scroll')||document.body,kind:target?'source':'main',native:null};
  }
  function session(){
    const target=host();let state=sessions.get(target.node);
    if(state)return state;
    state={...target,stack:[],active:null,last:null,recent:[0],cycle:null,
      nativeName:target.kind==='info'?'*info*':target.kind==='source'?'*source-desk*':'*documentation*'};
    sessions.set(target.node,state);return state;
  }
  function touch(state,id,{preserveCycle=false}={}) {
    if(!preserveCycle)state.cycle=null;
    state.recent=[id,...state.recent.filter(entry=>entry!==id && (entry===0||registry.has(entry)))].slice(0,100);
    if(registry.has(id))registry.get(id).touched=++accessClock;
  }
  function pauseActive(state) {
    const view=state.active;
    if(!view)return;
    view.abort?.abort();view.generation=(view.generation||0)+1;
  }
  function ensureNative(state){
    if(!state.native)state.native=[...state.node.children].filter(child=>child!==state.active?.shell);
  }
  function hideNative(state,hidden){
    ensureNative(state);
    for(const node of Array.isArray(state.native)?state.native:[state.native]) {
      node.hidden=hidden;
      node.classList.toggle('monad-buffer-hidden',hidden);
    }
  }
  function nativeLabel(state){
    return state.kind==='info'?(window.MonadInfo?.selectedWindow?.()?.model?.name||state.nativeName):state.nativeName;
  }
  function caption(state,label){
    if(state.kind==='info'){
      const caption=state.node.querySelector(':scope > .info-window-caption');
      if(caption)caption.textContent=label;
    }
  }
  function open(kind,label){
    const state=session();
    if(state.active){
      pauseActive(state);
      state.active.scroll=state.active.content.scrollTop;
      state.active.shell.hidden=true;
      state.stack.push(state.active);
    }
    hideNative(state,true);
    const shell=E('section','monad-buffer', '');shell.dataset.buffer=kind;
    const toolbar=E('header','monad-buffer-toolbar');
    const back=E('button','monad-buffer-back','← Previous buffer');back.type='button';back.addEventListener('click',()=>previous());
    const labelNode=E('span','monad-buffer-name',label);
    const close=E('button','monad-buffer-close','q  ·  Return');close.type='button';close.addEventListener('click',()=>previous());
    toolbar.append(back,labelNode,close);
    const content=E('div','monad-buffer-content');content.tabIndex=0;
    shell.append(toolbar,content);state.node.append(shell);
    state.active={id:++nextBufferId,kind,label,shell,content,toolbar,scroll:0,owner:state,
      abort:null,generation:0,pending:false};
    registry.set(state.active.id,state.active);
    touch(state,state.active.id);
    caption(state,label);
    // A buffer switch selects its reading surface. Without this, a hidden
    // Wikipedia search input keeps focus and silently swallows C-x chords.
    content.focus({preventScroll:true});
    return {state,view:state.active};
  }
  function previous(){
    const state=session();if(!state.active)return false;
    pauseActive(state);
    state.active.shell.remove();state.last=state.active;
    // Return/quit does not kill an Emacs buffer; it becomes undisplayed.
    state.active.owner=null;
    state.active=state.stack.pop()||null;
    if(state.active){
      state.active.shell.hidden=false;state.active.content.scrollTop=state.active.scroll;
      caption(state,state.active.label);
      touch(state,state.active.id);
      if(state.active.pending && typeof state.active.resume==='function')void state.active.resume();
      state.active.content.focus({preventScroll:true});
    }else {
      hideNative(state,false);caption(state,nativeLabel(state));
      touch(state,0);
      const native=Array.isArray(state.native)?state.native[0]:state.native;
      if(native){native.tabIndex=native.tabIndex<0?0:native.tabIndex;native.focus({preventScroll:true});}
    }
    return true;
  }
  function closeAll(){let count=0;while(previous()&&count++<20){}return count;}
  function bufferEntries() {
    const state=session();
    // Every live temporary buffer is eligible, even one hidden in another
    // split or currently undisplayed. Native Info buffers remain window-local.
    const values=[{id:0,kind:'native',label:nativeLabel(state),
      selected:!state.active}];
    // Native Info buffers participate in the same named-buffer completion as
    // Org/Help/Wikipedia. They remain in place when another split selects one:
    // a display of *info* is a view, not exclusive ownership of a DOM shell.
    if(state.kind==='info')for(const entry of window.MonadInfo?.nativeBufferEntries?.()||[]){
      if(entry.selected)continue; // id 0 already names the current native buffer.
      values.push({id:'info:'+entry.name,kind:'info',label:entry.name,
        selected:false,displayed:entry.displayed});
    }
    for(const view of [...registry.values()].sort((a,b)=>(b.touched||0)-(a.touched||0)))values.push({id:view.id,kind:view.kind,label:view.label,
      selected:view===state.active,displayed:Boolean(view.owner?.active===view)});
    return values;
  }
  function restoreOrigin(origin,view) {
    if(origin.active===view){
      view.scroll=view.content.scrollTop;
      pauseActive(origin);
      origin.active=origin.stack.pop()||null;
      if(origin.active){origin.active.shell.hidden=false;origin.active.content.scrollTop=origin.active.scroll;
        caption(origin,origin.active.label);
        if(origin.active.pending && typeof origin.active.resume==='function')void origin.active.resume();}
      else {hideNative(origin,false);caption(origin,origin.nativeName);}
    }else{
      const index=origin.stack.indexOf(view);
      if(index!==-1)origin.stack.splice(index,1);
    }
    view.owner=null;
    view.shell.hidden=true;
  }
  function switchToBuffer(id,options={}) {
    const state=session();
    // Distinct native Info buffers have symbolic names, not temporary DOM IDs.
    if(typeof id==='string' && id.startsWith('info:')){
      if(state.kind!=='info')return false;
      const name=id.slice(5);
      if(!window.MonadInfo?.nativeBufferEntries?.().some(item=>item.name===name))return false;
      if(state.active&&!switchToBuffer(0))return false;
      return Boolean(window.MonadInfo?.switchNativeBuffer?.(name));
    }
    const numeric=Number(id);
    if(!Number.isSafeInteger(numeric)||numeric<0)return false;
    if(numeric===0){
      if(state.active){pauseActive(state);state.active.scroll=state.active.content.scrollTop;
        state.active.shell.hidden=true;state.stack.push(state.active);state.active=null;}
      hideNative(state,false);caption(state,nativeLabel(state));touch(state,0,{preserveCycle:!!options.cycle});
      const native=Array.isArray(state.native)?state.native[0]:state.native;
      native?.focus?.({preventScroll:true});return true;
    }
    const next=registry.get(numeric);
    if(!next)return false;
    if(state.active===next){touch(state,numeric,{preserveCycle:!!options.cycle});return true;}
    // Relocate, rather than clone, a buffer shown in another Emacs window.
    // This preserves scroll, article history, Org markup, and event listeners.
    if(next.owner)restoreOrigin(next.owner,next);
    if(state.active){pauseActive(state);state.active.scroll=state.active.content.scrollTop;
      state.active.shell.hidden=true;state.stack.push(state.active);}
    hideNative(state,true);
    state.node.append(next.shell);
    state.active=next;next.owner=state;next.shell.hidden=false;
    caption(state,next.label);next.content.scrollTop=next.scroll;
    touch(state,numeric,{preserveCycle:!!options.cycle});
    next.content.focus({preventScroll:true});
    if(next.pending && typeof next.resume==='function')void next.resume();
    return true;
  }
  function cycleBuffer(direction=-1) {
    const state=session(),currentId=state.active?.id||0;
    // Freeze the display-order ring during a consecutive C-x Left/Right
    // sequence. Updating MRU after each movement must not produce an A/B
    // toggle when there are three or more buffers to visit.
    if(!state.cycle || state.cycle.order[state.cycle.index]!==currentId){
      const order=[currentId,...state.recent.filter(id=>id!==currentId&&(id===0||registry.has(id))),
        ...[0,...registry.keys()].filter(id=>id!==currentId&&!state.recent.includes(id))];
      state.cycle={order,index:0};
    }
    const cycle=state.cycle;
    if(cycle.order.length<=1)return false;
    const step=direction<0?1:-1;
    cycle.index=(cycle.index+step+cycle.order.length)%cycle.order.length;
    const id=cycle.order[cycle.index];
    const result=switchToBuffer(id,{cycle:true});
    if(!result)state.cycle=null;
    return result;
  }
  function killCurrentBuffer() {
    const state=session();if(!state.active)return false;
    pauseActive(state);
    const view=state.active;
    state.active=null;view.shell.remove();state.last=null;
    registry.delete(view.id);view.owner=null;
    window.MonadReadingPoint?.forgetBuffer?.(view);
    state.recent=state.recent.filter(id=>id!==view.id);
    if(state.stack.length){
      const next=state.stack.pop();state.active=next;next.shell.hidden=false;
      next.content.scrollTop=next.scroll;caption(state,next.label);
      touch(state,next.id);
      if(next.pending && typeof next.resume==='function')void next.resume();
      next.content.focus({preventScroll:true});
    }else{
      hideNative(state,false);caption(state,nativeLabel(state));touch(state,0);
      const native=Array.isArray(state.native)?state.native[0]:state.native;
      native?.focus?.({preventScroll:true});
    }
    return true;
  }
  function closeSwitcher() {
    if(!switchDialog)return;
    const popup=switchDialog;switchDialog=null;
    if(popup.open)popup.close();popup.remove();
    if(switchOrigin?.isConnected)switchOrigin.focus({preventScroll:true});
    switchOrigin=null;
  }
  function promptSwitch() {
    if(typeof document==='undefined')return false;
    closeSwitcher();switchOrigin=document.activeElement;
    const popup=E('dialog','monad-buffer-switch-dialog');
    popup.setAttribute('aria-labelledby','monad-buffer-switch-title');
    const title=E('h2','','Switch to buffer');title.id='monad-buffer-switch-title';
    const hint=E('p','','C-x b · Select any open buffer in this workspace. Escape cancels.');
    const input=E('input');input.type='search';input.autocomplete='off';
    input.setAttribute('aria-label','Buffer name');input.placeholder='Buffer name…';
    input.setAttribute('role','combobox');input.setAttribute('aria-autocomplete','list');
    input.setAttribute('aria-expanded','true');
    const results=E('div','monad-buffer-switch-results');results.setAttribute('role','listbox');
    results.id='monad-buffer-switch-results';input.setAttribute('aria-controls',results.id);
    const cancel=E('button','monad-buffer-switch-cancel','Cancel');cancel.type='button';
    cancel.addEventListener('click',closeSwitcher);
    const entries=bufferEntries();let filtered=[];let index=0;
    const choose=id=>{closeSwitcher();switchToBuffer(id);};
    function update(){
      const term=input.value.trim().toLocaleLowerCase();
      filtered=entries.filter(row=>!term || (row.label+' '+row.kind).toLocaleLowerCase().includes(term));
      index=Math.min(index,Math.max(0,filtered.length-1));results.replaceChildren();
      for(const [i,row] of filtered.entries()){
        const item=E('button','monad-buffer-switch-choice',row.label+'  ·  '+row.kind);
        item.type='button';item.setAttribute('role','option');item.setAttribute('aria-selected',String(i===index));
        item.dataset.bufferId=String(row.id);item.id='monad-buffer-choice-'+row.id;
        item.tabIndex=-1;
        item.addEventListener('click',()=>choose(row.id));results.append(item);
      }
      if(!filtered.length)results.append(E('p','monad-buffer-empty','No matching buffers.'));
      if(filtered[index])input.setAttribute('aria-activedescendant','monad-buffer-choice-'+filtered[index].id);
      else input.removeAttribute('aria-activedescendant');
    }
    input.addEventListener('input',()=>{index=0;update();});
    input.addEventListener('keydown',event=>{
      if(event.key==='ArrowDown'||event.key==='ArrowUp'){
        event.preventDefault();if(!filtered.length)return;
        index=(index+(event.key==='ArrowDown'?1:-1)+filtered.length)%filtered.length;update();
      }else if(event.key==='Enter'){
        event.preventDefault();if(filtered[index])choose(filtered[index].id);
      }else if(event.key==='Escape'||event.ctrlKey&&event.key.toLowerCase()==='g'){
        event.preventDefault();closeSwitcher();
      }
    });
    popup.addEventListener('cancel',event=>{event.preventDefault();closeSwitcher();});
    popup.append(title,hint,input,results,cancel);document.body.append(popup);switchDialog=popup;
    if(typeof popup.showModal==='function')popup.showModal();else popup.setAttribute('open','');
    update();input.focus();return true;
  }
  function listBuffers() {
    if(typeof document==='undefined')return false;
    const entries=bufferEntries();
    return openHelp('*Buffer List*',content=>{
      const title=E('h1','','Buffers');
      const intro=E('p','','Live buffers across this workspace. A buffer can move between split windows without losing its state.');
      content.append(title,intro);
      const list=E('ul','monad-buffer-list');content.append(list);
      for(const row of entries){
        const li=E('li');const button=E('button','',row.label+' · '+row.kind);
        button.type='button';button.addEventListener('click',()=>switchToBuffer(row.id));
        li.append(button);list.append(li);
      }
    });
  }
  function returnFromTemporary(){
    const state=session();if(!state.active)return false;
    if(!['help','org','wikipedia','source'].includes(state.active.kind))return false;
    return previous();
  }
  function current(){const s=session();return s.active?.kind||'native';}
  function setMessage(view,text){view.content.replaceChildren(E('p','monad-buffer-status',text));}
  function openHelp(title='*Help*', render=()=>{}) {
    const {view}=open('help',title);
    render(view.content);
    view.content.scrollTop=0;
    return true;
  }
  function openWikipedia(query=''){
    const clean=window.MonadWikiCore?.cleanQuery||String;
    const term=clean(query);
    const {state,view}=open('wikipedia','*wikipedia*'+(term?' · '+term:''));
    const core=window.MonadWikiCore;
    if(!core){setMessage(view,'Wikipedia infrastructure is unavailable.');return false;}
    const controls=E('form','monad-buffer-search');
    const input=E('input');input.type='search';input.placeholder='Search local Wikipedia…';input.value=term;input.setAttribute('aria-label','Local Wikipedia search');
    const run=E('button','','Search');run.type='submit';controls.append(input,run);
    const article=E('div','monad-buffer-article');article.append(E('p','','Searching your local encyclopedia…'));
    view.content.append(controls,article);
    const history=[],future=[];let currentArticle='';
    let lastTitle=term,lastLookup=true;
    view.pending=false;
    const actions=E('div','monad-buffer-history');
    const back=E('button','','← Article back'),forward=E('button','','Forward →');
    back.type=forward.type='button';actions.append(back,forward);controls.after(actions);
    const buttons=()=>{back.disabled=!history.length;forward.disabled=!future.length;};
    const perform=async(title,lookup=false,record=true)=>{
      lastTitle=title;lastLookup=lookup;view.pending=true;
      view.abort?.abort();const controller=new AbortController();view.abort=controller;
      const id=++view.generation;
      article.replaceChildren(E('p','monad-buffer-status',lookup?'Searching local articles…':`Opening ${title}…`));
      try{
        if(lookup){
          const response=await core.search(title,controller.signal);
          if(id!==view.generation)return;
          if(!response.ready){view.pending=false;article.replaceChildren(E('p','','No local Wikipedia corpus imported. Open the setup guide and import a Wikimedia dump.'));return;}
          const exact=response.results.find(item=>item.title.toLowerCase()===title.toLowerCase());
          if(exact)return perform(exact.title,false,record);
          const results=core.makeResults(response.results,value=>perform(value));
          view.pending=false;article.replaceChildren(E('h2','','Search results'),results);return;
        }
        const data=await core.article(title,controller.signal);
        if(id!==view.generation)return;
        if(record&&currentArticle&&currentArticle!==data.title){history.push(currentArticle);future.length=0;}
        currentArticle=data.title;input.value=data.title;view.pending=false;
        article.replaceChildren(core.buildArticle(data,{open:title=>perform(title)}));
        window.MonadEmacsKeys?.enhance(article);
        view.label=`*wikipedia* · ${data.title}`;
        view.toolbar.querySelector('.monad-buffer-name').textContent=view.label;
        caption(state,view.label);
        view.content.scrollTop=0;buttons();
      }catch(error){if(error.name==='AbortError'||id!==view.generation)return;
        view.pending=false;article.replaceChildren(E('p','monad-buffer-error',error.message||String(error)));}
    };
    view.resume=()=>perform(lastTitle,lastLookup,false);
    controls.addEventListener('submit',event=>{event.preventDefault();void perform(input.value,true);});
    back.addEventListener('click',()=>{if(!history.length)return;
      const target=history.pop();if(currentArticle)future.push(currentArticle);void perform(target,false,false);buttons();});
    forward.addEventListener('click',()=>{if(!future.length)return;
      const target=future.pop();if(currentArticle)history.push(currentArticle);void perform(target,false,false);buttons();});
    buttons();
    if(term)void perform(term,true);else {article.replaceChildren(E('h2','','Your local encyclopedia'),E('p','','Search or select a word and press Alt+W. Everything is served from your own Wikipedia corpus.'));input.focus();}
    return true;
  }
  function openOrg(path='documentation/README.org',fragment=''){
    const {state,view}=open('org',`*org* · ${path.split('/').at(-1)}`);
    view.pending=true;
    const load=async()=>{
      setMessage(view,'Loading Org document…');
      view.abort?.abort();const controller=new AbortController();view.abort=controller;
      const generation=++view.generation;
      try{
        const url=`/__api/org/render?${new URLSearchParams({path})}`;
        const result=await fetch(url,{signal:controller.signal,cache:'no-store'});
        const data=await result.json();if(!result.ok)throw Error(data.error||'Org document unavailable');
        if(generation!==view.generation)return;
        const callbacks={openWikipedia,openOrg,
          ...(window.MonadSourceInfo?.openFile ? {openSource:path=>window.MonadSourceInfo.openFile(path)} : {}),
          openInfo:(manual,node)=>{
          if(window.MonadInfo){previous();window.MonadInfo.navigate({manual,node});}
          else location.assign(`info.html?${new URLSearchParams({manual,node})}`);
        },runCommand:name=>window.MonadEmacsKeys?.executeCommand?.(name)};
        view.content.replaceChildren(window.MonadOrg.render(document,data,callbacks));
        view.pending=false;
        window.MonadEmacsKeys?.enhance(view.content);
        if(fragment){
          const headings=data.headings||[];
          const searched=fragment.startsWith('#') ? fragment.slice(1) : fragment;
          const headline=searched.startsWith('*')
            ? headings.find(h=>h.title===searched.slice(1))?.id
            : headings.find(h=>h.title===searched)?.id;
          const wanted=headline||searched;
          const destination=[...view.content.querySelectorAll('[id]')].find(el=>el.id===wanted||el.dataset.orgTarget===searched);
          destination?.scrollIntoView({block:'start'});
        }
      }catch(error){
        if(error.name!=='AbortError'&&generation===view.generation){
          view.pending=false;setMessage(view,error.message);
        }
      }
    };
    view.resume=load;
    void load();
    return true;
  }
  return Object.freeze({openWikipedia,openOrg,openHelp,previous,closeAll,current,host,session,
    bufferEntries,switchToBuffer,cycleBuffer,killCurrentBuffer,promptSwitch,listBuffers,returnFromTemporary,
    openSourceView:(label)=>open('source',label).view,
    bufferCount:()=>registry.size});
});

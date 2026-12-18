/* Source Desk Emacs commands and minibuffer. The editor owns each file's
 * editable source; dialogs are only views over its native buffer registry.
 * No in-memory unsaved draft is written to browser storage or remote services.
 */
(()=>{
  'use strict';
  const desk=window.MonadSourceDesk,keys=window.MonadEmacsKeys;
  if(!desk||!keys)return;
  const completion=window.MonadCompletion;
  const E=(tag,cls='',text='')=>{const e=document.createElement(tag);e.className=cls;e.textContent=text;return e;};
  const count=document.getElementById('source-buffers-count');
  let modal=null,opener=null,search=null,mode='',query=null,resultIndex=0,results=[],activeQuery='',direction=1;
  const hist={file:completion.history(),buffer:completion.history(),line:completion.history()};
  const originalSelection={start:0,end:0};
  function close(){
    if(!modal)return;
    if(modal.open)modal.close();modal.remove();modal=null;search=null;
    if(opener?.isConnected)opener.focus({preventScroll:true});opener=null;
  }
  function updateCount(){
    if(!count)return;
    const items=desk.entries();
    count.textContent=String(items.length);
    count.title=`${items.length} visited source buffers; ${items.filter(x=>x.modified).length} modified`;
    document.getElementById('source-buffers-toggle')?.classList.toggle('source-has-drafts',items.some(x=>x.modified));
  }
  async function switchFile(path){
    if(!path)return;
    close();window.MonadBuffers?.closeAll?.();
    await desk.open(path);updateCount();
  }
  const rowsFor=kind=>{
    if(kind==='file')return desk.files().map(path=>({label:path,detail:'Project file',path}));
    if(kind==='buffer')return desk.entries().map(b=>({label:b.path,detail:`${b.modified?'● modified · ':''}${b.mode} · ${b.kind}`,path:b.path}));
    return [];
  };
  function minibuffer(kind){
    close();mode=kind;opener=document.activeElement;resultIndex=0;
    const dialog=E('dialog','source-minibuffer');dialog.setAttribute('aria-label',kind==='file'?'Find file':kind==='buffer'?'Switch buffer':'Go to line');
    const header=E('header','source-mini-heading');
    header.append(E('span','','M-x'),E('strong','',kind==='file'?'Find file':kind==='buffer'?'Switch to buffer':'Go to line'));
    const cancel=E('button','source-mini-close','×');cancel.type='button';cancel.setAttribute('aria-label','Cancel minibuffer');cancel.addEventListener('click',close);header.append(cancel);
    const input=E('input','source-mini-input');input.type='search';input.spellcheck=false;input.autocomplete='off';input.placeholder=kind==='file'?'project/path/file.mon':kind==='buffer'?'Select an open buffer':'Line number';
    input.setAttribute('aria-label',kind==='file'?'Project-relative file name':kind==='buffer'?'Buffer name':'Line number');
    const list=E('div','source-mini-results');list.id='source-minibuffer-results';list.setAttribute('role','listbox');
    input.setAttribute('role','combobox');input.setAttribute('aria-autocomplete','list');input.setAttribute('aria-controls',list.id);input.setAttribute('aria-expanded','true');
    const footer=E('p','source-mini-hint','Tab complete · C-n / C-p choose · M-p / M-n history · Enter select · C-g quit');
    dialog.append(header,input,list,footer);document.body.append(dialog);
    modal=dialog;search=input;
    function render(){
      results=kind==='line'?[]:completion.rank(rowsFor(kind),input.value,80);
      resultIndex=Math.min(resultIndex,Math.max(0,results.length-1));list.replaceChildren();
      for(const [i,row]of results.entries()){
        const button=E('button','source-mini-choice');button.type='button';button.id=`source-mini-choice-${i}`;
        button.setAttribute('role','option');button.setAttribute('aria-selected',String(i===resultIndex));
        button.append(E('strong','',row.label),E('small','',row.detail));
        button.addEventListener('click',()=>choose(row));
        list.append(button);
      }
      const selected=list.children[resultIndex];
      if(selected)input.setAttribute('aria-activedescendant',selected.id);
      else input.removeAttribute('aria-activedescendant');
      footer.textContent=kind==='line'?'Enter a positive line number · C-g cancels':`${results.length} matching ${kind==='file'?'project files':'visited buffers'} · Tab complete · C-n / C-p choose · C-g quit`;
    }
    function choose(row){
      if(kind==='line'){
        const n=Number.parseInt(input.value,10);
        if(!Number.isSafeInteger(n)||n<1){footer.textContent='Enter a positive integer line number.';return;}
        hist.line.record(String(n));close();desk.goLine(n);return;
      }
      const selected=(row||results[resultIndex])?.path||input.value.trim();
      if(!selected)return;
      if(kind==='buffer'&&!desk.registry.get(selected)){
        footer.textContent='No buffer by that name. Use C-x C-f to visit a file.';return;
      }
      if(!desk.files().includes(selected)&&!desk.registry.get(selected)){
        footer.textContent='File is not in the local source catalog.';return;
      }
      hist[kind].record(selected);void switchFile(selected);
    }
    input.addEventListener('input',()=>{resultIndex=0;render();});
    input.addEventListener('keydown',event=>{
      if(event.key==='Escape'||event.ctrlKey&&event.key.toLowerCase()==='g'){
        event.preventDefault();event.stopPropagation();close();return;
      }
      if(event.key==='ArrowDown'||event.key==='ArrowUp'||event.ctrlKey&&['n','p'].includes(event.key.toLowerCase())){
        event.preventDefault();const d=event.key==='ArrowDown'||event.key.toLowerCase()==='n'?1:-1;
        resultIndex=Math.max(0,Math.min(results.length-1,resultIndex+d));render();return;
      }
      if(event.altKey&&['n','p'].includes(event.key.toLowerCase())){
        event.preventDefault();input.value=hist[kind].move(event.key.toLowerCase()==='p'?-1:1,input.value);render();return;
      }
      if(event.key==='Tab'&&results.length){
        event.preventDefault();const prefix=completion.commonPrefix(results.map(row=>row.label));
        input.value=prefix&&prefix.length>input.value.length?prefix:results[resultIndex].label;
        render();return;
      }
      if(event.key==='Enter'){event.preventDefault();choose();}
    });
    dialog.addEventListener('cancel',event=>{event.preventDefault();close();});
    dialog.showModal();render();input.focus();
  }
  function openBuffersList(){
    updateCount();
    window.MonadEmacsHelp?.open('*Buffer List*',(doc,root)=>{
      const intro=E('p','source-buffers-intro','Source Desk file buffers live in this browser tab. Unsaved drafts remain in memory until explicitly saved, killed, or the tab is closed.');root.append(intro);
      const table=E('table','source-buffer-list');
      const head=E('tr');for(const name of ['State','Buffer','Mode','Action'])head.append(E('th','',name));table.append(head);
      for(const item of desk.entries()){
        const tr=E('tr');tr.append(E('td','',`${item.selected?'▶ ':''}${item.modified?'●':''}`));
        tr.append(E('td','',item.path),E('td','',item.mode));
        const cell=E('td');const open=E('button','source-buffer-open','Visit');open.type='button';open.addEventListener('click',()=>switchFile(item.path));
        cell.append(open);tr.append(cell);table.append(tr);
      }
      root.append(table);
    });
  }
  function killBuffer(){
    const path=desk.current();if(!path)return;
    desk.snapshot();const entry=desk.registry.get(path);
    if(entry&&desk.registry.dirty(path)&&!window.confirm(`Kill modified buffer ${path}? Its unsaved changes will be lost. Export the draft first if needed.`))return;
    desk.bufferKill(path,true);updateCount();
  }
  async function cycle(direction){
    desk.snapshot();const dest=desk.registry.cycleFrom(desk.current(),direction);
    if(dest)await switchFile(dest);
  }
  function setMark(){desk.setMark();}
  function exchange(){if(!desk.exchangeMark())document.getElementById('file-message').textContent='No mark in this buffer.';}
  function popMark(){if(!desk.popMark())document.getElementById('file-message').textContent='Local mark ring empty.';}
  function wholeBuffer(){
    const path=desk.current();if(!path)return;
    const n=desk.getText().length;desk.registry.setMark(path,0);
    desk.select(n,0);
  }
  function startSearch(nextDirection=1){
    if(!desk.current())return;
    const existing=document.getElementById('source-isearch');
    if(existing){direction=nextDirection;step(true);return;}
    direction=nextDirection;activeQuery='';
    const position=desk.selection();originalSelection.start=position.start;originalSelection.end=position.end;
    const bar=E('div','source-isearch');bar.id='source-isearch';bar.setAttribute('role','search');
    const label=E('label','source-isearch-label',direction>0?'I-search:':'I-search backward:');
    const field=E('input','source-isearch-input');field.type='search';field.setAttribute('aria-label','Incremental search within current source buffer');field.autocomplete='off';field.spellcheck=false;
    const status=E('span','source-isearch-status','Type to find in current buffer');status.setAttribute('role','status');
    const done=E('button','source-isearch-done','Done');done.type='button';done.onclick=()=>stopSearch(false);
    bar.append(label,field,status,done);document.getElementById('workspace').append(bar);
    field.addEventListener('input',()=>{activeQuery=field.value;step(false);});
    field.addEventListener('keydown',event=>{
      if(event.key==='Escape'||event.ctrlKey&&event.key.toLowerCase()==='g'){
        event.preventDefault();stopSearch(true);return;
      }
      if(event.key==='Enter') {event.preventDefault();stopSearch(false);return;}
      if(event.ctrlKey&&['s','r'].includes(event.key.toLowerCase())){
        event.preventDefault();direction=event.key.toLowerCase()==='s'?1:-1;step(true);
      }
    });field.focus();
  }
  function step(repeat){
    const bar=document.getElementById('source-isearch');if(!bar)return;
    const input=bar.querySelector('input'),status=bar.querySelector('[role=status]');
    const term=input.value.trim();if(!term){status.textContent='Type to search';return;}
    const results=window.MonadSourceSearch.occurrences(desk.getText(),term);
    if(!results.length){status.textContent='Failing I-search · no matches';return;}
    const selection=desk.selection(),point=repeat?selection.start:originalSelection.start;
    const match=window.MonadSourceSearch.pick(results,point,direction,{include:!repeat});
    if(!match)return;
    const text=document.getElementById('source-text');text.setSelectionRange(match.start,match.end);
    text.scrollTop=Math.max(0,text.scrollTop); // selection remains native and accessible
    status.textContent=`${results.findIndex(item=>item.start===match.start)+1} / ${results.length} matches`;
    input.focus();
  }
  function stopSearch(cancel){
    const bar=document.getElementById('source-isearch');if(!bar)return;
    if(cancel){document.getElementById('source-text').setSelectionRange(originalSelection.start,originalSelection.end);}
    bar.remove();desk.focus();
  }
  // Canonical key bindings, including text-field-safe prefix sequences.
  const bindings=[
    ['C-x C-f','find-file','Visit a project file in its persistent Source Desk buffer.',()=>minibuffer('file')],
    ['C-x b','switch-to-buffer','Select a visited Source Desk buffer.',()=>minibuffer('buffer')],
    ['C-x C-b','list-buffers','Show source buffers, modification state and navigation actions.',openBuffersList],
    ['C-x k','kill-buffer','Kill the current file buffer after confirming unsaved changes.',killBuffer],
    ['C-x C-s','save-buffer','Save current source with revision conflict protection.',()=>desk.save()],
    ['C-x <left>','previous-buffer','Previous file buffer in the recent buffer ring.',()=>cycle(-1)],
    ['C-x <right>','next-buffer','Next file buffer in the recent buffer ring.',()=>cycle(1)],
    ['C-x C-q','read-only-mode','Toggle source preview and editable mode.',()=>desk.toggleMode()],
    ['C-SPC','set-mark-command','Set mark in the selected source file.',setMark],
    ['C-@','set-mark-command','Set mark in the selected source file.',setMark],
    ['C-x C-x','exchange-point-and-mark','Exchange point and mark within this file.',exchange],
    ['C-u C-SPC','pop-to-mark-command','Visit an older mark within this buffer.',popMark],
    ['C-x h','mark-whole-buffer','Select all source text with mark at the beginning.',wholeBuffer],
    ['M-g g','goto-line','Move to a line in the selected source file.',()=>minibuffer('line')],
    ['C-s','isearch-forward','Search forward in the current source buffer.',()=>startSearch(1)],
    ['C-r','isearch-backward','Search backward in the current source buffer.',()=>startSearch(-1)],
  ];
  const entries=bindings.map(([key,command,description,run])=>({key,command,description,run,allowInText:true}));
  keys.registerMap('global',entries,{extend:true});
  keys.registerMap('org',entries,{extend:true});
  keys.registerCommands('source-desk',entries);
  document.getElementById('source-buffers-toggle')?.addEventListener('click',()=>minibuffer('buffer'));
  document.addEventListener('input',event=>{if(event.target?.id==='source-text')updateCount();});
  document.addEventListener('click',event=>{if(event.target?.closest?.('#file-list,#open-file'))queueMicrotask(updateCount);});
  window.MonadSourceBuffersUI=Object.freeze({minibuffer,openBuffersList,startSearch,updateCount,stopSearch});
  updateCount();
})();

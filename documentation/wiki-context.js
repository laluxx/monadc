/* Any word opens a Wikipedia *buffer* in the selected web window.
 * The former right-hand dialog was removed: Info, Source Desk, manual reader
 * and ordinary pages all share the same buffer-switching contract.
 */
(() => {
  'use strict';
  if (window.parent!==window && window.frameElement?.id==='html-page-preview-frame')return;
  const core=window.MonadWikiCore;
  if(!core||!document.body||document.body.dataset.page==='wiki')return;
  const root=document.createElement('div');root.className='wiki-context-root';
  const launcher=document.createElement('button');launcher.type='button';launcher.className='wiki-launcher';
  launcher.textContent='W  Wikipedia';launcher.title='Replace selected window with a local Wikipedia buffer · Alt+W';
  const selectionAction=document.createElement('button');selectionAction.type='button';
  selectionAction.className='wiki-selection-action';selectionAction.textContent='W · Open Wikipedia buffer';
  selectionAction.hidden=true;
  root.append(launcher,selectionAction);document.body.append(root);
  let lastSelection='';
  function selectedWord(){
    const element=document.activeElement;
    if((element?.tagName==='TEXTAREA'||element?.tagName==='INPUT') &&
       typeof element.selectionStart==='number' && typeof element.selectionEnd==='number'){
      const start=element.selectionStart,end=element.selectionEnd;
      if(end>start)return core.cleanQuery(element.value.slice(start,end));
      const left=element.value.slice(0,start).match(/[\p{L}\p{N}\p{M}\p{Sm}\p{Pc}_-]+$/u)?.[0]||'';
      const right=element.value.slice(start).match(/^[\p{L}\p{N}\p{M}\p{Sm}\p{Pc}_-]+/u)?.[0]||'';
      if(left||right)return core.cleanQuery(left+right);
    }
    const selected=window.getSelection()?.toString();if(selected?.trim())return core.cleanQuery(selected);
    const iframe=document.querySelector('#manual-frame');
    try{const value=iframe?.contentWindow?.getSelection()?.toString();if(value?.trim())return core.cleanQuery(value);}catch{}
    return lastSelection;
  }
  function open(value=''){
    selectionAction.hidden=true;
    return window.MonadBuffers?.openWikipedia(core.cleanQuery(value||selectedWord()))||false;
  }
  function contextualSelection(view=window,frame=null){
    const selection=view.getSelection?.(),text=core.cleanQuery(selection?.toString()||'');
    if(!text||selection.isCollapsed||!selection.rangeCount){selectionAction.hidden=true;return;}
    lastSelection=text;
    const rect=selection.getRangeAt(0).getBoundingClientRect(),offset=frame?.getBoundingClientRect();
    selectionAction.dataset.term=text;
    selectionAction.style.left=Math.max(10,Math.min(innerWidth-235,rect.left+(offset?.left||0)))+'px';
    selectionAction.style.top=Math.max(10,Math.min(innerHeight-55,rect.bottom+(offset?.top||0)+9))+'px';
    selectionAction.hidden=false;
  }
  selectionAction.addEventListener('pointerdown',event=>event.preventDefault());
  selectionAction.addEventListener('click',()=>open(selectionAction.dataset.term));
  launcher.addEventListener('click',()=>open());
  document.addEventListener('mouseup',event=>{if(!event.target.closest?.('.wiki-context-root'))contextualSelection();});
  document.addEventListener('scroll',()=>{selectionAction.hidden=true;},true);
  document.addEventListener('keydown',event=>{
    if(event.defaultPrevented||event.isComposing)return;
    if(event.altKey&&!event.ctrlKey&&!event.metaKey&&event.code==='KeyW'){
      event.preventDefault();open();
    }
  });
  const iframe=document.querySelector('#manual-frame');
  iframe?.addEventListener('load',()=>{
    try{
      iframe.contentDocument?.addEventListener('mouseup',()=>contextualSelection(iframe.contentWindow,iframe));
      iframe.contentDocument?.addEventListener('selectionchange',()=>{
        const value=iframe.contentWindow?.getSelection()?.toString();if(value?.trim())lastSelection=core.cleanQuery(value);
      });
    }catch{}
  });
  window.MonadWiki=Object.freeze({open,selectedWord});
})();

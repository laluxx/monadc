/* Monad reading point and mark. Pure Unicode cursor model, with a native DOM
 * Range adapter. No canvas text, HTML rewriting, or global DOM selection cache.
 * A read-only point is a Unicode code-point offset, not a UTF-16 code unit.
 */
(function(root,factory){
  const lib=factory();
  if(typeof module==='object'&&module.exports)module.exports=lib;
  if(root?.document)root.MonadReadingPoint=lib;
})(typeof globalThis!=='undefined'?globalThis:null,function(){
  'use strict';
  const RING_MAX=16;
  const isWord=c=>!!c&&/[\p{L}\p{N}_]/u.test(c);
  const clamp=(x,max)=>Math.max(0,Math.min(max,Number.isFinite(x)?Math.trunc(x):0));
  class PointModel {
    constructor(text='',point=0){
      this.text=String(text);this.chars=Array.from(this.text);this.point=clamp(point,this.chars.length);
      this.mark=null;this.active=false;this.ring=[];this.column=null;
    }
    get length(){return this.chars.length;}
    at(offset,{vertical=false}={}){
      this.point=clamp(offset,this.length);if(!vertical)this.column=null;return this.point;
    }
    move(amount){return this.at(this.point+amount);}
    beginning(){return this.at(0);}
    end(){return this.at(this.length);}
    lineStart(pos=this.point){let i=clamp(pos,this.length);while(i>0&&this.chars[i-1]!=='\n')i--;return i;}
    lineEnd(pos=this.point){let i=clamp(pos,this.length);while(i<this.length&&this.chars[i]!=='\n')i++;return i;}
    beginningOfLine(){return this.at(this.lineStart());}
    endOfLine(){return this.at(this.lineEnd());}
    nextLine(direction){
      if(!direction)return this.point;
      const start=this.lineStart(),column=this.column??this.point-start;
      this.column=column;
      const target=direction>0?Math.min(this.length,this.lineEnd()+1)
        :start>0?this.lineStart(start-1):0;
      return this.at(Math.min(target+column,this.lineEnd(target)),{vertical:true});
    }
    word(direction){
      let p=this.point;
      if(direction>0){while(p<this.length&&!isWord(this.chars[p]))p++;
        while(p<this.length&&isWord(this.chars[p]))p++;
      }else{while(p>0&&!isWord(this.chars[p-1]))p--;
        while(p>0&&isWord(this.chars[p-1]))p--;}
      return this.at(p);
    }
    setMark(){
      // Two consecutive C-SPC commands toggle the region off, like the
      // common transient-mark interaction in GNU Emacs.
      if(this.active&&this.mark===this.point){this.active=false;return false;}
      if(this.mark!==null&&this.mark!==this.point){this.ring.unshift(this.mark);this.ring.length=Math.min(RING_MAX,this.ring.length);}
      this.mark=this.point;this.active=true;return true;
    }
    exchange(){
      if(this.mark===null)return false;
      const original=this.point;this.at(this.mark);this.mark=original;this.active=true;return true;
    }
    popMark(){
      if(this.mark===null)return false;
      const destination=this.mark;
      this.mark=this.ring.shift()??destination;
      this.ring.push(destination);this.ring.length=Math.min(RING_MAX,this.ring.length);
      this.at(destination);this.active=false;return true;
    }
    all(){this.mark=0;this.at(this.length);this.active=true;return true;}
    deactivate(){if(!this.active)return false;this.active=false;return true;}
    region(){return this.active&&this.mark!==null
      ?[Math.min(this.mark,this.point),Math.max(this.mark,this.point)]:null;}
    selectedText(){const range=this.region();return range?this.chars.slice(...range).join(''):'';}
    snapshot(){return {point:this.point,mark:this.mark,active:this.active,ring:[...this.ring]};}
    restore(snapshot){
      if(!snapshot||typeof snapshot!=='object')return;
      this.at(snapshot.point);this.mark=snapshot.mark===null?null:clamp(snapshot.mark,this.length);
      this.active=Boolean(snapshot.active)&&this.mark!==null;
      this.ring=(Array.isArray(snapshot.ring)?snapshot.ring:[]).slice(0,RING_MAX).map(x=>clamp(x,this.length));
    }
  }
  // DOM methods deliberately use Unicode code-point offsets; the browser's
  // Range boundary offsets are UTF-16, so surrogate pairs must be converted.
  const cpToUtf16=(text,cp)=>Array.from(text).slice(0,cp).join('').length;
  const utf16ToCp=(text,offset)=>Array.from(text.slice(0,offset)).length;
  function textNodes(root){
    if(!root?.ownerDocument)return[];
    const walker=root.ownerDocument.createTreeWalker(root,NodeFilter.SHOW_TEXT,{
      acceptNode(node){
        const element=node.parentElement;
        return element?.closest('[hidden],[aria-hidden="true"],script,style')
          ?NodeFilter.FILTER_REJECT:NodeFilter.FILTER_ACCEPT;
      }
    });
    const nodes=[];while(walker.nextNode())nodes.push(walker.currentNode);
    return nodes;
  }
  function domPosition(root,offset){
    let remaining=Math.max(0,Math.trunc(offset));
    const nodes=textNodes(root);
    for(const node of nodes){
      const size=Array.from(node.data).length;
      if(remaining<=size)return {node,offset:cpToUtf16(node.data,remaining)};
      remaining-=size;
    }
    const node=nodes.at(-1);return node?{node,offset:node.length}:{node:root,offset:0};
  }
  function domOffset(root,node,offset){
    if(!root?.contains(node))return null;
    const doc=root.ownerDocument;
    // Offset inside nested elements is handled by a DOM Range. The original
    // text, including Unicode in clickable anchors, remains the authority.
    try{
      const range=doc.createRange();range.selectNodeContents(root);range.setEnd(node,offset);
      // cloneContents keeps hidden attributes so offsets agree with readable
      // text, not with headings deliberately omitted by the renderer.
      return Array.from(textNodes(range.cloneContents()).map(n=>n.data).join('')).length;
    }catch{return null;}
  }
  let caret=null;
  function caretAt(root,model){
    const doc=root.ownerDocument;
    if(!caret){
      caret=doc.createElement('span');caret.className='monad-reading-caret';
      caret.setAttribute('aria-hidden','true');doc.body.append(caret);
    }
    try{
      const position=domPosition(root,model.point),range=doc.createRange();
      range.setStart(position.node,position.offset);range.collapse(true);
      const rect=range.getBoundingClientRect();
      const viewport=root.closest('.info-reading-surface,.monad-buffer-content')||root;
      const bounds=viewport.getBoundingClientRect();
      const visible=rect.height>0&&rect.bottom>=bounds.top&&rect.top<=bounds.bottom
        &&rect.left>=bounds.left-3&&rect.left<=bounds.right+3;
      caret.hidden=!visible;
      if(visible){
        caret.style.left=`${rect.left}px`;caret.style.top=`${rect.top}px`;
        caret.style.height=`${Math.max(12,rect.height)}px`;
      }
    }catch{caret.hidden=true;}
  }
  function modeline(model){
    const node=document.getElementById('info-point-position');
    if(!node)return;
    const chars=model.chars,position=model.point;
    let line=1,column=0;
    for(let i=0;i<position;i++){
      if(chars[i]==='\n'){line++;column=0;}else column++;
    }
    node.textContent=`Ln ${line}, Col ${column}`;
  }
  function showRange(root,model,scroll=true){
    const doc=root.ownerDocument,selection=doc.defaultView?.getSelection();
    if(!selection)return false;
    const end=domPosition(root,model.point),marked=model.region();
    const begin=marked?domPosition(root,marked[0]):end;
    const finish=marked?domPosition(root,marked[1]):end;
    const range=doc.createRange();
    try{range.setStart(begin.node,begin.offset);range.setEnd(finish.node,finish.offset);}catch{return false;}
    selection.removeAllRanges();selection.addRange(range);
    if(marked&&model.point===marked[0]&&typeof selection.extend==='function'){
      selection.collapse(finish.node,finish.offset);selection.extend(begin.node,begin.offset);
    }
    if(scroll){
      const cursor=doc.createRange();cursor.setStart(end.node,end.offset);cursor.collapse(true);
      const rect=cursor.getBoundingClientRect();
      const viewport=root.closest('.info-reading-surface,.monad-buffer-content')||root;
      const bounds=viewport.getBoundingClientRect();
      if(rect.height&&viewport.scrollBy){
        if(rect.bottom>bounds.bottom-40)viewport.scrollBy({top:rect.bottom-bounds.bottom+95,behavior:'instant'});
        else if(rect.top<bounds.top+28)viewport.scrollBy({top:rect.top-bounds.top-95,behavior:'instant'});
      }
    }
    modeline(model);caretAt(root,model);
    return true;
  }
  function captureDOM(root,model,{mouse=false}={}){
    const selection=root?.ownerDocument.defaultView?.getSelection();
    if(!selection||!root.contains(selection.focusNode))return false;
    const point=domOffset(root,selection.focusNode,selection.focusOffset);
    if(point===null)return false;
    model.at(point);
    if(mouse){
      if(!selection.isCollapsed&&root.contains(selection.anchorNode)){
        model.mark=domOffset(root,selection.anchorNode,selection.anchorOffset);
        model.active=model.mark!==null;
      }else model.deactivate();
    }
    modeline(model);caretAt(root,model);
    return true;
  }
  const native=new WeakMap(),temporary=new WeakMap();
  const globalMarks=typeof globalThis!=='undefined'&&globalThis.MonadGlobalMarks
    ?new globalThis.MonadGlobalMarks.GlobalMarkRing(16):null;
  // Emacs shares the mark and local mark ring between all windows displaying
  // one buffer, but keeps point and region activity window-local.
  function sharedMarks(model,shared){
    Object.defineProperties(model,{
      mark:{configurable:true,enumerable:true,get:()=>shared.mark,set:value=>{shared.mark=value;}},
      ring:{configurable:true,enumerable:true,get:()=>shared.ring,set:value=>{shared.ring=value;}},
    });
    return model;
  }
  function context(){
    if(typeof window==='undefined'||typeof document==='undefined')return null;
    const pane=window.MonadInfo?.selectedWindow?.();
    const view=window.MonadBuffers?.session?.().active;
    if(view&&view.owner){
      const root=view.kind==='wikipedia'?(view.content.querySelector('.monad-buffer-article')||view.content)
        :view.kind==='org'?(view.content.querySelector('.monad-org-paper')||view.content)
        :view.content;
      return {identity:view,root,key:`buffer:${view.id}`,storage:temporary};
    }
    if(pane){
      const root=pane.reader.querySelector('.info-node-body');
      const target=pane.model.current;
      if(!root||!target)return null;
      return {identity:pane,root,key:`info:${pane.model.name}\u0000${target.manual}\u0000${target.node}`,
        storage:native,buffer:pane.model};
    }
    return null;
  }
  function current(){
    const ctx=context();if(!ctx)return null;
    const {identity,root,key,storage}=ctx;
    let record=storage.get(identity);
    const text=textNodes(root).map(node=>node.data).join('');
    if(!record){record={key:'',model:null,cache:new Map()};storage.set(identity,record);}
    if(record.key!==key){
      if(record.model)record.cache.set(record.key,record.model.snapshot());
      record.key=key;record.model=new PointModel(text);
      if(ctx.buffer){
        const saved=record.cache.get(key);
        // Only point belongs to the view; marks belong to the Info buffer.
        if(saved)record.model.at(saved.point);
        sharedMarks(record.model,ctx.buffer.marks);
      }else record.model.restore(record.cache.get(key));
      // Native node transitions can exceed a long-lived tab's mark cache.
      if(record.cache.size>120)record.cache.delete(record.cache.keys().next().value);
    }else if(record.model.text!==text){
      const snapshot=record.model.snapshot();record.model=new PointModel(text);
      if(ctx.buffer){record.model.at(snapshot.point);sharedMarks(record.model,ctx.buffer.marks);}
      else record.model.restore(snapshot);
    }
    return {...ctx,model:record.model};
  }
  function status(message){const node=document.getElementById('info-status');if(node)node.textContent=message;}
  function run(action){
    const ctx=current();if(!ctx)return false;
    const {model,root}=ctx;
    const before=model.point,changed=action(model,root);
    if(changed===false)return false;
    showRange(root,model);
    if(model.active&&model.region())status(`Region ${model.region().join('–')} · point ${model.point} / ${model.length}`);
    else if(model.point!==before)status(`Point ${model.point} / ${model.length}`);
    return true;
  }
  function follow(){
    const ctx=current();if(!ctx)return false;
    const {root,model}=ctx;let offset=0;
    const links=[...root.querySelectorAll('a[href]')];
    for(const anchor of links){
      const start=domOffset(root,anchor,0);
      const end=domOffset(root,anchor,anchor.childNodes.length);
      if(start!==null&&end!==null&&model.point>=start&&model.point<=end){anchor.click();return true;}
    }
    // Info-follow-nearest-node does not silently choose a different link.
    status('No Info reference at point. Use TAB to visit the next link.');return false;
  }
  function atSelection(){const ctx=current();return ctx?captureDOM(ctx.root,ctx.model):false;}
  function setMark(){
    const ctx=current();if(!ctx)return false;
    const success=run(model=>model.setMark());
    if(success && ctx.model.active){
      const identity=ctx.buffer||ctx.identity;
      const location=ctx.buffer?.current||null;
      globalMarks?.record(identity,ctx.model.point,location);
    }
    return success;
  }
  async function popGlobalMark(){
    const entry=globalMarks?.pop();
    if(!entry){status('The global mark ring is empty.');return false;}
    if(entry.buffer?.name?.startsWith('*info*')){
      // A selected Help/Org/Wikipedia overlay must be hidden before an Info
      // mark can be restored; merely changing the underlying Info pane is
      // not enough to make its reading surface current.
      if(window.MonadBuffers?.current()!=='native')window.MonadBuffers?.switchToBuffer(0);
      const info=window.MonadInfo;
      if(!info?.switchNativeBuffer(entry.buffer.name))return false;
      const location=entry.location;
      const currentLocation=info.currentBuffer()?.current;
      if(location&&(location.manual!==currentLocation?.manual||location.node!==currentLocation?.node)){
        if(!await info.navigate(location,{record:false}))return false;
      }
    }else if(entry.buffer?.id){
      if(!window.MonadBuffers?.switchToBuffer(entry.buffer.id))return false;
    }else return false;
    const ctx=current();if(!ctx)return false;
    ctx.model.at(entry.position);ctx.model.deactivate();
    showRange(ctx.root,ctx.model);
    status(`Global mark · position ${ctx.model.point}`);
    return true;
  }
  function exchange(){return run(model=>model.exchange());}
  function popMark(){return run(model=>model.popMark());}
  function all(){return run(model=>model.all());}
  function deactivate(){const ctx=current();if(!ctx)return false;
    const changed=ctx.model.deactivate();if(changed)showRange(ctx.root,ctx.model,false);return changed;}
  function forgetBuffer(buffer){
    if(!buffer)return false;
    globalMarks?.discard(buffer);
    temporary.delete(buffer);
    return true;
  }
  function move(name){
    return run(model=>{
      const methods={forwardChar:()=>model.move(1),backwardChar:()=>model.move(-1),
        forwardWord:()=>model.word(1),backwardWord:()=>model.word(-1),
        nextLine:()=>model.nextLine(1),previousLine:()=>model.nextLine(-1),
        beginningOfLine:()=>model.beginningOfLine(),endOfLine:()=>model.endOfLine(),
        beginningOfBuffer:()=>model.beginning(),endOfBuffer:()=>model.end()};
      return methods[name]?.()??false;
    });
  }
  function install(){
    if(typeof document==='undefined')return;
    // Selection is stored on the document model; no synthetic click events.
    document.addEventListener('scroll',()=>{const ctx=current();if(ctx)caretAt(ctx.root,ctx.model);},{capture:true,passive:true});
    document.addEventListener('monad:info-pane',()=>{const ctx=current();if(ctx)showRange(ctx.root,ctx.model,false);});
    document.addEventListener('monad:info-node',()=>{const ctx=current();if(ctx)showRange(ctx.root,ctx.model,false);});
    document.addEventListener('pointerup',event=>{
      const ctx=current();if(ctx?.root.contains(event.target))captureDOM(ctx.root,ctx.model,{mouse:true});
    });
    const keys=window.MonadEmacsKeys;
    if(!keys)return;
    const defs=[
      ['C-f','forward-char','Move point forward one character.',()=>move('forwardChar')],
      ['C-b','backward-char','Move point back one character.',()=>move('backwardChar')],
      ['C-n','next-line','Move point one logical source line down.',()=>move('nextLine')],
      ['C-p','previous-line','Move point one source line up.',()=>move('previousLine')],
      ['C-a','move-beginning-of-line','Go to the beginning of the source line.',()=>move('beginningOfLine')],
      ['C-e','move-end-of-line','Go to the end of the source line.',()=>move('endOfLine')],
      ['M-f','forward-word','Move point forward over a word.',()=>move('forwardWord')],
      ['M-b','backward-word','Move point backward over a word.',()=>move('backwardWord')],
      ['C-SPC','set-mark-command','Set the mark and activate the region.',setMark],
      ['C-@','set-mark-command','Set the mark (alias for C-SPC).',setMark],
      ['C-x C-x','exchange-point-and-mark','Exchange point and mark, activating the region.',exchange],
      ['C-u C-SPC','pop-to-mark-command','Move point to a prior location in the local mark ring.',popMark],
      ['C-x C-SPC','pop-global-mark','Visit and rotate through marks in other buffers.',popGlobalMark],
      ['C-x h','mark-whole-buffer','Select all rendered content in the current reading buffer.',all],
      ['M-<','beginning-of-buffer','Move point to the beginning of this reading buffer.',()=>move('beginningOfBuffer')],
      ['M->','end-of-buffer','Move point to the end of this reading buffer.',()=>move('endOfBuffer')],
      ['C-g','keyboard-quit','Deactivate an active region or cancel the pending command.',deactivate],
      ['RET','Info-follow-nearest-node','Follow an Info reference at point.',follow],
    ];
    const records=defs.map(([key,command,description,run])=>({key,command,description,run}));
    keys.registerMap('info',records,{extend:true,active:true});
  }
  if(typeof window!=='undefined'&&window.document){
    if(window.document.readyState==='loading')window.document.addEventListener('DOMContentLoaded',install,{once:true});
    else install();
  }
  return Object.freeze({PointModel,cpToUtf16,utf16ToCp,domPosition,domOffset,
    current,run,move,setMark,exchange,popMark,popGlobalMark,all,deactivate,follow,atSelection,
    showRange,captureDOM,forgetBuffer,globalMarkRing:()=>globalMarks,install});
});

/* Source Desk file buffers. DOM-independent, no persistence and no network.
 * A visiting buffer owns its text and disk revision; windows hold display
 * position. Saving one buffer must never replace another buffer's revision.
 * Pure module: same contract is exercised by Node and the browser.
 */
(function(root,factory){
  const api=factory();
  if(typeof module==='object'&&module.exports)module.exports=api;
  if(root?.document)root.MonadSourceBuffers=api;
})(typeof globalThis!=='undefined'?globalThis:null,function(){
  'use strict';
  const MAX_BUFFERS=256,MAX_MARKS=16;
  const safePath=path=>typeof path==='string'&&path.length>0&&path.length<=4096
    &&!path.startsWith('/')&&!path.includes('\\')
    &&path.split('/').every(p=>p&&p!=='.'&&p!=='..'&&!/[\u0000-\u001f\u007f]/u.test(p));
  const clamp=(x,n)=>Math.max(0,Math.min(n,Number.isFinite(x)?Math.trunc(x):0));
  const normalize=t=>String(t??'').replace(/\r\n?/g,'\n');
  class Registry {
    constructor(limit=MAX_BUFFERS){
      if(!Number.isInteger(limit)||limit<1||limit>MAX_BUFFERS)throw Error('Invalid source-buffer limit');
      this.limit=limit;this.buffers=new Map();this.order=[];this.cycle=null;
    }
    get(path){return this.buffers.get(path)||null;}
    entries(){return this.order.map(path=>this.get(path)).filter(Boolean);}
    touch(path,{preserveCycle=false}={}){
      if(!this.buffers.has(path))return false;
      this.order=[path,...this.order.filter(item=>item!==path)];
      if(!preserveCycle)this.cycle=null;
      return true;
    }
    visit(payload){
      if(!payload||!safePath(payload.path))throw Error('Invalid source file path');
      const path=payload.path;
      if(this.buffers.has(path)){this.touch(path,{preserveCycle:this.cycle?.order[this.cycle.index]===path});return this.get(path);}
      if(this.buffers.size>=this.limit)throw Error('Too many source buffers; kill a buffer first');
      const saved=normalize(payload.content);
      const buffer={path,kind:String(payload.kind||'text'),editable:payload.editable===true,
        payload:{...payload},saved,revision:String(payload.sha256||''),text:saved,
        position:null,mode:'read',mark:null,marks:[],conflict:false,saveInFlight:false};
      this.buffers.set(path,buffer);this.touch(path);return buffer;
    }
    record(path,fields){
      const b=this.get(path);if(!b)return false;
      if(fields&&typeof fields==='object'){
        if(typeof fields.text==='string')b.text=normalize(fields.text);
        if(fields.position&&fields.position.path===path)b.position={...fields.position};
        if(fields.mode==='read'||fields.mode==='edit')b.mode=fields.mode;
        if(fields.mark===null)b.mark=null;
        else if(Number.isInteger(fields.mark))b.mark=clamp(fields.mark,b.text.length);
        if(typeof fields.conflict==='boolean')b.conflict=fields.conflict;
      }
      return true;
    }
    dirty(path){const b=this.get(path);return !!b&&b.text!==b.saved;}
    modified(){return this.entries().filter(b=>this.dirty(b.path));}
    // Disk receipt may arrive after switching to another file. Only a receipt
    // matching the revision originally submitted can update this buffer.
    saved(path,expectedRevision,submittedText,nextRevision){
      const b=this.get(path);
      if(!b||b.revision!==expectedRevision||typeof nextRevision!=='string'||!nextRevision)return false;
      b.revision=nextRevision;b.saved=normalize(submittedText);b.conflict=false;
      b.payload={...b.payload,sha256:nextRevision,content:b.saved};
      return true;
    }
    setConflict(path,expectedRevision){
      const b=this.get(path);if(!b||b.revision!==expectedRevision)return false;
      b.conflict=true;return true;
    }
    setMark(path,position){
      const b=this.get(path);if(!b)return false;
      if(b.mark!==null){b.marks.unshift(b.mark);b.marks=b.marks.slice(0,MAX_MARKS);}
      b.mark=clamp(position,b.text.length);return true;
    }
    popMark(path){
      const b=this.get(path);if(!b||!b.marks.length)return null;
      const next=b.marks.shift();if(b.mark!==null)b.marks.push(b.mark);
      b.mark=next;return next;
    }
    exchangeMark(path,point){
      const b=this.get(path);if(!b||b.mark===null)return null;
      const target=b.mark;b.mark=clamp(point,b.text.length);return target;
    }
    cycleFrom(path,direction){
      if(!this.get(path))return null;
      if(!this.cycle||this.cycle.order[this.cycle.index]!==path)
        this.cycle={order:[path,...this.order.filter(p=>p!==path)],index:0};
      if(this.cycle.order.length<2)return null;
      const step=direction<0?1:-1,c=this.cycle;
      c.index=(c.index+step+c.order.length)%c.order.length;
      return c.order[c.index];
    }
    kill(path,{discard=false}={}){
      if(!this.buffers.has(path))return false;
      if(this.dirty(path)&&!discard)return false;
      this.buffers.delete(path);this.order=this.order.filter(p=>p!==path);this.cycle=null;
      return true;
    }
  }
  return Object.freeze({Registry,MAX_BUFFERS,MAX_MARKS,safePath,normalize});
});

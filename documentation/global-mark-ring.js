/* The global mark ring belongs to the workspace, not to any one window.
 * GNU Emacs records a mark when switching buffers since the preceding set,
 * and C-x C-SPC rotates through those locations. No browser APIs here.
 */
(function(root,factory){
  const api=factory();
  if(typeof module==='object'&&module.exports)module.exports=api;
  if(root?.document)root.MonadGlobalMarks=api;
})(typeof globalThis!=='undefined'?globalThis:null,function(){
  'use strict';
  class GlobalMarkRing {
    constructor(max=16){
      if(!Number.isSafeInteger(max)||max<1||max>1024)throw Error('Invalid global mark ring capacity');
      this.max=max;this.entries=[];this.lastBuffer=null;
    }
    record(buffer,position,location=null){
      if(!buffer||!Number.isSafeInteger(position)||position<0)return false;
      if(this.lastBuffer===buffer)return false;
      this.lastBuffer=buffer;
      this.entries.unshift({buffer,position,location:location?{...location}:null});
      this.entries.length=Math.min(this.entries.length,this.max);
      return true;
    }
    // Rotation is intentionally non-destructive. Consecutive invocations
    // traverse the complete ring instead of exhausting it.
    pop(){
      if(!this.entries.length)return null;
      const entry=this.entries.shift();this.entries.push(entry);
      return {...entry,location:entry.location?{...entry.location}:null};
    }
    discard(buffer){
      this.entries=this.entries.filter(entry=>entry.buffer!==buffer);
      if(this.lastBuffer===buffer)this.lastBuffer=null;
    }
    snapshot(){return this.entries.map(e=>({position:e.position,location:e.location?{...e.location}:null}));}
  }
  return Object.freeze({GlobalMarkRing});
});

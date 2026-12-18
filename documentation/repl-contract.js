/* Stable frontend/backend contract for an opt-in Monad REPL engine.
 * The documentation server intentionally has no evaluator installed.
 */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;if(root&&root.document)root.MonadReplContract=api;})(typeof globalThis!=='undefined'?globalThis:null,()=>{
  'use strict';
  const VERSION='monad.repl.v1';
  const MODES=Object.freeze(['host','core','wisp']);
  const MAX_INPUT_BYTES=32*1024;
  function normalizeMode(mode){return MODES.includes(mode)?mode:null;}
  function evaluateRequest(mode,code,id){
    if(!normalizeMode(mode))throw Error('Unknown REPL mode');
    if(typeof code!=='string'||!code.trim())throw Error('Empty REPL input');
    if(new TextEncoder().encode(code).length>MAX_INPUT_BYTES)throw Error('REPL input exceeds 32768 bytes');
    if(typeof id!=='string'||!/^[a-zA-Z0-9_-]{1,64}$/.test(id))throw Error('Invalid request ID');
    return {contract:VERSION,mode,code,id};
  }
  function responseIsValid(reply,id){
    return Boolean(reply&&reply.contract===VERSION&&reply.id===id&&typeof reply.ok==='boolean'&&
      (reply.ok===false&&typeof reply.error?.code==='string'||reply.ok===true&&typeof reply.output==='string'));
  }
  return Object.freeze({VERSION,MODES,MAX_INPUT_BYTES,normalizeMode,evaluateRequest,responseIsValid});
});

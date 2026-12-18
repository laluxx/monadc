/* Cycle 12: browser-independent source/Info location contract.
 * A source path is always repository-relative, never an arbitrary URL.
 * Reading an API snapshot never implies sharing Source Desk's unsaved draft.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root?.document) root.MonadSourceInfoContract = api;
})(typeof globalThis !== 'undefined' ? globalThis : null, function () {
  'use strict';
  const PAGE_LINES = 400;
  const MAX_VIEW_LINES = 250000;
  const MAX_PATH_LENGTH = 4096;
  function validPath(path) {
    return typeof path === 'string' && path.length > 0 && path.length <= MAX_PATH_LENGTH
      && !path.startsWith('/') && !path.includes('\\')
      && !/[\u0000-\u001f\u007f]/u.test(path)
      && path.split('/').every(part => part && part !== '.' && part !== '..');
  }
  function lineNumber(value, total = Infinity) {
    const n = Number(value);
    return Number.isSafeInteger(n) && n > 0 ? Math.min(n, total) : 1;
  }
  function splitLines(text) {
    return String(text ?? '').split(/\r\n|\n|\r/u);
  }
  function pageFor(line, total, pageSize=PAGE_LINES) {
    const count=Math.max(1, Math.min(MAX_VIEW_LINES, total));
    const pos=lineNumber(line,count);
    const start=Math.floor((pos-1)/pageSize)*pageSize+1;
    return {start,end:Math.min(count,start+pageSize-1),line:pos,total:count,
      pages:Math.ceil(count/pageSize),index:Math.floor((pos-1)/pageSize)};
  }
  function sourceHref(path,line=1,mode='read') {
    if (!validPath(path)) throw new TypeError('Invalid repository-relative source path');
    const params=new URLSearchParams({path,line:String(lineNumber(line)),mode:mode==='edit'?'edit':'read'});
    return `editor.html?${params.toString()}#source`;
  }
  function infoHref(path,line=1,split=false) {
    if (!validPath(path)) throw new TypeError('Invalid repository-relative source path');
    const params=new URLSearchParams({source:path,line:String(lineNumber(line))});
    if (split) params.set('split','right');
    return `info.html?${params.toString()}`;
  }
  function sourceBufferName(path) {
    if (!validPath(path)) throw new TypeError('Invalid repository-relative source path');
    return `*source* ${path}`;
  }
  function extractIdentifier(text,offset) {
    const chars=Array.from(String(text ?? ''));
    const at=Math.max(0,Math.min(chars.length,Number.isInteger(offset)?offset:0));
    const letter=c=>Boolean(c)&&/[\p{L}\p{N}_]/u.test(c);
    let start=at,end=at;
    if (!letter(chars[start])&&letter(chars[start-1]))start--;
    while (start>0&&letter(chars[start-1]))start--;
    end=start;while(end<chars.length&&letter(chars[end]))end++;
    return chars.slice(start,end).join('').slice(0,128);
  }
  return Object.freeze({PAGE_LINES,MAX_VIEW_LINES,validPath,lineNumber,splitLines,pageFor,
    sourceHref,infoHref,sourceBufferName,extractIdentifier});
});

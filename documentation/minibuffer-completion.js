/* Ranked, deterministic, Unicode-aware completion for Monad's web minibuffer.
 * No remote service, document mutation, fuzzy dependency or implicit command
 * execution. Ranking is a pure, reusable contract for Info/Org/Source Desk.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root?.document) root.MonadCompletion = api;
})(typeof globalThis !== 'undefined' ? globalThis : null, function () {
  'use strict';
  const fold = value => String(value ?? '').normalize('NFKC').toLocaleLowerCase();
  function subsequence(text, term) {
    let at = 0, gaps = 0, contiguous = 0, prior = -2;
    for (const char of term) {
      const index = text.indexOf(char, at);
      if (index === -1) return null;
      gaps += index - at;
      if (index === prior + 1) contiguous++;
      prior = index;
      at = index + char.length;
    }
    return {gaps, contiguous};
  }
  function tokenScore(label, token) {
    if (label === token) return 0;
    if (label.startsWith(token)) return 3 + Math.min(12, label.length - token.length) * .01;
    const at = label.indexOf(token);
    if (at >= 0) {
      const boundary = at === 0 || /[\s._:/\-()[\]{}]/u.test(label[at - 1]);
      return (boundary ? 8 : 22) + at / 100;
    }
    const match = subsequence(label, token);
    if (!match) return Infinity;
    return 48 + match.gaps * 1.1 - match.contiguous * .2;
  }
  function score(label, description, query) {
    const name = fold(label), details = fold(description), words = fold(query).trim().split(/\s+/u).filter(Boolean);
    if (!words.length) return 0;
    // Every token must match; never show results unrelated to the requested name.
    let total = 0;
    for (const word of words) {
      const first = tokenScore(name, word);
      const second = tokenScore(details, word);
      const best = Math.min(first, Number.isFinite(second) ? second + 60 : Infinity);
      if (!Number.isFinite(best)) return Infinity;
      total += best;
    }
    return total + Math.min(name.length, 200) * .0001;
  }
  function rank(items, query, limit=60) {
    if (!Array.isArray(items)) return [];
    const upper = Math.max(0, Math.min(500, Math.trunc(Number(limit) || 60)));
    return items.map((item, index) => ({item,index,
      weight:score(item.label, item.detail, query)}))
      .filter(entry=>Number.isFinite(entry.weight))
      .sort((a,b)=>a.weight-b.weight||a.index-b.index)
      .slice(0,upper).map(entry=>entry.item);
  }
  function commonPrefix(values) {
    if (!values.length) return '';
    const first = String(values[0]);
    let limit = first.length;
    for (const candidate of values.slice(1)) {
      const other = String(candidate);let index=0;
      while(index<limit && index<other.length && first[index]===other[index])index++;
      limit=index;
      if(!limit)break;
    }
    return first.slice(0,limit);
  }
  function history(max=100) {
    const list=[];let position=-1,draft='';
    function record(value) {
      const entry=String(value??'').trim();if(!entry)return;
      const old=list.indexOf(entry);if(old!==-1)list.splice(old,1);
      list.unshift(entry);if(list.length>max)list.pop();position=-1;draft='';
    }
    function move(direction,current='') {
      if(!list.length)return String(current);
      if(position===-1)draft=String(current);
      position=Math.max(-1,Math.min(list.length-1,position+(direction<0?1:-1)));
      return position<0?draft:list[position];
    }
    function reset(){position=-1;draft='';}
    return Object.freeze({record,move,reset,items:()=>list.slice()});
  }
  return Object.freeze({fold,subsequence,score,rank,commonPrefix,history});
});

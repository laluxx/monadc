/* Monad syntax guide structural lens. Intentionally NOT a language parser.
 * The frontends are a reference interface; only the native compiler can
 * certify a Monad program. This module is pure and shared with Node tests.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root && root.document) root.MonadSyntaxGuideModel = api;
})(typeof globalThis !== 'undefined' ? globalThis : null, function () {
  'use strict';
  const EXAMPLES = Object.freeze({
    lisp: Object.freeze([
      {id:'compose',label:'Composition',description:'A small higher-order shape using nested forms.',
       code:'(define (compose f g)\n  (lambda (x) (f (g x))))'},
      {id:'map',label:'Recursive map',description:'A symbolic recursive form with two branches.',
       code:'(define (map f xs)\n  (match xs\n    (() ())\n    ((cons x rest)\n      (cons (f x) (map f rest)))))'},
      {id:'annotate',label:'Typed identity',description:'A minimal annotation sketch for structural exploration.',
       code:'(define id\n  (lambda (A x)\n    x))\n; inspect the form before consulting the compiler'}
    ]),
    wisp: Object.freeze([
      {id:'compose',label:'Composition',description:'Indented functional composition with a nested body.',
       code:'define compose f g =\n  lambda x → f (g x)'},
      {id:'map',label:'Recursive map',description:'A branch-oriented layout with a deeper clause body.',
       code:'define map f xs =\n  match xs with\n    [] → []\n    x :: rest →\n      f x :: map f rest'},
      {id:'scope',label:'Nested scope',description:'A compact sketch for studying indentation depth.',
       code:'define applyTwice f x =\n  let once = f x\n  in f once'}
    ])
  });

  function position(source, index) {
    const head = source.slice(0, index);
    const line = head.split('\n').length;
    const lastLineStart = head.lastIndexOf('\n');
    return {line, column: [...head.slice(lastLineStart + 1)].length + 1};
  }
  function diagnostic(source, index, kind, message, severity='warning') {
    return Object.freeze({kind, message, severity, ...position(source,index)});
  }
  function lisp(source) {
    const stack=[], diagnostics=[];
    const openers = {'(':')','[':']','{':'}'};
    const closers = new Set(Object.values(openers));
    let comment=false, string=false, escaped=false, pairs=0, maxDepth=0;
    for (let i=0;i<source.length;i++) {
      const char=source[i];
      if (comment) {if(char==='\n') comment=false;continue;}
      if (string) {
        if (escaped) escaped=false;
        else if(char==='\\') escaped=true;
        else if(char==='"') string=false;
        continue;
      }
      if(char===';') {comment=true;continue;}
      if(char==='"') {string=true;continue;}
      if(Object.hasOwn(openers,char)) {stack.push({char,index:i});maxDepth=Math.max(maxDepth,stack.length);continue;}
      if(closers.has(char)) {
        const last=stack.at(-1);
        if(!last || openers[last.char]!==char) {
          diagnostics.push(diagnostic(source,i,'delimiter',`Unexpected closing delimiter ${char}.`,'error'));
        } else {stack.pop();pairs++;}
      }
    }
    for(const unclosed of stack) diagnostics.push(diagnostic(source,unclosed.index,'delimiter',`Unclosed ${unclosed.char}.`,'error'));
    if(string) diagnostics.push(diagnostic(source,source.length,'string','Unterminated string literal.','error'));
    return Object.freeze({mode:'lisp',lines:source.split('\n').length,characters:[...source].length,
      depth:maxDepth,pairs,diagnostics,clean:diagnostics.length===0});
  }
  function wisp(source) {
    const lines=source.split('\n'), levels=[0],diagnostics=[];
    let maxDepth=0, blocks=0, previous=0;
    let offset=0;
    for(const line of lines) {
      const lead=/^[ \t]*/.exec(line)[0];
      const indent=[...lead].reduce((n,c)=>n+(c==='\t'?4:1),0);
      const meaningful=line.trim().length>0 && !/^\s*[;#]/.test(line);
      if(lead.includes('\t')) diagnostics.push(diagnostic(source,offset,'tab','Tab indentation detected; check the frontend’s indentation policy.'));
      if(/ +$/.test(line)) diagnostics.push(diagnostic(source,offset+line.length-line.match(/ +$/)[0].length,'whitespace','Trailing spaces.'));
      if(meaningful) {
        if(indent>levels.at(-1)) {levels.push(indent);blocks++;}
        else if(indent<levels.at(-1)) {
          while(levels.length>1 && levels.at(-1)>indent) levels.pop();
          // This is a structural hint only. Do not reject nonmatching
          // indentation: compiler-level Wisp grammar is authoritative.
          if(levels.at(-1)!==indent){diagnostics.push(diagnostic(source,offset,'indent','Dedent does not align with a previous indentation level.'));levels.push(indent);}
        }
        maxDepth=Math.max(maxDepth,levels.length-1);
        previous=indent;
      }
      offset += line.length+1;
    }
    return Object.freeze({mode:'wisp',lines:lines.length,characters:[...source].length,
      depth:maxDepth,pairs:blocks,diagnostics,clean:diagnostics.length===0});
  }
  function analyze(mode, source) {
    if(mode!=='lisp'&&mode!=='wisp') throw Error('Unsupported syntax guide mode');
    const text=String(source??'');
    if(text.length>65536)throw Error('Structural lens is limited to 64 KiB of source');
    return mode==='lisp'?lisp(text):wisp(text);
  }
  function examples(mode){return EXAMPLES[mode]||[];}
  return Object.freeze({analyze, examples});
});

import {readerHref} from './manual-api';

/** Documentation-reference links are attached only to explanatory prose.
 * Typechecked examples remain untouched, byte-for-byte. The local destination
 * table is checked by verify_agda_parity.py against catalog.json. */
export const MANUAL_TERMS:readonly [string,string][]=[
 ['Dependent pattern matching','language/dependent-pattern-matching.html'],
 ['Generalization of declared variables','language/generalization-of-declared-variables.html'],
 ['Positivity checking','language/positivity-checking.html'],
 ['Termination checking','language/termination-checking.html'],
 ['Coverage checking','language/coverage-checking.html'],
 ['Universe levels','language/universe-levels.html'],
 ['Instance arguments','language/instance-arguments.html'],
 ['Implicit arguments','language/implicit-arguments.html'],
 ['Pattern synonyms','language/pattern-synonyms.html'],
 ['Module system','language/module-system.html'],
 ['Mixfix operators','language/mixfix-operators.html'],
 ['Function types','language/function-types.html'],
 ['Record types','language/record-types.html'],
 ['Data types','language/data-types.html'],
 ['Sort system','language/sort-system.html'],
 ['With-abstraction','language/with-abstraction.html'],
 ['Local rewriting','language/local-rewriting.html'],
 ['Lossy unification','language/lossy-unification.html'],
 ['Irrelevance','language/irrelevance.html'],
 ['Reflection','language/reflection.html'],
 ['Cubical','language/cubical.html'],
 ['Copatterns','language/copatterns.html'],
 ['Coinduction','language/coinduction.html'],
 ['Postulates','language/postulates.html'],
 ['Pragmas','language/pragmas.html'],
 ['Rewriting','language/rewriting.html'],
 ['Literate programming','tools/literate-programming.html'],
 ['Command-line options','tools/command-line-options.html'],
 ['Emacs Mode','tools/emacs-mode.html'],
 ['Quantitative usage','language/quantities.html'],
 ['Identity types','language/identity-types.html'],
];
const escapeRegExp=(s:string)=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
const expression=new RegExp(`(?<![\\p{L}\\p{N}_])(${[...MANUAL_TERMS].sort((a,b)=>b[0].length-a[0].length).map(([text])=>escapeRegExp(text)).join('|')})(?![\\p{L}\\p{N}_])`,'giu');
const lookup=new Map(MANUAL_TERMS.map(([term,path])=>[term.toLocaleLowerCase(),path]));
/** Adds genuine links to chapter names. Never changes a literal source sample. */
export function addManualCrossrefs(content:HTMLElement,owner:Document,currentPath:string):number{
 const walker=owner.createTreeWalker(content,NodeFilter.SHOW_TEXT);
 const candidates:Text[]=[];
 while(walker.nextNode()){
  const text=walker.currentNode as Text;const parent=text.parentElement;
  if(!parent||!text.data.trim()||!parent.closest('p,li,dd,blockquote'))continue;
  if(parent.closest('a,pre,code,kbd,samp,script,style,h1,h2,h3,h4,.highlight,.admonition-title,.manual-original-credit'))continue;
  if(candidates.length<1200)candidates.push(text);
 }
 let count=0;
 for(const text of candidates){
  if(count>=160)break;
  const source=text.data;
  expression.lastIndex=0;
  const matches=Array.from(source.matchAll(expression));
  if(!matches.length)continue;
  const fragment=owner.createDocumentFragment();let position=0,localCount=0;
  for(const match of matches){
   const word=match[0],target=lookup.get(word.toLocaleLowerCase());
   if(!target||target===currentPath||match.index===undefined)continue;
   fragment.append(owner.createTextNode(source.slice(position,match.index)));
   const link=owner.createElement('a');link.href=readerHref(target);link.className='manual-crossref';link.title=`Read ${word} in the Monad reference`;
   link.append(owner.createTextNode(word));
   fragment.append(link);position=match.index+word.length;count++;localCount++;
   if(localCount>=3||count>=160)break;
  }
  if(!localCount)continue;
  fragment.append(owner.createTextNode(source.slice(position)));
  text.parentNode?.replaceChild(fragment,text);
 }
 return count;
}

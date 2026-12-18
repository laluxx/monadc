import type {NytrixName} from '../../systems/navigation/destinations';
import type {ManualPage} from './manual-api';

/** One explicit icon vocabulary for the complete Agda 2.9 chapter map.
 * Icon meanings match their subjects, and all masks come from Monad's
 * existing Nytrix collection. No emoji or third-party icon package. */
const symbols:readonly [RegExp,NytrixName][]=[
 [/generated\//,'cpu'],
 [/what-is|introduction|overview|tutorial|taste|hello-world/,'home'],
 [/installation|packages|package|library-management/,'package'],
 [/troubleshooting|debugging|error|diagnostic/,'bug'],
 [/abstract-definitions|opacity|opaque|irrelevance|private/,'lock'],
 [/built-ins|foreign-function|compiler|backend|runtime|c-embedding/,'cpu'],
 [/coinduction|guarded|sized-types|termination/,'timer'],
 [/copattern|pattern-synonym|pattern|with-abstraction/,'workflow'],
 [/core-language|lexical|syntactic|syntax|language-surface/,'code'],
 [/coverage|positivity|safe-agda|safe-monad|without-k/,'shield'],
 [/cubical|two-level|universe|sort-system|cumulativity/,'atom'],
 [/data-types|record-types|module-system|telescopes/,'layers'],
 [/flat-modality|modalities|polarity|quantity/,'math'],
 [/function-definitions|function-types|lambda/,'code'],
 [/generalization|implicit-argument|instance-argument/,'route'],
 [/local-definitions|mutual-recursion|rewriting|local-rewriting/,'workflow'],
 [/literal-overloading|mixfix-operators|syntax-declarations/,'tag'],
 [/lossy-unification|proof-search|auto/,'search'],
 [/postulates|prop|reflection|equality|identity/,'math'],
 [/pragmas|command-line|cabal-flag/,'terminal'],
 [/reflection|metaprogramming/,'atom'],
 [/generating-html|generating-latex|literate-programming|documentation-format/,'file'],
 [/emacs|editor|interface-files/,'window'],
 [/performance|optimization/,'zap'],
 [/search-definitions|genindex|search.html/,'search'],
 [/test|testing/,'checklist'],
 [/contribut|documentation/,'git-branch'],
 [/license|team.html/,'info'],
 [/effect|concurrency/,'network'],
 [/history|release/,'history'],
 [/index.html$/,'library'],
];
export function manualPageIcon(page:ManualPage):NytrixName{
 const path=page.path.toLocaleLowerCase();
 for(const [pattern,icon] of symbols)if(pattern.test(path))return icon;
 if(page.group==='Language Reference')return 'math';
 if(page.group==='Tools')return 'wrench';
 if(page.group==='Getting Started')return 'zap';
 if(page.group==='Compiler-Generated')return 'cpu';
 if(page.group==='Monad Extensions')return 'network';
 return 'book';
}
export type ManualIconTone='theory'|'syntax'|'runtime'|'tools'|'guide'|'meta';
export function manualPageTone(page:ManualPage):ManualIconTone{
 const key=page.path.toLowerCase();
 if(page.group==='Compiler-Generated'||/compiler|built-ins|runtime|foreign-function|backend|optimization/.test(key))return 'runtime';
 if(page.group==='Tools'||/debug|search|test|html|latex|installation|command/.test(key))return 'tools';
 if(page.group==='Getting Started'||page.group==='Overview')return 'guide';
 if(/syntax|lexical|function|module|record|data-type|pattern|lambda|rewrit|pragma/.test(key))return 'syntax';
 if(page.group==='Contribute'||page.group==='About'||page.group==='Indices and tables')return 'meta';
 return 'theory';
}
export function manualGroupIcon(group:string):NytrixName{
 const table:Record<string,NytrixName>={
  'Welcome':'home','Getting Started':'zap','Language Reference':'math',
  'Tools':'wrench','Contribute':'git-branch','About':'info',
  'Indices and tables':'list','Monad Extensions':'layers',
  'Overview':'home','Compiler-Generated':'cpu',
  'Additional Reference':'library'
 };
 return table[group]||'library';
}

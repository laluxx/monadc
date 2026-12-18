/* Monad source commentary model: pure parser for presentation, never changes source. */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root && root.document) root.MonadSourceSections = api;
})(typeof globalThis !== 'undefined' ? globalThis : null, () => {
  'use strict';
  const HEADING = /^\s*;;;[ \t]*(.+?)\s*$/u;
  const COMMENT = /^[ \t]*;[ \t]?(.*)$/u;
  const META = /^:[a-z][a-z-]*[ \t]+/iu;
  const DOCUMENTARY = /(?:commentary|overview|notes|explanation|discussion|rationale|design)/iu;
  const SYMBOL = /^(?:([\p{L}_][\p{L}\p{N}_'?!.-]*|_[ \t]*[^\s:]+[ \t]*_)\s*:\s*(.+)|\s*(?:type|data|module|pattern|class|instance|def|define)\s+([^\s(=:]+))/u;
  const NORMALIZE = /\r\n?|\u2028|\u2029/g;
  const create = (title, line, heading = false) => ({title, id: `section-${line}`, startLine:line, endLine:line, heading, notes:[], code:[], symbols:[]});
  function parse(source) {
    const lines = String(source ?? '').replace(NORMALIZE, '\n').split('\n');
    const sections=[];
    let current=create('Source',1);
    function finish(endLine) {
      current.endLine=Math.max(current.startLine,endLine);
      if (current.heading || current.notes.length || current.code.length) sections.push(current);
    }
    for(let n=0; n<lines.length; n++) {
      const line=lines[n], number=n+1;
      const heading=HEADING.exec(line);
      if(heading) {
        finish(number-1);
        current=create(heading[1].trim(),number,true);
        continue;
      }
      const comment=COMMENT.exec(line);
      if(comment || META.test(line) || DOCUMENTARY.test(current.title)) {
        current.notes.push({line:number,text:comment ? comment[1] : line.trimEnd()});
        continue;
      }
      current.code.push({line:number,text:line});
      const symbol=SYMBOL.exec(line);
      if(symbol && !line.startsWith(' ')) {
        current.symbols.push({line:number,name:(symbol[1]||symbol[3]).trim(), signature:(symbol[2]||'').trim()});
      }
    }
    finish(lines.length);
    return sections;
  }
  function search(sections,term) {
    const query=String(term||'').trim().toLocaleLowerCase();
    return query ? sections.filter(s => [s.title, ...s.symbols.map(x=>x.name), ...s.notes.map(x=>x.text)].some(v => v.toLocaleLowerCase().includes(query))) : sections;
  }
  return Object.freeze({parse,search});
});

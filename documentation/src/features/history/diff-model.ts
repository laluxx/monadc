/** A semantic, immutable model of bounded `git show --format=fuller --patch` output.
 * File/hunk identity, line numbering and folding are independent of the UI.
 * All source stays text: renderers never inject arbitrary HTML from commits. */
export type DiffKind = 'context'|'addition'|'deletion'|'meta';
export interface DiffRow {
  text: string;
  kind: DiffKind;
  oldLine: number|null;
  newLine: number|null;
}
export interface DiffHunk {
  id: string;
  header: string;
  section: string;
  oldStart: number;
  newStart: number;
  rows: DiffRow[];
}
export interface DiffFile {
  id: string;
  path: string;
  previousPath: string;
  header: string;
  metadata: string[];
  hunks: DiffHunk[];
  additions: number;
  deletions: number;
  binary: boolean;
}
export interface PatchDocument {
  intro: string[];
  files: DiffFile[];
  truncated: boolean;
  additions: number;
  deletions: number;
  hunkCount: number;
}
const HUNK=/^@@ -([0-9]+)(?:,[0-9]+)? \+([0-9]+)(?:,[0-9]+)? @@(.*)$/;
const FILE=/^diff --git a\/(.*?) b\/(.*)$/;
function pathFromHeader(line:string):{from:string;to:string}|null {
  const match=FILE.exec(line);
  return match?{from:match[1]||'',to:match[2]||''}:null;
}
export function parsePatch(source:string):PatchDocument {
  const doc:PatchDocument={intro:[],files:[],truncated:false,additions:0,deletions:0,hunkCount:0};
  let file:DiffFile|null=null;
  let hunk:DiffHunk|null=null;
  let oldLine=0,newLine=0;
  for(const line of source.split(/\r?\n/)) {
    if(line.startsWith('[Diff truncated after '))doc.truncated=true;
    const paths=pathFromHeader(line);
    if(paths){
      file={id:`f${doc.files.length}`,path:paths.to,previousPath:paths.from,header:line,
        metadata:[],hunks:[],additions:0,deletions:0,binary:false};
      doc.files.push(file);hunk=null;continue;
    }
    if(!file){doc.intro.push(line);continue;}
    const match=HUNK.exec(line);
    if(match){
      oldLine=Number(match[1]);newLine=Number(match[2]);
      hunk={id:`${file.id}:h${file.hunks.length}`,header:line,
        section:(match[3]||'').trim(),oldStart:oldLine,newStart:newLine,rows:[]};
      file.hunks.push(hunk);doc.hunkCount++;continue;
    }
    if(!hunk){
      file.metadata.push(line);
      if(line.startsWith('Binary files')||line.startsWith('GIT binary patch'))file.binary=true;
      continue;
    }
    // A patch line is content even when it starts with almost any symbol.
    // Treat file-marker lines as metadata only when a new file begins.
    if(line.startsWith('+')){
      hunk.rows.push({text:line,kind:'addition',oldLine:null,newLine:newLine++});
      file.additions++;doc.additions++;
    }else if(line.startsWith('-')){
      hunk.rows.push({text:line,kind:'deletion',oldLine:oldLine++,newLine:null});
      file.deletions++;doc.deletions++;
    }else if(line.startsWith(' ')){
      hunk.rows.push({text:line,kind:'context',oldLine:oldLine++,newLine:newLine++});
    }else hunk.rows.push({text:line,kind:'meta',oldLine:null,newLine:null});
  }
  return doc;
}
export interface DiffSection { id:string; fileIndex:number; hunkIndex:number|null; level:0|1; }
export function visibleSections(patch:PatchDocument,closed:ReadonlySet<string>):DiffSection[] {
  const sections:DiffSection[]=[];
  patch.files.forEach((file,fileIndex)=>{
    sections.push({id:file.id,fileIndex,hunkIndex:null,level:0});
    if(!closed.has(file.id))file.hunks.forEach((hunk,hunkIndex)=>
      sections.push({id:hunk.id,fileIndex,hunkIndex,level:1}));
  });
  return sections;
}
export function nextSection(sections:readonly DiffSection[],current:string|null,delta:number, siblingsOnly=false):DiffSection|null {
  if(!sections.length)return null;
  const currentIndex=sections.findIndex(section=>section.id===current);
  const currentSection=sections[currentIndex];
  const direction=delta<0?-1:1;
  for(let index=(currentIndex<0?(direction>0?-1:sections.length):currentIndex)+direction;
      index>=0&&index<sections.length;index+=direction){
    const candidate=sections[index]!;
    if(!siblingsOnly || !currentSection || candidate.level===currentSection.level)return candidate;
  }
  return currentSection||sections[0]!;
}

/** Git's path and mode metadata are data, never filesystem instructions. */
export type DiffFileChange='added'|'deleted'|'renamed'|'copied'|'modified'|'binary';
export function fileChangeKind(file:DiffFile):DiffFileChange {
  if(file.metadata.some(line=>line.startsWith('rename from ')))return 'renamed';
  if(file.metadata.some(line=>line.startsWith('copy from ')))return 'copied';
  if(file.metadata.some(line=>line.startsWith('new file mode ')))return 'added';
  if(file.metadata.some(line=>line.startsWith('deleted file mode ')))return 'deleted';
  if(file.binary)return 'binary';
  return 'modified';
}

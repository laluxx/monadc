/* Structured Org → safe web reading surface. Contracts: wiki:, info:, command:,
 * file: and semantic icon:/color: links. No source HTML or Babel evaluation.
 */
(function (root,factory) {
  const lib=factory();
  if (typeof module==='object' && module.exports) module.exports=lib;
  if (root?.document) root.MonadOrg=lib;
})(typeof globalThis!=='undefined'?globalThis:null,function () {
  'use strict';
  const ICONS=Object.freeze({book:'▤',info:'ⓘ',link:'↗',code:'⌘',wiki:'W',proof:'⊢',math:'∑',source:'⌁',check:'✓',warning:'!',search:'⌕',terminal:'›',command:'⌘'});
  const COLORS=new Set(['success','danger','warning','info','accent','muted','math','code']);
  const E=(doc,tag,cls='',label='')=>{const e=doc.createElement(tag);if(cls)e.className=cls;if(label)e.textContent=label;return e;};
  function resolveLink(target,path='') {
    if (typeof target!=='string' || target.length>512 || /[\x00-\x1f]/.test(target))return null;
    if (target.startsWith('wiki:'))return {type:'wiki',value:target.slice(5).replace(/_/g,' ')};
    if (target.startsWith('info:'))return {type:'info',value:target.slice(5)};
    if (target.startsWith('command:'))return {type:'command',value:target.slice(8)};
    if (target.startsWith('icon:'))return {type:'icon',value:target.slice(5)};
    if (target.startsWith('color:'))return {type:'color',value:target.slice(6)};
    if (/^https?:\/\//i.test(target))return {type:'external',value:target};
    if (target.startsWith('#'))return /^#[\w-]{1,200}$/u.test(target) ? {type:'fragment',value:target} : null;
    if (target.startsWith('*') && target.length>1)return {type:'internal',value:target};
    if (target.startsWith('file:') || /^\.\.?\//.test(target)) {
      const spec=target.startsWith('file:')?target.slice(5):target;
      let candidate=spec.split('::')[0];
      const fragment=spec.includes('::')?spec.split('::').slice(1).join('::'):'';
      if (!candidate || /^\/|\\|:\/\//.test(candidate))return null;
      const dir=path.split('/').slice(0,-1).join('/');
      const parts=[...dir.split('/'),...candidate.split('/')].filter(Boolean);
      const safe=[];
      for(const part of parts){
        if(part==='.')continue;
        if(part==='..'){if(!safe.length)return null;safe.pop();}else safe.push(part);
      }
      const file=safe.join('/');
      if(!/^(documentation|core)\//.test(file) || fragment.length>240)return null;
      if(file.endsWith('.org') && file.startsWith('documentation/'))
        return {type:'org',value:file,fragment};
      if(/\.(mon|md|txt|texi|info)$/i.test(file) || /\/(?:LICENSE|COPYING|NOTICE)$/i.test(file))
        return {type:'source',value:file};
      return null;
    }
    // Org's unqualified links resolve to a headline or a dedicated target.
    // Unknown URI schemes remain inert, never executable.
    if (!target.includes(':') && !target.includes('\\') && target.trim()===target && target.length)
      return {type:'internal',value:target};
    return null;
  }
  function inline(doc,parent,inlines,path,options) {
    for(const unit of inlines||[]) {
      if(unit.type==='text') {parent.append(doc.createTextNode(unit.value||''));continue;}
      if(unit.type==='target') {
        const target=E(doc,'span','org-dedicated-target');
        target.id=unit.id||'';target.dataset.orgTarget=unit.value||'';
        parent.append(target);continue;
      }
      if(unit.type==='link') {
        const destination=resolveLink(unit.target,path),name=unit.label||unit.target||'';
        if(!destination){parent.append(doc.createTextNode(name));continue;}
        if(destination.type==='internal' || destination.type==='fragment') {
          const anchor=options.resolveInternal?.(destination.value);
          if(!anchor){parent.append(doc.createTextNode(name));continue;}
          const a=E(doc,'a','org-link org-link-internal',name);
          a.href='#'+encodeURIComponent(anchor);
          a.addEventListener('click',event=>{
            if(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey||event.button!==0)return;
            event.preventDefault();
            const paper=a.closest('.monad-org-paper');
            const found=[...(paper?.querySelectorAll('[id]')||[])].find(el=>el.id===anchor);
            found?.scrollIntoView({block:'start'});
          });
          parent.append(a);continue;
        }
        if(destination.type==='icon'){
          const label=ICONS[destination.value]||ICONS.link;
          parent.append(E(doc,'span','org-icon',label),doc.createTextNode(' '+name));continue;
        }
        if(destination.type==='color'){
          const node=E(doc,'span',COLORS.has(destination.value)?`org-color-${destination.value}`:'',name);
          parent.append(node);continue;
        }
        const a=E(doc,'a',`org-link org-link-${destination.type}`,name);
        if(destination.type==='external'){
          a.href=destination.value;a.target='_blank';a.rel='noopener noreferrer';
        } else if(destination.type==='source'){
          a.href=`editor.html?${new URLSearchParams({path:destination.value})}`;
          a.title='Open source in Source Desk';
          a.addEventListener('click',event=>{
            if(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey||event.button!==0)return;
            // In the Info frame, source files are ordinary read-only buffers.
            // Other pages retain the canonical Source Desk hyperlink.
            if(!options.openSource)return;
            event.preventDefault();options.openSource(destination.value);
          });
        } else if(destination.type==='org'){
          a.href=`org.html?path=${encodeURIComponent(destination.value)}${destination.fragment?'#'+encodeURIComponent(destination.fragment):''}`;
          a.addEventListener('click',event=>{
            if(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey||event.button!==0)return;
            event.preventDefault();options.openOrg?.(destination.value,destination.fragment);
          });
        } else if(destination.type==='wiki'){
          a.href=`wiki.html?title=${encodeURIComponent(destination.value)}`;
          a.addEventListener('click',event=>{
            if(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey||event.button!==0)return;
            event.preventDefault();options.openWikipedia?.(destination.value);
          });
        } else if(destination.type==='info'){
          const [manual,node='Top']=destination.value.split('#');
          a.href=`info.html?manual=${encodeURIComponent(manual)}&node=${encodeURIComponent(node)}`;
          a.addEventListener('click',event=>{
            if(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey||event.button!==0)return;
            if(!options.openInfo)return;
            event.preventDefault();options.openInfo(manual,node);
          });
        } else if(destination.type==='command'){
          a.href='#run-command';
          a.addEventListener('click',event=>{
            event.preventDefault();options.runCommand?.(destination.value);
          });
        }
        parent.append(a);continue;
      }
      const tags={strong:'strong',em:'em',underline:'u',strike:'s',code:'code'};
      parent.append(E(doc,tags[unit.type]||'span','',unit.value||''));
    }
  }
  function render(doc,model,options={}) {
    if(!model||model.format!=='monad.org.v1')throw Error('Unsupported Org interchange contract');
    const root=E(doc,'article','monad-org-paper');root.dataset.orgPath=model.path||'';
    const cover=E(doc,'header','org-cover');
    cover.append(E(doc,'span','org-overline','MONAD · ORG / DOCUMENTATION'));
    cover.append(E(doc,'h1','org-document-title',model.metadata?.title||model.path?.split('/').at(-1)||'Org document'));
    if(model.metadata?.description)cover.append(E(doc,'p','org-description',model.metadata.description));
    root.append(cover);
    const anchors=new Map();
    for(const item of model.blocks||[]){
      if(item.name){
        anchors.set(item.name,item.nameId);
        anchors.set('#'+item.nameId,item.nameId);
      }
      if(item.type==='heading'){
        anchors.set('#'+item.id,item.id);
        if(!anchors.has('*'+item.title))anchors.set('*'+item.title,item.id);
        if(!anchors.has(item.title))anchors.set(item.title,item.id);
      }
      const groups=[item.inlines||[],...(item.items||[]),...(item.rows||[]).flat()];
      for(const unit of groups)if(unit.type==='target'&&unit.id){
        if(!anchors.has(unit.value))anchors.set(unit.value,unit.id);
        anchors.set('#'+unit.id,unit.id);
      }
    }
    const resolvedOptions={...options,resolveInternal:key=>anchors.get(key)||null};
    let index=0;
    for(const item of model.blocks||[]) {
      if(++index>10000)break;
      if(item.name && item.nameId){
        const anchor=E(doc,'span','org-dedicated-target');
        anchor.id=item.nameId;
        anchor.dataset.orgTarget=item.name;
        root.append(anchor);
      }
      if(item.type==='heading'){
        const heading=E(doc,`h${Math.min(6,(item.level||1)+1)}`,'org-heading');
        if(item.id)heading.id=item.id;
        if(item.todo)heading.append(E(doc,'span',`org-todo org-todo-${item.todo.toLowerCase()}`,item.todo));
        inline(doc,heading,item.inlines,model.path,resolvedOptions);
        for(const tag of item.tags||[])heading.append(E(doc,'span','org-tag',tag));
        root.append(heading);continue;
      }
      if(item.type==='paragraph'){
        const p=E(doc,'p','org-paragraph');inline(doc,p,item.inlines,model.path,resolvedOptions);root.append(p);continue;
      }
      if(item.type==='list'){
        const list=E(doc,item.ordered?'ol':'ul','org-list');
        for(const spans of item.items||[]){const li=E(doc,'li');inline(doc,li,spans,model.path,resolvedOptions);list.append(li);}
        root.append(list);continue;
      }
      if(item.type==='src'||item.type==='example'||item.type==='verse'){
        const pre=E(doc,'pre','org-source');const code=E(doc,'code','',item.text||'');
        if(item.language)code.dataset.language=item.language;
        pre.append(code);root.append(pre);continue;
      }
      if(item.type==='quote')root.append(E(doc,'blockquote','org-quote',item.text||''));
      if(item.type==='rule')root.append(E(doc,'hr','org-rule'));
      if(item.type==='table'){
        const table=E(doc,'table','org-table');
        for(const [i,row] of (item.rows||[]).entries()){
          const tr=E(doc,'tr');
          for(const cell of row){const td=E(doc,i===0?'th':'td');inline(doc,td,cell,model.path,resolvedOptions);tr.append(td);}
          table.append(tr);
        }
        root.append(table);
      }
    }
    return root;
  }
  return Object.freeze({resolveLink,render,ICONS,COLORS});
});

/* Project-wide executable command catalog and contextual keymaps.
 * Named actions are commands, not palette-only labels. Every advertised
 * command carries an actual callback. Unsupported contexts are filtered.
 */
(() => {
  'use strict';
  const keys=window.MonadEmacsKeys;
  if(!keys||!document.body)return;
  const page=document.body.dataset.page||'overview';
  const isInfo=page==='info';
  const orgPath=()=>document.querySelector('#current-path')?.textContent?.trim()||new URLSearchParams(location.search).get('path')||'';
  const textarea=()=>document.querySelector('#source-text');
  const activeEditor=()=>textarea() && !textarea().disabled && !textarea().readOnly;
  const orgReady=()=>activeEditor()&&/\.org$/i.test(orgPath());
  const pageRoutes={guide:'index.html',core:'core.html',history:'history.html',blog:'blog.html',
    changelog:'changelog.html',manual:'reader.html',source:'editor.html',info:'info.html',
    wikipedia:'wiki.html',org:'org.html',downloads:'downloads.html',settings:'settings.html',shortcuts:'shortcuts.html'};
  const routes=Object.entries(pageRoutes);
  const actions=[];
  function cmd(command,description,run,when=null){actions.push({command,description,run,when});}
  const safeURL=route=>new URL(route,location.href).href;
  const moveTo=route=>location.assign(safeURL(route));
  const scrollWindow=()=>{
    const container=window.MonadBuffers?.session?.();
    if(container?.active)return container.active.content;
    return document.querySelector('#info-reading-surface,#wiki-reader-scroll,#manual-frame,#source-text,.manual-reader-shell,main')||document.scrollingElement;
  };
  const scroll=(amount)=>{
    const node=scrollWindow();
    if(node?.tagName==='IFRAME'){
      try{node.contentWindow?.scrollBy({top:amount,behavior:'instant'});}catch{}return;
    }
    node?.scrollBy?.({top:amount,behavior:'instant'});
  };
  const scrollTo=(at)=>{const node=scrollWindow();if(node?.tagName==='IFRAME'){
    try{node.contentWindow?.scrollTo({top:at==='top'?0:node.contentDocument.body.scrollHeight});}catch{}return;
  }node?.scrollTo?.({top:at==='top'?0:node.scrollHeight,behavior:'instant'});};
  const headings=()=>[...document.querySelectorAll('main h1,main h2,main h3,main [id].org-heading,.info-document-heading')].filter(e=>e.getClientRects().length);
  const headingWalk=step=>{const entries=headings();if(!entries.length)return;
    const here=window.scrollY+80;
    const current=entries.findIndex(e=>e.getBoundingClientRect().top+window.scrollY>here);
    const idx=step>0?(current<0?entries.length-1:current):Math.max(0,(current<0?entries.length:current)-1);
    entries[idx]?.scrollIntoView({block:'start'});};
  const findInput=()=>document.querySelector('#info-command-input,#wiki-query-input,#manual-palette-input,#core-search-query,#file-search-input,#source-search-input,input[type=search]');
  const typed=()=>{const selected=window.getSelection()?.toString().trim();
    const field=document.activeElement;if(field?.selectionStart!==undefined&&field.selectionEnd>field.selectionStart)
      return field.value.slice(field.selectionStart,field.selectionEnd);return selected||'';};
  const pickedPath=()=>orgPath().startsWith('documentation/')?orgPath():'documentation/README.org';
  for(const [name,route] of routes){
    cmd(`monad-open-${name}`,`Visit ${name} in the current web frame.`,()=>moveTo(route));
  }
  for(const [name,route] of routes){
    cmd(`monad-copy-${name}-link`,`Copy the stable local ${name} documentation URL.`,()=>navigator.clipboard?.writeText(safeURL(route)));
  }
  cmd('monad-open-current-new-tab','Open the current documentation page in a new browser tab.',()=>window.open(location.href,'_blank','noopener'));
  cmd('monad-copy-current-link','Copy the current page and fragment URL.',()=>navigator.clipboard?.writeText(location.href));
  cmd('monad-reload-page','Reload the current documentation page.',()=>location.reload());
  cmd('monad-print-page','Print the selected documentation page.',()=>window.print());
  cmd('monad-focus-search','Focus the active page search field.',()=>findInput()?.focus());
  cmd('monad-search-selection','Search the active page for the selected text.',()=>{
    const input=findInput();if(!input)return;
    input.value=typed()||input.value;input.focus();input.dispatchEvent(new Event('input',{bubbles:true}));
  });
  cmd('monad-focus-main','Move focus to the main reading area.',()=>document.querySelector('main,.info-reading-surface')?.focus());
  cmd('monad-focus-navigation','Focus the local documentation navigation.',()=>document.querySelector('nav a,nav button')?.focus());
  cmd('monad-focus-source','Focus the Source Desk textarea.',()=>textarea()?.focus(),()=>page==='source-desk'||page==='editor');
  cmd('monad-focus-minibuffer','Focus the Info minibuffer command entry.',()=>window.MonadInfo?.prompt('commands'),()=>page==='info');
  cmd('monad-scroll-line-down','Scroll selected window by one text line.',()=>scroll(38));
  cmd('monad-scroll-line-up','Scroll selected window backward by one text line.',()=>scroll(-38));
  cmd('monad-scroll-half-page-down','Scroll selected window down by half a viewport.',()=>scroll(innerHeight*.45));
  cmd('monad-scroll-half-page-up','Scroll selected window up by half a viewport.',()=>scroll(-innerHeight*.45));
  cmd('monad-scroll-page-down','Scroll selected window forward by one viewport.',()=>scroll(innerHeight*.85));
  cmd('monad-scroll-page-up','Scroll selected window backward by one viewport.',()=>scroll(-innerHeight*.85));
  cmd('monad-beginning-of-buffer','Move to the start of the reading buffer.',()=>scrollTo('top'));
  cmd('monad-end-of-buffer','Move to the end of the reading buffer.',()=>scrollTo('bottom'));
  cmd('monad-next-heading','Visit the next visible heading.',()=>headingWalk(1));
  cmd('monad-previous-heading','Visit the previous visible heading.',()=>headingWalk(-1));
  cmd('monad-recenter-window','Recenter the selected reading window.',()=>{const el=document.activeElement;
    if(el?.scrollIntoView)el.scrollIntoView({block:'center'});});
  cmd('monad-zoom-in','Increase local reading type scale.',()=>{document.documentElement.style.fontSize=`${Math.min(24,parseFloat(getComputedStyle(document.documentElement).fontSize)+1)}px`;});
  cmd('monad-zoom-out','Decrease local reading type scale.',()=>{document.documentElement.style.fontSize=`${Math.max(13,parseFloat(getComputedStyle(document.documentElement).fontSize)-1)}px`;});
  cmd('monad-zoom-reset','Reset the original reading type scale.',()=>{document.documentElement.style.fontSize='';});
  cmd('monad-copy-selection','Copy the current selection.',()=>navigator.clipboard?.writeText(typed()));
  cmd('monad-open-keymap','Open the interactive keymap reference.',()=>moveTo('shortcuts.html'));
  cmd('monad-open-source-at-point','Open the current Source Desk file and line in its own workspace.',()=>moveTo('editor.html'));
  cmd('list-buffers','Show the selected window’s named buffers.',()=>window.MonadBuffers?.listBuffers());
  cmd('monad-list-buffers','Show the selected window’s named buffers.',()=>window.MonadBuffers?.listBuffers());
  cmd('switch-to-buffer','Switch to an existing named buffer in the selected window.',()=>window.MonadBuffers?.promptSwitch());
  cmd('switch-to-prev-buffer','Return to the previously visible buffer.',()=>window.MonadBuffers?.previous());
  cmd('kill-buffer','Kill the current temporary buffer, preserving other window buffers.',()=>window.MonadBuffers?.killCurrentBuffer());
  cmd('monad-kill-current-buffer','Kill the current temporary buffer, preserving other window buffers.',()=>window.MonadBuffers?.killCurrentBuffer());
  cmd('monad-restore-original-window','Return to the original documentation or source view.',()=>window.MonadBuffers?.closeAll());
  cmd('wikipedia','Replace the selected window with the local Wikipedia buffer.',()=>window.MonadWiki?.open?.() ?? window.MonadBuffers?.openWikipedia());
  cmd('wikipedia-search','Search the imported self-hosted Wikipedia corpus.',()=>{
    const term=window.prompt('Search local Wikipedia:');if(term!==null)window.MonadBuffers?.openWikipedia(term);
  });
  cmd('wikipedia-at-point','Explain selected word or source identifier in Wikipedia.',()=>window.MonadWiki?.open?.() ?? window.MonadBuffers?.openWikipedia(typed()));
  cmd('wikipedia-open-full-reader','Open the independent full-page Wikipedia workspace.',()=>moveTo('wiki.html'));
  cmd('wikipedia-lookup-emacs','Open the local encyclopedia article about GNU Emacs.',()=>window.MonadBuffers?.openWikipedia('GNU Emacs'));
  cmd('wikipedia-lookup-org-mode','Open the local encyclopedia article about Org-mode.',()=>window.MonadBuffers?.openWikipedia('Org-mode'));
  cmd('org-open-document','Open an Org source as a rendered buffer in the current window.',()=>{
    const path=window.prompt('Org path inside documentation/:',pickedPath());if(path!==null)window.MonadBuffers?.openOrg(path);
  });
  cmd('org-open-handbook','Read the converted Documentation handbook as an Org buffer.',()=>window.MonadBuffers?.openOrg('documentation/README.org'));
  cmd('org-open-changelog','Open the Org changelog inside the selected window.',()=>window.MonadBuffers?.openOrg('documentation/changelog.org'));
  cmd('org-open-type-search','Open the Org Core type-search guide.',()=>window.MonadBuffers?.openOrg('documentation/type-search.org'));
  cmd('org-open-wiki-contract','Read the linked Org/Wikipedia integration contract.',()=>window.MonadBuffers?.openOrg('documentation/org-web-contract.org'));
  cmd('org-open-rendered','Render the current .org file inside the selected web window.',()=>window.MonadBuffers?.openOrg(pickedPath()));
  // Source Desk text commands: only enabled with an editable source buffer.
  const edit=(replacement,from,to)=>{
    const el=textarea();if(!el||el.readOnly||el.disabled)return false;
    const left=from??el.selectionStart,right=to??el.selectionEnd;
    el.setRangeText(replacement,left,right,'end');el.dispatchEvent(new Event('input',{bubbles:true}));el.focus();return true;
  };
  const sourceActive=()=>Boolean(activeEditor());
  const lineRange=()=>{const el=textarea();if(!el)return null;
    const start=el.value.lastIndexOf('\n',el.selectionStart-1)+1;
    const end=el.value.indexOf('\n',el.selectionEnd);
    return {el,start,end:end<0?el.value.length:end};};
  const insertWrap=(open,close)=>{const el=textarea();if(!el)return;
    const from=el.selectionStart,to=el.selectionEnd,text=el.value.slice(from,to);
    if(edit(open+text+close,from,to))el.setSelectionRange(from+open.length,from+open.length+text.length);
  };
  const startLine=(text)=>{const range=lineRange();if(range)edit(text,range.start,range.start);};
  const transformLine=fn=>{const range=lineRange();if(range)edit(fn(range.el.value.slice(range.start,range.end)),range.start,range.end);};
  const moveCaret=(where)=>{const el=textarea();if(!el)return;
    const point=el.selectionStart;let next=point;
    if(where==='beginning-line')next=el.value.lastIndexOf('\n',point-1)+1;
    if(where==='end-line'){next=el.value.indexOf('\n',point);if(next<0)next=el.value.length;}
    if(where==='forward-char')next=Math.min(el.value.length,point+1);
    if(where==='backward-char')next=Math.max(0,point-1);
    if(where==='forward-word')next=Math.min(el.value.length,(el.value.slice(point).match(/^\W*\w+\W*/)||[''])[0].length+point);
    if(where==='backward-word')next=Math.max(0,point-(el.value.slice(0,point).match(/\w+\W*$/)||[''])[0].length);
    if(where==='beginning-buffer')next=0;
    if(where==='end-buffer')next=el.value.length;
    el.setSelectionRange(next,next);el.focus();};
  for(const [name,part] of [['beginning-of-line','beginning-line'],['end-of-line','end-line'],
    ['forward-char','forward-char'],['backward-char','backward-char'],['forward-word','forward-word'],
    ['backward-word','backward-word'],['beginning-of-buffer','beginning-buffer'],['end-of-buffer','end-buffer']]){
    cmd(name,`Move the source caret: ${name}.`,()=>moveCaret(part),sourceActive);
  }
  cmd('source-insert-tab','Insert four spaces at the current source caret.',()=>edit('    '),sourceActive);
  cmd('source-insert-newline','Insert a newline at the current source caret.',()=>edit('\n'),sourceActive);
  cmd('source-delete-region','Delete the selected source text.',()=>edit(''),sourceActive);
  cmd('source-kill-line','Delete source text to the end of the current line.',()=>{
    const el=textarea(),point=el.selectionStart;
    let end=el.value.indexOf('\n',point);if(end<0)end=el.value.length;
    edit('',point,end);
  },sourceActive);
  cmd('source-duplicate-line','Duplicate the current source line.',()=>transformLine(line=>line+'\n'+line),sourceActive);
  cmd('source-join-lines','Join the current line with its successor.',()=>{
    const el=textarea(),point=el.selectionStart,end=el.value.indexOf('\n',point);
    if(end>=0)edit(' ',end,end+1);
  },sourceActive);
  cmd('source-upcase-region','Uppercase the selected source text.',()=>{
    const el=textarea();edit(el.value.slice(el.selectionStart,el.selectionEnd).toUpperCase());
  },sourceActive);
  cmd('source-downcase-region','Lowercase the selected source text.',()=>{
    const el=textarea();edit(el.value.slice(el.selectionStart,el.selectionEnd).toLowerCase());
  },sourceActive);
  cmd('source-indent-line','Indent the current source line by two spaces.',()=>startLine('  '),sourceActive);
  cmd('source-unindent-line','Remove up to two spaces of indentation from the current line.',()=>transformLine(line=>line.replace(/^ {1,2}/,'')),sourceActive);
  cmd('source-save-buffer','Save source changes using Source Desk transaction checking.',()=>document.querySelector('#save-file')?.click(),sourceActive);
  cmd('source-copy-file-path','Copy the current repository source path.',()=>navigator.clipboard?.writeText(orgPath()),()=>!!orgPath());
  // Org commands work on a real editable .org source buffer, preserving undo via input events.
  cmd('org-insert-heading','Insert a level-one Org heading.',()=>startLine('* '),orgReady);
  cmd('org-insert-subheading','Insert a level-two Org heading.',()=>startLine('** '),orgReady);
  cmd('org-promote-heading','Promote the current Org headline one level.',()=>transformLine(line=>line.replace(/^\*{2,} /,m=>m.slice(1))),orgReady);
  cmd('org-demote-heading','Demote the current Org headline one level.',()=>transformLine(line=>line.replace(/^(\*+) /,(m,stars)=>'*'+stars+' ')),orgReady);
  cmd('org-cycle-todo','Cycle Org TODO → DONE → blank on current headline.',()=>transformLine(line=>line.replace(/^(\*+ )(?:(TODO|DONE) )?/,(_,prefix,state)=>prefix+(!state?'TODO ':state==='TODO'?'DONE ':'')).trimEnd()),orgReady);
  cmd('org-insert-link','Insert an Org hyperlink at the caret.',()=>{
    const target=window.prompt('Org link target (wiki:, info:, file:, command:, https:):','wiki:Lambda calculus');
    if(target!==null){const el=textarea(),label=el.value.slice(el.selectionStart,el.selectionEnd)||window.prompt('Description:',target)||target;
      edit(`[[${target}][${label}]]`);}
  },orgReady);
  cmd('org-store-link','Copy an Org hyperlink for this document.',()=>navigator.clipboard?.writeText(`[[file:${orgPath().split('/').at(-1)}]]`),()=>!!orgPath());
  cmd('org-wikipedia-annotate','Wrap selection as a Wikipedia Org hyperlink.',()=>{
    const el=textarea(),selected=el.value.slice(el.selectionStart,el.selectionEnd);
    const label=selected||window.prompt('Wikipedia concept:','Lambda calculus');
    if(label)edit(`[[wiki:${label.replace(/\s+/g,'_')}][${label}]]`);
  },orgReady);
  cmd('org-insert-info-link','Insert a native GNU Info cross-manual link.',()=>insertWrap('[[info:emacs#Top][',']]'),orgReady);
  cmd('org-insert-command-link','Annotate selected text with a real executable web command.',()=>insertWrap('[[command:Info-next][',']]'),orgReady);
  cmd('org-insert-color-link','Wrap text with a semantic color link.',()=>insertWrap('[[color:math][',']]'),orgReady);
  cmd('org-insert-icon-link','Insert a typed Org icon link.',()=>insertWrap('[[icon:proof][',']]'),orgReady);
  cmd('org-insert-src-block','Insert an Org source block.',()=>edit('#+BEGIN_SRC monad\n\n#+END_SRC'),orgReady);
  cmd('org-insert-example-block','Insert an Org example block.',()=>edit('#+BEGIN_EXAMPLE\n\n#+END_EXAMPLE'),orgReady);
  cmd('org-insert-quote-block','Insert an Org quotation block.',()=>edit('#+BEGIN_QUOTE\n\n#+END_QUOTE'),orgReady);
  cmd('org-insert-checkbox','Insert a new Org checkbox item.',()=>startLine('- [ ] '),orgReady);
  cmd('org-insert-list-item','Insert an unordered Org list item.',()=>startLine('- '),orgReady);
  cmd('org-insert-table-row','Insert an Org table row.',()=>edit('|  |  |\n'),orgReady);
  cmd('org-insert-date','Insert today’s local Org date.',()=>edit('<'+new Date().toLocaleDateString('en-CA')+'>'),orgReady);
  cmd('org-insert-timestamp','Insert a local Org timestamp with time.',()=>{
    const d=new Date();edit('<'+d.toLocaleDateString('en-CA')+' '+d.toTimeString().slice(0,5)+'>');
  },orgReady);
  cmd('org-insert-property-drawer','Insert an Org properties drawer.',()=>edit(':PROPERTIES:\n:CUSTOM_ID: my-section\n:END:\n'),orgReady);
  cmd('org-insert-custom-id','Insert a CUSTOM_ID for the current heading.',()=>edit(':PROPERTIES:\n:CUSTOM_ID: '+(window.prompt('CUSTOM_ID:','new-section')||'new-section')+'\n:END:\n'),orgReady);
  cmd('org-insert-horizontal-rule','Insert a semantic Org rule.',()=>edit('-----\n'),orgReady);
  cmd('org-next-heading','Move the caret to the next Org headline.',()=>{
    const el=textarea(),pos=el.value.slice(el.selectionEnd).search(/^\*+ /m);
    if(pos>=0){const n=el.selectionEnd+pos;el.setSelectionRange(n,n);el.focus();}
  },orgReady);
  cmd('org-previous-heading','Move the caret to the previous Org headline.',()=>{
    const el=textarea(),text=el.value.slice(0,el.selectionStart),hits=[...text.matchAll(/^\*+ /gm)];
    if(hits.length){const n=hits.at(-1).index;el.setSelectionRange(n,n);el.focus();}
  },orgReady);
  cmd('org-open-link-at-point','Follow an Org hyperlink intersecting the source caret.',()=>{
    const el=textarea(),pos=el.selectionStart;
    const re=/\[\[([^\]]+)\](?:\[([^\]]*)\])?\]/g;let m;
    while((m=re.exec(el.value)))if(m.index<=pos&&re.lastIndex>=pos){
      const link=window.MonadOrg?.resolveLink(m[1],orgPath());if(!link)return;
      if(link.type==='wiki')window.MonadBuffers?.openWikipedia(link.value);
      if(link.type==='org')window.MonadBuffers?.openOrg(link.value,link.fragment);
      if(link.type==='info'){
        const [manual,node='Top']=link.value.split('#');location.assign('info.html?'+new URLSearchParams({manual,node}));
      }
      if(link.type==='command')keys.executeCommand(link.value);
      if(link.type==='external')window.open(link.value,'_blank','noopener');
      return;
    }
  },orgReady);
  cmd('org-narrow-to-subtree','Select the current headline text for focused editing.',()=>{
    const range=lineRange();if(!range)return;range.el.setSelectionRange(range.start,range.end);range.el.focus();
  },orgReady);
  cmd('org-widen','Select the complete Org source document.',()=>{
    const el=textarea();el.setSelectionRange(0,el.value.length);el.focus();
  },orgReady);
  // Hypertext and accessibility commands work across every reader and buffer.
  // They act on real DOM elements; commands do not pretend to emulate an OS shortcut.
  const visible=(el)=>el && el.getClientRects().length && !el.closest('[hidden],[inert]');
  const pageLinks=()=>[...document.querySelectorAll('a[href],button:not([disabled])')].filter(visible);
  const focusLink=(direction)=>{
    const links=pageLinks();if(!links.length)return false;
    let index=links.indexOf(document.activeElement);
    if(index<0)index=direction>0?-1:0;
    links[(index+direction+links.length)%links.length]?.focus();return true;
  };
  const selectedHeading=()=>{
    const headings=[...document.querySelectorAll('h1,h2,h3,h4,h5,h6')].filter(visible);
    return headings.findLast(h=>h.getBoundingClientRect().top<innerHeight*.3)||headings[0];
  };
  const focusTarget=(selector)=>{const element=[...document.querySelectorAll(selector)].find(visible);
    element?.focus();return !!element;};
  const selectedArticle=()=>document.querySelector('.monad-buffer:not([hidden]) .monad-buffer-content, .info-reading-surface,.org-full-window,main');
  const wikiTopic=topic=>window.MonadBuffers?.openWikipedia(topic);
  cmd('forward-hyperlink','Focus the next visible hypertext link or button.',()=>focusLink(1));
  cmd('backward-hyperlink','Focus the previous visible hypertext link or button.',()=>focusLink(-1));
  cmd('monad-first-link','Focus the first visible hyperlink.',()=>pageLinks()[0]?.focus());
  cmd('monad-last-link','Focus the last visible hyperlink.',()=>pageLinks().at(-1)?.focus());
  cmd('monad-open-focused-link','Open the focused hyperlink or activate the focused button.',()=>{
    const el=document.activeElement;if(el?.matches?.('a[href],button:not([disabled])'))el.click();});
  cmd('monad-copy-focused-link','Copy the focused hyperlink target.',()=>{
    const el=document.activeElement;if(el?.matches?.('a[href]'))navigator.clipboard?.writeText(el.href);});
  cmd('monad-focus-article','Focus the active article window.',()=>selectedArticle()?.focus());
  cmd('monad-focus-first-heading','Focus the first document heading.',()=>focusTarget('main h1,main h2,.org-heading,.info-document-heading'));
  cmd('monad-copy-heading','Copy the current visible heading as text.',()=>navigator.clipboard?.writeText(selectedHeading()?.textContent?.trim()||''));
  cmd('monad-copy-heading-link','Copy an absolute URL to the current heading.',()=>{
    const h=selectedHeading();if(!h?.id)return;
    const url=new URL(location.href);url.hash=h.id;navigator.clipboard?.writeText(url.href);});
  cmd('monad-open-heading-link','Navigate to the current visible heading bookmark.',()=>{
    const h=selectedHeading();if(h?.id)location.hash=h.id;});
  cmd('monad-focus-next-section','Scroll to the following section.',()=>headingWalk(1));
  cmd('monad-focus-previous-section','Scroll to the preceding section.',()=>headingWalk(-1));
  cmd('monad-focus-first-input','Focus the first active form field.',()=>focusTarget('input:not([disabled]),textarea:not([disabled]),select:not([disabled])'));
  cmd('monad-focus-last-input','Focus the last active form field.',()=>{
    const el=[...document.querySelectorAll('input:not([disabled]),textarea:not([disabled]),select:not([disabled])')].filter(visible).at(-1);el?.focus();});
  cmd('monad-clear-search','Clear the focused search field and refresh results.',()=>{
    const el=findInput();if(!el)return;el.value='';el.dispatchEvent(new Event('input',{bubbles:true}));el.focus();});
  cmd('monad-select-search','Select the entire current query for editing.',()=>findInput()?.select());
  cmd('monad-scroll-quarter-down','Scroll one quarter of the active window.',()=>scroll(innerHeight*.25));
  cmd('monad-scroll-quarter-up','Scroll back one quarter of the active window.',()=>scroll(-innerHeight*.25));
  cmd('monad-scroll-three-quarters-down','Scroll three quarters of the active window.',()=>scroll(innerHeight*.75));
  cmd('monad-scroll-three-quarters-up','Scroll back three quarters of the active window.',()=>scroll(-innerHeight*.75));
  cmd('monad-zoom-large','Use larger documentation typography.',()=>{document.documentElement.style.fontSize='20px';});
  cmd('monad-zoom-compact','Use compact documentation typography.',()=>{document.documentElement.style.fontSize='14px';});
  cmd('monad-zoom-comfortable','Use comfortable documentation typography.',()=>{document.documentElement.style.fontSize='18px';});
  cmd('monad-focus-document','Focus the active document for keyboard reading.',()=>{const el=selectedArticle();if(el){el.tabIndex=0;el.focus();}});
  cmd('monad-open-wiki-type-theory','Read the local encyclopedia entry on type theory.',()=>wikiTopic('Type theory'));
  cmd('monad-open-wiki-lambda-calculus','Read the local encyclopedia entry on lambda calculus.',()=>wikiTopic('Lambda calculus'));
  cmd('monad-open-wiki-category-theory','Read the local encyclopedia entry on category theory.',()=>wikiTopic('Category theory'));
  cmd('monad-open-wiki-dependent-type','Read the local encyclopedia entry on dependent types.',()=>wikiTopic('Dependent type'));
  cmd('monad-open-wiki-compiler','Read the local encyclopedia entry on compilers.',()=>wikiTopic('Compiler'));
  cmd('monad-open-wiki-formal-proof','Read the local encyclopedia entry on formal proofs.',()=>wikiTopic('Formal proof'));
  cmd('monad-validate-org','Audit canonical Org files, internal targets and local source links.',async()=>{
    try{
      const response=await fetch('/__api/org/audit',{cache:'no-store'});
      if(!response.ok)throw Error(`Org audit HTTP ${response.status}`);
      const report=await response.json();
      window.MonadEmacsHelp?.open('*Org* · Link integrity',(doc,root)=>{
        const intro=doc.createElement('p');
        intro.textContent=`${report.pages} Org documents · ${report.checked} links checked · ${report.deferred} external or runtime-dependent references deferred · ${report.issues.length} issues.`;
        root.append(intro);
        for(const problem of report.issues){
          const p=doc.createElement('p');p.className='emacs-help-meta';
          const button=doc.createElement('button');button.type='button';button.className='emacs-help-action';
          button.textContent=problem.file;
          button.addEventListener('click',()=>window.MonadBuffers?.openOrg('documentation/'+problem.file));
          p.append(button,doc.createTextNode(`  ${problem.kind} · ${problem.link}`));root.append(p);
        }
        if(report.ok){const pass=doc.createElement('p');pass.textContent='All locally resolvable Org references are valid.';root.append(pass);}
      });
    }catch(error){window.MonadCommandHub?.status?.('Org audit unavailable: '+error.message);}
  });
  cmd('monad-open-org-web-contract','Open the versioned Org interchange contract.',()=>window.MonadBuffers?.openOrg('documentation/org-web-contract.org'));
  cmd('monad-emacs-conformance','Inspect tested Emacs/Info/Org behavior and implementation limits.',()=>window.MonadBuffers?.openOrg('documentation/emacs-conformance.org'));
  cmd('monad-open-org-wikipedia-contract','Open the linked Wikipedia integration specification.',()=>window.MonadBuffers?.openOrg('documentation/wiki-integration.org'));
  // All named actions are registered before the palette is initialized.
  keys.registerCommands('workspace',actions);
  const activeMap=[
    {key:'M-x',command:'execute-extended-command',description:'Execute a named workspace command.',run:()=>openPalette()},
    {key:'C-x b',command:'switch-to-buffer',description:'Switch to a named buffer.',allowInText:true,run:()=>window.MonadBuffers?.promptSwitch()},
    {key:'C-x C-b',command:'list-buffers',description:'List buffers in the selected window.',allowInText:true,run:()=>window.MonadBuffers?.listBuffers()},
    {key:'C-x k',command:'kill-buffer',description:'Kill the selected temporary buffer.',allowInText:true,run:()=>window.MonadBuffers?.killCurrentBuffer()},
    {key:'q',command:'quit-window',description:'Return from a temporary reader or Help buffer.',run:()=>window.MonadBuffers?.returnFromTemporary()},
    {key:'C-h b',command:'describe-bindings',description:'Inspect active Emacs bindings.',run:()=>openPalette('key')},
    {key:'C-l',command:'recenter-top-bottom',description:'Recenter current window.',run:()=>keys.executeCommand('monad-recenter-window')},
    {key:'C-s',command:'isearch-forward',description:'Focus page search.',run:()=>keys.executeCommand('monad-focus-search')},
  ];
  if(!isInfo)keys.registerMap('global',activeMap,{extend:true});
  const sourceBindings=[
    {key:'C-c C-l',command:'org-insert-link',description:'Insert an Org hyperlink.',allowInText:true,run:()=>keys.executeCommand('org-insert-link')},
    {key:'C-c C-o',command:'org-open-link-at-point',description:'Follow the Org hyperlink at point.',allowInText:true,run:()=>keys.executeCommand('org-open-link-at-point')},
    {key:'C-c C-t',command:'org-cycle-todo',description:'Cycle TODO state.',allowInText:true,run:()=>keys.executeCommand('org-cycle-todo')},
    {key:'C-c C-w',command:'org-wikipedia-annotate',description:'Annotate selection with a Wikipedia link.',allowInText:true,run:()=>keys.executeCommand('org-wikipedia-annotate')},
    {key:'C-c C-n',command:'org-next-heading',description:'Next Org heading.',allowInText:true,run:()=>keys.executeCommand('org-next-heading')},
    {key:'C-c C-p',command:'org-previous-heading',description:'Previous Org heading.',allowInText:true,run:()=>keys.executeCommand('org-previous-heading')},
    {key:'C-c C-r',command:'org-open-rendered',description:'Render Org in a web buffer.',allowInText:true,run:()=>keys.executeCommand('org-open-rendered')},
  ];
  keys.registerMap('org',sourceBindings);
  function updateMode(){
    if(isInfo)return;
    if(document.activeElement===textarea()&&orgReady())keys.setActive('org');
    else keys.setActive('global');
  }
  if(textarea()){
    textarea().addEventListener('focus',updateMode);
    textarea().addEventListener('blur',()=>keys.setActive('global'));
    textarea().addEventListener('input',()=>{if(document.activeElement===textarea())updateMode();});
  }
  // The unified guide palette is the sole command surface.  The registry
  // retains all executable callbacks, including contextual Source Desk/Org
  // commands; M-x, Commands and C-h b now enter the same dialog.
  function openPalette(search = "") {
    document.dispatchEvent(new CustomEvent("monad-open-command-palette", {
      detail: { query: String(search).replace(/^M-x\s*/i, "") },
    }));
  }
  function status(message) {
    const node = document.querySelector("#guide-shortcut-toast,#info-status,#manual-reader-status,#editor-status");
    if (node) { node.textContent = message; node.hidden = false; }
  }
  window.MonadCommandHub = Object.freeze({
    openPalette, status,
    commands: () => keys.availableCommands(),
    invoke: (name) => keys.executeCommand(name),
  });
})();

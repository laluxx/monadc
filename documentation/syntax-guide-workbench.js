/* Language guide interactions. The structural lens is deliberately pure
 * frontend inspection; only the native compiler can judge Monad semantics.
 */
(() => {
  'use strict';
  const model = window.MonadSyntaxGuideModel;
  const root = document.querySelector('[data-syntax-workbench]');
  const mode = document.body.dataset.syntaxMode;
  if(!root || !model || !['lisp','wisp'].includes(mode))return;
  const $ = selector => document.querySelector(selector);
  const source = $('#syntax-source');
  const picker = $('#syntax-example-buttons');
  const description = $('#syntax-example-description');
  const lines = $('#syntax-line-count');
  const pairs = $('#syntax-pair-count');
  const depth = $('#syntax-depth');
  const summary = $('#syntax-lens-summary');
  const diagnostics = $('#syntax-diagnostics');
  const preview = $('#syntax-colorized');
  const previewWrap = $('#syntax-colorized-wrap');
  const rail = $('#syntax-line-rail');
  const status = $('#syntax-action-status');
  const examples = model.examples(mode);
  let selected = 0;
  let visiblePreview = true;
  const actionButtons = [...document.querySelectorAll('[data-guide-action]')];

  function notify(message) {status.textContent=message;}
  function setCaret(index) {
    source.focus({preventScroll:true});
    const position = Math.max(0,Math.min(source.value.length,index));
    source.setSelectionRange(position,position);
    const line = source.value.slice(0,position).split('\n').length;
    const lineHeight = parseFloat(getComputedStyle(source).lineHeight)||26;
    source.scrollTop=Math.max(0,(line-2)*lineHeight);
  }
  function caretOf(line,col=1) {
    const rows=source.value.split('\n');
    const clamped=Math.max(1,Math.min(rows.length,Number(line)||1));
    let position=0;
    for(let i=1;i<clamped;i++)position+=rows[i-1].length+1;
    return Math.min(source.value.length,position+[...rows[clamped-1]].slice(0,Math.max(0,Number(col)-1)).join('').length);
  }
  function renderLineRail() {
    const count=source.value.split('\n').length;
    const fragment=document.createDocumentFragment();
    for(let i=1;i<=Math.min(count,2000);i++) {
      const row=document.createElement('span');
      row.textContent=String(i).padStart(2,'0');
      fragment.append(row);
    }
    rail.replaceChildren(fragment);
    rail.scrollTop=source.scrollTop;
  }
  function paintCode() {
    if(!visiblePreview)return;
    const src=source.value;
    const fragment=document.createDocumentFragment();
    const rx=mode==='lisp'
      ? /(;[^\n]*|"(?:\\.|[^"\\])*"|\b(?:define|lambda|match|module|let|if)\b|[()\[\]{}]|[→⇒λ∀])/gu
      : /(;[^\n]*|\b(?:define|lambda|match|with|let|in|module)\b|[→⇒λ∀]|::|[=\[\]()])/gu;
    let position=0;
    for(const match of src.matchAll(rx)) {
      const at=match.index;
      if(at>position)fragment.append(document.createTextNode(src.slice(position,at)));
      const token=document.createElement('span');token.textContent=match[0];
      token.className=match[0].startsWith(';')?'syntax-token-comment'
        : match[0].startsWith('"')?'syntax-token-string'
        : /^(?:define|lambda|match|module|with|let|in|if)$/.test(match[0])?'syntax-token-keyword'
        : /[()\[\]{}]/.test(match[0])?'syntax-token-delimiter':'syntax-token-operator';
      fragment.append(token);position=at+match[0].length;
    }
    if(position<src.length)fragment.append(document.createTextNode(src.slice(position)));
    preview.replaceChildren(fragment);
  }
  function updateLens() {
    let result;
    try {result=model.analyze(mode,source.value);}catch(error) {
      summary.textContent=error.message;
      diagnostics.replaceChildren();return;
    }
    lines.textContent=String(result.lines);
    pairs.textContent=String(result.pairs);
    depth.textContent=String(result.depth);
    summary.textContent=result.clean
      ? (mode==='lisp'?'No unmatched delimiters detected.':'No indentation hints to report.')
      : `${result.diagnostics.length} structural observation${result.diagnostics.length===1?'':'s'}.`;
    summary.dataset.state=result.clean?'clean':'review';
    const fragment=document.createDocumentFragment();
    for(const issue of result.diagnostics.slice(0,20)) {
      const item=document.createElement('li');
      const button=document.createElement('button');button.type='button';
      button.className='syntax-issue';
      const pos=document.createElement('span');pos.className='syntax-issue-position';pos.textContent=`${issue.line}:${issue.column}`;
      const msg=document.createElement('span');msg.textContent=issue.message;
      button.append(pos,msg);button.addEventListener('click',()=>setCaret(caretOf(issue.line,issue.column)));
      item.append(button);fragment.append(item);
    }
    if(!result.diagnostics.length) {
      const item=document.createElement('li');item.className='syntax-no-issues';
      item.textContent='The visible form is structurally consistent for this limited check.';fragment.append(item);
    }
    diagnostics.replaceChildren(fragment);
    renderLineRail();paintCode();
  }
  function selectExample(index) {
    if(!examples.length)return;
    selected=(index+examples.length)%examples.length;
    source.value=examples[selected].code;
    description.textContent=examples[selected].description;
    for(const [i,button] of [...picker.querySelectorAll('button')].entries()) {
      button.setAttribute('aria-pressed',String(i===selected));
      button.dataset.active=String(i===selected);
    }
    updateLens();notify(`Loaded ${examples[selected].label}. This is an illustrative source sketch.`);
  }
  function buildPicker() {
    const fragment=document.createDocumentFragment();
    examples.forEach((example,index)=>{
      const button=document.createElement('button');button.type='button';
      button.textContent=example.label;button.dataset.example=example.id;
      button.setAttribute('aria-pressed',String(index===selected));
      button.addEventListener('click',()=>selectExample(index));fragment.append(button);
    });
    picker.replaceChildren(fragment);
  }
  async function copy() {
    try {
      if(!navigator.clipboard?.writeText)throw Error('Clipboard API unavailable');
      await navigator.clipboard.writeText(source.value);
      notify('Copied the current form to the clipboard.');
      return true;
    }catch {
      source.focus();source.select();notify('Clipboard permission unavailable. Source selected for manual copy.');
      return false;
    }
  }
  function send() {
    const replMode=mode==='wisp'?'wisp':'host';
    if(!window.MonadRepl?.open) {notify('REPL interface unavailable.');return false;}
    window.MonadRepl.open(replMode,{code:source.value,origin:'syntax-guide'});
    notify('Sent this sketch to the REPL input. Nothing has been evaluated.');
    return true;
  }
  function focusEditor() {source.focus();return true;}
  function togglePreview() {
    visiblePreview=!visiblePreview;previewWrap.hidden=!visiblePreview;
    if(visiblePreview)paintCode();
    notify(visiblePreview?'Color-coded reading enabled.':'Color-coded reading hidden.');
  }
  function runAction(action) {
    switch(action) {
      case 'commands':window.MonadCommandHub?.openPalette();return;
      case 'open-repl':window.MonadRepl?.open(mode==='wisp'?'wisp':'host');return;
      case 'copy':void copy();return;
      case 'send':send();return;
      case 'reset':selectExample(selected);return;
      case 'preview':togglePreview();return;
      case 'next':selectExample(selected+1);return;
      case 'previous':selectExample(selected-1);return;
      case 'focus':focusEditor();return;
      case 'other':location.assign(mode==='lisp'?'wisp.html':'lisp.html');return;
    }
  }
  function installCommands() {
    const keys=window.MonadEmacsKeys;
    if(!keys)return;
    const bindings=[
      ['C-c C-n','monad-syntax-next-example','Next syntax example.',()=>runAction('next')],
      ['C-c C-p','monad-syntax-previous-example','Previous syntax example.',()=>runAction('previous')],
      ['C-c C-c','monad-syntax-send-to-repl','Stage the current example in the local REPL. Does not evaluate.',()=>runAction('send')],
      ['C-c C-y','monad-syntax-copy','Copy source form to clipboard.',()=>runAction('copy')],
      ['C-c C-l','monad-syntax-toggle-colors','Toggle the color-coded source preview.',()=>runAction('preview')],
      ['C-c C-t','monad-syntax-other-surface','Visit the other Monad syntax guide.',()=>runAction('other')],
      ['C-c C-e','monad-syntax-focus-editor','Focus the structural example editor.',()=>runAction('focus')],
      ['M-x','execute-extended-command','Open the workspace command palette.',()=>runAction('commands')],
    ].map(([key,command,description,run])=>({key,command,description,run,allowInText:true}));
    keys.registerMap('syntax-guide',bindings,{active:true});
    keys.registerCommands('syntax-guide',[
      {command:'monad-syntax-reset',description:'Restore the current syntax example.',run:()=>runAction('reset')},
      {command:'monad-syntax-analyze',description:'Refresh the local structural lens.',run:updateLens},
      {command:'monad-syntax-open-repl',description:'Open the matching local REPL.',run:()=>runAction('open-repl')},
    ]);
    keys.enhance(document.querySelector('.syntax-key-help'));
  }
  buildPicker();
  selectExample(0);
  source.addEventListener('input',()=>{updateLens();notify('Source changed. Structural inspection is live.');});
  source.addEventListener('scroll',()=>{rail.scrollTop=source.scrollTop;});
  for(const button of actionButtons)button.addEventListener('click',()=>runAction(button.dataset.guideAction));
  installCommands();
  window.MonadSyntaxWorkbench=Object.freeze({mode,selectExample,analyze:()=>model.analyze(mode,source.value),source:()=>source.value,send,copy});
})();

/* Emacs help is documentation in a buffer, not an unrelated popup or URL.
 * The active keymaps/command registry are the only source of truth. This is
 * intentionally an interpreter of *registered browser commands*, not Elisp.
 */
(function (root, factory) {
  const lib=factory();
  if(typeof module==='object'&&module.exports)module.exports=lib;
  if(root?.document){root.MonadEmacsHelp=lib;lib.install();}
})(typeof globalThis!=='undefined'?globalThis:null,function(){
  'use strict';
  const api=()=>globalThis.MonadEmacsKeys;
  const E=(doc,tag,cls='',text='')=>{const el=doc.createElement(tag);if(cls)el.className=cls;el.textContent=text;return el;};
  const sort=(rows)=>[...rows].sort((a,b)=>a.key.localeCompare(b.key,undefined,{numeric:true}));
  function open(title,render) {
    const buffers=globalThis.MonadBuffers;
    if(!buffers?.openHelp)return false;
    return buffers.openHelp(title,container=>{
      const doc=container.ownerDocument;
      const article=E(doc,'article','emacs-help-paper');
      const overline=E(doc,'p','emacs-help-overline','MONAD · EMACS HELP');
      const heading=E(doc,'h1','emacs-help-title',title);
      article.append(overline,heading);
      render(doc,article);
      container.append(article);
      globalThis.MonadEmacsKeys?.enhance(article);
      return true;
    });
  }
  function copyButton(doc,text,action,label='Open'){
    const button=E(doc,'button','emacs-help-action',text);
    button.type='button';button.setAttribute('aria-label',label+' '+text);
    button.addEventListener('click',action);return button;
  }
  function intro(doc,root,text){root.append(E(doc,'p','emacs-help-intro',text));}
  function commandAction(doc,name){return copyButton(doc,name,()=>openCommand(name),'Describe command');}
  function bindingRows(doc,root,bindings){
    if(!bindings.length){intro(doc,root,'No active bindings match this query.');return;}
    const list=E(doc,'div','emacs-help-bindings');
    for(const row of sort(bindings)){
      const item=E(doc,'div','emacs-help-binding');
      const key=api().linkFor(row.key);
      const title=commandAction(doc,row.command);
      const detail=E(doc,'span','emacs-help-binding-description',row.description||'');
      item.append(key,title,detail);list.append(item);
    }
    root.append(list);
  }
  function openBindings(){
    return open('*Help* · Active bindings',(doc,root)=>{
      const map=api().effectiveBindings();
      intro(doc,root,`These ${map.length} bindings belong to the effective keymap of the current documentation mode. Click a key to inspect it; click a command to read its description. Prefix keys remain live until a complete sequence is entered.`);
      bindingRows(doc,root,map);
    });
  }
  function openPrefix(prefix){
    const rows=api().prefixBindings(prefix);
    return open(`*Help* · ${prefix}`,(doc,root)=>{
      intro(doc,root,`${rows.length} active bindings follow ${prefix}. The list reflects the currently active keymap, not a static key chart.`);
      bindingRows(doc,root,rows);
    });
  }
  function openKey(sequence){
    const binding=api().describe(sequence);
    return open(`*Help* · ${sequence}`,(doc,root)=>{
      const keys=E(doc,'p','emacs-help-key');keys.append(api().linkFor(sequence));root.append(keys);
      if(binding.command==='undefined'){
        intro(doc,root,`${sequence} is undefined in the current keymap.`);return;
      }
      root.append(E(doc,'h2','emacs-help-subtitle',binding.command));
      intro(doc,root,binding.description||'No documentation string is registered for this command.');
      const meta=E(doc,'p','emacs-help-meta',`Keymap: ${binding.context}`);root.append(meta);
      root.append(copyButton(doc,'Run command',()=>api().execute(sequence),'Execute binding'));
    });
  }
  function describeKey(brief=false){
    api().captureSequence((sequence,binding)=>{
      if(brief){
        const status=globalThis.MonadCommandHub?.status;
        const line=`${sequence} runs ${binding.command}`;
        if(status)status(line);
        else openKey(sequence);
      }else openKey(sequence);
    });
    return true;
  }
  function openCommand(name){
    const data=api().commandInfo(name);
    return open(`*Help* · ${name}`,(doc,root)=>{
      if(!data){intro(doc,root,`No registered command named ${name}.`);return;}
      intro(doc,root,data.description||'No description supplied.');
      const section=E(doc,'h2','emacs-help-subtitle','Key bindings');root.append(section);
      const keys=data.keys||api().whereIs(name);
      if(!keys.length)intro(doc,root,`No active key is bound to ${name}. It may be invoked through M-x.`);
      else bindingRows(doc,root,api().effectiveBindings().filter(row=>keys.includes(row.key)));
      if(typeof data.run==='function')root.append(copyButton(doc,'Execute '+name,()=>api().executeCommand(name),'Execute command'));
      root.append(E(doc,'p','emacs-help-meta',`Registry: ${data.context||'active keymap'}`));
    });
  }
  function openWhereIs(name){
    return open(`*Help* · Where is ${name}`,(doc,root)=>{
      const keys=api().whereIs(name);
      intro(doc,root,keys.length?`${name} is on ${keys.join(', ')}.`:`${name} has no active key binding. Use M-x to execute it if available.`);
      if(keys.length)bindingRows(doc,root,api().effectiveBindings().filter(row=>keys.includes(row.key)));
      root.append(commandAction(doc,name));
    });
  }
  function query(title,question,done,filter=''){
    return open(title,(doc,root)=>{
      const form=E(doc,'form','emacs-help-query');
      const label=E(doc,'label','',question);label.htmlFor='emacs-help-lookup';
      const input=E(doc,'input');input.type='search';input.id='emacs-help-lookup';input.autocomplete='off';
      const submit=copyButton(doc,'Describe',()=>{},'Submit');submit.type='submit';
      const options=E(doc,'div','emacs-help-suggestions');
      form.append(label,input,submit);root.append(form,options);
      const names=()=>api().availableCommands().map(row=>row.command).sort();
      const update=()=>{
        options.replaceChildren();
        const prefix=input.value.trim().toLocaleLowerCase();
        if(!prefix){intro(doc,options,'Type a command name or a few characters to search.');return;}
        const values=names().filter(name=>(!filter||name.includes(filter))&&name.toLocaleLowerCase().includes(prefix)).slice(0,30);
        for(const name of values){options.append(copyButton(doc,name,()=>done(name),'Select command'));}
        if(!values.length)intro(doc,options,'No matching registered commands.');
      };
      input.addEventListener('input',update);
      form.addEventListener('submit',event=>{event.preventDefault();const typed=input.value.trim();if(typed)done(typed);});
      update();input.focus();
    });
  }
  function whereIs(){return query('*Help* · Where is','Command name:',openWhereIs);}
  function describeFunction(){return query('*Help* · Describe function','Command or function name:',openCommand);}
  function apropos(){
    return open('*Help* · Apropos command',(doc,root)=>{
      intro(doc,root,'Search the registered browser command names and descriptions. Results update as you type.');
      const input=E(doc,'input','emacs-help-search');input.type='search';
      input.setAttribute('aria-label','Apropos command search');input.placeholder='Search available commands…';
      const results=E(doc,'div','emacs-help-results');root.append(input,results);
      const render=()=>{
        const query=input.value.trim().toLocaleLowerCase();results.replaceChildren();
        const found=api().availableCommands().filter(c=>(c.command+' '+c.description).toLocaleLowerCase().includes(query)).slice(0,120);
        root.dataset.matches=String(found.length);
        for(const item of found){
          const row=E(doc,'div','emacs-help-result');
          row.append(commandAction(doc,item.command),E(doc,'span','',item.description));results.append(row);
        }
        if(!found.length)intro(doc,results,'No matching commands.');
      };
      input.addEventListener('input',render);render();input.focus();
    });
  }
  function openMode(){
    return open('*Help* · Mode',(doc,root)=>{
      intro(doc,root,'Active documentation context and its keybindings. The browser implements a subset of GNU Emacs commands, not a full Emacs Lisp runtime.');
      bindingRows(doc,root,api().effectiveBindings());
    });
  }
  function lossage(){
    return open('*Help* · Recent keys',(doc,root)=>{
      const rows=api().recentKeys();
      intro(doc,root,`${rows.length} recent intercepted key sequences, kept only in this browser session. Browser/OS-reserved shortcuts cannot be recorded.`);
      const list=E(doc,'ol','emacs-help-lossage');
      for(const row of rows.slice(-300).reverse()){
        const li=E(doc,'li');li.append(E(doc,'kbd','',row.key),E(doc,'span','',row.command||'prefix'));list.append(li);
      }
      root.append(list);
    });
  }
  function quickHelp(){
    return open('*Help* · Help commands',(doc,root)=>{
      intro(doc,root,'The GNU Emacs help prefix C-h is available throughout the Monad documentation workspace. Help replaces the selected buffer, preserving the prior content for q. Use C-x b to select a named buffer.');
      const rows=api().effectiveBindings().filter(r=>r.key.startsWith('C-h '));
      bindingRows(doc,root,rows);
    });
  }
  const HELP=[
    ['C-h k','describe-key','Read the next physical key sequence, and describe its binding.',()=>describeKey()],
    ['C-h c','describe-key-briefly','Read the next key sequence and show its command in the echo area.',()=>describeKey(true)],
    ['C-h b','describe-bindings','List effective key bindings of this documentation mode.',openBindings],
    ['C-h m','describe-mode','Describe the active documentation keymap.',openMode],
    ['C-h w','where-is','Find the active keys for a named command.',whereIs],
    ['C-h f','describe-function','Describe a registered command or function.',describeFunction],
    ['C-h x','describe-command','Describe a named interactive command.',describeFunction],
    ['C-h a','apropos-command','Search command names and descriptions.',apropos],
    ['C-h l','view-lossage','Show recent intercepted keyboard commands.',lossage],
    ['C-h ?','help-for-help','List available help commands.',quickHelp],
    ['C-h i','info','Open the local GNU Info manual directory.',()=>{
      if(globalThis.MonadInfo?.directory)globalThis.MonadInfo.directory();
      else globalThis.location.assign('info.html');
    }],
  ];
  function install(){
    const keys=api();if(!keys)return;
    keys.registerMap('global',HELP.map(([key,command,description,run])=>({key,command,description,run,allowInText:true})),{extend:true});
    keys.registerCommands('emacs-help',HELP.map(([key,command,description,run])=>({key,command,description,run,allowInText:true})));
  }
  return Object.freeze({install,open,openBindings,openPrefix,openKey,describeKey,
    openCommand,openWhereIs,whereIs,describeFunction,apropos,openMode,lossage,quickHelp});
});

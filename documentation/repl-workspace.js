/* One REPL surface for dashboard, Source Desk, GNU Info and syntax guides.
 * Does NOT simulate successful evaluation or execute JS in the browser.
 */
(()=>{
  'use strict';
  const contract=window.MonadReplContract;if(!contract)return;
  const E=(tag,cls='',text='')=>{const el=document.createElement(tag);if(cls)el.className=cls;if(text)el.textContent=text;return el;};
  const sessions=new Map(contract.MODES.map(mode=>[mode,{history:[],log:[],cursor:0}]));
  let view=null,mode='host',seq=0,controller=null,lastFocus=null;
  const label={host:'Host',core:'Core',wisp:'Wisp'};
  function status(message){const s=view?.querySelector('.repl-runtime-status');if(s)s.textContent=message;}
  function log(type,message){
    const session=sessions.get(mode);session.log.push({type,message});
    if(session.log.length>250)session.log.splice(0,session.log.length-250);
    paintLog();
  }
  function paintLog(){
    const logContainer=view?.querySelector('.repl-transcript');if(!logContainer)return;
    logContainer.replaceChildren();
    for(const entry of sessions.get(mode).log){
      const row=E('div',`repl-log-entry repl-log-${entry.type}`);
      row.append(E('span','repl-log-glyph',entry.type==='input'?'λ':entry.type==='error'?'!':'›'),E('pre','',entry.message));
      logContainer.append(row);
    }
    logContainer.scrollTop=logContainer.scrollHeight;
  }
  function switchMode(value){
    const newMode=contract.normalizeMode(value);if(!newMode)return false;
    mode=newMode;
    for(const button of view?.querySelectorAll('[data-repl-mode]')||[]) {
      button.setAttribute('aria-selected',String(button.dataset.replMode===mode));
    }
    view.querySelector('.repl-mode-title').textContent=`${label[mode]} REPL`;
    view.querySelector('.repl-input').placeholder=mode==='wisp'?'Enter Wisp expressions…':`Enter ${label[mode]} expressions…`;
    paintLog();view.querySelector('.repl-input').focus();return true;
  }
  async function capabilities(){
    if(!view)return;
    status('Checking local runtime…');
    try{
      const res=await fetch('/__api/repl/capabilities',{headers:{Accept:'application/json'},cache:'no-store'});
      if(!res.ok)throw Error(`HTTP ${res.status}`);
      const body=await res.json();
      if(body.contract!==contract.VERSION)throw Error('Unsupported runtime protocol');
      if(!view)return;
      status(body.available ? 'REPL backend available' : 'Runtime not connected · frontend contract ready');
      view.dataset.available=String(Boolean(body.available));
    }catch{
      status('Runtime endpoint not installed · frontend contract only');
      view.dataset.available='false';
    }
  }
  function close(){if(!view)return;controller?.abort();controller=null;const old=view;view=null;old.close();old.remove();lastFocus?.isConnected&&lastFocus.focus({preventScroll:true});}
  function make(){
    const dialog=E('dialog','monad-repl-dialog');dialog.setAttribute('aria-label','Monad local REPL');
    const header=E('header','repl-heading');const brand=E('div','repl-brand');
    brand.append(E('span','repl-identity','λ'),E('div','repl-mode-title','Host REPL'));
    const closeButton=E('button','repl-close','×');closeButton.type='button';closeButton.setAttribute('aria-label','Close REPL');closeButton.addEventListener('click',close);
    header.append(brand,closeButton);
    const modes=E('div','repl-modes');modes.setAttribute('role','tablist');modes.setAttribute('aria-label','REPL runtime');
    for(const value of contract.MODES){const button=E('button','repl-mode-button',label[value]);button.type='button';button.dataset.replMode=value;button.setAttribute('role','tab');button.addEventListener('click',()=>switchMode(value));modes.append(button);}
    const subtitle=E('p','repl-runtime-status','Checking local runtime…');subtitle.setAttribute('role','status');
    const transcript=E('div','repl-transcript');transcript.setAttribute('role','log');transcript.setAttribute('aria-live','polite');transcript.setAttribute('aria-label','REPL output');
    const form=E('form','repl-form');
    const prompt=E('label','repl-input-label','Expression');prompt.htmlFor='monad-repl-input';
    const input=E('textarea','repl-input');input.id='monad-repl-input';input.rows=3;input.spellcheck=false;
    const foot=E('div','repl-actions');
    const hint=E('p','repl-hint','Ctrl+Enter evaluate · M-p/M-n history · C-g close');
    const clear=E('button','repl-clear','Clear output');clear.type='button';
    const submit=E('button','repl-submit','Evaluate');submit.type='submit';
    foot.append(hint,clear,submit);form.append(prompt,input,foot);
    const note=E('p','repl-contract-note','Execution is delegated to the local compiler runtime. No browser JavaScript evaluation or fake results.');
    dialog.append(header,modes,subtitle,transcript,form,note);
    dialog.addEventListener('cancel',event=>{event.preventDefault();close();});
    form.addEventListener('submit',event=>{event.preventDefault();void evaluate();});
    clear.addEventListener('click',()=>{sessions.get(mode).log=[];paintLog();});
    input.addEventListener('keydown',event=>{
      if((event.ctrlKey||event.metaKey)&&event.key==='Enter'){event.preventDefault();void evaluate();return;}
      if(event.ctrlKey&&event.key.toLowerCase()==='g'){event.preventDefault();close();return;}
      if(event.altKey&&['p','n'].includes(event.key.toLowerCase())){
        event.preventDefault();const s=sessions.get(mode);
        s.cursor=Math.max(0,Math.min(s.history.length,s.cursor+(event.key.toLowerCase()==='p'?-1:1)));
        input.value=s.cursor===s.history.length?'':s.history[s.cursor];
      }
    });
    document.body.append(dialog);return dialog;
  }
  async function evaluate(){
    if(!view||controller)return;
    const input=view.querySelector('.repl-input');const code=input.value;
    const id=`repl-${++seq}`;let request;
    try{request=contract.evaluateRequest(mode,code,id);}catch(error){status(error.message);return;}
    const submittedMode=mode, session=sessions.get(mode);
    session.history.push(code);if(session.history.length>100)session.history.shift();session.cursor=session.history.length;
    log('input',code);input.value='';
    const abort=new AbortController();controller=abort;view.querySelector('.repl-submit').disabled=true;
    try{
      const res=await fetch('/__api/repl/evaluate',{method:'POST',headers:{'Content-Type':'application/json',Accept:'application/json'},body:JSON.stringify(request),signal:abort.signal});
      const response=await res.json();
      if(!contract.responseIsValid(response,id))throw Error('REPL response does not satisfy monad.repl.v1');
      if(submittedMode!==mode){
        sessions.get(submittedMode).log.push({type:response.ok?'output':'error',message:response.ok?response.output:response.error.message});
      }else{
        log(response.ok?'output':'error',response.ok?response.output:response.error.message);
      }
      if(!res.ok)status(`Runtime unavailable · ${response.error?.code||res.status}`);
      else status('Evaluation complete');
    }catch(error){
      if(error.name!=='AbortError'){
        sessions.get(submittedMode).log.push({type:'error',message:`No evaluator connected: ${error.message}`});paintLog();
        status('Runtime unavailable');
      }
    }finally{
      if(controller===abort)controller=null;
      if(view)view.querySelector('.repl-submit').disabled=false;
    }
  }
  function open(requestedMode='host', options={}){
    if(!contract.normalizeMode(requestedMode))requestedMode='host';
    lastFocus=document.activeElement;
    if(!view){view=make();view.showModal();void capabilities();}
    switchMode(requestedMode);
    // Stage an example in the input only. Do not implicitly evaluate source.
    if(options && Object.hasOwn(options,'code')){
      const staged=String(options.code??'');
      if(staged.length<=65536){
        const input=view.querySelector('.repl-input');
        input.value=staged;
        status('Example staged · review before evaluating · runtime availability checked locally');
        input.focus();
      }else status('Example too large to stage (64 KiB limit).');
    }
    return true;
  }
  document.addEventListener('click',event=>{
    const launch=event.target.closest?.('[data-repl-launch]');
    if(!launch)return;
    event.preventDefault();open(launch.dataset.replLaunch);
  });
  const keys=window.MonadEmacsKeys;
  if(keys){
    const bindings=[{key:'C-c C-z',command:'monad-open-repl',description:'Open the local REPL console (Monad extension).',run:()=>open('host'),allowInText:false}];
    keys.registerMap('global',bindings,{extend:true});
    keys.registerCommands('repl',[
      ...bindings,
      ...contract.MODES.map(value=>({command:`monad-repl-${value}`,description:`Open the ${label[value]} REPL console.`,run:()=>open(value)})),
    ]);
  }
  window.MonadRepl=Object.freeze({open,close,mode:()=>mode,sessions:()=>contract.MODES.map(x=>({mode:x,count:sessions.get(x).log.length}))});
})();

/* Source Desk -> Info reader. Explicitly opens a saved snapshot in a separate
 * tab, leaving Source Desk's in-memory unsaved drafts untouched.
 * The destination opens a native source reading buffer beside GNU Info.
 */
(() => {
  'use strict';
  const link=document.getElementById('source-open-in-info');
  const source=window.MonadSourceDesk,contract=window.MonadSourceInfoContract;
  if(!link||!source||!contract)return;
  function locationForSource(){
    const path=source.current();
    if(!contract.validPath(path))return null;
    const text=source.getText()||'';
    const offset=source.selection()?.point||0;
    const line=1+(text.slice(0,offset).match(/\n/g)||[]).length;
    return contract.infoHref(path,line,true);
  }
  function refresh(){
    const url=locationForSource();
    link.href=url||'info.html';
    link.setAttribute('aria-disabled',String(!url));
    link.title=url?'Open the saved disk version beside GNU Info. Unsaved drafts remain in Source Desk.':'Choose a source file first.';
    return url;
  }
  link.addEventListener('pointerdown',refresh);
  link.addEventListener('focus',refresh);
  link.addEventListener('click',event=>{if(!refresh())event.preventDefault();});
  const execute=()=>{
    const url=refresh();if(!url)return false;
    window.open(new URL(url,location.href).href,'_blank','noopener');
    return true;
  };
  const command={key:'C-c C-i',command:'monad-source-read-in-info',description:'Read the saved source file beside GNU Info in another browser tab.',run:execute,allowInText:true};
  const keys=window.MonadEmacsKeys;
  keys?.registerMap('global',[command],{extend:true});
  keys?.registerMap('org',[command],{extend:true});
  keys?.registerCommands('source-desk',[command]);
  window.MonadSourceInfoLink=Object.freeze({refresh,execute,locationForSource});
  refresh();
})();

import {useEffect,useState} from 'react';
import {NytrixIcon} from '../../components/icons/NytrixIcon';

type ThemeOption={id:string;label:string;detail?:string;swatches?:string[]};
type ThemeAPI={themes:ThemeOption[];current:()=>ThemeOption;apply:(id:string)=>boolean;reset:()=>boolean};
type ThemeWindow=Window&{MonadThemes?:ThemeAPI};

/** Shares the ONE theme engine used by History, Info, Source, and the shell. */
export function ManualThemePicker(){
 const themeAPI=()=> (window as ThemeWindow).MonadThemes;
 const [active,setActive]=useState(()=>document.documentElement.dataset.theme||'paper');
 useEffect(()=>{
  const sync=()=>setActive(themeAPI()?.current()?.id||document.documentElement.dataset.theme||'paper');
  sync();window.addEventListener('monad-theme-change',sync);
  window.addEventListener('storage',sync);
  return()=>{window.removeEventListener('monad-theme-change',sync);window.removeEventListener('storage',sync);};
 },[]);
 const options=themeAPI()?.themes||[];
 return <fieldset className="manual-theme-picker">
  <legend><NytrixIcon name="atom"/> Appearance <span>Shared with Monad</span></legend>
  <div className="manual-theme-picker__options" role="group" aria-label="Documentation color theme">
  {options.map(option=><button key={option.id} type="button" aria-pressed={active===option.id}
    className="manual-theme-picker__choice" onClick={()=>{if(themeAPI()?.apply(option.id))setActive(option.id);}}>
   <span className="manual-theme-picker__swatch" aria-hidden="true" style={{background:option.swatches?.[0]||'var(--ui-paper)',color:option.swatches?.[1]||'var(--ui-ink)'}}>
    <NytrixIcon name="book"/></span>
   <span><strong>{option.label}</strong><small>{option.detail||'Theme'}</small></span>
   {active===option.id&&<NytrixIcon name="check"/>}
  </button>)}
  </div>
  <p>Your selection follows you across the documentation, GNU Info, Git History and Source Desk.</p>
 </fieldset>;
}

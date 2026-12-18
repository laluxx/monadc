import { useEffect, useRef, useState } from 'react';
import { ReadingSheet,ReadingField,ReadingEmpty } from '../../components/reading/ReadingWorkspace';
import { NytrixIcon } from '../../components/icons/NytrixIcon';
import type { ReadingPreferences,ReadingFont,ReadingMeasure } from '../../components/reading/useReadingPreferences';
import { searchInfo,type InfoHit,type InfoTarget } from './info-api';

type Scope='manual'|'all'|'index';
export function InfoSearchPanel({manual,navigate,onClose,initialScope='manual'}:{
  manual:string;navigate:(target:InfoTarget)=>void;onClose:()=>void;initialScope?:Scope;
}){
  const [query,setQuery]=useState('');
  const [scope,setScope]=useState<Scope>(initialScope);
  const [results,setResults]=useState<InfoHit[]>([]);
  const [pending,setPending]=useState(false);
  const [error,setError]=useState('');
  const [selection,setSelection]=useState(0);
  const input=useRef<HTMLInputElement>(null);
  useEffect(()=>{input.current?.focus();},[]);
  useEffect(()=>{
    const controller=new AbortController();
    if(query.trim().length<2){setResults([]);setPending(false);setError('');return;}
    setPending(true);setError('');
    const timer=window.setTimeout(()=>{void searchInfo(query,manual,scope,controller.signal)
      .then(payload=>{if(!controller.signal.aborted){setResults(payload.results);setSelection(0);setPending(false);}})
      .catch(exc=>{if(!controller.signal.aborted){setError(String(exc));setPending(false);}});},170);
    return()=>{window.clearTimeout(timer);controller.abort();};
  },[query,scope,manual]);
  const choose=(entry:InfoHit)=>{navigate({manual:entry.manual,node:entry.node});onClose();};
  return <ReadingSheet title="Find anything in Info" eyebrow="LOCAL REFERENCE SEARCH" onClose={onClose} className="info-search-sheet">
    <div className="info-search__field" onKeyDown={event=>{
      if(event.key==='ArrowDown'){event.preventDefault();setSelection(value=>Math.min(results.length-1,value+1));}
      if(event.key==='ArrowUp'){event.preventDefault();setSelection(value=>Math.max(0,value-1));}
      if(event.key==='Enter'&&results[selection]){event.preventDefault();choose(results[selection]!);}
    }}><ReadingField id="info-react-search" label="Search GNU Info" inputRef={input}
      value={query} onChange={setQuery} placeholder="Functions, topics, and index entries…"/></div>
    <div className="info-search__scopes" role="group" aria-label="Search scope">
      {([['manual','This manual'],['all','Every manual'],['index','Index entries']] as const).map(([value,label])=><button key={value}
        type="button" aria-pressed={scope===value} onClick={()=>setScope(value)}>{label}</button>)}
    </div>
    <div className="info-search__results" role="listbox" aria-label="Search results" aria-live="polite">
      {pending?<div className="info-search__message" role="status">Searching local references…</div>:
       error?<ReadingEmpty icon="alert" title="Search unavailable" description={error}/>:
       results.length?results.map((entry,index)=><button type="button" role="option"
          aria-selected={selection===index} key={`${entry.manual}:${entry.node}:${entry.offset}:${index}`}
          className={selection===index?'is-selected':''} onMouseEnter={()=>setSelection(index)}
          onClick={()=>choose(entry)}>
          <NytrixIcon name="file"/><span><strong>{entry.node}</strong><small>{entry.snippet}</small></span>
          <em>{entry.manual}</em></button>):
       <ReadingEmpty icon="search" title={query.length<2?'Search local knowledge':'No matching nodes'}
         description={query.length<2?'Enter at least two characters. Results use the original Info files.':'Try a different term or widen the search scope.'}/>}
    </div>
    <div className="info-search__foot"><span><kbd>↑</kbd> <kbd>↓</kbd> Select · <kbd>↵</kbd> Open</span><span><kbd>Esc</kbd> Close</span></div>
  </ReadingSheet>;
}
export function InfoPreferencesPanel({value,update,reset,onClose}:{
  value:ReadingPreferences;update:(next:Partial<ReadingPreferences>)=>void;
  reset:()=>void;onClose:()=>void;
}){
  return <ReadingSheet title="Make it yours" eyebrow="READING APPEARANCE" onClose={onClose} className="info-preferences-sheet">
    <p className="info-preferences__intro">A calm page, tuned to the way you read. These settings follow you across Monad readers.</p>
    <fieldset className="info-preferences__group"><legend>Typeface</legend>
      {([['serif','Editorial','Elegant and expressive'],['sans','Modern','Clean and precise']] as const).map(([font,name,description])=><button
        key={font} type="button" aria-pressed={value.font===font} onClick={()=>update({font:font as ReadingFont})}>
        <span className={`info-preferences__preview info-preferences__preview--${font}`}>Ag</span>
        <strong>{name}</strong><small>{description}</small>{value.font===font&&<NytrixIcon name="check"/>}
      </button>)}
    </fieldset>
    <fieldset className="info-preferences__group info-preferences__group--size"><legend>Text size <strong>{value.size}px</strong></legend>
      <div><span>A</span><input type="range" min="15" max="22" step="1" aria-label="Reading text size"
        value={value.size} onChange={event=>update({size:Number(event.target.value)})}/><span>A</span></div>
    </fieldset>
    <fieldset className="info-preferences__group"><legend>Measure</legend>
      {([['comfortable','Focused','A comfortable reading column'],['wide','Expanded','More room for dense references']] as const).map(([measure,name,description])=><button
        key={measure} type="button" aria-pressed={value.measure===measure} onClick={()=>update({measure:measure as ReadingMeasure})}>
        <NytrixIcon name={measure==='wide'?'layers':'book'}/><strong>{name}</strong><small>{description}</small>
        {value.measure===measure&&<NytrixIcon name="check"/>}</button>)}
    </fieldset>
    <button type="button" className="info-preferences__reset" onClick={reset}>Restore default reading settings</button>
  </ReadingSheet>;
}

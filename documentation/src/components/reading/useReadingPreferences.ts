import { useEffect, useState } from 'react';

export type ReadingFont='serif'|'sans';
export type ReadingMeasure='comfortable'|'wide';
export interface ReadingPreferences { font:ReadingFont;size:number;measure:ReadingMeasure }
export const DEFAULT_READING_PREFERENCES:ReadingPreferences={font:'serif',size:18,measure:'comfortable'};
const KEY='monad:reading:v1';
export function normalizeReadingPreferences(raw:unknown):ReadingPreferences {
  if(!raw||typeof raw!=='object')return {...DEFAULT_READING_PREFERENCES};
  const item=raw as Partial<ReadingPreferences>;
  return {
    font:item.font==='sans'?'sans':'serif',
    measure:item.measure==='wide'?'wide':'comfortable',
    size:typeof item.size==='number'&&Number.isFinite(item.size)?Math.max(15,Math.min(22,Math.round(item.size))):18,
  };
}
function initial():ReadingPreferences {
  try{return normalizeReadingPreferences(JSON.parse(localStorage.getItem(KEY)||'null'));}
  catch{return {...DEFAULT_READING_PREFERENCES};}
}
/** Reader preferences follow the person across Info and future React readers. */
export function useReadingPreferences(){
  const [preferences,setPreferences]=useState<ReadingPreferences>(initial);
  useEffect(()=>{try{localStorage.setItem(KEY,JSON.stringify(preferences));}catch{/* optional */}},[preferences]);
  return {preferences,update:(next:Partial<ReadingPreferences>)=>setPreferences(prev=>normalizeReadingPreferences({...prev,...next})),reset:()=>setPreferences({...DEFAULT_READING_PREFERENCES})};
}

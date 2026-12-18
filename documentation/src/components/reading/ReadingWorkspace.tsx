import { useEffect, useRef, type ReactNode } from 'react';
import { NytrixIcon } from '../icons/NytrixIcon';
import type { NytrixName } from '../../systems/navigation/destinations';
import './reading-workspace.css';

/** Reading primitives are content-agnostic: Info, Org, Wiki and manuals can
 * share their layout, command surfaces, landmark semantics and focus policy. */
export function ReadingWorkspace({left,right,children,className=''}:{
  left?:ReactNode;right?:ReactNode;children:ReactNode;className?:string;
}){
  return <div className="reading-workspace-frame"><div className={`reading-workspace ${className}`}>
    {left&&<aside className="reading-workspace__left" aria-label="Library navigation">{left}</aside>}
    <div className="reading-workspace__main">{children}</div>
    {right&&<aside className="reading-workspace__right" aria-label="Document outline">{right}</aside>}
  </div></div>;
}

export function ReadingRailHeading({eyebrow,title,action}:{eyebrow:string;title:string;action?:ReactNode}){
  return <div className="reading-rail-heading"><div><span className="reading-eyebrow">{eyebrow}</span>
    <h2>{title}</h2></div>{action}</div>;
}

export function ReadingButton({icon,label,selected=false,shortcut,children,disabled,onClick,className=''}:{
  icon:NytrixName;label:string;selected?:boolean;shortcut?:string;children?:ReactNode;
  disabled?:boolean;onClick?:()=>void;className?:string;
}){
  return <button className={`reading-button ${selected?'is-selected':''} ${className}`} type="button"
    aria-label={label} aria-pressed={selected||undefined} title={shortcut?`${label} (${shortcut})`:label}
    disabled={disabled} onClick={onClick}>
    <NytrixIcon name={icon}/>{children&&<span className="reading-button__text">{children}</span>}
    {shortcut&&<kbd>{shortcut}</kbd>}
  </button>;
}

export function ReadingIconButton({icon,label,onClick,disabled=false,pressed,shortcut,className=''}:{
  icon:NytrixName;label:string;onClick?:()=>void;disabled?:boolean;pressed?:boolean;
  shortcut?:string;className?:string;
}){
  return <button type="button" className={`reading-icon-button ${className}`} aria-label={label}
    aria-pressed={pressed} title={shortcut?`${label} · ${shortcut}`:label} disabled={disabled} onClick={onClick}>
    <NytrixIcon name={icon}/>
  </button>;
}

export function ReadingField({id,value,onChange,placeholder,label,inputRef}:{
  id:string;value:string;onChange:(value:string)=>void;placeholder:string;label:string;
  inputRef?:React.RefObject<HTMLInputElement|null>;
}){
  return <div className="reading-search-field"><label htmlFor={id} className="reading-sr-only">{label}</label>
    <NytrixIcon name="search"/><input id={id} type="search" ref={inputRef} value={value}
      autoComplete="off" placeholder={placeholder} onChange={event=>onChange(event.target.value)}/>
    {value&&<button type="button" aria-label={`Clear ${label.toLowerCase()}`} onClick={()=>onChange('')}>×</button>}
  </div>;
}

export function ReadingListButton({active,icon,title,description,trailing,onClick}:{
  active?:boolean;icon?:NytrixName;title:string;description?:ReactNode;
  trailing?:ReactNode;onClick:()=>void;
}){
  return <button className={`reading-list-button ${active?'is-active':''}`} aria-current={active?'page':undefined}
    type="button" onClick={onClick} title={title}>
    {icon&&<NytrixIcon name={icon}/>}<span className="reading-list-button__content"><strong>{title}</strong>
      {description&&<small>{description}</small>}</span>{trailing&&<span className="reading-list-button__trailing">{trailing}</span>}
  </button>;
}

export function ReadingEmpty({icon,title,description}:{icon:NytrixName;title:string;description:string}){
  return <div className="reading-empty"><NytrixIcon name={icon}/><strong>{title}</strong><p>{description}</p></div>;
}

/** One reusable accessible overlay. It restores focus and traps Tab inside;
 * the surrounding reader's keymap yields while this dialog is active. */
export function ReadingSheet({title,eyebrow,children,onClose,className=''}:{
  title:string;eyebrow?:string;children:ReactNode;onClose:()=>void;className?:string;
}){
  const sheet=useRef<HTMLElement>(null);
  const previousFocus=useRef<HTMLElement|null>(null);
  useEffect(()=>{
    previousFocus.current=document.activeElement instanceof HTMLElement?document.activeElement:null;
    const first=sheet.current?.querySelector<HTMLElement>('input,button,[tabindex="0"]');
    first?.focus({preventScroll:true});
    const keydown=(event:KeyboardEvent)=>{
      if(event.key==='Escape') {event.preventDefault();event.stopPropagation();onClose();return;}
      if(event.key!=='Tab'||!sheet.current)return;
      const all=Array.from(sheet.current.querySelectorAll<HTMLElement>('input:not(:disabled),button:not(:disabled),a[href],[tabindex="0"]'))
        .filter(element=>element.getClientRects().length>0);
      if(!all.length)return;
      const first=all[0]!,last=all[all.length-1]!;
      if(event.shiftKey&&document.activeElement===first){event.preventDefault();last.focus();}
      else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus();}
    };
    document.addEventListener('keydown',keydown,true);
    return()=>{document.removeEventListener('keydown',keydown,true);previousFocus.current?.focus({preventScroll:true});};
  },[onClose]);
  return <div className="reading-overlay" onMouseDown={event=>{if(event.target===event.currentTarget)onClose();}}>
    <section ref={sheet} role="dialog" aria-modal="true" aria-label={title}
      className={`reading-sheet ${className}`}>
      <header className="reading-sheet__heading"><div>{eyebrow&&<span className="reading-eyebrow">{eyebrow}</span>}
        <h2>{title}</h2></div><ReadingIconButton icon="check" label="Close panel" onClick={onClose}/></header>
      {children}
    </section>
  </div>;
}

import type { ButtonHTMLAttributes, ReactNode } from 'react';
import { NytrixIcon } from '../icons/NytrixIcon';
import type { NytrixName } from '../../systems/navigation/destinations';

/** One accessible button vocabulary for the gradually migrating applications. */
export function Action({icon,children,tone='quiet',className='',...props}:ButtonHTMLAttributes<HTMLButtonElement>&{
  icon?:NytrixName;children?:ReactNode;tone?:'quiet'|'primary'|'soft'|'danger';
}) {
  return <button {...props} aria-label={props['aria-label'] ?? (typeof children==='string'? children:undefined)} type={props.type||'button'} className={`monad-action monad-action--${tone} ${className}`.trim()}>
    {icon&&<NytrixIcon name={icon}/>} {children&&<span>{children}</span>}
  </button>;
}
export function IconAction({icon,label,...props}:Omit<ButtonHTMLAttributes<HTMLButtonElement>,'children'|'aria-label'> & {
 icon:NytrixName;label:string;
}) {
 return <button {...props} type="button" className={`monad-icon-action ${props.className||''}`.trim()} aria-label={label} title={props.title||label}>
   <NytrixIcon name={icon}/>
 </button>;
}
export function EmptyState({icon,title,description,children}: {icon:NytrixName;title:string;description:string;children?:ReactNode}){
 return <div className="monad-empty-state" role="status"><span className="monad-empty-symbol"><NytrixIcon name={icon}/></span>
   <strong>{title}</strong><p>{description}</p>{children}</div>;
}

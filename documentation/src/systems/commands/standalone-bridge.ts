import { destinations } from '../navigation/destinations';
import type { CommandItem } from '../../features/commands/command-model';

/** React-native routes cannot depend on the legacy site.js command palette.
 * Provide one shared palette adapter; legacy routes keep their richer registry
 * until migrated. Commands are expressed as events rather than DOM selectors.
 */
const nativeCommands: CommandItem[] = [
  {type:'executable',id:'source.open',label:'Open source file',detail:'Find a project path',shortcut:'Ctrl+P'},
  {type:'executable',id:'source.find',label:'Find in current source',detail:'Search within an open buffer',shortcut:'Ctrl+F'},
  {type:'executable',id:'source.save',label:'Save current file',detail:'Write using optimistic conflict protection',shortcut:'Ctrl+S'},
  {type:'executable',id:'source.outline',label:'Show symbols',detail:'Browse definitions in the current buffer'},
  {type:'executable',id:'source.format',label:'Format Monad source',detail:'Use the compiler formatter when available'},
  {type:'executable',id:'source.inspector',label:'Toggle inspector',detail:'Show file details and source outline'},
];
function filterNative(query:string): CommandItem[] {
  const needle=query.replace(/^m-x\s*/i,'').trim().toLowerCase();
  const items:CommandItem[] = [
    ...destinations.map(d=>({type:'destination' as const,id:d.id,label:d.label,href:d.href,detail:d.keywords})),
    ...nativeCommands,
  ];
  return needle?items.filter(item=>`${item.label} ${item.detail||''} ${item.id||''}`.toLowerCase().includes(needle)):items;
}
export function installStandaloneCommands(){
  if(window.MonadGuidePaletteBridge)return;
  window.MonadGuidePaletteBridge={
    query:filterNative,
    preload:async()=>{},
    run(item){
      if(item.type==='destination' && item.href){location.assign(item.href);return;}
      if(item.id?.startsWith('source.'))document.dispatchEvent(new CustomEvent('monad:source-command',{detail:{name:item.id}}));
    },
  };
}

import type { LegacyCommandBridge, CommandItem } from '../commands/command-model';
import { destinations } from '../../systems/navigation/destinations';

/** Info uses the canonical React command palette. Its executable command
 * entries dispatch to InfoApp's React controller, never back into legacy
 * info-reader.js, and cross-page workspace commands use the same service.
 */
const INFO_ACTIONS = [
  ['Info-next','Next Info node','n'], ['Info-prev','Previous Info node','p'],
  ['Info-up','Parent Info node','u'], ['Info-top-node','Top node','t'],
  ['Info-history-back','Back in Info history','l'], ['Info-history-forward','Forward in Info history','r'],
  ['Info-list-manuals','Choose installed manual','d'],
  ['Info-menu','Choose a node from contents','m'], ['Info-goto-node','Go to an Info node','g'],
  ['Info-search','Search current Info manual','/'], ['Info-index','Search Info index','i'],
  ['split-window-below','Split workspace below','C-x 2'],
  ['split-window-right','Split workspace right','C-x 3'],
  ['other-window','Select other workspace pane','C-x o'],
  ['delete-other-windows','Keep active workspace pane','C-x 1'],
] as const;

export function installInfoCommandBridge():void {
  const commands:CommandItem[]=INFO_ACTIONS.map(([id,detail,shortcut])=>({
    type:'executable',id,label:id,detail,shortcut,context:'info',
  }));
  const paths:CommandItem[]=destinations.map(d=>({
    type:'destination',id:d.id,label:d.label,detail:d.keywords,href:d.href,
  }));
  const bridge:LegacyCommandBridge={
    query:(query)=>{
      const words=query.replace(/^(?:M-x|\/commands?|>)\s*/i,'').trim().toLowerCase();
      const pool=/^(?:M-x|\/commands?|>)\s*/i.test(query)?commands:[...commands,...paths];
      return pool.filter(item=>`${item.label} ${item.detail} ${item.shortcut}`.toLowerCase().includes(words)).slice(0,80);
    },
    run:(item)=>{
      if(item.type==='destination'&&item.href){location.assign(item.href);return;}
      const command=item.id||'';
      const global:Record<string,string>={
        'split-window-below':'split-horizontal','split-window-right':'split-vertical',
        'other-window':'other','delete-other-windows':'only',
      };
      if(command in global){
        document.dispatchEvent(new CustomEvent('monad:workspace-command',{detail:{operation:global[command]}}));
      }else document.dispatchEvent(new CustomEvent('monad:info-command',{detail:{name:command}}));
    },
    preload:async()=>undefined,
  };
  window.MonadGuidePaletteBridge=bridge;
}

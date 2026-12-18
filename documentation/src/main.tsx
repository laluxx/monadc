import { createRoot } from 'react-dom/client';
import { MonadShell } from './app/shell/MonadShell';
import { PaneWorkspace } from './features/workspace/PaneWorkspace';
import { InfoApp } from './features/info/InfoApp';
import { SourceDesk } from './features/source/SourceDesk';
import { HistoryApp } from './features/history/HistoryApp';
import { ManualApp } from './features/manual/ManualApp';
import { installStandaloneCommands } from './systems/commands/standalone-bridge';
import { installNavigationKeys } from './systems/navigation/keyboard-navigation';
import { installInfoCommandBridge } from './features/info/info-command-bridge';
import { MonadNavigationRouting } from './systems/navigation/navigation-routing';
import { DashboardControls } from './features/dashboard/DashboardControls';
import { LinkHints } from './systems/navigation/LinkHints';
import { ChangelogPage } from './features/changelog/ChangelogPage';
import { BlogPage } from './features/blog/BlogPage';
import { DownloadsBuildCommand, DownloadsReleases } from './features/downloads/DownloadsPage';

/** One React entry runs on every website route. React owns the shared shell,
 * global pane controller, and the completely replaced GNU Info UI.
 * Existing source/Org/Wiki content remains independent until its own port;
 * nested iframes are never recursively split or granted a second site header.
 */
// Routing is owned by the typed React platform, not a stale parallel script.
window.MonadNavigationRouting=MonadNavigationRouting;
const dashboardRoot=document.querySelector<HTMLElement>('#dashboard-react-status');
const infoRoot=document.querySelector<HTMLElement>('#info-react-root');
const sourceRoot=document.querySelector<HTMLElement>('#source-react-root');
const historyRoot=document.querySelector<HTMLElement>('#history-react-root');
const manualRoot=document.querySelector<HTMLElement>('#manual-react-root');
const changelogRoot=document.querySelector<HTMLElement>('#changelog-react-root');
const blogRoot=document.querySelector<HTMLElement>('#blog-react-root');
const downloadsRoot=document.querySelector<HTMLElement>('#downloads-react-root');
const downloadsCopyRoot=document.querySelector<HTMLElement>('#downloads-copy-root');
installStandaloneCommands();
// The old navigation-keys.js is no longer present in local checkouts.
// Reuse the typed global dispatcher for unported pages, but never compete
// with the Info and Source readers' contextual j/k/n/p handlers.
if(!infoRoot && !sourceRoot && !historyRoot && !manualRoot && !window.MonadNavigationKeys)installNavigationKeys(window);
const embedded=new URLSearchParams(location.search).get('monad_pane')==='1';
if(infoRoot)installInfoCommandBridge();

const header=document.querySelector<HTMLElement>('.portal-header.monad-shell-header');
const legacyPalette=document.querySelector<HTMLElement>('#guide-command-palette');
if(header && !embedded &&
   !document.body.classList.contains('is-rendered-preview')) {
  const originalChildren=document.createDocumentFragment();
  while(header.firstChild)originalChildren.append(header.firstChild);
  legacyPalette?.remove();
  try {
    window.MonadReactShell={active:true,version:'26'};
    createRoot(header).render(<MonadShell/>);
    header.dataset.reactShell='true';
    document.documentElement.classList.add('monad-react-active');
  }catch(error){
    window.MonadReactShell={active:false,version:'26'};
    header.replaceChildren(originalChildren);
    if(legacyPalette)document.body.append(legacyPalette);
    console.error('Monad React shell failed to mount.',error);
  }
}
if(infoRoot)createRoot(infoRoot).render(<InfoApp/>);
if(dashboardRoot)createRoot(dashboardRoot).render(<DashboardControls/>);
if(sourceRoot)createRoot(sourceRoot).render(<SourceDesk/>);
if(historyRoot)createRoot(historyRoot).render(<HistoryApp/>);
if(manualRoot){manualRoot.dataset.reactMounted="true";createRoot(manualRoot).render(<ManualApp/>);}
if(changelogRoot)createRoot(changelogRoot).render(<ChangelogPage/>);
if(blogRoot)createRoot(blogRoot).render(<BlogPage/>);
if(downloadsRoot)createRoot(downloadsRoot).render(<DownloadsReleases/>);
if(downloadsCopyRoot)createRoot(downloadsCopyRoot).render(<DownloadsBuildCommand/>);
// Always mount keyboard routing, including inside same-origin secondary panes.
// The dock renders only in its owning top-level page.
if(!document.body.classList.contains('is-rendered-preview')){
  const host=document.createElement('div');
  host.id='monad-workspace-root';
  document.body.append(host);
  createRoot(host).render(<><PaneWorkspace/><LinkHints/></>);
}

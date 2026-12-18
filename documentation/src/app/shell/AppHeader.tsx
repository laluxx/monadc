import { useEffect, useRef } from 'react';
import { NytrixIcon } from '../../components/icons/NytrixIcon';
import { openPalette } from '../../features/commands/command-adapter';
import {
  destinations, primaryDestinations, secondaryDestinations,
  currentDestination, type Destination,
} from '../../systems/navigation/destinations';

function DestinationLink({ destination, current, className = '' }: {
  destination: Destination; current: string; className?: string;
}) {
  return (
    <a href={destination.href} className={`nav-link ${className}`.trim()}
       data-destination={destination.id} data-search={destination.keywords}
       aria-current={current === destination.id ? 'page' : undefined}>
      <NytrixIcon name={destination.icon} /><span>{destination.label}</span>
    </a>
  );
}

export function AppHeader() {
  const current = currentDestination(window.location.pathname, document.body.dataset.page);
  const menu = useRef<HTMLDetailsElement>(null);
  const mobileMenu = useRef<HTMLDetailsElement>(null);

  useEffect(() => {
    const close = (event: PointerEvent) => {
      if (menu.current && !menu.current.contains(event.target as Node)) menu.current.open = false;
      if (mobileMenu.current && !mobileMenu.current.contains(event.target as Node)) mobileMenu.current.open = false;
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && (menu.current?.open || mobileMenu.current?.open)) {
        if (menu.current) menu.current.open = false;
        if (mobileMenu.current) mobileMenu.current.open = false;
        event.preventDefault();
      }
    };
    document.addEventListener('pointerdown', close);
    document.addEventListener('keydown', escape);
    return () => {
      document.removeEventListener('pointerdown', close);
      document.removeEventListener('keydown', escape);
    };
  }, []);

  const closeOther = (active: 'menu' | 'mobile') => {
    if (active !== 'menu' && menu.current) menu.current.open = false;
    if (active !== 'mobile' && mobileMenu.current) mobileMenu.current.open = false;
  };

  return <>
    <a className="portal-brand monad-shell-brand" href="index.html#overview" aria-label="Monad home">
      <span className="portal-brand-mark monad-shell-mark" aria-hidden="true">M</span>
      <span className="monad-shell-brand-copy"><strong>monad</strong><small>LANGUAGE ENVIRONMENT</small></span>
    </a>
    <nav className="portal-nav monad-shell-nav" aria-label="Primary pages">
      {primaryDestinations.map(destination => <DestinationLink
        key={destination.id} destination={destination} current={current} className="monad-shell-link" />)}
      <details className="portal-more-menu monad-shell-more" ref={menu}
               onClick={() => closeOther('menu')}>
        <summary className="nav-link monad-shell-more-trigger">
          <NytrixIcon name="dots" /><span>Explore</span><NytrixIcon name="chevron" />
        </summary>
        <div className="portal-more-menu-popover monad-shell-popover">
          {secondaryDestinations.map(destination => <DestinationLink
            key={destination.id} destination={destination} current={current} className="monad-shell-menu-link" />)}
        </div>
      </details>
    </nav>
    <details className="portal-page-menu monad-shell-mobile-menu" ref={mobileMenu}
             onClick={() => closeOther('mobile')}>
      <summary className="portal-page-menu-trigger"><NytrixIcon name="layers" /><span>Explore</span><NytrixIcon name="chevron" /></summary>
      <nav className="portal-page-menu-popover monad-shell-popover" aria-label="All pages">
        {destinations.map(destination => <DestinationLink
          key={destination.id} destination={destination} current={current}
          className="monad-shell-menu-link" />)}
      </nav>
    </details>
    <div className="portal-actions monad-shell-actions">
      <button className="portal-search monad-shell-search" id="doc-search-trigger" type="button"
              aria-label="Search Monad" aria-keyshortcuts="/" aria-haspopup="dialog"
              aria-controls="guide-command-palette" onClick={() => openPalette('search')}>
        <NytrixIcon name="search" /><span>Search anywhere</span><kbd>/</kbd>
      </button>
      <button className="command-button portal-command monad-shell-command" id="guide-command-button"
              type="button" aria-label="Open command palette" aria-keyshortcuts="Alt+X Control+K"
              aria-haspopup="dialog" aria-controls="guide-command-palette"
              onClick={() => openPalette('commands')}>
        <NytrixIcon name="terminal" /><span>Commands</span><kbd>M-x</kbd>
      </button>
      <button className="command-button portal-keyboard monad-shell-icon-button"
              id="keyboard-inspector-button" type="button" title="Inspect key bindings"
              aria-label="Inspect key bindings" onClick={() => {
                const w = window as Window & {
                  MonadKeyboardInspector?: { open?: (options: {context: string}) => void };
                };
                w.MonadKeyboardInspector?.open?.({ context: current });
              }}><NytrixIcon name="key" /></button>
      <a className="shortcut-button portal-shortcuts monad-shell-icon-button" href="shortcuts.html"
         title="Keyboard reference" aria-label="Keyboard reference" data-destination="shortcuts">
        <NytrixIcon name="checklist" />
      </a>
    </div>
  </>;
}

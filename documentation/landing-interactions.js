/* Monad landing: connect semantic controls to the shared executable commands.
 * No duplicate palette, fake REPL, or navigation implementation lives here.
 */
(() => {
  'use strict';
  const home = document.querySelector('.portal-page--dashboard #dashboard');
  if (!home) return;

  const status = document.createElement('output');
  status.className = 'landing-action-status';
  status.setAttribute('role', 'status');
  status.setAttribute('aria-live', 'polite');
  status.hidden = true;
  home.append(status);

  function report(message) {
    status.hidden = false;
    status.textContent = message;
  }
  const keys = window.MonadEmacsKeys;
  if (keys) {
    keys.registerMap('landing', [
      {key:'C-c C-r',command:'monad-repl-host',description:'Open the local Host REPL.',run:()=>window.MonadRepl?.open('host')},
      {key:'C-c C-i',command:'monad-open-info',description:'Open GNU Info.',run:()=>location.assign('info.html')},
      {key:'C-c C-s',command:'monad-open-source',description:'Open Source Desk.',run:()=>location.assign('editor.html')},
      {key:'C-c C-k',command:'monad-open-keymap',description:'Open the key reference.',run:()=>location.assign('shortcuts.html')},
    ],{active:true});
  }
  document.addEventListener('click', event => {
    const trigger = event.target.closest?.('[data-monad-command]');
    if (!trigger || !trigger.closest?.('.landing-section')) return;
    if (!trigger.matches('button')) return;
    const command = trigger.dataset.monadCommand;
    if (!/^[a-zA-Z][\w-]{0,100}$/.test(command || '')) return;
    if (!window.MonadEmacsKeys?.executeCommand(command)) report(`Command unavailable: ${command}`);
  });
})();

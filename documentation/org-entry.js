(() => {
  'use strict';
  const params=new URLSearchParams(location.search);
  const path=params.get('path')||'documentation/README.org';
  document.getElementById('org-command-button')?.addEventListener('click',()=>window.MonadCommandHub?.openPalette());
  void window.MonadBuffers?.openOrg(path,decodeURIComponent(location.hash.slice(1)));
})();

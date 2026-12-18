/* Self-hosted precision icon set for Monad Documentation.
 * Minimal inline SVG; native vector text and controls stay accessible.
 */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;if(root&&root.document){root.MonadIcons=api;api.enhance(root.document);}})(typeof globalThis!=='undefined'?globalThis:null,()=>{
  'use strict';
  const shapes={
    terminal:['M4 5h16v14H4z','m7 9 3 3-3 3','M12 16h5'],
    book:['M12 7c-3-2-6-2-9-1v14c3-1 6-1 9 1','M12 7c3-2 6-2 9-1v14c-3-1-6-1-9 1','M12 7v14'],
    code:['m8 7-5 5 5 5','m16 7 5 5-5 5','m14 4-4 16'],
    globe:['M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20z','M2 12h20','M12 2c6 6 6 14 0 20','M12 2c-6 6-6 14 0 20'],
    org:['M5 4h11l3 3v13H5z','M16 4v4h3','M8 12h8','M8 16h6'],
    search:['M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16z','m17 17 5 5'],
    command:['M8 9V6a3 3 0 1 0-3 3h3zm0 0h8m0 0h3a3 3 0 1 0-3-3v3zm0 0v8m0 0v3a3 3 0 1 0 3-3h-3zm0 0H8m0 0H5a3 3 0 1 0 3 3v-3z','M8 9v8'],
    layers:['M12 2 2 8l10 6 10-6z','m2 12 10 6 10-6','m2 16 10 6 10-6'],
    source:['M5 3h9l5 5v13H5z','M14 3v5h5','m9 13-2 2 2 2','m15 13 2 2-2 2'],
    grid:['M3 3h8v8H3z','M13 3h8v8h-8z','M3 13h8v8H3z','M13 13h8v8h-8z'],
    history:['M3 12a9 9 0 1 0 3-7','M3 3v5h5','M12 7v5l3 2'],
    arrow:['M4 12h16','m13 5 7 7-7 7'],
    spark:['m12 2 2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5z'],
    proof:['M5 3h14v18H5z','m8 12 3 3 5-6'],
    keyboard:['M2 5h20v14H2z','M5 9h1','M9 9h1','M13 9h1','M17 9h1','M5 12h1','M9 12h1','M13 12h1','M17 12h1','M6 16h12'],
    refresh:['M3 12a9 9 0 0 1 16-5','m19 2 1 6-6-1','M21 12a9 9 0 0 1-16 5','m5 22-1-6 6 1'],
    folder:['M2 5h7l2 3h11v12H2z'],
    check:['M20 6 9 17l-5-5'],
    fold:['M4 8h16','M4 16h16','m10 5 2-2 2 2','m10 19 2 2 2-2'],
    info:['M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20z','M12 11v6','M12 7h.01'],
    lightning:['m13 2-8 11h6l-1 9 9-12h-6z'],
    cpu:['M5 5h14v14H5z','M9 9h6v6H9z','M9 2v3','M15 2v3','M9 19v3','M15 19v3','M2 9h3','M2 15h3','M19 9h3','M19 15h3'],
    flow:['M3 6h7','m7 3 3 3-3 3','M13 6h8','M3 18h7','m7-3 3 3-3 3','M13 18h8'],
    lambda:['m4 3 6 1 7 17','M11 12c-2 5-5 8-8 9','m14 17 6 4'],
    indent:['M4 5h16','M4 10h6','M10 15h10','M10 20h10','m5 13 3 2-3 2'],
    copy:['M8 7h12v14H8z','M4 17V3h12'],
  };
  const ns='http://www.w3.org/2000/svg';
  function icon(name, size=20){
    if(typeof document==='undefined'||!Object.hasOwn(shapes,name))return null;
    const svg=document.createElementNS(ns,'svg');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('width',String(size));svg.setAttribute('height',String(size));svg.setAttribute('fill','none');svg.setAttribute('stroke','currentColor');svg.setAttribute('stroke-width','1.5');svg.setAttribute('stroke-linecap','round');svg.setAttribute('stroke-linejoin','round');svg.setAttribute('aria-hidden','true');svg.classList.add('monad-icon');
    for(const d of shapes[name]){const path=document.createElementNS(ns,'path');path.setAttribute('d',d);svg.append(path);}
    return svg;
  }
  function enhance(root){
    if(typeof document==='undefined')return;
    for(const element of root.querySelectorAll('[data-monad-icon]:not([data-icon-ready])')){
      const glyph=icon(element.dataset.monadIcon);
      if(!glyph)continue;
      element.replaceChildren(glyph);element.dataset.iconReady='true';
    }
  }
  return Object.freeze({icon,enhance,names:()=>Object.keys(shapes)});
});

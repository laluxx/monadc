/* Cycle 26 real compiled React Info smoke. Isolated DOM because Chromium in
 * this environment disallows localhost/file page navigation. Mock APIs retain
 * the same wire schema as serve.py, without bypassing frontend components. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'..');
const css=['site.css','portal.css','ui-foundation.css','src/styles/monad-shell.css',
  'src/features/workspace/pane-workspace.css','src/components/reading/reading-workspace.css',
  'src/features/info/info-react.css','assets/react-shell.css'];
const topText=`Monad Web Info Reader\n*********************\n\nWelcome to the browser-based GNU Info reader in the Monad documentation workspace.\nThis is a modern reading experience with excellent text rendering.\n\n* Menu:\n\n* Reading Nodes::         Understand Info's node graph.\n* Keyboard::              Keyboard conventions and navigation.\n\n   GNU Info cross-references remain real navigable links.\n`;
const nodes={
  Top:{name:'Top',prev:null,next:{manual:'monad-reader',node:'Reading Nodes'},up:null,body:topText,
    links:['Reading Nodes','Keyboard'].map(label=>({start:topText.indexOf(`* ${label}::`)+2,end:topText.indexOf(`* ${label}::`)+2+label.length,
      kind:'menu',target:{manual:'monad-reader',node:label}})),menu:[],position:0,total:3},
  'Reading Nodes':{name:'Reading Nodes',prev:{manual:'monad-reader',node:'Top'},next:{manual:'monad-reader',node:'Keyboard'},up:{manual:'monad-reader',node:'Top'},
    body:'1 Reading Nodes\n***************\n\nEach Info document consists of named nodes. Every node can provide navigation pointers and links.\n\n    validate : Term → Bool\n    validate term = True\n\nSearch within the installed manual to find related concepts.\n',
    links:[],menu:[],position:1,total:3},
  Keyboard:{name:'Keyboard',prev:{manual:'monad-reader',node:'Reading Nodes'},next:null,up:{manual:'monad-reader',node:'Top'},
    body:'2 Keyboard\n**********\n\nUse j and k to scroll. Use n and p to move between nodes.\n',links:[],menu:[],position:2,total:3}
};
const allToc=Object.values(nodes).map(node=>({name:node.name,up:node.up?.node||null,next:node.next?.node||null,items:node.menu.length}));
async function verify(page,width){
  const errors=[];page.on('pageerror',error=>errors.push(error.message));
  await page.setViewportSize({width,height:840});
  await page.setContent('<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1"></head><body class="info-react-page" data-page="info"><header class="portal-header monad-shell-header"></header><div id="info-react-root"></div></body></html>');
  await page.evaluate(()=>{
    history.pushState=()=>{};history.replaceState=()=>{};
    const entries=new Map();
    Object.defineProperty(window,'localStorage',{configurable:true,value:{getItem:key=>entries.get(key)??null,setItem:(key,value)=>entries.set(key,String(value)),removeItem:key=>entries.delete(key)}});
    const top='monad-reader';
    const data={Top:{name:'Top',prev:null,next:{manual:top,node:'Reading Nodes'},up:null},'Reading Nodes':{},Keyboard:{}};
    window.infoApiCalls=[];
    window.fetch=async(request)=>{
      const url=new URL(String(request),'http://local.invalid');
      window.infoApiCalls.push(url.pathname);
      let payload;
      if(url.pathname==='/__api/info/manuals')payload={manuals:[{id:top,title:'Monad Web Info Reader',nodes:3}],has_dir:false,count:1};
      else if(url.pathname==='/__api/info/node'){
        const name=url.searchParams.get('node')||'Top';
        const actual=window.__infoNodes?.[name]||window.__infoNodes?.Top;
        payload={node:actual,title:'Monad Web Info Reader',toc:window.__infoToc,order_prev:actual.prev?.node||null,order_next:actual.next?.node||null};
      }else if(url.pathname==='/__api/info/search')payload={results:[{manual:top,node:'Keyboard',title:'Keyboard',snippet:'Use j and k to scroll',offset:0}],truncated:false};
      else return new Response(JSON.stringify({error:`Unsupported ${url}`}),{status:404});
      return new Response(JSON.stringify(payload),{status:200,headers:{'Content-Type':'application/json'}});
    };
  });
  await page.evaluate(({nodes,toc})=>{window.__infoNodes=nodes;window.__infoToc=toc;},{nodes,toc:allToc});
  // About:blank isolated previews cannot resolve relative SVG masks; embed the
  // exact checked-in Nytrix SVG bytes only in the browser test harness.
  for(const file of css){
    let stylesheet=fs.readFileSync(path.join(root,file),'utf8');
    if(file==='src/styles/monad-shell.css')stylesheet=stylesheet.replace(
      /url\('\.\.\/\.\.\/vendor\/nytrix-assets\/assets\/website\/svg\/([a-z0-9-]+\.svg)'\)/g,
      (_,asset)=>`url("data:image/svg+xml,${encodeURIComponent(fs.readFileSync(path.join(root,'vendor/nytrix-assets/assets/website/svg',asset),'utf8'))}")`
    );
    await page.addStyleTag({content:stylesheet});
  }
  await page.addScriptTag({content:fs.readFileSync(path.join(root,'assets/react-shell.js'),'utf8'),type:'module'});
  await page.getByRole('heading',{name:'Monad Web Info Reader',exact:true}).first().waitFor({timeout:12000});
  assert.equal(await page.locator('.reading-workspace').count(),1);
  assert.equal(await page.locator('.info-article__document h1').count(),1);
  assert.equal(await page.locator('.info-menu-entry').count(),2,'Structured Info menu entries');
  assert.equal(await page.locator('.info-article__footer-nav').count(),1,'Contextual navigation at bottom only');
  assert.ok(await page.locator('.info-content').evaluate((el,width)=>el.getBoundingClientRect().width>=Math.min(285,width*.42), width), 'Reader text does not collapse to a narrow column');
  await page.screenshot({path:`/mnt/data/cycle26_info_${width}.png`,fullPage:false});
  const isNarrow=width<=760;
  if(isNarrow){
    await page.getByRole('button',{name:'Browse installed manuals'}).first().click();
    await page.getByRole('dialog',{name:'Your manual library'}).waitFor();
    await page.keyboard.press('Escape');
    await page.getByRole('dialog',{name:'Your manual library'}).waitFor({state:'hidden'});
  }else{
    assert.equal(await page.locator('.info-library:not(.info-library--compact)').isVisible(),true);
  }
  await page.getByRole('button',{name:'Reading appearance'}).click();
  await page.getByRole('dialog',{name:'Make it yours'}).waitFor();
  await page.getByRole('button',{name:/Modern/}).click();
  await page.getByRole('slider',{name:'Reading text size'}).fill('21');
  await page.keyboard.press('Escape');
  assert.equal(await page.locator('.info-article--sans').count(),1,'Preference switches rendered typography');
  assert.equal(await page.locator('.info-article').evaluate(el=>el.style.getPropertyValue('--info-reading-size')),'21px');
  await page.getByRole('button',{name:'Search GNU Info'}).first().click();
  await page.getByRole('dialog',{name:'Find anything in Info'}).waitFor();
  await page.getByRole('searchbox',{name:'Search GNU Info'}).fill('keyboard');
  await page.getByRole('option',{name:/Keyboard/}).waitFor();
  await page.getByRole('option',{name:/Keyboard/}).click();
  await page.getByRole('heading',{name:'Keyboard',exact:true}).last().waitFor();
  await page.keyboard.press('p');
  await page.getByRole('heading',{name:'Reading Nodes',exact:true}).last().waitFor();
  await page.getByRole('button',{name:'Save',exact:true}).click();
  assert.equal(await page.locator('.info-article__metadata button[aria-pressed="true"]').count(),1);
  assert.equal((await page.evaluate(()=>JSON.parse(localStorage.getItem('monad:info:bookmarks:v2')))).length,1);
  await page.keyboard.press('/');
  await page.getByRole('dialog',{name:'Find anything in Info'}).waitFor();
  await page.keyboard.press('Escape');
  assert.deepEqual(errors,[],'No React browser runtime errors');
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1),false,'No horizontal viewport overflow');
  console.log(`Info React: ${width}px PASS`);
}
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||'/usr/bin/chromium',headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
  try{for(const width of [1500,900,650,390]){const page=await browser.newPage();await verify(page,width);await page.close();}}
  finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});

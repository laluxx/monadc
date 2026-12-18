const {chromium}=require('playwright');
const fs=require('fs'),path=require('path');
const root=path.resolve(__dirname,'..');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'/usr/bin/chromium',args:['--no-sandbox','--disable-dev-shm-usage']});
 const page=await browser.newPage({viewport:{width:1500,height:930},deviceScaleFactor:1});
 const errors=[];page.on('pageerror',err=>errors.push(err.message));
 const manifest=JSON.parse(fs.readFileSync(path.join(root,'manual/catalog.json'),'utf8'));
 const catalog={...manifest,count:manifest.pages.length,editable:true,content_parity:false,pages:manifest.pages.map(p=>({...p,origin:p.group==='Monad Extensions'?'monad-native':'local-draft'}))};
 const documents={};for(const entry of manifest.pages){documents[entry.path]=fs.readFileSync(path.join(root,'manual',entry.path),'utf8');}
 await page.setContent('<!doctype html><html><head><title>Monad</title></head><body class="manual-react-page" data-page="documentation"><header class="portal-header monad-shell-header"></header><div id="manual-react-root"></div></body></html>');
 for(const sheet of ['site.css','portal.css','src/components/reading/reading-workspace.css','ui-foundation.css','src/styles/monad-shell.css','assets/react-shell.css']){await page.addStyleTag({path:path.join(root,sheet)});}
 await page.addScriptTag({path:path.join(root,'themes.js')});
 await page.evaluate(()=>window.MonadThemes?.apply('night',{persist:false}));
 await page.evaluate(({catalog,documents})=>{
  history.pushState=()=>{};history.replaceState=()=>{};
  window.fetch=async(input)=>{const url=String(input);if(url.includes('/__api/manual/catalog'))return new Response(JSON.stringify(catalog),{status:200,headers:{'content-type':'application/json'}});
   const match=url.match(/\/documentation\/reference\/mark\/([^?]+)/);if(match){const filename=decodeURIComponent(match[1]);const data=documents[filename];return new Response(data||'not found',{status:data?200:404});}
   return new Response(JSON.stringify({results:[],pages:81,matched_pages:0,scope:''}),{status:200,headers:{'content-type':'application/json'}});};
 },{catalog,documents});
 await page.addScriptTag({path:path.join(root,'assets/react-shell.js'),type:'module'});
 await page.locator('.manual-paper__heading h1').waitFor({timeout:12000});
 await page.getByRole('button',{name:/Reference Atlas/}).click();
 await page.locator('.manual-atlas__chapter').first().waitFor();
 const count=await page.locator('.manual-atlas__chapter').count();
 if(count!==80)throw new Error('Expected 80 non-home chapters, got '+count);
 await page.screenshot({path:'/mnt/data/Monad_Cycle_37_Atlas.png',fullPage:false,animations:'disabled'});
 await page.getByRole('button',{name:/Agda reference/}).click();
 const agda=await page.locator('.manual-atlas__chapter').count();
 if(agda!==75)throw new Error('Expected 75 ref chapters, got '+agda);
 await page.getByRole('button',{name:/All chapters/}).click();
 await page.getByRole('textbox',{name:/Filter the chapter atlas/}).fill('cubical');
 if(await page.locator('.manual-atlas__chapter').count()<1)throw new Error('Cubical filter missed');
 await page.locator('.manual-atlas__chapter').first().click();
 await page.waitForFunction(()=>document.querySelector('.manual-paper__heading h1')?.textContent?.toLowerCase().includes('cubical'),null,{timeout:5000});
 const title=await page.locator('.manual-paper__heading h1').innerText();
 if(!title.toLowerCase().includes('cubical'))throw new Error('Navigation failed '+title);
 await page.keyboard.press('a');await page.locator('.manual-atlas__chapter').first().waitFor();
 await page.keyboard.press('Escape');if(await page.locator('.manual-atlas').count())throw new Error('Cannot dismiss atlas');
 console.log(JSON.stringify({count,agda,title,errors,desktop:'ok'}));
 await page.setViewportSize({width:414,height:850});
 await page.getByRole('button',{name:/Reference Atlas/}).click();
 await page.locator('.manual-atlas__search input').waitFor();
 await page.screenshot({path:'/mnt/data/Monad_Cycle_37_Atlas_Mobile.png',animations:'disabled'});
 if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2))throw new Error('Mobile page overflows');
 if(errors.length)throw new Error(errors.join('\n'));
 console.log('mobile ok');
 await browser.close();
})().catch(error=>{console.error(error);process.exit(1)});

/* Cycle 26: the typed application shell replaces two broken legacy script
 * references while the React homepage controls remain live. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'..');
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||'/usr/bin/chromium',args:['--no-sandbox']});
  try{
    const page=await browser.newPage();
    const errors=[];page.on('pageerror',error=>errors.push(error.message));
    await page.setContent('<!doctype html><html><body class="portal-page--dashboard" data-page="overview"><header class="portal-header monad-shell-header"></header><section id="dashboard-react-status"></section><span data-dashboard-copy-root data-copy-command="./make all"></span></body></html>');
    await page.evaluate(()=>{
      window.__calls=[];
      window.fetch=async request=>{
        const pathname=new URL(String(request),'http://local.invalid').pathname;
        window.__calls.push(pathname);
        const response={
          '/__api/compiler-status':{available:true,locations:['build/bin/monad']},
          '/__api/info/manuals':{manuals:[{id:'proof',title:'Proof'}]},
          '/__api/wiki/status':{ready:false,articles:0},
          '/__api/repl/capabilities':{available:false}
        }[pathname];
        return new Response(JSON.stringify(response??{}),{status:response?200:404,headers:{'Content-Type':'application/json'}});
      };
    });
    await page.addScriptTag({type:'module',content:fs.readFileSync(path.join(root,'assets/react-shell.js'),'utf8')});
    await page.locator('[data-dashboard-status="info"] [data-dashboard-state]').getByText('Available').waitFor();
    assert.equal(await page.locator('.dashboard-status-card').count(),4);
    const types=await page.evaluate(()=>({routing:window.MonadNavigationRouting?.classify('info.html','http://local.invalid/documentation/index.html'),
      source:window.MonadNavigationRouting?.classify('core/Foo.mon','http://local.invalid/documentation/index.html'),calls:window.__calls}));
    assert.equal(types.routing,'page');
    assert.equal(types.source,'source');
    assert.equal(types.calls.length,4);
    await page.getByRole('button',{name:'Refresh status'}).click();
    await page.waitForFunction(()=>window.__calls.length===8);
    assert.equal(await page.getByRole('button',{name:'Copy'}).count(),1);
    await page.getByRole('button',{name:'Copy'}).click();
    await page.getByRole('button',{name:/Copied|Copy unavailable/}).waitFor();
    assert.deepEqual(errors,[]);
    console.log('React shell navigation and dashboard controls: PASS');
    await page.close();
  }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1});

// Offline Chrome only. Test build exposes shadow roots to Playwright.
const {chromium}=require(require('node:path').join(process.env.TEMP,'coach-browser-031','node_modules/playwright-core'))
const assert=require('node:assert/strict')
const code=require('node:fs').readFileSync('tools/market-intelligence.user.js','utf8').replace("mode:'closed'","mode:'open'")
async function main(){
 const browser=await chromium.launch({channel:'chrome',headless:true})
 try{
  for(const width of [390,1440]){
   const p=await browser.newPage({viewport:{width,height:850}})
   p.setDefaultTimeout(4000)
   const auction=width===390
   const url='https://www.torn.com/'+(auction?'amarket.php':'page.php?sid=ItemMarket')
   const errors=[]
   p.on('pageerror',e=>errors.push(e.message))
   await p.route('**/*',route=>route.request().url()===url?route.fulfill({contentType:'text/html',body:
     '<main><div class="auction-row market-row"><span class="item-name">Axe</span> Common 987654 Damage: 46.49 Accuracy: 69.08 <span class="bonus" title="Warlord 15%"></span></div>'+
     '<div class="auction-row market-row" data-uid="777" '+(auction?'data-auction-id="42"':'')+'>'+
     '<span class="item-name">Axe</span><span class="price current-bid">$1,000</span><button id="native">Trade</button></div></main>'}):route.abort())
   await p.goto(url)
   const setup=async()=>{
    await p.evaluate(mobile=>{
     window.calls=[]
     const store={get:k=>JSON.parse(localStorage.getItem(k)),set:(k,v)=>localStorage.setItem(k,JSON.stringify(v)),delete:k=>localStorage.removeItem(k)}
     function reply(url,headers,data){
        if(window.fail)throw Error()
        if(!headers.Authorization.startsWith('Overlay '))throw Error()
        if(window.revoke)return {status:401,responseText:'{"error":"revoked"}'}
        const body=JSON.parse(data)
        const x={source:'auction',tone:'amber',label:'Review',name:'Axe',uid:777,id:42,category:'melee',
            bonuses:[{title:'Test',value:10}],stats:{},reasons:[],stamp:Math.floor(Date.now()/1000),cached:900,
            ends:Math.floor(Date.now()/1000)+200,ticket:'fixture',fair:1100,match:'Verified'}
        if(body.rows)calls.push(body)
        if(body.action)window.action=body.action
        return {status:200,responseText:JSON.stringify(body.rows?{as_of:x.stamp,rows:body.rows.map(r=>r.uid?x:{label:'Insufficient attributes',match:'Attributes'})}:
            {saved:true,token:'y'.repeat(43),api:1,script:'0.11.0',account:'7890',device:'123456abcdef',expires:x.stamp+1800})}
     }
     if(mobile){
        window.PDA_storage=store
        window.PDA_httpPost=async(...args)=>reply(...args)
     }else{
        window.GM_getValue=store.get
        window.GM_setValue=store.set
        window.GM_deleteValue=store.delete
        window.GM_xmlhttpRequest=o=>{try{o.onload(reply(o.url,o.headers,o.data))}catch{o.onerror()}}
     }
    },auction)
    await p.addScriptTag({content:code})
   }
   await setup()
   await p.addScriptTag({content:code})
   assert.equal(await p.locator('#tmi-control').count(),1)
   p.on('dialog',d=>d.type()==='prompt'?d.accept('z'.repeat(43)):d.accept())
   const click=name=>p.getByRole('button',{name,exact:true}).click()
   await click('Settings')
   await click('Pair')
   await p.getByText('Connected',{exact:true}).waitFor()
   await click('Settings')
   await p.getByText(/Fair \$1,100/).waitFor()
   await click('Settings')
   await p.getByText('Filter & sort assessed rows',{exact:true}).click()
   await p.getByLabel('Show').selectOption({label:'Watched'})
   assert.equal(await p.locator('.tmi-panel:visible').count(),0)
   await click('Reset')
   assert.equal(await p.locator('.tmi-panel:visible').count(),2)
   await click('Settings')
   const calls=await p.evaluate(()=>window.calls)
   assert.equal(calls.length,1)
   assert.equal(calls[0].rows.length,2)
   const [a,b]=calls[0].rows
   assert(!a.auction && !a.uid && a.damage===46.49 && a.bonuses[0].value===15)
   assert.equal(b.price,1000)
   assert.equal(b.uid,777)
   assert.equal(b.auction,auction?42:undefined)
   assert.equal(await p.locator('.tmi-panel').count(),2)
   assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
   assert(await p.locator('#native').isEnabled())
   if(auction){
    await p.getByText(/Fair \$1,100/).click()
    await p.getByText('Watch auction',{exact:true}).click()
    await click('Confirm watch…')
    assert.equal(await p.evaluate(()=>window.action),'register')
   }
   await p.reload()
   await setup()
   await p.getByText('Connected',{exact:true}).waitFor()
   await p.getByText(/Fair \$1,100/).waitFor()
   await p.locator('.price').evaluate(el=>el.textContent='$1,200')
   await p.getByText(/Fair \$1,100/).waitFor({state:'detached'})
   await click('Settings')
   await p.getByText('Diagnostics',{exact:true}).click()
   await click('Preview row structure')
   assert(!/987654|Axe|7890|zzzzz|yyyyy/.test(await p.locator('textarea').inputValue()))
   await p.getByText('Diagnostics',{exact:true}).click()
   await p.evaluate(()=>window.fail=true)
   await click('Test connection')
   await p.getByText('Backend unavailable',{exact:true}).first().waitFor()
   await p.evaluate(()=>{window.fail=false;window.revoke=true})
   await click('Test connection')
   await p.getByText('Authentication revoked',{exact:true}).first().waitFor()
   assert.equal(await p.locator('.tmi-panel').count(),0)
   assert.deepEqual(errors,[])
   await p.close()
  }
 } finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})

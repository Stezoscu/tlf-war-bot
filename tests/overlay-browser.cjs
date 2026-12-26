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
     '<main><div class="auction-row market-row"><span class="item-name">Axe</span> In circulation 987654</div>'+
     '<div class="auction-row market-row" data-uid="777" '+(auction?'data-auction-id="42"':'')+'>'+
     '<span class="item-name">Axe</span><span class="price current-bid">$1,000</span><button id="native">Trade</button></div></main>'}):route.abort())
   await p.goto(url)
   await p.evaluate(()=>{
    window.calls=[]
    window.GM_xmlhttpRequest=o=>{
     calls.push(JSON.parse(o.data))
     if(window.fail)return o.onerror()
     const x={source:'auction',tone:'amber',label:'Review',name:'Axe',uid:777,id:42,category:'melee',
        bonuses:[{title:'Test',value:10}],stats:{},reasons:[],stamp:Math.floor(Date.now()/1000),cached:900,
        ends:Math.floor(Date.now()/1000)+200,ticket:'fixture',fair:1100}
     o.onload({status:200,responseText:JSON.stringify({as_of:x.stamp,rows:[x]})})
    }
   })
   await p.addScriptTag({content:code})
   await p.addScriptTag({content:code})
   assert.equal(await p.locator('#tmi-control').count(),1)
   p.on('dialog',d=>d.type()==='prompt'?d.accept('z'.repeat(43)):d.dismiss())
   const click=name=>p.getByRole('button',{name,exact:true}).click()
   await click('MI')
   await click('Connect')
   await click('Assess visible')
   await click('Assess visible')
   const calls=await p.evaluate(()=>window.calls)
   assert.equal(calls.length,1)
   assert.equal(calls[0].rows.length,1)
   assert.equal(calls[0].rows[0].price,1000)
   assert.equal(calls[0].rows[0].uid,777)
   assert.equal(calls[0].rows[0].auction,auction?42:undefined)
   assert.equal(await p.locator('.tmi-panel').count(),1)
   assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
   assert(await p.locator('#native').isEnabled())
   await p.locator('.price').evaluate(el=>el.textContent='$1,200')
   await p.locator('.tmi-panel').waitFor({state:'detached'})
   await p.evaluate(()=>window.fail=true)
   await click('Assess visible')
   await p.getByText(/Unavailable/).waitFor()
   await p.evaluate(()=>window.fail=false)
   await click('Assess visible')
   assert.equal(await p.locator('.tmi-panel').count(),1)
   await click('Off')
   assert.equal(await p.locator('.tmi-panel').count(),0)
   assert.deepEqual(errors,[])
   await p.close()
  }
 } finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})

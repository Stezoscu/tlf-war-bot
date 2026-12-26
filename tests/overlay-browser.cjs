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
    await p.evaluate(({mobile,panels})=>{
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
        if(panels && mobile)Object.assign(x,panels[0])
        if(body.rows)calls.push(body)
        if(body.action)window.action=body.action
        return {status:200,responseText:JSON.stringify(body.rows?{as_of:x.stamp,rows:body.rows.map(r=>r.uid?x:panels && mobile?panels[1]:{label:'Insufficient attributes',match:'Attributes'})}:
            {saved:true,token:'y'.repeat(43),api:1,script:'0.13.1',account:'7890',device:'123456abcdef',expires:x.stamp+1800})}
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
    },{mobile:auction,panels:JSON.parse(process.env.MI_FIXTURE||"null")})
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
   await p.getByText(/Verified .*Fair .*Details/).waitFor()
   await click('Settings')
   await p.getByText('Filter & sort assessed rows',{exact:true}).click()
   await p.getByLabel('Show').selectOption({label:'Watched'})
   assert.equal(await p.locator('.tmi-panel:visible').count(),0)
   await click('Reset')
   assert.equal(await p.locator('.tmi-panel:visible').count(),2)
   await click('Settings')
   if(auction && process.env.MI_FIXTURE){
    assert.equal(await p.getByText(/Supported resale max .*100,000,000 .*99,999,000 room/).count(),1)
    assert.equal(await p.getByText(/Indicative manual max .*93,204,347/).count(),1)
    await p.getByText(/Manual estimate .*Group median error .*Details/).click()
    await p.getByText(/December overall band coverage/).waitFor()
    await p.getByText(/1 close sale/).click()
    await p.getByText(/UID 21353727259/).waitFor()
    await p.getByText(/damage 61.45 .*0.93/).waitFor()
    await p.getByText(/1 close sale/).click()
   }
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
    await p.getByText(/Verified .*Fair .*Details/).click()
    await p.getByText('Watch auction',{exact:true}).click()
    await click('Confirm watch…')
    assert.equal(await p.evaluate(()=>window.action),'register')
   }
   await p.reload()
   await setup()
   await p.getByText('Connected',{exact:true}).waitFor()
   await p.getByText(/Verified .*Fair .*Details/).waitFor()
   await p.locator('.price').evaluate(el=>el.textContent='$1,200')
   await p.getByText(/Verified .*Fair .*Details/).waitFor({state:'detached'})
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
   const q=await browser.newPage({viewport:{width,height:900}})
   const cases=[['Thompson',487,45.07,47.56,'Powerful',19,23600001,'JonnySince'],
       ['Claymore Sword',217,65.62,52.32,'Bleed',25,50000001,'xilh'],
       ['Enfield SA-80',219,71.33,61.13,'Focus',17,73600001,'xilh'],
       ['Glock 17',12,33.44,57.73,'Motivation',18,28000001,'xilh']]
   const html=cases.map(([name,id,d,a,b,v,price,seller],i)=>
       '<li data-item-id="'+id+'"><div class="item-cont-wrap"><span class="title">'+name+' (Common 256353)</span></div>'+
       (width===390?'<div data-damage="'+d+'" data-accuracy="'+a+'"></div>':
       '<span><i title="Damage"></i><b>'+d+'</b></span><span><i class="accuracy-icon"></i>'+a+'</span>')+
       '<span class="iconsbonuses"><i title="'+b+' '+v+'%"></i></span>'+
       '<div class="seller-wrap"><a>'+seller+'</a></div><div class="c-bid-wrap">$'+price.toLocaleString('en-US')+'</div>'+
       '<time datetime="2027-01-01T00:00:00Z"></time></li>').join('')
   await q.route('**/*',route=>route.fulfill({contentType:'text/html',body:'<main><ul class="items-list">'+html+'</ul></main>'}))
   await q.goto('https://www.torn.com/amarket.php')
   await q.evaluate(()=>{
     window.GM_xmlhttpRequest=o=>{
       const body=JSON.parse(o.data)
       if(body.rows)window.rows=body.rows
       o.onload({status:200,responseText:JSON.stringify(body.rows?{as_of:1,rows:body.rows.map(()=>({
           match:'Attributes',basis:'Model only',label:'Indicative research',range:[20000000,30000000],count:10}))}:
           {api:1,script:'0.13.1',account:'7890',device:'123456abcdef',expires:Date.now()/1000+500})})
     }
     window.GM_getValue=k=>k==='mi-device'?'x'.repeat(43):undefined
     window.GM_setValue=window.GM_deleteValue=()=>{}
   })
   await q.addScriptTag({content:code})
   await q.getByText(/0 verified .*4 research/).waitFor({timeout:4000})
   const rows=await q.evaluate(()=>window.rows)
   for(const [i,[name,item_id,damage,accuracy,title,value,price,seller]] of cases.entries()){
       assert.deepEqual(rows[i],{source:'auction',name,item_id,damage,accuracy,price,seller,
         bonuses:[{title,value}],ends:1798761600})
   }
   assert.equal(await q.locator('.tmi-panel').count(),4)
   await q.evaluate(()=>{
     document.querySelector('.items-list').innerHTML=
       '<li data-item-id="9" data-damage="49.71" data-accuracy="64.28">'+
       '<div class="item-name">Scimitar (Common 256353)</div>'+
       '<div class="seller"><a href="profiles.php?XID=345">Legendary87</a></div>'+
       '<div class="top-bidder"><a href="profiles.php?XID=777">Player</a></div>'+
       '<div class="bids-wrap">14 bids</div><div class="c-bid-wrap"><span class="amount">14,861,975</span> · 14 bids</div>'+
       '<div class="time-left">1 hour 50 minutes</div></li>'
   })
   await q.getByRole('button',{name:'Settings'}).click()
   await q.getByRole('button',{name:'Refresh'}).click()
   await q.waitForFunction(()=>window.rows.length===1,null,{timeout:4000})
   const scimitar=await q.evaluate(()=>window.rows[0])
   assert.equal(scimitar.price,14861975)
   assert.equal(scimitar.seller_id,345)
   assert.equal(scimitar.seller,'Legendary87')
   assert.equal(scimitar.item_id,9)
   assert(!scimitar.auction && !scimitar.uid)
   assert(Math.abs(scimitar.approx-Date.now()/1000-6600)<10)
   await q.close()
  }
 } finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})

// Offline Chrome only. Test build exposes shadow roots to Playwright.
const {chromium}=require(require('node:path').join(process.env.TEMP,'coach-browser-031','node_modules/playwright-core'))
const assert=require('node:assert/strict')
const code=require('node:fs').readFileSync('tools/market-intelligence.user.js','utf8').replace("mode:'closed'","mode:'open'")
// Same observed prices through both complete userscript adapters. Only the HTTP service is simulated.
async function priceParity(browser,mobile){
 const examples=[
    ['Jackhammer','Warlord',17,175252564,250000001,179239130,'High','amber'],
    ['Luger','Execute',19,106300001,140711884,100884301,'Low','red'],
    ['Skorpion','Warlord',16,222222793,196123322,140611893,'Moderate','red'],
    ['Metal Nunchaku','Rage',4,52000003,52000001,32874000,'Low','red'],
    ['Thompson','Revitalize',10,105000001,170000000,121882608,'Moderate','amber']]
 const p=await browser.newPage({viewport:{width:mobile?390:1440,height:1150},isMobile:mobile,hasTouch:mobile})
 const html=examples.map(([name,title,value,price],i)=>
    `<li><div class="item-cont-wrap"><span class="item-name">${name}</span>
      <i class="bonus" title="${title} ${value}%"></i><i class="item damage bonus"></i><span>51.24</span>
      <i class="item accuracy bonus"></i><span>60.07</span></div>
      <div class="seller-wrap"><div class="name"><a>Seller${i}</a></div><div><div class="t-name"><a>Other</a></div></div></div>
      <div class="bids">23</div><div class="c-bid-wrap">${i===1?'<span>Current bid:</span> ':''}<span>$${price.toLocaleString('en-US')}</span></div>
      <div class="bid-wrap"><button>Bid</button></div><div class="time-wrap"><div class="time"><span>1h 20m</span> <span>1h 20m</span></div></div></li>`).join('')
 await p.route('**/*',r=>r.fulfill({contentType:'text/html',body:'<meta name="viewport" content="width=device-width"><ul class="items-list">'+html+'</ul>'}))
 await p.goto('https://www.torn.com/amarket.php')
 if(mobile)await p.addStyleTag({content:'.c-bid-wrap,.time-wrap{display:none}'})
 await p.evaluate(({examples,mobile,version})=>{
    window.requests=[]
    const store={get:k=>k==='mi-device'?'x'.repeat(43):undefined,set:()=>{},delete:()=>{}}
    const reply=data=>{
        const now=Math.floor(Date.now()/1000),{rows}=JSON.parse(data)
        if(rows)requests.push(rows)
        return {status:200,responseText:JSON.stringify(rows?{as_of:now,rows:rows.map((row,i)=>{
            const [name,title,value,price,fair,manual_max,confidence]=examples[i]
            const cached=i===3?39089670:price
            return {label:'Worth researching',name,id:i+1,match:'Identified',stamp:now-1040,ends:now+4800,
                cached,price_verified:!!row.price && row.price>=cached,bid_ready:true,fair,manual_max,confidence,
                bonuses:[{title,value}],ticket:'fixture'}
        })}:{api:1,script:version,account:'7890',device:'123456abcdef',expires:now+500})}
    }
    if(mobile){
        window.PDA_storage=store
        window.PDA_httpPost=async(url,headers,data)=>reply(data)
    }else{
        window.GM_getValue=store.get
        window.GM_setValue=store.set
        window.GM_deleteValue=store.delete
        window.GM_xmlhttpRequest=o=>o.onload(reply(o.data))
    }
 },{examples,mobile,version:code.match(/const version='([^']+)'/)[1]})
 await p.addScriptTag({content:code})
 const panels=p.locator('.tmi-panel')
 await panels.nth(4).waitFor({timeout:5000})
 const captured=await p.evaluate(()=>requests[0])
 const labels={red:'Above maximum',amber:'Approaching maximum',grey:'Current bid unavailable'}
 const colors={red:'rgb(255, 133, 133)',amber:'rgb(255, 190, 91)'}
 for(const [i,[name,title,value,price,,,confidence,tone]] of examples.entries()){
    assert.equal(captured[i].name,name)
    assert.equal(captured[i].price,price)
    const summary=panels.nth(i).locator('summary').first()
    assert((await summary.textContent()).includes(confidence))
    const heading=summary.locator('b').first()
    assert.equal(await heading.textContent(),labels[tone])
    assert.equal(await heading.evaluate(n=>n.style.color),colors[tone])
 }
 const first=panels.first().locator('summary').first()
 const details=()=>panels.first().locator('details').first().textContent()
 if(mobile)assert.match(await details(),/Responsive row amount/)
 const change=async(text,pattern)=>{
    await p.locator('.c-bid-wrap').first().evaluate((n,value)=>n.textContent=value,text)
    await first.filter({hasText:pattern}).waitFor({timeout:3500})
 }
 await change('$178,239,130',/Approaching maximum .*1.00m room/)
 await change('$179,239,130',/Above maximum .*no room/)
 await change('$180,239,130',/Above maximum .*1.00m over/)
 await change('',/Current bid unavailable/)
 assert.match(await details(),/Current bid unavailable/)
 await change('$181,239,130',/Above maximum .*2.00m over/)
 await change('$175,252,564',/Current bid unavailable/)
 assert.match(await details(),/below the cached or last observed bid/)
 if(mobile){
    await change('$182,239,130 $182,239,130',/Above maximum .*3.00m over/)
    await change('$182,239,130 $183,239,130',/Current bid unavailable/)
    await change('$183,239,130',/Above maximum .*4.00m over/)
    await change('$183,23,9130',/Current bid unavailable/)
    await p.locator('li').first().evaluate(row=>{
        const live=document.createElement('span')
        live.className='current-bid'
        live.textContent='$184,239,130'
        row.append(live)
    })
    await first.filter({hasText:/Above maximum .*5.00m over/}).waitFor({timeout:3500})
    assert.doesNotMatch(await details(),/Responsive row amount/)
 }
 assert.equal(await p.evaluate(()=>requests.length),1)
 await p.close()
}

async function catalogueParity(browser,mobile){
 const p=await browser.newPage({viewport:{width:mobile?390:1440,height:1600},isMobile:mobile,hasTouch:mobile})
 const rows=[
    ['Luger',489,44.61,56.29,106300001,737921],
    ['Fiveseven',18,61.28,57.19,70315552,631742],
    ['P90',25,54.84,55.62,245000001,12345],
    ['Kodachi',237,75.69,66.95,2000000001,12345],
    ['Skorpion',485,47.16,59.45,222222793,12345],
    ['Thompson',487,46.98,46.8,105000001,12345]]
 const html=rows.map(([name,id,d,a,price,count],i)=>
    `<li><img src="/images/items/${id}/large.png"><span class="item-name">${name}\n(Very Common ${count})</span>
    <span><i class="item damage bonus"></i><span>${d}</span></span>
    <span><i class="item accuracy bonus"></i><span>${a}</span></span>
    ${i===1?'<i class="bonus" title="Specialist 35%"></i>':''}
    <div class="seller-wrap"><div class="name"><a href="/profiles.php?XID=9123456">Test_Seller</a></div></div>
    <div class="c-bid-wrap">$${price.toLocaleString('en-US')}</div><div class="time-left">45m 58s</div></li>`).join('')
 await p.route('**/*',r=>r.request().resourceType()==='document'?r.fulfill({contentType:'text/html',body:'<meta name="viewport" content="width=device-width"><ul class="items-list">'+html+'</ul>'}):r.abort())
 await p.goto('https://www.torn.com/amarket.php')
 await p.evaluate(({mobile,version})=>{
    const get=k=>k==='mi-device'?'x'.repeat(43):undefined
    function reply(data){
        const {rows}=JSON.parse(data),now=Math.floor(Date.now()/1000)
        if(rows)window.sent=rows
        return {status:200,responseText:JSON.stringify(rows?{as_of:now,rows:rows.map((r,i)=>i<4?{
            label:'Fair',id:i+1,name:r.name,item_id:r.item_id,match:'Identified',catalogue_status:'matched',
            price_verified:true,manual_max:i===0?100000000:null,fair:i<2?140000000:null,
            prediction:{value:125000000,error:24,cutoff:now-1000,maximum:i===2?80000000:null},
            bonuses:r.bonuses||[],ticket:'test'}:{label:'Model unresolved',match:'Attributes',
            identity_reason:'catalogue conflict',catalogue_status:'catalogue conflict',
            catalogue_candidates:[{name:'P90',item_id:25}]})}:
            {api:1,script:version,account:'7890',device:'123456abcdef',expires:now+500})}
    }
    if(mobile){
        window.PDA_storage={get,set:()=>{},delete:()=>{}}
        window.PDA_httpPost=async(u,h,data)=>reply(data)
    }else{
        window.GM_getValue=get
        window.GM_setValue=window.GM_deleteValue=()=>{}
        window.GM_xmlhttpRequest=o=>o.onload(reply(o.data))
    }
 },{mobile,version:code.match(/const version='([^']+)'/)[1]})
 await p.addScriptTag({content:code})
 await p.getByText(/4 verified .*4 valued .*2 standard .*4 predictive .*2 limits/).waitFor({timeout:5000})
 const sent=await p.evaluate(()=>window.sent)
 for(const [i,[name,item_id,damage,accuracy,price]] of rows.entries()){
    const v=sent[i]
    assert.deepEqual([v.name,v.item_id,v.damage,v.accuracy,v.price],[name,item_id,damage,accuracy,price])
 }
 assert(!sent[0].bonuses)
 assert.deepEqual(sent[1].bonuses,[{title:'Specialist',value:35}])
 assert.equal(await p.getByText('Watch auction',{exact:true}).count(),4)
 assert.equal(await p.locator('.tmi-panel summary').filter({hasText:/Fair |Manual estimate /}).count(),4)
 await p.getByRole('button',{name:'Settings',exact:true}).click()
 await p.getByText('Diagnostics',{exact:true}).click()
 const info=JSON.parse(await p.locator('textarea:visible').inputValue())
 assert.deepEqual([info.valued,info.standard,info.predictive,info.predictiveOnly,info.maximum],[4,2,4,2,2])
 await p.getByRole('button',{name:'Preview recent diagnostics'}).click()
 const raw=await p.locator('textarea:visible').last().inputValue()
 assert(!/Test_Seller|9123456|737921|631742|xxxxxxxx|ticket/.test(raw))
 const recent=JSON.parse(raw).recent
 assert(recent.some(x=>x.model==='Thompson' && x.catalogue===487 && x.candidates[0].catalogue===25))
 assert(recent.some(x=>x.model==='Fiveseven' && x.predictive && x.standard && !x.maximum))
 await p.close()
}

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
            {saved:true,token:'y'.repeat(43),api:1,script:'0.13.8',account:'7890',device:'123456abcdef',expires:x.stamp+1800})}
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
   await p.locator("summary").filter({hasText:/Fair .*Details/}).waitFor()
   await click('Settings')
   await p.getByText('Filter & sort assessed rows',{exact:true}).click()
   await p.getByLabel('Show').selectOption({label:'Watched'})
   assert.equal(await p.locator('.tmi-panel:visible').count(),0)
   await click('Reset')
   assert.equal(await p.locator('.tmi-panel:visible').count(),2)
   await click('Settings')
   if(auction && process.env.MI_FIXTURE){
    assert.equal(await p.locator("summary").filter({hasText:/Supported resale max .*100.00m .*100.00m room/}).count(),1)
    assert.equal(await p.getByText(/Indicative manual max .*93,204,347/).count(),1)
    await p.locator("summary").filter({hasText:/Manual estimate .*Group median error .*Details/}).click()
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
    await p.locator("summary").filter({hasText:/Fair .*Details/}).click()
    await p.getByText('Watch auction',{exact:true}).click()
    await click('Confirm watch…')
    assert.equal(await p.evaluate(()=>window.action),'register')
   }
   await p.reload()
   await setup()
   await p.getByText('Connected',{exact:true}).waitFor()
   await p.locator("summary").filter({hasText:/Fair .*Details/}).waitFor()
   await p.locator('.price').evaluate(el=>el.textContent='$1,200')
   if(auction){
    const title=p.locator('summary').filter({hasText:/Fair .*Details/})
    const change=async (price,label,color)=>{
        await p.locator('.price').evaluate((el,value)=>el.textContent=value,price)
        await title.filter({hasText:label}).waitFor()
        assert.equal(await title.locator('b').evaluate(n=>getComputedStyle(n).color),color)
    }
    await change('$79,999,999',/Good headroom .*20.00m room/,'rgb(99, 232, 156)')
    await change('$80,000,000',/Approaching maximum .*20.00m room/,'rgb(255, 190, 91)')
    await change('$99,999,999',/Approaching maximum .*1 room/,'rgb(255, 190, 91)')
    await change('$100,000,000',/Above maximum .*no room/,'rgb(255, 133, 133)')
    await change('$100,000,001',/Above maximum .*1 over/,'rgb(255, 133, 133)')
    await change('—','Current bid unavailable','rgb(152, 166, 186)')
    await change('$100','Current bid unavailable','rgb(152, 166, 186)')
    assert.equal(await p.evaluate(()=>window.calls.length),1)
   }else await p.locator("summary").filter({hasText:/Fair .*Details/}).waitFor({state:'detached'})
   await click('Settings')
   await p.getByText('Diagnostics',{exact:true}).click()
   await click('Preview row structure')
   const diagnostic=await p.locator('textarea:visible').inputValue()
   assert(!/987654|7890|zzzzz|yyyyy/.test(diagnostic))
   if(auction)assert(JSON.parse(diagnostic).fields.some(x=>x.model==='Axe'))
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
           {api:1,script:'0.13.8',account:'7890',device:'123456abcdef',expires:Date.now()/1000+500})})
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
  const demo=await browser.newPage({viewport:{width:1440,height:1100}})
  const input=[{manual_max:100},{prediction:{maximum:100,value:200,error:18,cutoff:1798306447}},
    {manual_range:[100,130]},{personal_match:true,personal_max:350,ceiling:100},
     {ceiling:200,stale:true},{},
    {prediction:{value:220,error:24,cutoff:1798306447}},
    {id:null,match:'Attributes'},{id:null,match:'Unavailable'},{fair:220,confidence:'Low'}]
  const rows=input.map((_,i)=>'<li data-auction-id="'+(i+1)+'"><span class="item-name">Test</span>'+
    '<span class="current-bid">$'+[79,80,100,200,50,20,20,20,20,20][i]+'</span></li>').join('')
  await demo.route('**/*',r=>r.fulfill({contentType:'text/html',body:'<ul class="items-list">'+rows+'</ul>'}))
  await demo.goto('https://www.torn.com/amarket.php')
  await demo.evaluate(input=>{
    const now=Math.floor(Date.now()/1000)
    window.GM_getValue=k=>k==='mi-device'?'x'.repeat(43):undefined
    window.GM_setValue=window.GM_deleteValue=()=>{}
    window.GM_xmlhttpRequest=o=>o.onload({status:200,responseText:JSON.stringify(JSON.parse(o.data).rows?
        {as_of:now,rows:JSON.parse(o.data).rows.map(({auction})=>{
            const v=input[auction-1]
            return {label:'Worth researching',id:auction,match:'Verified',
                price_verified:true,stamp:now-(v.stale?1900:900),...v}
        })}:
        {api:1,script:'0.13.8',account:'7890',device:'123456abcdef',expires:now+500})})
  },input)
  await demo.addScriptTag({content:code})
  const titles=demo.locator('.tmi-panel summary').filter({hasText:'Details'})
  await titles.nth(9).waitFor({timeout:13000})
  const labels=await titles.allTextContents()
  assert.match(labels[0],/Good headroom .*Manual max/)
  assert.match(labels[1],/Approaching maximum .*Manual estimate/)
  assert.match(labels[2],/Above maximum .*Manual range low/)
  assert.match(labels[3],/Good headroom .*Personal max .*150 room.*Supported resale max .*100 over/)
  assert.equal(await titles.nth(3).getByText(/Supported resale max/).evaluate(n=>getComputedStyle(n).color),'rgb(255, 133, 133)')
  assert(labels[4].startsWith('Current bid unavailable'))
  assert(labels[5].startsWith('Insufficient valuation evidence'))
  assert.match(labels[6],/Estimated value available .*no defensible maximum .*Manual estimate .*24%/)
  assert.match(labels[7],/^Unable to identify auction/)
  assert.match(labels[8],/^Assessment temporarily unavailable/)
  assert.match(labels[9],/Estimated value available .*Fair .*Low/)
  await demo.getByRole('button',{name:'Settings'}).click()
  const threshold=demo.getByLabel('Amber from (% of max)')
  await threshold.fill('75')
  await threshold.blur()
  assert.match(await titles.first().textContent(),/Approaching maximum/)
  await demo.close()
  for(const mobile of [false,true]){await priceParity(browser,mobile);await catalogueParity(browser,mobile)}
 } finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})

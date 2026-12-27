// Reconstructed narrow layout, never a physical-device or signed-in capture.
const {chromium}=require(require('node:path').join(process.env.TEMP,'coach-browser-031','node_modules/playwright-core'))
const assert=require('node:assert/strict')
const code=require('node:fs').readFileSync('tools/market-intelligence.user.js','utf8').replace("mode:'closed'","mode:'open'")
const rows=[
    ['MP5k',483,'Seller-One',50.99,59.42,105000001,14],
    ['Skorpion',485,'Seller-One',47.16,59.45,222222793,14],
    ['Bushmaster Carbon 15',241,'Second',55.47,61.08,56392025,19]]
const pairs=!!process.env.MI_PAIRS
if(pairs)rows.splice(0,rows.length,
    ['ArmaLite M-15A4',399,'Player220224',73.96,62.97,68637968,43],
    ['ArmaLite M-15A4',399,'Player220224',75.76,62.78,451111112,44],
    ['MP5k',483,'Seller-One',50.57,58.42,70213442,48],
    ['MP5k',483,'Seller-One',50.99,59.42,105000001,48])
function paired([name,item,seller,d,a,price,m],i){
    const cls=i%2?'item name':'item-name'
    return `<li><div class="item-cont-wrap"><span><span class="item"><img class="item"></span>
        <span class="item"><em aria-label="info"></em></span></span>
        <span class="title"><span class="${cls}">${name}</span><small>1,234 in circulation</small></span>
        <div class="item bonus"><div class="bonus"><span class="title bonus">Bonuses<i class="bonus"></i></span></div>
        <div class="bonus"><span class="bonus"><i class="item damage bonus"></i><span>${d}</span></span>
        <span class="bonus"><i class="item-accuracy-bonus"></i><span>${a}</span></span></div></div></div>
        <div class="seller"><div class="name"><a>${seller}</a></div></div>
        <div><div><div></div></div><div class="name"><a>Other</a></div></div>
        <div class="bid"><div class="bid">$${price.toLocaleString('en-US')}</div>
        <div class="bid"><a aria-label="Time" class="bid">1h ${m}m</a></div></div></li>`
}
function markup([name,item,seller,d,a,price,m],i){
    const title='<span class="item-name">'+name+' (Common: 1,234)</span>'
    const stats='<div><span><i aria-label="Damage"></i></span><b>'+d+'</b></div>'+
        '<div><span><i title="Accuracy"></i></span><b>'+a+'</b></div>'
    const time='2h '+m+'m'
    return '<li><div class="auction-row"><img src="/items/'+item+'/large.png" alt="'+name+'">'+title+
        (i===1?stats:'<span data-damage="'+d+'" data-accuracy="'+a+'"></span>')+'</div>'+
        (i===1?'<div>Seller: <a href="profiles.php?XID=123">'+seller+'</a></div>':'<div class="seller"><a>'+seller+'</a></div>')+
        '<div class="current-bid">$'+price.toLocaleString('en-US')+'</div>'+
        '<div class="time-left">'+time+(i===0?' '+time:'')+'</div></li>'
}
async function run(){
 const browser=await chromium.launch({channel:'chrome',headless:true})
 try{
    const p=await browser.newPage({viewport:{width:390,height:840},isMobile:true,hasTouch:true})
    p.setDefaultTimeout(9000)
    const html='<meta name="viewport" content="width=device-width, initial-scale=1"><style>img{display:none}</style>'+
      '<main><ul class="items-list">'+rows.map(pairs?paired:markup).join('')+'</ul><div style="height:2000px"></div></main>'
    await p.route('**/*',r=>r.request().resourceType()==='document'?r.fulfill({contentType:'text/html',body:html}):r.abort())
    await p.goto('https://www.torn.com/amarket.php')
    const batches=[],responses=[],actions=[]
    let fail=false
    await p.exposeFunction('native',async(op,data,auth)=>{
        assert.equal(typeof data,'string')
        assert(['status','assess','watch'].includes(op))
        if(op==='assess')batches.push(JSON.parse(data).rows)
        if(fail && op==='assess')return {status:503,responseText:'{}'}
        if(!process.env.MI_PORT)return {status:200,responseText:JSON.stringify(op==='status'?
            {api:1,script:code.match(/const version='([^']+)'/)[1],device:'123456abcdef',account:'7890',expires:Date.now()/1000+500}:
            {rows:JSON.parse(data).rows.map(()=>({label:'Insufficient evidence',match:'Attributes'})),as_of:Date.now()/1000})}
        const res=await fetch('http://127.0.0.1:'+Number(process.env.MI_PORT)+'/overlay/v1/'+op,
            {method:'POST',body:data,headers:{Authorization:auth,'Content-Type':'application/json','X-Forwarded-Proto':'https'}})
        const responseText=await res.text()
        if(op==='assess')responses.push(JSON.parse(responseText).rows)
        if(op==='watch'){
            assert.equal(res.status,200)
            actions.push(JSON.parse(data).action)
        }
        return {status:res.status,responseText}
    })
    await p.evaluate(token=>{
        window.PDA_storage={get:async k=>k==='mi-device'?token:undefined,set:async()=>{},delete:async()=>{}}
        window.PDA_httpPost=(url,headers,text)=>window.native(url.split('/').pop(),text,headers.Authorization)
        Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>window.copied=text}})
    },process.env.MI_TEST_DEVICE||'test')
    await p.addScriptTag({content:code})
    if(pairs){
        await p.waitForFunction(()=>document.querySelectorAll('.tmi-panel').length===4,null,{timeout:5000})
        assert.equal(batches[0]?.length,4)
        for(const [i,v] of batches[0].entries()){
            const [name,,seller,damage,accuracy,price,m]=rows[i]
            const {approx,...fields}=v
            assert.deepEqual(fields,{source:'auction',name,seller,damage,accuracy,price})
            assert(Math.abs(approx-Date.now()/1000-3600-m*60)<15)
        }
        if(process.env.MI_PORT){
            assert.deepEqual(responses[0].map(x=>x.id),[500,501,502,503])
            assert(responses[0].every(x=>x.ticket && (x.fair||x.prediction)))
            assert.equal(await p.getByText('Watch auction',{exact:true}).count(),4)
            for(const panel of await p.locator('.tmi-panel').all())
                assert.match(await panel.locator('summary').first().textContent(),/Manual estimate|Fair/)
            const list=p.locator('.items-list')
            await list.evaluate(n=>n.innerHTML='<li><div class="seller"><a>PrivateName</a></div><i class="damage"></i><span>73.96</span></li>'+
                '<li><span class="item name">MP5k</span><div class="bid">00:00:00</div></li>'+
                '<li><span class="item name">MP5k</span><span class="item name">Axe</span></li>')
            await p.getByText(/MI · missing model/).waitFor()
            await p.getByText(/MI · conflicting models/).waitFor()
            assert.equal(batches.length,1)
            await p.getByRole('button',{name:'MI · Recent',exact:true}).click()
            await p.getByRole('button',{name:'Copy recent diagnostics',exact:true}).click()
            const copy=await p.evaluate(()=>window.copied)
            assert(!/PrivateName|Player220224|Seller-One/.test(copy))
            const {recent}=JSON.parse(copy)
            assert(recent.some(x=>x.result==='auction ended'))
            assert(recent.some(x=>x.result.startsWith('missing model') && x.seller && x.damage===73.96 &&
                x.detail.some(n=>n.classes.includes('damage') && n.next>0)))
            await p.getByRole('button',{name:'Close',exact:true}).click()
            await list.evaluate((n,s)=>n.innerHTML=s,paired(rows[0],0).replace(/<span class="title">.*<\/small><\/span>/,'').replace('<li>','<li data-item-id="399">'))
            await p.getByText('Watch auction',{exact:true}).waitFor({timeout:12000})
            assert.equal(batches.at(-1)[0].name,'#399')
            assert.equal(responses.at(-1)[0].id,500)
        }
        return
    }
    await p.locator('.tmi-panel').nth(2).waitFor()
    for(const [i,v] of batches[0].entries()){
        const [name,item,seller,d,a,price,m]=rows[i]
        const complete=v.name===name && v.item_id===item && v.seller===seller && v.damage===d && v.accuracy===a && v.price===price &&
            Math.abs(v.approx-Date.now()/1000-7200-m*60)<15
        if(!process.env.MI_PORT)console.log(name,Object.keys(v),Math.round((v.approx-Date.now()/1000)/60),complete)
        else assert(complete)
    }
    if(!process.env.MI_PORT)return
    const results=responses[0]
    assert.deepEqual(results.map(x=>x.id),[500,501,502])
    assert(results.every(x=>x.ticket && x.prediction?.maximum && x.price_verified))
    assert.equal(results.filter(x=>x.fair).length,2)
    const title=p.locator('.tmi-panel').first().locator('summary').first()
    assert.match(await title.textContent(),/Above maximum .*Manual estimate .*Proficience 29% .*Manual max/)
    assert.equal(await p.getByText('Watch auction',{exact:true}).count(),3)
    p.on('dialog',d=>d.accept())
    const click=label=>p.getByRole('button',{name:label,exact:true}).click()
    const first=p.locator('.tmi-panel').first()
    await first.getByText('Watch auction',{exact:true}).click()
    await first.getByLabel('Maximum $').fill('120000000')
    await first.getByLabel('Purpose').selectOption('personal')
    await first.getByLabel('I have bid').check()
    await first.getByLabel('5 min',{exact:true}).check()
    await click('Confirm watch…')
    await first.getByText('Edit watch',{exact:true}).click()
    assert.equal(await first.getByLabel('Maximum $').inputValue(),'120000000')
    assert.equal(await first.getByLabel('Purpose').inputValue(),'personal')
    assert(await first.getByLabel('I have bid').isChecked())
    assert(await first.getByLabel('5 min',{exact:true}).isChecked())
    await first.getByLabel('Maximum $').fill('125000000')
    const previous=await first.elementHandle()
    await click('Confirm watch…')
    await previous.waitForElementState('hidden')
    await first.getByText('Edit watch',{exact:true}).click()
    assert.equal(await first.getByLabel('Maximum $').inputValue(),'125000000')
    await click('Remove…')
    await p.getByText('Watch auction',{exact:true}).nth(2).waitFor()
    await first.getByText('Watch auction',{exact:true}).waitFor()
    assert.deepEqual(actions,['register','amend','unwatch'])
    await p.evaluate(()=>window.scrollTo(0,document.body.scrollHeight))
    await p.waitForTimeout(850)
    await click('MI · Recent')
    await click('Copy recent diagnostics')
    const copy=await p.evaluate(()=>window.copied)
    assert(!copy.includes(process.env.MI_TEST_DEVICE) && !/Seller-One|"Second"|Authorization|Overlay |ticket/.test(copy))
    const diag=JSON.parse(copy)
    assert.equal(diag.lastDetection.rows,0)
    assert(diag.recent.length<=12 && diag.recent.some(x=>x.model==='MP5k' && x.verified && x.watch))
    await click('Close')
    await p.evaluate(()=>window.scrollTo(0,0))
    await click('Settings')
    fail=true
    await click('Refresh')
    await first.getByText(/Update failed/).waitFor()
    fail=false
    await click('Refresh')
    await first.getByText(/Update failed/).waitFor({state:'detached'})
    await click('Settings')
    await p.evaluate(()=>window.scrollTo(0,0))
    const timer=p.locator('.time-left').first()
    await timer.evaluate(n=>n.innerText='00:00:00')
    await p.waitForFunction(()=>document.querySelectorAll('.tmi-panel').length===2)
    await timer.evaluate(n=>n.innerText='2h 16m')
    await p.locator('.tmi-panel').nth(2).waitFor({timeout:15000})
    await p.locator('.items-list').evaluate(n=>n.innerHTML='<li><span class="item-name">Test armour</span><span data-armor="35.1"></span></li>')
    await p.waitForFunction(()=>document.querySelectorAll('.tmi-panel').length===1)
    assert.equal(batches.at(-1)[0].armour,35.1)
    assert.equal(await p.getByText('Watch auction',{exact:true}).count(),0)
 }finally{await browser.close()}
}
run().catch(e=>{console.error(e.message);process.exitCode=1})

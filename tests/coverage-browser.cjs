// Offline replay of sanitised paired assessment responses. Input via stdin, no device records.
const {chromium}=require(require('node:path').join(process.env.TEMP,'coach-browser-031','node_modules/playwright-core'))
const assert=require('node:assert/strict')
const fs=require('node:fs')
const code=fs.readFileSync('tools/market-intelligence.user.js','utf8').replace("mode:'closed'","mode:'open'")
const [now,sample]=JSON.parse(require('node:zlib').inflateSync(Buffer.from(fs.readFileSync(0,'utf8').trim(),'base64')))
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;')
function listing([v]){
 const stats=['damage','accuracy','armour'].filter(k=>v[k]).map(k=>
    `<span><i class="item ${k} bonus"></i><span>${v[k]}</span></span>`).join('')
 const bonuses=(v.bonuses||[]).map(b=>`<i class="bonus" title="${esc(b.title)} ${b.value}%"></i>`).join('')
 return `<li data-item-id="${v.item_id}"><span class="item-name">${esc(v.name)}${esc(v.item_id===489?" (Very Common 737921)":v.item_id===18?" (Very Common 631742)":"")}</span>
    ${stats}${bonuses}<div class="seller-wrap"><div class="name"><a>${esc(v.seller)}</a></div>
    <div><div class="t-name"><a>Other</a></div></div></div>
    <div class="c-bid-wrap">$${v.price.toLocaleString('en-US')}</div></li>`
}
async function replay(browser,mobile,rows){
 const p=await browser.newPage({viewport:{width:mobile?390:1440,height:5400},isMobile:mobile,hasTouch:mobile})
 try{
    await p.route('**/*',r=>r.fulfill({contentType:'text/html',body:'<meta name="viewport" content="width=device-width"><ul class="items-list">'+rows.map(listing).join('')+'</ul>'}))
    await p.goto('https://www.torn.com/amarket.php')
    await p.evaluate(({now,mobile,rows,version})=>{
        const offset=Date.now()-now*1000,clock=Date.now
        Date.now=()=>clock()-offset
        window.sent=[]
        const store={get:k=>k==='mi-device'?'x'.repeat(43):undefined,set:()=>{},delete:()=>{}}
        function reply(data){
            const q=JSON.parse(data)
            const answer=q.rows?{rows:q.rows.map(v=>{
                sent.push(v)
                return rows.find(([r])=>r.seller===v.seller && r.name===v.name)?.[1]
            }),as_of:now}:{api:1,script:version,account:'7890',device:'123456abcdef',expires:now+500}
            return {status:200,responseText:JSON.stringify(answer)}
        }
        if(mobile){
            window.PDA_storage=store
            window.PDA_httpPost=async(u,h,d)=>reply(d)
        }else{
            window.GM_getValue=store.get
            window.GM_setValue=store.set
            window.GM_deleteValue=store.delete
            window.GM_xmlhttpRequest=o=>o.onload(reply(o.data))
        }
    },{now,mobile,rows,version:code.match(/const version='([^']+)'/)[1]})
    await p.addScriptTag({content:code})
    const panels=p.locator('.tmi-panel')
    await panels.nth(rows.length-1).waitFor({timeout:23000})
    assert.deepEqual(await p.evaluate(()=>sent),rows.map(([v])=>v))
    const rendered=[]
    for(const [i,[,x,id]] of rows.entries()){
        assert.equal(id,x.id)
        const panel=panels.nth(i)
        const title=await panel.locator('summary').first().textContent()
        const watch=await panel.getByText('Watch auction',{exact:true}).count()
        rendered.push([title,watch])
    }
    return rendered
 }finally{await p.close()}
}
async function run(){
 const browser=await chromium.launch({channel:'chrome',headless:true})
 try{
    // Keep the first six together. The earliest auction expires before the next batch.
    for(const [i,n] of sample.length<=12?[[0,sample.length]]:[[0,6],[6,6],[12,12],[24,12],[36,12],[48,18]]){
        const rows=sample.slice(i,i+n)
        const desktop=await replay(browser,false,rows)
        const mobile=await replay(browser,true,rows)
        assert.deepEqual(desktop,mobile)
        console.log('page',i,n,'values',desktop.filter(([s])=>/Fair |Manual estimate /.test(s)).length,
            'limits',desktop.filter(([s])=>/Manual max |Supported resale max |Manual range low /.test(s)).length,
            'watches',desktop.filter(([,w])=>w).length)
    }
 }finally{await browser.close()}
}
run().catch(e=>{console.error(e.message.slice(0,480));process.exitCode=1})

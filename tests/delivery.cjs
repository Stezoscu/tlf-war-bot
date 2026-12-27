// Browser extraction -> loopback HTTP -> real disposable PostgreSQL -> browser rendering.
const {chromium}=require(require('node:path').join(process.env.TEMP,'coach-browser-031','node_modules/playwright-core'))
const assert=require('node:assert/strict')
const code=require('node:fs').readFileSync('tools/market-intelligence.user.js','utf8').replace("mode:'closed'","mode:'open'")
async function run(){
    const browser=await chromium.launch({channel:'chrome',headless:true})
    try{
        const page=await browser.newPage({viewport:{width:1440,height:1080}})
        const visible=JSON.parse(process.env.MI_SAMPLE)
        const html=visible.map((x,i)=>'<li><span class="item-name">'+x.name+'</span>'+
            '<div><i title="Damage"></i><span>'+x.damage+'</span></div>'+
            '<div><i class="accuracy-icon"></i>'+x.accuracy+'</div>'+
            (i%2?'<a class="sellerName">'+x.seller+'</a>':'<div class="seller-wrap"><a>'+x.seller+'</a></div>')+
            '<span class="current-bid">$'+x.price.toLocaleString('en-US')+'</span></li>').join('')
        await page.route('**/*',r=>r.fulfill({contentType:'text/html',body:'<ul class="items-list">'+html+'</ul>'}))
        await page.goto('https://www.torn.com/amarket.php')
        let calls=0
        await page.exposeFunction('sendLocal',async(op,data,auth)=>{
            assert(['status','assess'].includes(op))
            if(op==='assess'){
                assert.deepEqual(JSON.parse(data).rows,visible)
                if(++calls===1)return {status:503,responseText:'{}'}
            }
            const res=await fetch('http://127.0.0.1:'+Number(process.env.MI_PORT)+'/overlay/v1/'+op,
                {method:'POST',body:data,headers:{Authorization:auth,'Content-Type':'application/json','X-Forwarded-Proto':'https'}})
            return {status:res.status,responseText:await res.text()}
        })
        await page.evaluate(key=>{
            window.GM_getValue=k=>k==='mi-device'?key:undefined
            window.GM_setValue=window.GM_deleteValue=()=>{}
            window.GM_xmlhttpRequest=o=>window.sendLocal(o.url.split('/').pop(),o.data,o.headers.Authorization).then(o.onload)
        },process.env.MI_TEST_DEVICE)
        await page.addScriptTag({content:code})
        await page.getByText(/6 rows .*6 verified .*6 valued .*0 standard .*6 predictive .*0 research .*0 unsupported/).waitFor({timeout:10000})
        assert.equal(await page.getByText('Watch auction',{exact:true}).count(),6)
        assert.equal(await page.locator("summary").filter({hasText:/Manual estimate .*Details/}).count(),6)
        assert.equal(calls,2)
    }finally{await browser.close()}
}
run().catch(e=>{console.error(e.message);process.exitCode=1})

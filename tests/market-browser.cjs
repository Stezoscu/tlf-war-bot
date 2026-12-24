// Offline Chrome workflow against a disposable aiohttp server. No external network.
const path = require('node:path')
const {chromium}=require(path.join(process.env.TEMP,'coach-browser-031','node_modules/playwright-core'))
const [port,width,code]=process.argv.slice(2)
async function main(){
 const browser=await chromium.launch({channel:'chrome',headless:true})
 try {
  const p=await browser.newPage({viewport:{width:+width,height:820}})
  p.setDefaultTimeout(5000)
  const origin='https://test.up.railway.app'
  let session=''
  await p.route('**/*',async route=>{
   const r=route.request()
   if(r.url()!==origin+'/') return route.abort()
   const headers={...r.headers(),host:'test.up.railway.app','x-forwarded-proto':'https',cookie:session}
   let result=await p.request.fetch('http://127.0.0.1:'+port+'/',{method:r.method(),headers,
       data:r.postDataBuffer()||undefined,maxRedirects:0})
   if(result.status()===303){
     session=result.headers()['set-cookie'].split(';')[0]
     result=await p.request.get('http://127.0.0.1:'+port+'/',{headers:{host:'test.up.railway.app','x-forwarded-proto':'https',cookie:session}})
   }
   if(result.status()>=400)console.error('HTTP',result.status())
   await route.fulfill({response:result})
  })
  await p.goto(origin)
  const click=async selector=>{
    await Promise.all([p.waitForEvent('load'),p.locator(selector).first().click()])
    console.log(selector,await p.title())
    if(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth))throw Error('overflow '+await p.title())
  }
  await p.fill('[name=code]',code)
  await click('button')
  await p.fill('main [name=bonus]','Warlord')
  await click('main button:text-is("Search")')
  await p.locator('h2:has-text("2 results")').waitFor()
  await click('button[value=compare]')
  await p.locator('.compare article').waitFor()
  await click('form.filters button[value=Find]')
  const watch=p.locator('details').filter({has:p.locator('summary:text-is("Watch this auction")')}).last()
  await watch.locator('summary').click()
  await watch.locator('[name=maximum]').fill('500')
  await watch.locator('[name=confirm]').check()
  await click('button[value=register]')
  await p.locator('article:has-text("Personal watch saved")').waitFor()
  await click('form.filters button[value=Strategy]')
  await p.fill('textarea[name=document]',require('fs').readFileSync('docs/strategy.example.json','utf8'))
  await click('button[value=preview]')
  await p.check('article input[name=confirm]')
  await click('button[value=apply]')
  await p.locator('article:has-text("Strategy confirmed")').waitFor()
  const [file]=await Promise.all([p.waitForEvent('download'),p.click('[data-download=strategy]')])
  if(JSON.parse(require('fs').readFileSync(await file.path(),'utf8')).targets.length!==4)throw Error('export')
  await click('form.filters button[value=Find]')
  await p.click('summary:has-text("Save these")')
  await p.fill('[name=title]','War')
  await click('button[value=remember]')
  await click('button[value=rerun]')
  await p.locator('h2:has-text("2 results")').waitFor()
  console.log('Passed viewport',width)
 } finally {await browser.close()}
}
main().catch(e=>{console.error(e.message);process.exitCode=1})

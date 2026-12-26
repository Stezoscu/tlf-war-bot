// ==UserScript==
// @name         Torn Market Intelligence
// @namespace    tornmarketintelligence.overlay
// @version      0.10.0
// @description  Assess visible equipment and manage private auction reminders. Manual trading only.
// @match        https://www.torn.com/amarket.php*
// @match        https://www.torn.com/page.php?sid=ItemMarket*
// @match        https://torn.com/amarket.php*
// @match        https://torn.com/page.php?sid=ItemMarket*
// @grant        GM_xmlhttpRequest
// @connect      endearing-reprieve-production-5dddb4f7.up.railway.app
// @run-at       document-idle
// @noframes
// ==/UserScript==
(() => {
'use strict'
const base='https://endearing-reprieve-production-5dddb4f7.up.railway.app'
const auction=location.pathname==='/amarket.php'
if (window!==top || document.getElementById('tmi-control') ||
    !(auction || new URLSearchParams(location.search).get('sid')==='ItemMarket')) return
const visible=()=>!document.hidden && document.hasFocus()
const selector=auction ? '#auction-house-tabs .items-list>li,#types-tab-1 .items-list>li,#types-tab-2 .items-list>li,.items-list>li[class*="bg-"],[data-auction-id],.auction-row'
    : '[data-listing-id],[class*="sellerRow"],[class*="listingRow"],.market-row'
const clean=s=>(s||'').replace(/\s+/g,' ').trim()
const text=(el,q)=>clean(el.querySelector(q)?.innerText)
const num=s=>/^[1-9]\d{0,15}$/.test(s) && Number.isSafeInteger(+s) ? +s : null
const money=v=>v==null?'—':'$'+v.toLocaleString('en-US')
const onscreen=el=>{
    const b=el.getBoundingClientRect()
    return b.height>0 && b.width>0 && b.bottom>0 && b.top<innerHeight && b.left<innerWidth && b.right>0 && getComputedStyle(el).visibility==='visible'
}
function extract(el){
    const raw=el.innerText
    function identity(attr,re){
        const values=[el.getAttribute(attr),...Array.from(el.querySelectorAll('['+attr+']'),n=>n.getAttribute(attr)),
            ...Array.from(raw.matchAll(re),m=>m[1])].filter(Boolean)
        if(values.some(v=>!num(v)) || new Set(values).size>1) throw Error()
        return num(values[0])
    }
    const id=auction && identity('data-auction-id',/\bauction\s*(?:id|number|#)\s*[:#]?\s*(\d+)\b/gi)
    const uid=identity('data-uid',/\b(?:equipment\s+|item\s+)?uid\s*[:#]?\s*(\d+)\b/gi)
    const name=text(el,'.item-cont-wrap .title,.item-name,[class*="itemName"],[data-item-name]')
    if(!name || name.length>100 || !(id || uid)) return
    const p=text(el,auction?'.c-bid-wrap,.current-bid,[class*="c-bid"],.bids-wrap':'.price,[class*="price_"],[data-price]')
    const dollars=[...p.matchAll(/\$\s*(\d{1,3}(?:,\d{3})+|\d+)(?![\d.,a-z])/gi)]
    const price=dollars.length===1 ? num(dollars[0][1].replaceAll(',','')) : null
    const row={source:auction?'auction':'market',name}
    if(id) row.auction=id
    if(uid) row.uid=uid
    if(price) row.price=price
    const bidder=el.querySelector('.top-bidder a,.bidder a,[data-top-bidder] a')
    const me=document.querySelector('#sidebar a[href*="profiles.php"][data-own-profile],a[aria-label="My profile"][href*="profiles.php"]')
    const xid=a=>a && num(new URL(a.href,location.href).searchParams.get('XID'))
    const leading=Boolean(auction && bidder && bidder.getClientRects().length && xid(me) && xid(me)===xid(bidder))
    return {row,leading,key:JSON.stringify(row),seller:text(el,'.seller a,[data-seller]'),bidder:clean(bidder?.innerText),
        remaining:text(el,'.time-left,.time-wrap,[data-remaining]')}
}
function get(el){try{return extract(el)}catch{return null}}
function request(op,body){
    return new Promise((resolve,reject)=>{
        const fail=()=>reject(Error('Unavailable. Check watches before retrying.'))
        if(!visible() || !token) return fail()
        const timer=setTimeout(fail,10000)
        const done=r=>{
            clearTimeout(timer)
            if(r.status===401) return reject(Error('Expired. Reconnect with /marketoverlay.'))
            if(r.status===429) return reject(Error('Busy. Retry in one minute.'))
            if(r.status!==200) return fail()
            try {resolve(JSON.parse(r.responseText))}catch{fail()}
        }
        GM_xmlhttpRequest({method:'POST',url:base+'/overlay/v1/'+op,anonymous:true,redirect:'error',
            headers:{Authorization:'Overlay '+token,'Content-Type':'application/json'},
            data:JSON.stringify(body),timeout:9000,onload:done,onerror:fail,ontimeout:fail})
    })
}
const colors={grey:'#98a6ba',amber:'#ffbe5b',purple:'#da9cff',blue:'#64bcff',green:'#63e89c',red:'#ff8585'}
const style=':host{all:initial}*{box-sizing:border-box}section{font:13px/1.45 system-ui;color:#e3edf9;background:#132434;border-left:4px solid #70e3d5;border-radius:6px;padding:6px;overflow-wrap:anywhere}button,select,input{font:inherit;color:white;background:#243e55;border:1px solid #548199;border-radius:6px;padding:6px;min-height:34px;max-width:100%;margin:2px}button,summary{cursor:pointer}input{width:9em}input[type=checkbox]{width:auto;min-height:0}label{display:inline-block}a{color:#85e9ff}b{color:#fff}details{padding:3px}p{margin:3px 0}'
function shell(host){
    const shadow=host.attachShadow({mode:'closed'})
    const css=document.createElement('style')
    css.textContent=style
    const area=document.createElement('section')
    shadow.append(css,area)
    return area
}
function add(parent,tag,label=''){
    const child=document.createElement(tag)
    child.textContent=label
    parent.append(child)
    return child
}
function button(parent,label,fn){
    const b=add(parent,'button',label)
    b.type='button'
    b.onclick=e=>{e.stopPropagation();if(e.isTrusted && visible())fn()}
    return b
}
const host=add(document.body,'div')
host.id='tmi-control'
host.style.cssText='position:fixed;bottom:4rem;right:6px;z-index:99990;max-width:calc(100vw - 12px)'
const bar=shell(host)
let token='',expires=0,enabled=false,busy=false,timer,session=0
const records=new Map(),cache=new Map()
const toggle=button(bar,'MI',()=>{drawer.hidden=!drawer.hidden})
const drawer=add(bar,'div')
drawer.style.cssText='width:min(350px,88vw);max-height:56vh;overflow:auto'
drawer.hidden=true
const notice=add(drawer,'p','Loaded page only · no automatic trading')
function clear(){
    for(const v of records.values())v.host.remove()
    records.clear()
}
function stop(){
    enabled=false
    token=''
    session++
    cache.clear()
    clear()
    list.replaceChildren()
    notice.textContent='Off · use /marketoverlay revoke to end server access'
}
button(drawer,'Connect',()=>{
    if(typeof GM_xmlhttpRequest!=='function'){notice.textContent='Requires GM_xmlhttpRequest. Use the private dashboard instead.';return}
    const key=prompt('Private /marketoverlay connect key only. Never paste Torn or Coach credentials.')?.trim()
    if(!/^[\w-]{43}$/.test(key||'')){notice.textContent='Key not accepted';return}
    stop()
    token=key
    enabled=true
    expires=Date.now()+1800000
    notice.textContent='Select Assess visible. Match by ID and name only.'
})
button(drawer,'Assess visible',()=>scan())
button(drawer,'Off',stop)
const filters=add(drawer,'details')
add(filters,'summary','Filter & sort assessed rows')
function field(parent,name,choices,initial){
    const label=add(parent,'label',name+' ')
    const input=add(label,choices?'select':'input')
    if(choices)for(const option of choices)add(input,'option',option)
    if(initial!=null)input.value=initial
    return input
}
const mode=field(filters,'Show',['All','Resale','Personal','Watched','Leading'])
const bonus=field(filters,'Bonus'),min=field(filters,'Min %'),max=field(filters,'Max $'),category=field(filters,'Category')
const conf=field(filters,'Confidence',['Any','Low','Moderate','High'])
const ending=field(filters,'Ends in min')
const sort=field(filters,'Sort',['Page','Profit','Return','Price / fair','Bonus','Ending'])
const compact=field(filters,'Layout',['Compact','Full'])
const list=add(drawer,'div')
function apply(){
    list.replaceChildren()
    const result=[]
    for(const [el,v] of records){
        const x=v.data,price=v.row.price
        const values=x.bonuses.filter(b=>b.title.toLowerCase().includes(bonus.value.toLowerCase()) && b.value!=null).map(b=>b.value)
        const best=Math.max(0,...values)
        const rank=s=>['Any','Low','Moderate','High'].indexOf(s)
        const show=({All:true,Leading:v.leading,Personal:x.personal,Resale:x.resale,Watched:x.watch})[mode.value] &&
            (!(bonus.value||min.value) || values.length && best>=+min.value) && (!max.value || price && price<=+max.value) &&
            (!category.value || x.category.includes(category.value.toLowerCase())) &&
            (!ending.value || x.ends && x.ends>Date.now()/1000 && x.ends-Date.now()/1000<=60*+ending.value) &&
            (conf.value==='Any'||rank(x.confidence)>=rank(conf.value))
        v.host.hidden=!show
        v.more.open=compact.value==='Full'
        if(show)result.push({el,x,price,order:({'Profit':-(x.profit??-Infinity),'Return':-(x.roi??-Infinity),
            'Price / fair':price && x.fair?price/x.fair:Infinity,Bonus:-best,Ending:x.ends||Infinity})[sort.value]||0})
    }
    add(list,'p',result.length+' matching panels · native rows unchanged')
    for(const v of result.sort((a,b)=>a.order-b.order))button(list,v.x.name+' '+money(v.price),()=>v.el.scrollIntoView({block:'center'}))
}
filters.oninput=apply

function render(el,v,x,until){
    const root=document.createElement('div')
    root.className='tmi-panel'
    root.style.cssText='display:block;clear:both;max-width:100%;flex-basis:100%;grid-column:1/-1'
    const card=shell(root)
    card.style.borderColor=colors[x.tone]
    const more=add(card,'details')
    const title=add(more,'summary')
    title.textContent=[x.label,x.watch?'Watched':'',v.leading?'Visibly leading':'',
        'Fair '+money(x.fair),'Resale cap '+money(x.ceiling),'Personal '+money(x.personal_max),
        x.confidence||'Unrated'].filter(Boolean).join(' · ')
    add(more,'p',x.name+' · UID '+(x.uid||'?')+' · '+(x.rarity||'')+' · '+x.bonuses.map(b=>b.title+' '+(b.value??'?')+'%').join(', '))
    add(more,'p',(auction?'Bid (no win implied) ':'Ask (check availability) ')+money(v.row.price)+
        ' · cached '+money(x.cached)+' · '+Math.max(0,Math.floor(Date.now()/1000-x.stamp))+'s old at check · '+x.packs+' DP')
    add(more,'p','Conservative net '+money(x.net)+' · estimated profit '+money(x.profit)+' · return '+(x.roi==null?'—':x.roi.toFixed(1)+'%'))
    add(more,'p',[x.category,x.liquidity,x.count==null?'':x.count+' comparable sales',x.model,
        ...Object.entries(x.stats).filter(([,n])=>n!=null).map(([k,n])=>k+' '+n)].filter(Boolean).join(' · '))
    add(more,'p',x.reasons.join(' · '))
    if(auction)add(more,'p',['Auction #'+x.id,v.seller && 'Seller '+v.seller,v.bidder && 'Top bidder '+v.bidder,
        v.remaining || new Date(x.ends*1000).toLocaleString()].filter(Boolean).join(' · '))
    const link=add(more,'a','Research · /dashboard → Value, History, Compare or Strategy')
    link.href=base+'/login'
    link.target='_blank'
    link.rel='noopener noreferrer'
    const status=add(more,'p')
    if(auction && v.row.auction)button(more,'Copy auction ID',async()=>{
        try{await navigator.clipboard.writeText(String(v.row.auction))}
        catch{prompt('Copy auction ID',String(v.row.auction))}
    })
    if(auction && x.ticket){
        const form=add(more,'details')
        add(form,'summary',x.watch?'Edit watch':v.leading?'Import visible lead':'Watch auction')
        const old=x.watch||{fifteen:true}
        const maximum=field(form,'Maximum $',null,old.maximum)
        const purpose=field(form,'Purpose',['unspecified','personal','resale','both'],old.purpose)
        const committed=field(form,'Reported commitment $',null,old.committed)
        const checks={}
        for(const [k,label] of Object.entries({bid:'I have bid',fifteen:'15 min',five:'5 min',ceiling:'Above maximum'})){
            const box=field(form,label)
            box.type='checkbox'
            box.checked=!!old[k]
            checks[k]=box
        }
        async function save(action){
            if(busy || !enabled || Date.now()>=until || get(el)?.key!==v.key || !onscreen(el)){
                status.textContent='Refresh visible rows first.';return
            }
            const data={ticket:x.ticket,action,confirm:true}
            if(action!=='unwatch'){
                for(const [k,input] of Object.entries({maximum,committed})){
                    if(!/^\d{0,15}$/.test(input.value)){status.textContent='Enter whole dollars.';return}
                    data[k]=Number(input.value)
                }
                data.purpose=purpose.value
                for(const [k,b] of Object.entries(checks))data[k]=b.checked
            }
            const summary=action==='unwatch'?'Remove watch':action+' watch · '+data.purpose+' · max '+money(data.maximum)+
                ' · reported bid '+data.bid+' · committed '+money(data.committed)+' · 15m '+data.fifteen+' · 5m '+data.five+' · ceiling '+data.ceiling
            if(!confirm(summary+' for '+x.name+' #'+x.id+'? No bid will be placed.'))return
            busy=true
            try{
                await request('watch',data)
                cache.clear()
                status.textContent='Watch changed. Assess again to refresh.'
                form.remove()
                title.textContent='Watch changed · refresh'
            }catch(err){status.textContent=err.message}
            finally{busy=false}
        }
        button(form,'Confirm watch…',()=>save(x.watch?'amend':'register'))
        if(x.watch)button(form,'Remove…',()=>save('unwatch'))
    }
    el.after(root)
    records.set(el,{...v,data:x,host:root,more,until})
}
function prune(){
    if(!enabled)return
    if(Date.now()>=expires){stop();return}
    let changed=false
    for(const [el,v] of records){
        const current=visible() && el.isConnected && get(el)
        if(!v.host.isConnected || el.nextElementSibling!==v.host || !current || current.key!==v.key ||
                current.leading!==v.leading || Date.now()>=v.until){
            v.host.remove()
            records.delete(el)
            cache.delete(v.key)
            changed=true
        }
    }
    if(changed){
        apply()
        notice.textContent='Rows changed or expired. Assess visible to update.'
    }
}
async function scan(){
    if(!enabled || !token){notice.textContent='Connect with /marketoverlay first.';return}
    if(busy || !visible())return
    prune()
    const original=session
    const nodes=Array.from(document.querySelectorAll(selector)).slice(0,250)
    const group=[]
    for(const el of nodes){
        if(!onscreen(el) || nodes.some(other=>other!==el && other.contains(el)))continue
        const v=get(el)
        if(v)group.push([el,v])
        if(group.length===20)break
    }
    busy=true
    notice.textContent='Checking visible IDs…'
    try{
        const todo=group.filter(([,v])=>!(cache.get(v.key)?.until>Date.now()))
        if(todo.length){
            const data=await request('assess',{rows:todo.map(([,v])=>v.row)})
            if(original!==session || !visible())return
            if(cache.size>80)cache.clear()
            todo.forEach(([,v],i)=>{
                const x=data.rows[i]
                const life=Math.min(60,x?.ends?x.ends-data.as_of:60,x?x.stamp+(auction?1800:7200)-data.as_of:60)
                cache.set(v.key,{x,until:Date.now()+1000*Math.max(1,life)})
            })
        }
        for(const [el,v] of group){
            const hit=cache.get(v.key)
            if(hit?.x && el.isConnected && get(el)?.key===v.key && !records.has(el))render(el,v,hit.x,hit.until)
        }
        notice.textContent=records.size+' assessed on loaded page · unmatched or ambiguous rows skipped. Scroll and assess again.'
        apply()
    }catch(e){notice.textContent=e.message}
    finally{busy=false}
}
function pause(){clear();list.replaceChildren();cache.clear()}
window.addEventListener('blur',pause)
document.addEventListener('visibilitychange',()=>{if(document.hidden)pause()})
window.addEventListener('pagehide',stop)
window.addEventListener('hashchange',pause)
new MutationObserver(changes=>{
    if(!enabled || !records.size || !visible() || timer || !changes.some(c=>!c.target.closest?.('.tmi-panel')))return
    timer=setTimeout(()=>{timer=null;prune()},350)
}).observe(document.body,{childList:true,subtree:true,characterData:true,attributes:true,
    attributeFilter:['data-auction-id','data-uid','href','data-price']})
setInterval(()=>{if(enabled && visible())prune()},5000)
})()

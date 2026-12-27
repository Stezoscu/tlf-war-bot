// ==UserScript==
// @name         Torn Market Intelligence
// @namespace    tornmarketintelligence.overlay
// @version      0.13.8
// @updateURL    https://endearing-reprieve-production-5dddb4f7.up.railway.app/market-intelligence.user.js
// @downloadURL  https://endearing-reprieve-production-5dddb4f7.up.railway.app/market-intelligence.user.js
// @grant        GM_getValue
// @grant        GM_setValue
// @grant        GM_deleteValue
// @description  Assess visible equipment and manage private auction reminders. Manual trading only.
// @match        https://www.torn.com/amarket.php*
// @match        https://www.torn.com/page.php?*sid=ItemMarket*
// @match        https://torn.com/amarket.php*
// @match        https://torn.com/page.php?*sid=ItemMarket*
// @grant        GM_xmlhttpRequest
// @connect      endearing-reprieve-production-5dddb4f7.up.railway.app
// @run-at       document-idle
// @noframes
// ==/UserScript==
(() => {
'use strict'
const base='https://endearing-reprieve-production-5dddb4f7.up.railway.app'
const auction=location.pathname==='/amarket.php'
if (window!==top || document.getElementById('tmi-control')) return
const supported=auction || new URLSearchParams(location.search).get('sid')==='ItemMarket'
const visible=()=>supported && !document.hidden && (pda || document.hasFocus())
const selector=auction ? '#auction-house-tabs .items-list>li,#types-tab-1 .items-list>li,#types-tab-2 .items-list>li,.items-list>li[class*="bg-"],[data-auction-id],.auction-row,.items-list>li,[class*="auctionRow"],[class*="auction-item"],[data-auctionid]'
    : '[data-listing-id],[class*="sellerRow"],[class*="listingRow"],.market-row,[class*="seller-row"],[class*="listing-row"],[class*="sellerList"]>li'
const clean=s=>(s||'').replace(/\s+/g,' ').trim()
const text=(el,q)=>clean(el.querySelector(q)?.innerText)
const num=s=>/^[1-9]\d{0,15}$/.test(s) && Number.isSafeInteger(+s) ? +s : null
const money=v=>v==null?'—':'$'+v.toLocaleString('en-US')
const compactMoney=n=>n>=1e9?'$'+(n/1e9).toFixed(2)+'bn':n>=1e6?'$'+(n/1e6).toFixed(2)+'m':money(n)
const onscreen=el=>{
    const b=el.getBoundingClientRect()
    return b.height>0 && b.width>0 && b.bottom>0 && b.top<innerHeight && b.left<innerWidth && b.right>0 && getComputedStyle(el).visibility==='visible'
}

const version='0.13.8'
const pda=typeof PDA_httpPost==='function'
const transport=pda?'PDA':typeof GM_xmlhttpRequest==='function'?'GM':'unsupported'
const store=pda ? (typeof PDA_storage!=='undefined'?PDA_storage:null) :
    typeof GM_getValue==='function' && typeof GM_setValue==='function' && typeof GM_deleteValue==='function' ?
    {get:k=>GM_getValue(k),set:(k,v)=>GM_setValue(k,v),delete:k=>GM_deleteValue(k)} : null
const age=s=>s<0?'elapsed':s<60?Math.floor(s)+'s':s<3600?Math.floor(s/60)+'m':Math.floor(s/3600)+'h '+Math.floor(s%3600/60)+'m'
const clocks=new WeakMap(),nodesById=new WeakMap()
let nextNode=0
function approximate(el,remaining){
    const clock=remaining.match(/^(?:(\d+):)?(\d{1,2}):(\d\d)$/)
    const units=[...remaining.matchAll(/(\d+)\s*(days?|hours?|hrs?|minutes?|mins?|seconds?|secs?|[dhms])\b/gi)]
    const seconds=clock?Number(clock[1]||0)*3600+Number(clock[2])*60+Number(clock[3]):
        units.reduce((n,m)=>n+Number(m[1])*({d:86400,h:3600,m:60,s:1})[m[2][0].toLowerCase()],0)
    if(!seconds || seconds>864000)return
    const end=Math.round(Date.now()/1000)+seconds
    const old=clocks.get(el)
    if(!old || Math.abs(old-end)>80)clocks.set(el,end)
    return clocks.get(el)
}
function bidAmount(el,attr,raw){
    const amount=s=>num(clean(s).replace(/^\$\s*/,'').replaceAll(',',''))
    const dollars=s=>[...s.matchAll(/\$\s*(\d{1,3}(?:,\d{3})+|\d+)(?![\d.,a-z])/gi)].map(m=>amount(m[1])).filter(Boolean)
    const selector=auction?'.c-bid-wrap,.current-bid,[class*="c-bid"],[class*="currentBid"],[class*="bidAmount"],.bid-price,[data-current-bid]':'.price,[class*="price_"],[data-price]'
    const values=new Set()
    const fields=el.querySelectorAll(selector)
    for(const n of fields){
        if(auction && !n.getClientRects().length)continue
        const content=clean(n.innerText)
        for(const value of dollars(content))values.add(value)
        if(!dollars(content).length){
            const v=amount(content.replace(/^current bid\s*:?\s*/i,''))||amount(n.querySelector('.amount,.value,[class*="money"]')?.innerText)
            if(v)values.add(v)
        }
    }
    if(values.size)return values.size===1?[...values][0]:null
    if(auction && fields.length && [...fields].some(n=>!n.hasAttribute('data-current-bid') || clean(n.innerText)))return null
    const data=amount(attr(auction?'current-bid':'price'))
    if(data)return data
    const bids=dollars(raw)
    if(bids.length===1 && !/(minimum|starting|next|min\.?)\s+bid/i.test(raw))return bids[0]
    const labeled=[...raw.matchAll(/\bcurrent bid\s*:?\s*\$?\s*([\d,]+)(?![\d.,a-z])/gi)]
    return auction && labeled.length===1?amount(labeled[0][1]):null
}
// Circulation is metadata. Match the entire qualifier before removing it.
const modelName=s=>clean(s).replace(/(?:\s+|\s*\(\s*)(?:(?:(?:very )?(?:uncommon|common|rare)|in circulation)\s*[:#]?\s*[\d,]+|[\d,]+\s+in circulation)\s*\)?$/i,'').trim()
function extract(el){
    const raw=el.innerText
    const attr=k=>el.getAttribute('data-'+k)||el.querySelector('[data-'+k+']')?.getAttribute('data-'+k)
    const hint=n=>clean((n.getAttribute('title')||n.getAttribute('aria-label')||n.getAttribute('alt')||'').replace(/<[^>]*>/g,' '))
    let conflicting=false
    function identity(attrs,re){
        const values=attrs.flatMap(a=>[el.getAttribute(a),...Array.from(el.querySelectorAll('['+a+']'),n=>n.getAttribute(a))])
        values.push(...Array.from(raw.matchAll(re),m=>m[1]))
        const ids=values.filter(Boolean)
        if(ids.some(v=>!num(v)) || new Set(ids).size>1){conflicting=true;return null}
        return num(ids[0])
    }
    const id=auction && identity(['data-auction-id','data-auctionid'],/\bauction\s*(?:id|number|#)\s*[:#]?\s*(\d+)\b/gi)
    const uid=identity(['data-uid','data-item-uid','data-itemuid','data-equipment-uid'],/\b(?:equipment\s+|item\s+)?uid\s*[:#]?\s*(\d+)\b/gi)
    const name=modelName(attr('item-name') || text(el,'.item-name,[class*="itemName"],[data-item-name],.item-cont-wrap .title,.item-title,.name-wrap .name,.item-cont .name') ||
        el.querySelector('img[src*="/items/"][alt]')?.alt || (!auction && text(document,'[class*="selectedItem"] [class*="itemName"]')))
    if(!name || name.length>100)return
    const price=bidAmount(el,attr,raw)
    const row={source:auction?'auction':'market',name}
    if(id && !conflicting)row.auction=id
    if(uid && !conflicting)row.uid=uid
    if(price)row.price=price
    const item=num(attr('item-id')||attr('itemid')||el.querySelector('img[src*="/items/"]')?.src.match(/\/items\/(\d+)(?:\/|\.)/)?.[1])
    if(item)row.item_id=item
    const icons=Array.from(el.querySelectorAll('[title],[aria-label],[alt],[data-stat],i,svg,[class*="icon"],[class*="damage"],[class*="accuracy"],[class*="armor"],[class*="armour"],[class*="quality"]')).slice(0,80)
    const hints=icons.map(hint)
    for(const k of ['damage','accuracy','armour','quality']){
        const label=k==='armour'?'armou?r':k
        const pattern=new RegExp('\\b'+label+'\\s*:?\\s*(\\d+(?:\\.\\d+)?)','i')
        const exact=new RegExp('(?:^|[-_\\s])'+label+'(?:$|[-_\\s:])','i')
        const values=new Set()
        function take(value){
            const n=Number(clean(value).match(/^(\d+(?:\.\d+)?)\s*%?$/)?.[1])
            if(n>0 && n<=10000)values.add(n)
        }
        take(attr(k)||(k==='armour' && attr('armor'))||'')
        take(text(el,'.'+k+',.'+k+'-wrap,[data-stat="'+k+'"]'))
        for(const h of [raw,...hints])take(h.match(pattern)?.[1])
        for(const icon of icons){
            if(!exact.test([hint(icon),icon.dataset.stat,icon.getAttribute('class')].join(' ')))continue
            take(icon.dataset.value)
            take(icon.innerText)
            if(icon.nextSibling?.nodeType===3)take(icon.nextSibling.textContent)
            if(!icon.nextSibling?.textContent?.trim() || icon.nextSibling.nodeType!==3)take(icon.nextElementSibling?.innerText)
            if(icon.parentElement!==el)take(icon.parentElement?.innerText)
        }
        if(values.size===1)row[k]=[...values][0]
    }
    if(row.armour && (row.damage||row.accuracy)){
        delete row.armour
        delete row.damage
        delete row.accuracy
    }
    const rarity=clean(attr('rarity')).match(/^(yellow|orange|red)$/i)||
        (raw+' '+el.className+' '+hints.join(' ')).match(/(?:\brarity\s*:?\s*|\brarity-)(yellow|orange|red)\b/i)
    if(rarity)row.rarity=rarity[1].toLowerCase()
    const bonuses=[]
    for(const n of el.querySelectorAll('.iconsbonuses [title],[class*="bonus"][title],[data-bonus],[class*="bonus"] [aria-label],.bonus')){
        const h=clean(n.dataset.bonus||hint(n)||n.innerText)
        const m=h.match(/^(?:Bonus[: ]+)?([a-z][a-z -]{1,40}?)\s*[:(+-]*\s*(\d+(?:\.\d+)?)\s*%/i)
        const title=clean(m?.[1]||h)
        const value=Number(m?.[2]||n.dataset.value||clean(n.innerText).match(/^(\d+(?:\.\d+)?)%$/)?.[1])
        if(!/^[a-z][a-z -]{1,40}$/i.test(title) || bonuses.some(b=>b.title===title))continue
        bonuses.push({title,value:value>0 && value<=10000?value:null})
    }
    if(bonuses.length && bonuses.length<=3){
        row.bonuses=bonuses
        if(num(attr('bonus-count'))===bonuses.length)row.complete=true
    }
    const sellerLink=el.querySelector('.seller a,.seller-wrap a,[class*="seller"] a,a[class*="seller"],[data-seller] a')
    const seller=clean(sellerLink?.innerText||attr('seller')||text(el,'.seller,.seller-wrap,[class*="sellerName"]'))
        .replace(/^seller\s*:\s*/i,'').replace(/\s*\[\d+\]\s*$/,'')
    if(auction && /^[\w-]{1,30}$/.test(seller))row.seller=seller
    const stamp=attr('ends')||attr('end-time')||attr('auction-end')||el.querySelector('time[datetime]')?.dateTime
    const end=num(stamp)||(/(Z|[+-]\d\d:\d\d)$/.test(stamp)?Date.parse(stamp)/1000:null)
    if(auction && end && end>1e9 && end<1e14)row.ends=Math.floor(end>1e12?end/1000:end)
    const bidder=el.querySelector('.top-bidder a,.bidder a,[data-top-bidder] a')
    const me=document.querySelector('#sidebar a[href*="profiles.php"][data-own-profile],a[aria-label="My profile"][href*="profiles.php"]')
    const xid=a=>a && num(new URL(a.href,location.href).searchParams.get('XID'))
    const sellerId=xid(sellerLink)||num(attr('seller-id'))
    if(auction && sellerId)row.seller_id=sellerId
    const remaining=text(el,'.time-left,.time-wrap,[data-remaining],[class*="timeLeft"],.time-left-wrap')
    const estimate=auction && !row.ends && approximate(el,remaining)
    if(estimate)row.approx=estimate
    const leading=Boolean(auction && bidder && bidder.getClientRects().length && xid(me) && xid(me)===xid(bidder))
    if(!nodesById.has(el))nodesById.set(el,++nextNode)
    // Never share a watch ticket across indistinguishable DOM rows.
    const key=auction?JSON.stringify([nodesById.get(el),{...row,price:undefined}]):JSON.stringify(row)
    return {row,leading,key,seller,bidder:clean(bidder?.innerText||attr('top-bidder')||text(el,'.top-bidder,.bidder-wrap')),
        remaining}
}
// PDA only. Keep evidence inside one auction boundary, never pair adjacent listings by order.
const mobileClocks=new WeakMap(),mobileState=new WeakMap(),mobileNotes=new WeakMap()
function mobileAuction(el){
    const row={source:'auction'}
    const evidence={},issues=[]
    for(const key of ['name','item_id','seller','bidder','damage','accuracy','armour','quality','price','approx','bonuses'])
        evidence[key]={status:'skipped'}
    const state={row,evidence,issues}
    mobileState.set(el,state)
    const status=(seen,parsed)=>parsed>1?'equivalent duplicates':parsed?'parsed':seen?'parse failed':'absent'
    function collect(field,fn){
        state.stage=field
        try{fn()}catch{
            evidence[field]={status:'parse failed'}
            issues.push('extraction exception at '+field)
        }
    }
    const visibleNode=n=>n.getClientRects().length && getComputedStyle(n).visibility==='visible'
    const fields=q=>Array.from(el.querySelectorAll(q)).filter(visibleNode)
    const attr=k=>el.getAttribute('data-'+k)||el.querySelector('[data-'+k+']')?.getAttribute('data-'+k)
    const read=n=>clean(n?.innerText||n?.textContent)
    const model=n=>modelName(n.getAttribute('data-item-name')||read(n))
    collect('name',()=>{
        // A title may include both the actual model and its circulation count.
        const leaves=fields('.item-name,[data-item-name],span[class*="item" i][class*="name" i],.item-cont .name,.name-wrap .name')
        const candidates=leaves.filter(n=>!leaves.some(other=>n!==other && n.contains(other)))
        const nodes=candidates.length?candidates:fields('.item-cont-wrap .title,.item-title,span.title:not([class*="bonus"])')
        const parsed=nodes.map(model).filter(s=>s && s.length<=100 && !/^(?:[\d, ]+|bonus(?:es)?|stats?)$/i.test(s))
        const names=new Set(parsed)
        if(names.size===1)row.name=[...names][0]
        evidence.name={source:candidates.length?'model leaf':'title',status:names.size>1?'conflict':status(nodes.length,parsed.length)}
        if(names.size>1 || el.querySelectorAll('.auction-row').length>1)issues.push('conflicting models or rows')
    })
    collect('item_id',()=>{
        const items=new Set(Array.from(el.querySelectorAll('img[src*="/items/"]'),n=>num(n.src.match(/\/items\/(\d+)(?:\/|\.)/)?.[1])).filter(Boolean))
        for(const n of [el,...el.querySelectorAll('[data-item-id],[data-itemid]')]){
            const id=num(n.getAttribute('data-item-id')||n.getAttribute('data-itemid'))
            if(id)items.add(id)
        }
        if(items.size===1)row.item_id=[...items][0]
        evidence.item_id={source:'catalogue attribute or image',status:items.size>1?'conflict':status(el.querySelector('img[src*="/items/"],[data-item-id],[data-itemid]'),items.size)}
        if(items.size>1)issues.push('conflicting catalogue IDs')
    })
    collect('identifiers',()=>{
        for(const group of [['data-auction-id','data-auctionid'],['data-uid','data-item-uid','data-itemuid','data-equipment-uid']]){
            const ids=new Set(group.flatMap(k=>[el,...el.querySelectorAll('['+k+']')].map(n=>n.getAttribute(k))).filter(Boolean))
            if(ids.size>1)issues.push('conflicting identifiers')
        }
    })
    // Optional legacy hints (including UID) must not gate mobile extraction.
    let base
    try{base=extract(el)}catch{state.hintError=true}
    if(evidence.name.status!=='conflict' && !row.name && !row.item_id && base?.row.name && !/^(?:[\d, ]+|bonus(?:es)?|stats?)$/i.test(base.row.name)){
        row.name=base.row.name
        evidence.name={source:'legacy hint',status:'parsed'}
    }
    for(const key of ['auction','uid','ends','rarity','bonuses','complete'])
        if(base?.row[key]!=null)row[key]=base.row[key]
    // PDA uses the bonus class for headings and stat icons too.
    if(row.bonuses){
        const actual=row.bonuses.filter(b=>!/^(bonus(es)?|damage|accuracy|armou?r|quality|stats?)$/i.test(b.title))
        if(actual.length!==row.bonuses.length)delete row.complete
        if(actual.length)row.bonuses=actual
        else delete row.bonuses
    }
    evidence.bonuses={source:'bonus hints',status:row.bonuses?'parsed':!base?'skipped':
        el.querySelector('[data-bonus],.bonus[title]')?'parse failed':'absent'}
    // The PDA seller-wrap contains TWO player roles. Never inherit desktop's first link.
    let bidder='',leading=false
    const xid=n=>{
        try{return n?.href && num(new URL(n.href,location.href).searchParams.get('XID'))}
        catch{return null}
    }
    collect('players',()=>{
        const people={seller:[],bidder:[]}
        const add=(role,source,name,id)=>{
            name=clean(name).replace(/\s*\[\d+\]$/,'')
            people[role].push({source,name:/^[\w-]{1,30}$/.test(name)?name:'',id})
        }
        for(const link of fields('a')){
            const label=clean(link.previousSibling?.textContent)
            const wrap=link.closest('.seller-wrap')
            const name=read(link),id=xid(link)
            if(link.closest('.top-bidder,.bidder,.bidder-wrap,[data-top-bidder],[class*="bidder" i]') ||
                /^(?:top|highest) bidder\s*:?$/i.test(label))
                add('bidder','bidder label',name,id)
            else if(link.closest('.seller,.sellerName,.seller-name,[data-seller]') ||
                /^(?:seller|listed by)\s*:?$/i.test(label))
                add('seller','seller label',name,id)
            else if(link.matches('.seller-wrap > .name > a'))
                add('seller','seller-wrap > .name > a',name,id)
            else if(wrap && link.matches('.seller-wrap > div:not(.name) [class*="name" i] > a') &&
                wrap.querySelector('.seller-wrap > .name > a'))
                add('bidder','nested player name',name,id)
        }
        for(const node of [el,...fields('[data-seller],[data-seller-id]')]){
            if(node.dataset.seller||node.dataset.sellerId)
                add('seller','data-seller',node.dataset.seller,num(node.dataset.sellerId))
        }
        for(const role of ['seller','bidder']){
            const entries=people[role]
            const names=new Map(entries.filter(p=>p.name).map(p=>[p.name.toLowerCase(),p.name]))
            const ids=new Set(entries.map(p=>p.id).filter(Boolean))
            const conflict=names.size>1 || ids.size>1
            evidence[role]={sources:entries.slice(0,6).map(p=>p.source),names:names.size,ids:ids.size,
                status:conflict?'conflict':status(entries.length,entries.filter(p=>p.name||p.id).length)}
            if(conflict){
                if(role==='seller')issues.push('conflicting sellers')
                continue
            }
            const name=[...names.values()][0],id=[...ids][0]
            if(role==='seller'){
                if(name)row.seller=name
                if(id)row.seller_id=id
            }else{
                bidder=name||''
                const me=document.querySelector('#sidebar a[href*="profiles.php"][data-own-profile],a[aria-label="My profile"][href*="profiles.php"]')
                leading=!!id && xid(me)===id
            }
        }
    })
    let icons=[]
    collect('icons',()=>{
        icons=fields('[aria-label],[title],[data-stat],i,svg,[class*="damage" i],[class*="accuracy" i]').slice(0,80)
    })
    for(const stat of ['damage','accuracy','armour','quality'])collect(stat,()=>{
        const values=new Set()
        let hits=0,seen=false
        const take=s=>{
            const token=clean(s).match(/^(\d+(?:\.\d+)?)\s*%?$/)
            if(!token || +token[1]<=0 || +token[1]>10000)return false
            hits++
            values.add(+token[1])
            return true
        }
        seen=!!attr(stat)
        take(attr(stat)||(stat==='armour'?attr('armor'):''))
        for(const icon of icons){
            const label=clean(icon.getAttribute('data-stat')||icon.getAttribute('aria-label')||icon.getAttribute('title'))
                .toLowerCase().replace(/^armor$/,'armour')
            const cls=(icon.getAttribute('class')||'').toLowerCase().replace('armor','armour')
            if(label!==stat && !cls.includes(stat))continue
            seen=true
            if(take(icon.getAttribute('data-value'))||take(read(icon)))continue
            for(let node=icon,depth=0;depth<3 && node && node!==el;depth++,node=node.parentElement){
                const value=read(node)
                if(value && !/^(damage|accuracy|armou?r|quality):?$/i.test(value))break
                const next=node.nextSibling?.nodeType===3 && read(node.nextSibling)?node.nextSibling:node.nextElementSibling
                if(next && (next.nodeType===3 || (visibleNode(next) && !next.querySelector('i,svg,[data-stat]'))) && take(read(next)))break
                if(node.parentElement!==el && node.parentElement.querySelectorAll('i,svg,[data-stat]').length<=1 && take(read(node.parentElement)))break
            }
        }
        const value=[...values][0]??base?.row[stat]
        evidence[stat]={source:seen?'icon or attribute':value?'legacy hint':undefined,
            status:values.size>1?'conflict':status(seen,hits||Number(!!value))}
        if(values.size>1)issues.push('conflicting '+stat)
        else if(value)row[stat]=value
    })
    collect('price',()=>{
        // A responsive column can have no layout box in the webview. Restrict
        // non-rendered evidence to the current-bid slot of this on-screen row.
        const selector='.c-bid-wrap,.current-bid,.bid-price,[data-current-bid],[class*="currentBid"],[class*="bidAmount"]'
        const visible=fields(selector)
        const slots=visible.length?visible:Array.from(el.querySelectorAll('.c-bid-wrap'))
        const responsive=!visible.length && slots.length>0
        const prices=new Set()
        let seen=0,invalid=false
        for(const slot of slots){
            if(slot.closest('button,template,.bid-wrap') || slot.querySelector('input,button,form'))continue
            const text=responsive?slot.textContent:slot.innerText
            const content=clean(text||(!responsive && slot.getAttribute('data-current-bid'))).replace(/[\u200b-\u200f\u2060\ufeff]/g,'')
            if(!content)continue
            // Accept only complete amounts, optionally labelled and repeated by responsive markup.
            const bare=content.replace(/^current bid\s*:?\s*/i,'')
            const amounts=bare.split(/(?=\$)/)
            for(const token of amounts){
                if(!token)continue
                const amount=token.trim().replace(/^\$\s*/,'')
                const price=/^(?:\d{1,3}(?:,\d{3})+|\d+)$/.test(amount) && num(amount.replace(/,/g,''))
                if(price){prices.add(price);seen++}
                else invalid=true
            }
        }
        const conflict=prices.size>1
        const price=slots.length?(!invalid && !conflict && [...prices][0]):bidAmount(el,attr,el.innerText||'')
        evidence.price={source:responsive?'responsive current bid':visible.length?'visible current bid':'bid fallback',
            status:conflict?'conflict':status(slots.length,price?seen||1:0)}
        if(price)row.price=price
    })
    let duration
    collect('approx',()=>{
        const timers=fields('.time-wrap .time')
        const blocks=timers.length?timers:fields('.time-left,.time-wrap,[data-remaining],[class*="timeLeft"],.time-left-wrap')
        const values=[]
        for(const block of blocks){
            const whole=mobileDuration(read(block)||block.dataset.remaining||'')
            const children=Array.from(block.children).filter(visibleNode).map(n=>mobileDuration(read(n))).filter(v=>v!=null)
            // Responsive copies have identical complete clocks. Unit fragments need the parent.
            if(children.length>1 && (whole==null || children.every(v=>v===whole)))values.push(...children)
            else if(whole!=null)values.push(whole)
        }
        if(!blocks.length){
            const bids=fields('div[class*="bid" i],a[class*="bid" i]')
            const fallback=mobileDuration(bids.filter(n=>!bids.some(other=>other!==n && other.contains(n))).map(read).join(' '))
            if(fallback!=null)values.push(fallback)
        }
        const conflict=new Set(values).size>1
        evidence.approx={source:timers.length?'.time-wrap .time':blocks.length?'timer':'bid area',
            status:conflict?'conflict':status(blocks.length,values.length)}
        if(conflict)issues.push('conflicting countdowns')
        else duration=values[0]
        if(duration>0 && duration<=864000 && !row.ends){
            const end=Math.round(Date.now()/1000)+duration
            const old=mobileClocks.get(el)
            if(!old || Math.abs(old-end)>80)mobileClocks.set(el,end)
            row.approx=mobileClocks.get(el)
        }
    })
    // Validation starts only after every independent reader has run.
    if(row.armour && (row.damage||row.accuracy))issues.push('mixed equipment stats')
    if(duration===0 || (row.ends && row.ends<=Date.now()/1000))issues.unshift('auction ended')
    if(!row.name && row.item_id)row.name='#'+row.item_id
    if(!row.name)issues.push('missing model and catalogue ID')
    if(issues.length){
        state.reason=issues[0]
        return null
    }
    if(!nodesById.has(el))nodesById.set(el,++nextNode)
    const key=JSON.stringify([nodesById.get(el),{...row,price:undefined}])
    return {row,key,seller:row.seller||'',bidder,leading,evidence,issues,
        remaining:duration==null?'':age(duration)}
}
function mobileDuration(s){
    const clocks=[...s.matchAll(/\b(?:(\d+):)?(\d{1,2}):(\d\d)\b/g)]
    if(clocks.length){
        const totals=new Set(clocks.map(m=>Number(m[1]||0)*3600+Number(m[2])*60+Number(m[3])))
        return totals.size===1?[...totals][0]:null
    }
    const parts={}
    for(const m of s.matchAll(/(\d+)\s*(days?|hours?|hrs?|minutes?|mins?|seconds?|secs?|[dhms])(?=\b|\d)/gi)){
        const unit=m[2][0].toLowerCase()
        if(unit in parts && parts[unit]!==+m[1])return null
        parts[unit]=+m[1]
    }
    if(Object.keys(parts).length)return (parts.d||0)*86400+(parts.h||0)*3600+(parts.m||0)*60+(parts.s||0)
    return null
}
function get(el){
    if(!pda || !auction){try{return extract(el)}catch{return null}}
    try{return mobileAuction(el)}catch(e){
        const state=mobileState.get(el)
        if(state)state.reason='extraction exception at '+state.stage+(e instanceof TypeError?' (TypeError)':'')
        return null
    }
}
function mobileFeedback(el,v){
    const state=mobileState.get(el)
    const previous=mobileNotes.get(el)
    if(v){
        previous?.note?.remove()
        mobileNotes.delete(el)
        return
    }
    const reason=state?.reason||'extraction failed'
    if(previous?.reason===reason && (!previous.note||previous.note.isConnected) && Date.now()-previous.at<15000)return
    traceRow(el,state,null,null,null,reason)
    previous?.note?.remove()
    let note
    if(reason!=='auction ended'){
        note=document.createElement('small')
        note.className='tmi-pda-note'
        note.textContent='MI · '+reason
        el.append(note)
    }
    mobileNotes.set(el,{note,reason,at:Date.now()})
}
// Only structural tokens, recognised numeric fields and the model. Never links or free-form row text.
function mobileDetail(el,r){
    const nodes=[el,...Array.from(el.querySelectorAll('*')).slice(0,48)]
    const allowed=/^(?:item|cont|wrap|name|title|seller|bonus|bonuses|damage|accuracy|armou?r|quality|bid|current|time|left|icon|stat|value|amount|price|auction|row|c)$/i
    return nodes.map((n,i)=>{
        const classes=Array.from(n.classList).filter(s=>s.length<=40 && s.split(/[-_]/).every(part=>allowed.test(part))).slice(0,4)
        const label=clean(n.innerText)
        const text=label===r.name?safeWord(label):
            /^\$[\d,]{1,16}$|^(?:\d{1,3}[dhms]\s*){1,4}$|^\d{1,3}\.\d{1,3}%?$/i.test(label)?label:null
        return {i,parent:nodes.indexOf(n.parentElement),next:nodes.indexOf(n.nextElementSibling),classes,text}
    }).filter(n=>n.classes.length||n.text)
}
async function request(op,body,secret=token){
    const original=session
    try{return await transmit(op,body,secret)}
    catch(e){
        if(!['status','assess'].includes(op) || e.message!=='Backend unavailable')throw e
        await new Promise(resolve=>setTimeout(resolve,900))
        if(original!==session || !visible())throw Error('Cancelled')
        return transmit(op,body,secret)
    }
}
function transmit(op,body,secret){
    return new Promise((resolve,reject)=>{
        const url=base+'/overlay/v1/'+op
        const headers={Authorization:'Overlay '+secret,'Content-Type':'application/json'}
        const data=JSON.stringify(body)
        let settled=false,handle
        const fail=(message='Backend unavailable')=>{
            if(settled)return
            settled=true
            clearTimeout(clock)
            reject(Error(message))
        }
        const clock=setTimeout(()=>fail(),10000)
        if(op==='assess')cancel=()=>{fail('Cancelled');handle?.abort?.()}
        const done=r=>{
            if(settled)return
            if(op==='assess')requestCode=+r.status||0
            let response
            try{response=JSON.parse(r.responseText)}catch{}
            if(+r.status===401){
                const why=response?.error
                return fail(({expired:'Authentication expired',revoked:'Authentication revoked','device limit':'Device limit - revoke an old device'})[why]||'Invalid credentials or expired code')
            }
            if(+r.status===429)return fail('Busy - retry in one minute')
            if(+r.status===400)return fail('Invalid selection - refresh')
            if(+r.status===403)return fail('Request blocked - check transport')
            if(+r.status!==200)return fail()
            if(!response || typeof response!=='object')return fail('Invalid backend response')
            settled=true
            clearTimeout(clock)
            resolve(response)
        }
        try{
            if(pda)PDA_httpPost(url,headers,data).then(done).catch(()=>fail())
            else if(transport==='GM')handle=GM_xmlhttpRequest({method:'POST',url,anonymous:true,redirect:'error',
                headers,data,timeout:9000,onload:done,onerror:()=>fail(),ontimeout:()=>fail()})
            else fail('Unsupported browser requests')
        }catch{fail()}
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
host.style.cssText='display:block;clear:both;max-width:100%;margin:4px auto'
function place(){
    const anchor=document.querySelector('#auction-house-tabs,#item-market-root,[class*="itemMarketRoot"],.content-wrapper h4,main')
    if(anchor && anchor.previousElementSibling!==host)anchor.before(host)
    else if(!anchor && !host.isConnected)document.body.prepend(host)
}
document.body.prepend(host)
place()
const bar=shell(host)
let token='',enabled=false,busy=false,timer,session=0,cancel,expires=0,last=0,retry=0
const records=new Map(),cache=new Map(),rechecks=new Map()
const errors={authentication:0,network:0,render:0}
let failures=0
let counts={},info=''
const remember=(k,v)=>Promise.resolve().then(()=>store?.set(k,v)).catch(()=>{notice.textContent='Storage unavailable'})
button(bar,'MI',()=>{progress.hidden=!progress.hidden;drawer.hidden=true;remember('compact',progress.hidden)})
const state=add(bar,'b','Not connected')
const progress=add(bar,'span')
button(bar,'Settings',()=>{drawer.hidden=!drawer.hidden})
const drawer=add(bar,'div')
drawer.hidden=true
const notice=add(drawer,'p')
const storage=pda?(store?'PDA native':'tab only'):(store?'Manager':'tab only')
add(drawer,'p','MI '+version+' · '+transport+' · '+storage+' · manually loaded rows only')
const automatic=field(drawer,'Auto')
automatic.type='checkbox'
automatic.checked=true
automatic.onchange=()=>{remember('auto',automatic.checked);schedule()}
function clear(){
    for(const v of records.values())v.host.remove()
    records.clear()
    list.replaceChildren()
    progress.textContent=''
}
function pause(){
    session++
    failures=0
    cancel?.()
    clearTimeout(timer)
    timer=null
    clear()
    cache.clear()
    rechecks.clear()
}
function stop(message){
    pause()
    enabled=false
    token=''
    info=''
    state.textContent=message
}
function report(error){
    const message=error.message
    if(message==='Cancelled')return
    if(/^(Authentication|Invalid credentials)/.test(message)){
        errors.authentication++
        stop(message)
    }else{
        errors.network++
        state.textContent=message
        retry=Date.now()+(message.startsWith('Busy')?60000:15000)
    }
    notice.textContent=message
}
async function connect(pair=false){
    if(busy)return
    if(transport==='unsupported'){state.textContent='Unsupported browser requests';return}
    let secret=token
    if(pair){
        secret=prompt('One-time /marketoverlay connect code. Never enter Torn or Coach keys.')?.trim()
        if(!secret)return
        if(!/^[\w-]{43}$/.test(secret)){notice.textContent='Invalid code format';return}
    }
    if(!secret){state.textContent='Not connected';notice.textContent='Use Pair with /marketoverlay connect';return}
    pause()
    enabled=false
    busy=true
    state.textContent='Connecting'
    try{
        const r=await request(pair?'pair':'status',{},secret)
        if(r.api!==1 || !(r.script===version || Array.isArray(r.compatible) && r.compatible.includes(version)))
            throw Error('Update MI script')
        if(!/^[a-f0-9]{12}$/.test(r.device) || !/^\d{1,4}$/.test(r.account) || !(r.expires>Date.now()/1000) ||
            pair && !/^[\w-]{43}$/.test(r.token))throw Error('Invalid backend response')
        token=pair?r.token:secret
        expires=r.expires*1000
        info='Discord ending '+r.account+' · device '+r.device+' · API v1 · MI '+version+' · renews on use'
        notice.textContent=(pair?'Paired. ':'Verified. ')+info
        if(pair && store)try{await store.set('mi-device',token)}catch{notice.textContent+=' · storage failed, tab only'}
        enabled=true
        retry=0
        state.textContent='Connected'
        if(pair)drawer.hidden=false
    }catch(e){report(e)}
    finally{busy=false;schedule()}
}
button(drawer,'Pair',()=>connect(true))
button(drawer,'Test connection',()=>connect())
button(drawer,'Refresh',()=>{
    if(busy)return
    if(pda && auction && enabled){rechecks.clear();failures=0}
    else pause()
    retry=0
    scan(true)
})
button(drawer,'Logout',async()=>{
    if(busy)return
    const key=token
    recent.length=0
    stop('Not connected')
    busy=true
    try{
        await store?.delete('mi-device')
        if(key)await request('logout',{},key)
        notice.textContent='Signed out'
    }catch{notice.textContent='Check /marketoverlay devices and revoke in Discord'}
    finally{busy=false}
})
const help=add(drawer,'details')
add(help,'summary','Help and example')
add(help,'p','Discord /marketoverlay connect → Pair. Use only on trusted devices with trusted scripts. Revoke under /marketoverlay devices → revoke. Open details yourself to reveal stats. Research matches cannot be watched.')
add(help,'p','EXAMPLE ONLY · Review · Warlord 15% · Fair $86.75m · High · Active · 4m old · 24m left. Bids can rise. No automatic trades.')
const diag=add(drawer,'details')
add(diag,'summary','Diagnostics')
const preview=add(diag,'textarea')
preview.readOnly=true
preview.style.cssText='width:100%;height:12em;color:#111;background:white'
function diagnose(sample=false){
    const el=document.querySelector(selector)||document.querySelector('.items-list li,main li,.content-wrapper li')
    const shape=n=>[...['div','li','span','a','img','ul','button','time'].filter(t=>n.localName===t),
        ...['data-uid','data-auction-id','data-item-uid','title','aria-label','data-price'].filter(a=>n.hasAttribute(a)),
        ...['title','name','bid','bonus','time','seller','price','stat','item','row','damage','accuracy'].filter(s=>String(n.className).toLowerCase().includes(s))]
    preview.value=JSON.stringify({version,transport,storage,page:supported?(auction?'auction':'market'):'unsupported',
        status:state.textContent,auto:automatic.checked,...counts,...errors,
        shape:sample && el?[el,...Array.from(el.querySelectorAll('*')).slice(0,45)].map(shape):undefined},null,1)
}
diag.ontoggle=()=>{if(diag.open)diagnose()}
button(diag,'Preview row structure',()=>diagnose(true))
button(diag,'Copy diagnostics',async()=>{
    try{await navigator.clipboard.writeText(preview.value)}catch{preview.select()}
})
// Local, short-lived auction evidence. Never retain request bodies, credentials or page text.
const recent=[]
let lastAssessment=null,lastDetection=null,requestCode=0
const safeWord=s=>typeof s==='string' && /^[a-z0-9][a-z0-9 .'()+&/-]{0,49}$/i.test(s) &&
    !/[a-z0-9]{14}|\d{8}|token|cookie|password|authorization|api key/i.test(s)?s:null
function availability(x){
    const standard=!!x?.fair,prediction=!!x?.prediction?.value
    const hasSupported=!!x?.id && x.ceiling>0
    const hasManual=(!x?.id && x?.ceiling>0) || x?.manual_max>0 || x?.prediction?.maximum>0 || x?.manual_range?.[0]>0
    const personal=!!x?.personal_match && x.personal_max>0
    return {standard,prediction,valued:standard||prediction,hasSupported,hasManual,personal,
        maximum:hasSupported||hasManual||personal,resaleEligible:!!x?.resale}
}
function catalogueFields(r,x){
    return {model:safeWord(r.name),catalogue:r.item_id||null,resolution:x?.catalogue_status,
        resolvedModel:safeWord(x?.name),resolvedId:x?.item_id||null,
        candidates:x?.catalogue_candidates?.slice(0,4).map(c=>({model:safeWord(c.name),catalogue:c.item_id})),
        reason:x?.identity_reason}
}
function traceRow(el,v,x,code,duration,why){
    if(!auction)return
    const r=v?.row||{}
    const verified=!!x?.id && ['Verified','Identified'].includes(x.match)
    const {prediction:pred,standard,maximum,resaleEligible,hasManual,hasSupported}=availability(x)
    const identified=r.auction||r.uid||((r.seller||r.seller_id) && (r.armour||r.damage && r.accuracy))
    const result=why || (verified && (pred||standard)?'successful assessment':
        x?.match==='Ambiguous'||x?.label==='Ambiguous'?'ambiguous matches':
        x?.label==='Model unresolved'?'equipment model unresolved':
        !identified && !verified?'identifying attributes missing':
        !verified?'auction identity unresolved':
        x.range?'historical evidence insufficient':'predictive estimate unavailable')
    const shape=[el,...Array.from(el.querySelectorAll('*')).slice(0,32)].map(n=>{
        const tag=['div','li','span','i','img','a','b','time','svg'].includes(n.localName)?n.localName:'other'
        return [tag,...['data-stat','aria-label','title','data-item-id','data-auction-id','data-current-bid']
            .filter(k=>n.hasAttribute(k)),...['item','name','title','bid','stat','time','seller','damage','accuracy','bonus']
            .filter(k=>String(n.className).toLowerCase().includes(k))].join('.')
    })
    const entry={at:new Date().toISOString(),...catalogueFields(r,x),
        seller:!!r.seller,sellerId:!!r.seller_id,auctionId:!!r.auction,uid:!!r.uid,
        damage:r.damage??null,accuracy:r.accuracy??null,armour:r.armour??null,quality:r.quality??null,
        bid:r.price??null,remainingSeconds:(r.ends||r.approx)?Math.round((r.ends||r.approx)-Date.now()/1000):null,
        rarity:r.rarity,bonuses:r.bonuses?.map(b=>[safeWord(b.title),b.value]),http:code,ms:duration,
        result,match:x?.match,origin:x?.origin,verified,standard,predictive:pred,
        supported:hasSupported,manual:hasManual,maximum,resaleEligible,
        watch:!!x?.ticket,researchOnly:!standard&&!pred&&!!(x?.range||x?.research?.examples?.length),shape,
        fields:v?.evidence,issues:v?.issues,
        identity:identified?'identity evidence':'insufficient identity evidence',
        hintError:mobileState.get(el)?.hintError,detail:pda && (!verified || !r.price)?mobileDetail(el,r):undefined}
    if(code!=null)lastAssessment=entry.at
    recent.unshift(entry)
    recent.length=Math.min(recent.length,12)
}
function recentText(){
    return JSON.stringify({version,transport,storage,page:'auction',status:state.textContent,
        auto:automatic.checked,lastAssessment,lastDetection,...errors,recent},null,1)
}
if(auction){
    const panel=add(bar,'div')
    panel.hidden=true
    panel.style.cssText='position:fixed;inset:12% 4% auto;max-height:72vh;overflow:auto;padding:10px;background:#132434;z-index:2147483647'
    add(panel,'p','Preview · recent item fields and match results only. Nothing is shared automatically.')
    const output=add(panel,'textarea')
    output.readOnly=true
    output.style.cssText='width:96%;height:35vh;color:#111;background:white'
    const note=add(panel,'p')
    button(panel,'Copy recent diagnostics',async()=>{
        try{await navigator.clipboard.writeText(output.value);note.textContent='Copied'}
        catch{output.focus();output.select();output.setSelectionRange(0,output.value.length);note.textContent='Use Copy on the selected text.'}
    })
    button(panel,'Close',()=>{panel.hidden=true;output.value=''})
    const show=()=>{output.value=recentText();panel.hidden=false;note.textContent=''}
    button(diag,'Preview recent diagnostics',show)
    if(pda)button(bar,'MI · Recent',show).style.cssText='position:fixed;right:6px;bottom:calc(8px + env(safe-area-inset-bottom));z-index:2147483646;font-size:11px;opacity:.85'
}
const filters=add(drawer,'details')
add(filters,'summary','Filter & sort assessed rows')
function field(parent,name,choices,initial){
    const label=add(parent,'label',name+' ')
    const input=add(label,choices?'select':'input')
    if(choices)for(const option of choices)add(input,'option',option)
    if(initial!=null)input.value=initial
    return input
}
const mode=field(filters,'Show',['All','Resale','Personal','Both','Watched','Leading'])
const bonus=field(filters,'Bonus'),min=field(filters,'Min %'),max=field(filters,'Max $'),category=field(filters,'Category')
const conf=field(filters,'Confidence',['Any','Low','Moderate','High'])
const ending=field(filters,'Ends in min')
const sort=field(filters,'Sort',['Page','Profit','Return','Price / fair','Bonus','Ending'])
const compact=field(filters,'Layout',['Compact','Full'])
const list=add(drawer,'div')
function apply(layout=false){
    list.replaceChildren()
    const result=[]
    for(const [el,v] of records){
        const x=v.data,price=v.row.price
        const values=x.bonuses.filter(b=>b.title.toLowerCase().includes(bonus.value.toLowerCase()) && b.value!=null).map(b=>b.value)
        const best=Math.max(0,...values)
        const rank=s=>['Any','Low','Moderate','High'].indexOf(s)
        const show=({All:true,Both:x.personal && x.resale,Leading:v.leading,Personal:x.personal,Resale:x.resale,Watched:x.watch})[mode.value] &&
            (!(bonus.value||min.value) || values.length && best>=+min.value) && (!max.value || price && price<=+max.value) &&
            (!category.value || x.category.includes(category.value.toLowerCase())) &&
            (!ending.value || x.ends && x.ends>Date.now()/1000 && x.ends-Date.now()/1000<=60*+ending.value) &&
            (conf.value==='Any'||rank(x.confidence)>=rank(conf.value))
        v.host.style.display=show?'block':'none'
        if(layout)v.more.open=compact.value==='Full'
        if(show)result.push({el,x,price,order:({'Profit':-(x.profit??-Infinity),'Return':-(x.roi??-Infinity),
            'Price / fair':price && x.fair?price/x.fair:Infinity,Bonus:-best,Ending:x.ends||Infinity})[sort.value]||0})
    }
    add(list,'p',result.length+' matching panels · native rows unchanged')
    for(const v of result.sort((a,b)=>a.order-b.order))button(list,v.x.name+' '+money(v.price),()=>v.el.scrollIntoView({block:'center'}))
}
filters.oninput=()=>{apply(true);remember('layout',compact.value)}
button(filters,'Reset',()=>{
    for(const i of filters.querySelectorAll('input,select'))i.value=i.options?i.options[0].value:''
    filters.oninput()
})

// Price colour only describes the displayed bid. No valuation or eligibility changes.
function attraction(price,cap,valid,threshold){
    if(!valid || !Number.isSafeInteger(price) || price<=0 || !Number.isSafeInteger(cap) || cap<=0)
        return ['grey','Insufficient evidence']
    if(price>=cap)return ['red','Above maximum']
    if(price*100>=cap*threshold)return ['amber','Approaching maximum']
    return ['green','Good headroom']
}
function resaleLimit(x){
    if(x.ceiling!=null)return [x.id?'Supported resale max':'Manual max',x.ceiling]
    const maxima=[x.manual_max,x.prediction?.maximum].filter(n=>n!=null)
    if(maxima.length)return ['Manual max',Math.min(...maxima)]
    if(x.manual_range?.length)return ['Manual range low',Math.min(...x.manual_range)]
    return ['No resale max',null]
}
function decision(x,price,valid,threshold){
    const [label,amount]=resaleLimit(x)
    const personal=x.personal_match?x.personal_max:null
    const main=personal??amount
    const [tone,assessment]=attraction(price,main,valid,threshold)
    const lines=[]
    if(personal!=null)lines.push(['Personal max',personal])
    if(amount!=null)lines.push([label,amount])
    if(tone!=='grey')return {tone,assessment,lines}
    const estimated=x.fair || x.prediction?.value
    let reason
    if(x.match==='Unavailable' || (!estimated && (x.temporary || x.retry_index)))reason='Assessment temporarily unavailable'
    else if(!estimated && !x.id && ['Attributes','Ambiguous','Identity conflict','Observation match'].includes(x.match))
        reason='Unable to identify auction'
    else if(!main && estimated)reason='Estimated value available · no defensible maximum'
    else if(!main)reason=x.research?.close?'Close sales only':x.range || x.research?.examples?.length?
        'Historical research only':'Insufficient valuation evidence'
    else reason='Current bid unavailable'
    return {tone,assessment:reason,lines}
}
const amber=field(drawer,'Amber from (% of max)',null,80)
amber.type='number'
amber.min='1'
amber.max='99'
const threshold=()=>Number.isInteger(+amber.value) && +amber.value>0 && +amber.value<100?+amber.value:80
amber.onchange=()=>{
    amber.value=threshold()
    remember('amber',threshold())
    for(const v of records.values())v.paint(v.row.price,v.evidence)
}
add(drawer,'p','Colours show bid headroom only. Red starts at the maximum. Bids can rise. Personal limits take priority when set.')

function limits(x,price){
    const exact=n=>'$'+n.toLocaleString('en-US')
    const room=n=>!auction || !price || !x.price_verified?'':n>price?
        ' ('+exact(n-price)+' room)':n===price?' (no room)':' ('+exact(price-n)+' over)'
    const maximum=(label,n)=>n==null?'':label+' '+exact(n)+room(n)
    return [maximum(auction?'Supported resale max':'Resale cap',x.ceiling),
        maximum('Indicative manual max',x.manual_max),
        x.manual_range?'Indicative manual range '+x.manual_range.map(n=>exact(n)+room(n)).join(' – '):'',
        x.binding?'Resale capital limit binds':'',
        maximum('Personal max',x.personal_max)].filter(Boolean).join(' · ')
}
function salesPanel(parent,x){
    const r=x.research
    if(!r?.examples?.length)return
    const details=add(parent,'details')
    const moneyExact=n=>'$'+n.toLocaleString('en-US')
    const count=x.fair?x.count:x.standard_count
    const base=x.range?x.count+' '+x.basis.toLowerCase()+' sales':''
    add(details,'summary',[r.close+' close '+(r.close===1?'sale':'sales'),base,count!=null?count+' estimator matches':''].filter(Boolean).join(' · '))
    add(details,'p','Same rarity, exact bonuses and similar stats · '+r.close+' sales · '+r.units+' distinct known UIDs · '+r.last30+' in 30 days')
    if(!x.fair && r.effective!=null && count!=null){
        add(details,'p','Estimator needs '+r.minimum+' sales and effective sample '+Math.min(3,r.minimum-1)+
            '. After weighting: '+r.effective.toFixed(2)+'. No individual valuation.')
    }
    if(r.span)add(details,'p','Observed span '+r.span.map(moneyExact).join(' – ')+'. Historical sales only, no implied resale price.')
    add(details,'p',r.near+' same rarity within 1 percentage point · '+r.other+' different or unknown rarity. Other bonuses can affect price.')
    if(x.range)add(details,'p','Broader history · '+x.basis+' · '+x.range.map(moneyExact).join(' – ')+' middle 50%. Separate from close sales.')
    if(x.below_peers!=null)add(details,'p','Displayed bid '+x.below_peers+'% below the lowest close sale in 180 days ('+r.recent_units+' known UIDs). Bids can rise. No guarantee of resale.').className='peer-comparison'
    add(details,'p','Selected sales, newest 500 per model and up to 500 per rarity. Differences are sale minus current item. Dates UTC.')
    for(const s of r.examples){
        const line=add(details,'p')
        line.style.borderTop='1px solid #486078'
        const age=s.age<=0?'today':s.age+'d ago'
        add(line,'b',moneyExact(s.price)+' · '+new Date(s.ended*1000).toISOString().slice(0,10)+' · '+age)
        const changes=Object.entries(s.stats).map(([k,v])=>{
            const d=s.delta[k]
            return k+' '+v+(d==null?'':d===0?' (=)':' ('+(d>0?'+':'')+d.toFixed(2)+')')
        })
        const bonuses=s.bonuses.map(b=>b.title+' '+(b.value??'?')+'%').join(' + ')
        add(line,'div',[s.close?'Close · exact bonus':s.group,s.same?'same rarity':'different or unknown rarity',
            s.rarity,bonuses,s.bonuses.length>1?'multiple bonuses':'single bonus'].filter(Boolean).join(' · '))
        add(line,'div',changes.join(' · '))
        add(line,'div','#'+s.id+' · UID '+(s.uid||'unknown')+(s.repeat?' · repeat UID':'')+
            (s.base && s.same?' · model sample':''))
    }
}
function render(el,v,x,until){
    x={name:v.row.name,tone:'grey',category:'',stats:{},reasons:[],bonuses:v.row.bonuses||[],...x}
    const root=document.createElement('div')
    root.className='tmi-panel'
    root.style.cssText='display:block;clear:both;max-width:100%;flex-basis:100%;grid-column:1/-1'
    const card=shell(root)
    card.style.borderColor=colors[x.tone]
    const more=add(card,'details')
    more.open=compact.value==='Full'
    const title=add(more,'summary')
    const pred=x.prediction
    const broad=pred && !x.fair
    const valuation=broad?'Manual estimate '+compactMoney(pred.value):x.fair?'Fair '+compactMoney(x.fair):!auction?'Research only':''
    const evidence=add(more,'p')
    const prices=add(more,'p')
    const returns=add(more,'p')
    const original={...x}
    let highest=Math.max(x.cached||0,x.checkedPrice||0)
    function paint(price,fields=v.evidence){
        const now=Date.now()/1000
        const fresh=Date.now()<until && (!x.ends || now<x.ends) &&
            (!x.stamp || (now>=x.stamp && now-x.stamp<=1800))
        const changed=auction && price!==original.checkedPrice
        if(auction){
            highest=Math.max(highest,price||0)
            x.price_verified=!!(fresh && (original.bid_ready??original.price_verified) && price && price>=highest)
            x.resale=!!(original.resale && x.price_verified && price<x.ceiling)
            x.personal=!!(original.personal && x.price_verified && price<x.personal_max)
            x.profit=changed?null:original.profit
            x.roi=changed?null:original.roi
        }
        const {tone,assessment,lines}=decision(x,price,x.price_verified,threshold())
        const color=colors[auction?tone:x.tone]
        card.style.borderColor=color
        title.replaceChildren()
        const heading=add(title,'b',auction?assessment:x.label)
        heading.style.color=color
        const part=(s,c)=>{if(s)add(title,'span',' · '+s).style.color=c||'inherit'}
        part(valuation)
        if(auction && x.id && ['Verified','Identified'].includes(x.match))
            part(x.bonuses.filter(b=>b.value!=null).map(b=>b.title+' '+b.value+'%').join(' + '))
        if(auction){
            for(const [purpose,cap] of lines){
                const [shade]=attraction(price,cap,x.price_verified,threshold())
                const room=shade==='grey'?'':price===cap?' (no room)':
                    ' ('+compactMoney(Math.abs(cap-price))+(cap>price?' room)':' over)')
                part(purpose+' '+compactMoney(cap)+room,colors[shade])
            }
            if(x.personal_match && x.personal_max==null)part('Personal target · no limit set')
        }else part(limits(x,price))
        part(broad?'Group median error '+pred.error+'%':x.confidence)
        if(v.leading)part('Visibly leading')
        part('Details')
        evidence.textContent=[x.match,x.fair?'Fair '+money(x.fair):'',x.personal_match?'Personal target':'',limits(x,price),
            x.liquidity,x.stamp?age(now-x.stamp)+' old':'',x.ends?age(x.ends-now)+' left':v.remaining,
            x.watch?'Watched':''].filter(Boolean).join(' · ')
        prices.textContent=[auction?'Bid (can rise)':'Ask',money(price),
            auction && !price?'Current bid unavailable or ambiguous':
            auction && !fresh?'Auction observation expired or outside the freshness window':
            auction && price<highest?'Bid below the cached or last observed bid':
            auction && !x.price_verified?'Bid comparison unavailable':'',
            auction && price && fields?.price?.source==='responsive current bid'?'Responsive row amount · confirm on Torn':'',
            x.stamp?'Cached '+money(x.cached):'',
            !changed && x.packs!=null?x.packs+' DP':''].filter(Boolean).join(' · ')
        returns.textContent=changed?'Bid changed · recheck before acting.':
            'Conservative net '+money(x.net)+' · estimated profit '+money(x.profit)+' · return '+(x.roi==null?'—':x.roi.toFixed(1)+'%')
        const comparison=more.querySelector('.peer-comparison')
        if(comparison)comparison.hidden=changed||!x.price_verified
        rationale.hidden=changed
    }
    if(pred){
        add(more,'p','Manual model · '+money(pred.value)+' · historical band '+money(pred.low)+' – '+money(pred.high)+
            '. November '+pred.group+' group: '+pred.samples+' predictions, '+pred.error+
            '% median absolute error. December overall band coverage 73.8%. Individual outcomes vary.')
        add(more,'p',pred.history+' model, rarity and bonus-name sales, including '+pred.recent+
            ' in the recent pool. Fit through '+new Date(pred.cutoff*1000).toISOString().slice(0,10)+'.')
        const missing=!original.price_verified?'Displayed bid missing or below the cached bid. Refresh with a reliable price.':
            pred.recent<3?'Only '+pred.recent+' recent model and bonus sales. Three required.':'Resale terms unavailable.'
        add(more,'p',pred.maximum==null?'No predictive maximum. '+missing:
            'Manual max $'+pred.maximum.toLocaleString('en-US')+' · '+pred.resale+'% resale, '+pred.fee+
            '% fee'+(pred.binding?' · Resale capital limit binds':'')+'. No automated eligibility.')
    }
    salesPanel(more,x)
    const fields=['item_id','uid','damage','accuracy','armour','quality','bonuses','rarity','price']
    if(auction)fields.push('auction','seller','seller_id','ends','approx')
    const seen=fields.filter(k=>v.row[k]!=null)
    add(more,'p',[x.id?'Verified identity':'Exact identity unresolved',x.match,x.origin,x.stage?'Stage '+x.stage:'',
        x.item_id?'Model #'+x.item_id:'',x.level?'Level '+x.level:'',
        x.fair?'Valuation available':x.range?'Indicative only':x.label].filter(Boolean).join(' · '))
    add(more,'p','Extracted: '+seen.map(k=>k+(['seller','seller_id','bonuses'].includes(k)?'':' '+v.row[k])).join(', ')+
        (v.bidder?', top bidder':'')+'. Not seen: '+fields.filter(k=>!seen.includes(k)).join(', '))
    add(more,'p',(x.name||v.row.name)+' · UID '+(x.uid||'?')+' · '+(x.rarity||'')+' · '+x.bonuses.map(b=>b.title+' '+(b.value??'?')+'%').join(', '))
    add(more,'p',[x.category,x.liquidity,x.count==null?'':x.count+(x.range?' research sales':' comparable sales'),x.model,
        ...Object.entries(x.stats).filter(([,n])=>n!=null).map(([k,n])=>k+' '+n)].filter(Boolean).join(' · '))
    if(x.peer_count)add(more,'p',x.peer_count+' exact bonus and rarity peers · lower quartile to median '+x.peer_prices.map(money).join('–'))
    if(x.manual_max!=null || x.manual_range)add(more,'p','Indicative only. Manual review required. No automatic eligibility.')
    if(auction){
        if(x.identity_reason)add(more,'p','Auction identification · '+x.identity_reason)
        if(x.temporary)add(more,'p','Part of this assessment timed out. Refresh to retry.')
        if(x.fair && !resaleLimit(x)[1])add(more,'p',x.restriction ||
            'No positive resale limit supported by the evidence and current budget.')
    }
    const rationale=add(more,'p',x.reasons.join(' · '))
    paint(v.row.price)
    if(auction)add(more,'p',[x.id?'Auction #'+x.id:'',(x.seller||v.seller) && 'Seller '+(x.seller||v.seller),v.bidder && 'Top bidder '+v.bidder,
        v.remaining || (x.ends?new Date(x.ends*1000).toLocaleString():'')].filter(Boolean).join(' · '))
    const link=add(more,'a','Research · /dashboard → Value, History, Compare or Strategy')
    link.href=base+'/login'
    link.target='_blank'
    link.rel='noopener noreferrer'
    const status=add(more,'p')
    if(['Attributes','Observation match','Ambiguous'].includes(x.match) && !x.fair){
        const manual=add(more,'details')
        add(manual,'summary','Value manually from visible stats')
        const rarity=field(manual,'Rarity',['Choose','yellow','orange','red'],v.row.rarity)
        const inputs={}
        for(const k of ['damage','accuracy','armour','quality'])inputs[k]=field(manual,k,null,v.row[k])
        const bonuses=field(manual,'All bonuses (Focus 3%, Warlord 15%)',null,
            x.bonuses.map(b=>b.title+' '+(b.value??'')+'%').join(', '))
        button(manual,'Research only',async()=>{
            if(!enabled || busy || get(el)?.key!==v.key)return
            const row={name:v.row.name,source:v.row.source,rarity:rarity.value,bonuses:[],complete:true,price:v.row.price}
            for(const [k,i] of Object.entries(inputs))if(i.value)row[k]=Number(i.value)
            for(const entry of bonuses.value.split(',')){
                const m=entry.trim().match(/^([a-z][a-z -]{1,40}?)\s+(\d+(?:\.\d+)?)%?$/i)
                if(!m || rarity.value==='Choose'){status.textContent='Choose rarity and enter all bonus names and percentages.';return}
                row.bonuses.push({title:m[1],value:+m[2]})
            }
            busy=true
            try{
                const r=(await request('assess',{rows:[row]})).rows[0]
                status.textContent='Manual research only · '+(r.fair?'Fair '+money(r.fair)+' · '+r.confidence+' · '+r.liquidity+ ' · '+limits(r,row.price):r.range?r.basis+' '+r.range.map(money).join('–')+' · '+limits(r,row.price):r.label)
            }catch(e){report(e);status.textContent=e.message}
            finally{busy=false}
        })
    }
    if(auction && x.id)button(more,'Copy auction ID',async()=>{
        try{await navigator.clipboard.writeText(String(x.id))}
        catch{prompt('Copy auction ID',String(x.id))}
    })
    if(auction && x.ticket){
        const form=add(card,'details')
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
            if(busy || !enabled || Date.now()>=until || get(el)?.key!==v.key || !onscreen(form)){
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
                if(!(await request('watch',data)).saved)throw Error('Watch unconfirmed')
                cache.clear()
                notice.textContent=status.textContent='Watch '+(action==='unwatch'?'removed':'saved')+' on server'
                records.get(el)?.host.remove()
                records.delete(el)
                schedule(true)
                form.remove()
                title.textContent='Watch changed · refresh'
            }catch(err){report(err);status.textContent=err.message+'. Check /auctionwatch before retrying.'}
            finally{busy=false}
        }
        button(form,'Confirm watch…',()=>save(x.watch?'amend':'register'))
        if(x.watch)button(form,'Remove…',()=>save('unwatch'))
    }
    el.after(root)
    const warning=pda && auction?add(card,'b'):null
    records.set(el,{...v,data:x,host:root,more,until,paint,warning})
}

function prune(){
    let changed=false
    for(const [el,v] of records){
        const current=el.isConnected && get(el)
        if(el.nextElementSibling!==v.host || !current || current.key!==v.key ||
                current.leading!==v.leading || (pda && auction && current.bidder!==v.bidder) || Date.now()>=v.until){
            v.host.remove()
            records.delete(el)
            changed=true
        }else if(auction && (current.row.price!==v.row.price ||
                (pda && current.evidence?.price?.source!==v.evidence?.price?.source))){
            if(pda)v.evidence=current.evidence
            v.row=current.row
            v.paint(current.row.price,current.evidence)
            changed=true
        }
    }
    if(changed)apply()
    return changed
}
function schedule(force=false){
    if(!visible() || (!force && !automatic.checked))return
    if(timer && !force)return
    clearTimeout(timer)
    timer=setTimeout(()=>{timer=null;scan(force)},force?300:500)
}
async function scan(manual=false){
    if(!visible() || (!manual && !automatic.checked))return
    if(busy){schedule();return}
    place()
    prune()
    const nodes=Array.from(document.querySelectorAll(selector)).slice(0,250)
    const group=[]
    let total=0
    for(const el of nodes){
        if(!onscreen(el) || nodes.some(other=>other!==el && other.contains(el)))continue
        total++
        const v=get(el)
        if(v)group.push([el,v])
        if(pda && auction)mobileFeedback(el,v)
    }
    if(auction)lastDetection={at:new Date().toISOString(),rows:total,extracted:group.length,
        status:total?'rows detected':'no rows detected'}
    const next={auctionRows:auction?total:0,marketRows:auction?0:total,eligible:group.length,standard:0,predictive:0,predictiveOnly:0,maximum:0,resaleEligible:0,
        identities:group.filter(([,v])=>v.row.uid||v.row.auction).length,cached:0,identified:0,attributeValues:0,research:0,matched:0,valued:0,unsupported:0,ambiguous:0}
    if(!enabled || !group.length){
        counts=next
        progress.textContent=!total?' · no visible rows':!group.length && pda && auction?' · see Recent':!group.length?' · '+total+' rows, missing name or conflicting IDs':' · '+total+' rows, pair to assess'
        return
    }
    if(Date.now()>=expires){await connect();return}
    const pending=new Map()
    for(const [,v] of group){
        if(!(manual && pda && auction) && cache.get(v.key)?.until>Date.now())next.cached++
        else if(!pending.has(v.key))pending.set(v.key,v.row)
    }
    const original=session
    let sent=[],started=0
    busy=true
    try{
        if(pending.size && (manual || failures<2)){
            const delay=Math.max(last+5500,retry)-Date.now()
            if(delay>0 && !manual){
                clearTimeout(timer)
                timer=setTimeout(()=>{timer=null;schedule()},delay)
            }else{
                progress.textContent=' · '+total+' rows · checking'
                last=Date.now()
                const todo=Array.from(pending).slice(0,auction?6:20)
                sent=todo
                started=Date.now()
                requestCode=0
                const data=await request('assess',{rows:todo.map(([,row])=>row)})
                if(original!==session || !visible())return
                if(!Array.isArray(data.rows) || data.rows.length!==todo.length || !Number.isFinite(data.as_of) ||
                    data.rows.some(x=>!x?.label))throw Error('Invalid backend response')
                state.textContent='Connected'
                failures=0
                retry=0
                todo.forEach(([key],i)=>{
                    const x={...data.rows[i],checkedPrice:todo[i][1].price}
                    if(auction){
                        const [node,entry]=group.find(([,v])=>v.key===key)
                        traceRow(node,entry,x,requestCode,Date.now()-started)
                    }
                    // A successful retry must replace the existing research-only card on both platforms.
                    if(auction){
                        const node=group.find(([,v])=>v.key===key)?.[0]
                        if(records.get(node)?.key===key){
                            records.get(node).host.remove()
                            records.delete(node)
                        }
                    }
                    const tries=rechecks.get(key)||0
                    const unresolved=pda && auction && x.match==='Attributes' && x.item_id &&
                        (todo[i][1].seller || todo[i][1].seller_id || todo[i][1].auction || todo[i][1].uid)
                    const again=(x.retry_index || unresolved || x.temporary) && tries<5
                    if(again)rechecks.set(key,tries+1)
                    if(!x.retry_index && !unresolved && !x.temporary)rechecks.delete(key)
                    while(rechecks.size>120)rechecks.delete(rechecks.keys().next().value)
                    const life=Math.min(again?40:90,x.ends?x.ends-data.as_of:90,x.stamp && x.tone!=='grey'?x.stamp+(auction?1800:7200)-data.as_of:90)
                    if(again && automatic.checked)setTimeout(()=>{
                        if(original===session && failures<2 && cache.get(key)?.x===x)schedule()
                    },41000)
                    cache.set(key,{x,until:Date.now()+1000*Math.max(1,life)})
                })
                while(cache.size>120)cache.delete(cache.keys().next().value)
                if(pending.size>todo.length)schedule()
            }
        }
        counts=next
        counts.unsupported=total-group.length
        const reasons={}
        for(const [el,v] of group){
            const hit=cache.get(v.key)
            if(!hit || hit.until<=Date.now() || !el.isConnected || get(el)?.key!==v.key)continue
            const x=hit.x
            if(auction)v.row=get(el).row
            if(x.match==='Verified')counts.matched++
            if(x.match==='Identified')counts.identified++
            if(x.match==='Ambiguous' || x.label==='Ambiguous')counts.ambiguous++
            const flags=availability(x)
            if(flags.standard)counts.standard++
            if(flags.prediction)counts.predictive++
            if(flags.prediction && !flags.standard)counts.predictiveOnly++
            if(flags.maximum)counts.maximum++
            if(flags.resaleEligible)counts.resaleEligible++
            if(flags.valued){
                counts.valued++
                if(!x.id)counts.attributeValues++
            }
            else if(x.range || x.research?.examples?.length)counts.research++
            else{
                counts.unsupported++
                reasons[x.label]=(reasons[x.label]||0)+1
            }
            if(records.get(el)?.data.match==='Unavailable'){
                records.get(el).host.remove()
                records.delete(el)
            }
            if(!records.has(el)){
                try{render(el,v,x,hit.until)}catch{errors.render++}
            }
        }
        counts.reasons=reasons
        counts.fields=group.map(([,v])=>{
            const x=cache.get(v.key)?.x
            return {seen:Object.keys(v.row),bidder:!!v.bidder,time:!!v.remaining,
                valuedBonuses:v.row.bonuses?.filter(b=>b.value!=null).length,result:x?.label,
                match:x?.match,origin:x?.origin,...catalogueFields(v.row,x),...availability(x)}
        })
        const waiting=total-counts.valued-counts.research-counts.unsupported
        progress.textContent=' · '+total+' rows · '+(counts.matched+counts.identified)+' verified · '+counts.valued+' valued · '+counts.standard+' standard · '+counts.predictive+' predictive · '+counts.maximum+' limits · '+counts.research+' research · '+counts.unsupported+' unsupported'+
            (waiting?' · '+waiting+(failures>=2?' need refresh':' pending'):'')+(errors.render?' · render error':'')
        if(pending.size || !list.childNodes.length || manual)apply()
    }catch(e){
        if(original===session){
            if(auction && e.message!=='Cancelled'){
                for(const [el,v] of group)if(sent.some(([key])=>key===v.key)){
                    traceRow(el,v,null,requestCode,Date.now()-started,requestCode===401?'authentication failure':'backend unavailable')
                    const prior=records.get(el)
                    if(pda && prior?.key===v.key && prior.data.id && prior.until>Date.now() && prior.data.ends>Date.now()/1000)
                        prior.warning.textContent='Update failed · earlier assessment'
                }
            }
            report(e)
            progress.textContent=' · backend request failed'
            if(enabled)for(const [el,v] of group){
                if(el.isConnected && !records.has(el) && get(el)?.key===v.key)
                    render(el,v,{label:'Backend request failed',match:'Unavailable'},Date.now()+10000)
            }
            failures+=/^(Busy|Backend unavailable)/.test(e.message)?1:2
            if(enabled && retry && automatic.checked && failures<2)schedule()
        }
    }finally{busy=false;cancel=null}
}
window.addEventListener('scroll',()=>schedule(),true)
window.addEventListener('focus',()=>schedule())
document.addEventListener('visibilitychange',()=>document.hidden?pause():schedule())
window.addEventListener('pagehide',pause)
window.addEventListener('pageshow',()=>schedule())
window.addEventListener('hashchange',()=>{pause();schedule()})
new MutationObserver(changes=>{
    if(auction && enabled && !automatic.checked && visible())prune()
    if(changes.some(c=>![...c.addedNodes,...c.removedNodes].every(n=>n===host||n.classList?.contains('tmi-panel')) ||
        c.type!=='childList'))schedule()
}).observe(document.body,{childList:true,subtree:true,characterData:true,attributes:true,
    attributeFilter:['data-auction-id','data-uid','href','data-price','title','data-ends','data-accuracy','data-damage','data-armour','data-quality','data-bonus-count','data-rarity','data-current-bid','data-item-id']})
setInterval(()=>{if(enabled && visible() && prune() && !records.size){
    progress.textContent=' · changed or expired, refresh'
}},5000)
async function start(){
    if(!supported){state.textContent='Unsupported page';return}
    if(transport==='unsupported'){state.textContent='Unsupported browser requests';return}
    try{
        amber.value=(await store?.get('amber'))??80
        amber.value=threshold()
        automatic.checked=(await store?.get('auto'))!==false
        compact.value=(await store?.get('layout'))==='Full'?'Full':'Compact'
        progress.hidden=!!(await store?.get('compact'))
        token=await store?.get('mi-device')||''
    }catch{notice.textContent='Storage unavailable'}
    if(token)await connect()
    else schedule()
}
start()
})()

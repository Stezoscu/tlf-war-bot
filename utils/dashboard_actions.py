"""Only explicit owner actions. No network, automated trades or bank writes."""
from commands.opportunities import configure
from utils import auction_watch, trading_ledger, opportunity_store, planning
from utils.auction_queries import positive_id, Filters
from utils.opportunity_alerts import preferences

TRADES = ('buy','listing','sell','correct_buy','correct_listing','correct_sale')
WATCH = ('watch','update')
SAVED = ('item','uid','bonus','rarity','days')


def select(key,options):
    return f'<label>{key}<select name="{key}">'+''.join(f'<option>{x}</option>' for x in options)+'</select></label>'


def forms(view,token,field):
    def form(title,content,commit=True):
        confirm = '<label>Confirm recording<input type=checkbox name=confirm value=yes required></label>' if commit else ''
        return (f'<details><summary>{title}</summary><form method=post class=filters>{token}'
                f'<input type=hidden name=view value="{view}">{content}{confirm}<button>{title}</button></form></details>')

    def inputs(names):
        return ''.join(field(k) for k in names.split())

    if view=='Setup':
        flags=['unchanged','yes','no']
        return (form('1 · Identity, limits and defaults',select('action',['account'])+
            '<small>Optional manual player ID. Available is a resale limit. Budget caps each personal purchase. Rates apply to personal goals. Reminders apply to new watches.</small>'+
            inputs('player available budget dp_dollars gbp_per_25')+select('fifteen',flags)+select('five',flags)+
            select('destination',['unchanged','private','off']))+
            form('2 · Add Dexterity targets only',select('action',['preset']))+
            form('3 · Record owned equipment',select('action',['owned'])+inputs('name uid priority')+
                 select('slot',['','head','body','hands','legs','feet','primary','secondary','melee'])+select('equipped',flags))+
            form('4 · Add or update target',select('action',['rule'])+inputs('name uid priority')+
                 select('slot',['','head','body','hands','legs','feet','primary','secondary','melee'])+
                 inputs('required minimum preferred preferred_value armour damage accuracy quality target maximum set_name')+
                 select('independent_head',flags)))
    if view=='Ledger':
        return (form('Record manual transaction',select('action',TRADES)+
                '<small>Position for updates only. Buy needs UID, name, category and purpose (personal or resale). Include source and actual price. Optional ISO date in UTC. Blank fields stay unchanged on correction.</small>'+
                inputs('position uid name category purpose source price costs fees date bonuses evaluation watch'))+
                form('Download latest 500 positions','<input type=hidden name=action value=export>',False))
    if view=='Watches':
        return form('Manage shared-feed auction watch',select('action',WATCH)+inputs('auction maximum committed')+
                    select('bid',['unchanged','yes','no'])+select('five',['unchanged','yes','no'])+
                    select('fifteen',['unchanged','yes','no'])+select('purpose',['unchanged','resale','personal']))
    if view in ('Vanguard','Armour'):
        return (form('Allocate realised profit',select('action',['allocate'])+inputs('percent'))+
                form('Update an existing target',select('action',['target'])+inputs('name target maximum priority')))
    if view=='Preferences':
        return form('Update private preferences',select('action',['alerts'])+
                    select('destination',['off','private'])+inputs('minutes'))
    return ''


async def change(c,owner,f,now):
    def key(name):
        return positive_id(f.get(name,''))
    def number(name):
        raw = f.get(name,'')
        if not raw.isascii() or not raw.isdecimal() or len(raw)>16:
            raise ValueError('Use non-negative whole numbers.')
        return int(raw)

    action = f['action']
    from utils import market_actions
    if action in market_actions.MUTATIONS:
        expected='Watches' if action in ('register','amend','unwatch') else 'Setup'
        if f.get('view')!=expected:
            raise ValueError('Choose the matching section.')
        destination,message=await market_actions.run(c,owner,f,now)
        f['view']=destination['view']
        return message
    views = {**dict.fromkeys(TRADES,'Ledger'), **dict.fromkeys((*WATCH,'pick'),'Watches'),
             'allocate':'Vanguard','target':'Vanguard','alerts':'Preferences','save':'History'}
    if f.get('view')=='Setup' and f.get('confirm')=='yes':
        from utils.onboarding import setup
        await opportunity_store.edit(c,owner,lambda s:setup(s,f))
        return 'Private settings updated. Check the summary and target list.'
    if f.get('view')=='Armour' and action in ('target','allocate'):
        views[action]='Armour'
    if views.get(action)!=f.get('view'):
        raise ValueError('Choose the matching section.')
    if action=='save':
        values = {k:f[k] for k in SAVED if f.get(k)}
        if 'days' in values:
            values['days']=number('days')
        Filters(**values)
        await opportunity_store.edit(c,owner,lambda s:s.update(history_filter=values))
        return 'Saved your historical search.'
    if f.get('confirm')!='yes':
        raise ValueError('Confirm the record first.')
    if action=='pick':
        from utils.auction_search import register
        aid=await register(c,owner,f.get('choice'),number('maximum') if f.get('maximum') else None)
        return f'Watching #{aid}. Review your reminders below.'
    if action in TRADES:
        if action=='buy' and f.get('position'):
            raise ValueError('Leave position blank when purchasing.')
        values = {k:f[k] for k in ('name','source','category','purpose','bonuses') if f.get(k)}
        for k in ('price','costs','fees'):
            if f.get(k):
                values[k]=number(k)
        for k in ('uid','evaluation','watch'):
            if f.get(k):
                values[k]=key(k)
        if f.get('date'):
            values['at']=trading_ledger.timestamp(f['date'],now)
        position = None if action=='buy' else key('position')
        result = await trading_ledger.change(c,owner,action,position,values,now,True)
        return f'Recorded position #{result}. See /ledger history for revisions.'
    if action in WATCH:
        aid = key('auction')
        options = {k:number(k) for k in ('maximum','committed') if f.get(k)}
        for k in ('bid','five','fifteen'):
            if f.get(k) in ('yes','no'):
                options[k]=f[k]=='yes'
        if f.get('purpose') in ('personal','resale'):
            options['purpose']=f['purpose']
        if action=='watch':
            data, stamp = await auction_watch.shared(c,aid)
            options.update(add=True,data=data,stamp=stamp)
        await auction_watch.save(c,owner,aid,now,**options)
        return 'Private watch saved. No bid placed.'
    def edit(s):
        if action=='allocate':
            planning.allocate(s,number('percent'))
        elif action=='target':
            rule = s.get('rules',{}).get(f.get('name','').strip().casefold())
            if not rule:
                raise ValueError('Create the target first with /equipmentprofile.')
            updates = {k:number(k) for k in ('target','maximum','priority') if f.get(k)}
            if not 1<=updates.get('priority',1)<=100 or max(updates.values(),default=0)>10**15:
                raise ValueError('Priority must be 1–100 and amounts at most one quadrillion.')
            opts = {**rule,**updates}
            if opts.get('maximum') and opts.get('target',0)>opts['maximum']:
                raise ValueError('Target exceeds the personal maximum.')
            configure(s,'rule',rule['name'],rule['slot'],opts)
        elif action=='alerts':
            options = dict(s.get('alerts',{}),destination=f.get('destination'))
            if f.get('minutes'):
                options['minutes']=number('minutes')
            s['alerts']=preferences(options)
        else:
            raise ValueError('Unknown action.')
    await opportunity_store.edit(c,owner,edit)
    return 'Settings saved. Opportunity delivery remains off.'

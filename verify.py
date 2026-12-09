import concurrent.futures as cf, json, sys, urllib.request, urllib.error
url=sys.argv[1]
def api(action, session=None, **extra):
    payload=dict(session or {},action=action,**extra)
    req=urllib.request.Request(url+'/api',json.dumps(payload).encode(),{'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(req,timeout=40) as res: return json.load(res)
    except urllib.error.HTTPError as e:
        if e.code==400: return json.load(e)
        raise
for path in ('/','/docent','/demo','/health','/model.json'):
    with urllib.request.urlopen(url+path,timeout=70) as res: assert res.status==200
with urllib.request.urlopen(url+'/model.json',timeout=40) as res: model=json.load(res)
round_count=len(model['rounds'])
vote_stage=round_count+1
final_stage=vote_stage+1
assert round_count==6
host=api('create',variant=0)
with cf.ThreadPoolExecutor(max_workers=16) as pool:
    players=list(pool.map(lambda _:api('join',code=host['code']),range(35)))
    assert len({p['token'] for p in players})==35
    assert 'error' in api('join',code=host['code'])
    assert 'error' in api('next',players[0],stage=0)
    for stage in range(1,round_count+1):
        h=api('next',host,stage=stage-1)
        assert h['stage']==stage and h['done']==0
        assert len(h['comparison'])==35
        rs=list(pool.map(lambda p:api('choose',p,stage=stage,option=0 if stage==1 else 2),players))
        assert all(str(stage) in r['me']['history'] for r in rs)
        assert api('state',host)['done']==35
        view=api('state',players[0])
        assert view['rows'] is None and len(view['comparison'])==35
        assert all(str(stage) not in row['history'] for row in view['comparison'])
        assert len(view['live'])==35 and all(r['result'] for r in view['live'])
        assert not any('token' in row for row in view['comparison'])
        assert 'error' in api('choose',players[0],stage=stage,option=2)
    assert api('next',host,stage=round_count)['stage']==vote_stage
    results=list(pool.map(lambda item:api('vote',item[1],option=int(item[0]>24)),enumerate(players)))
    assert all(r['me']['vote'] is not None for r in results)
    assert api('state',host)['votes']==[25,10,0]
    final=api('next',host,stage=vote_stage)
    assert len(api('state',players[0])['comparison'][0]['history'])==round_count
    assert final['winner']==0 and final['stage']==final_stage and final['n']==35
    for key,points in [('amina',1),('marta',3)]:
        assert all(r['history']['1']['points']==points for r in final['rows'] if r['key']==key)
    assert final['total']==sum(r['score']+r['bonus'] for r in final['rows'])
    assert all(r['bonus']==(2 if r['key'] in ('joan','samira') else 0) for r in final['rows'])
    reset=api('reset',host)
    assert reset['stage']==0 and reset['total']==0 and reset['n']==35 and reset['votes']==[0,0,0]
host=api('create',variant=0)
players=[api('join',code=host['code']) for _ in range(8)]
joan=next(p for p in players if api('state',p)['me']['profile']['key']=='joan')
api('next',host,stage=0)
assert api('choose',joan,stage=1,option=1)['me']['cash']==1
api('next',host,stage=1)
assert api('choose',joan,stage=2,option=1)['me']['cash']==0
api('next',host,stage=2)
assert 'error' in api('choose',joan,stage=3,option=0)
assert 'error' in api('choose',joan,stage=3,option=1)
housing=api('choose',joan,stage=3,option=3)
assert housing['me']['cash']==1 and housing['me']['history']['3']['points']==-1
api('next',host,stage=3)
row=next(r for r in api('state',joan)['comparison'] if r['key']=='joan')
assert row['cash']==1 and row['history']['3']['option']==3
assert api('choose',joan,stage=4,option=0)['me']['cash']==0
print('OK · tercera ronda: sortida amb zero fitxes, costos respectats i efecte a la ronda 4')
print('OK · 35 clients concurrents, límit 35, control docent, 210 decisions, duplicats rebutjats, vot 25/10/0, resultat, bonificacions i reinici')

demo=api('demo',variant=0)
view=api('state',demo)
assert view['demo'] and view['stage']==1 and len(view['comparison'])==8
assert view['me']['profile']['key']=='amina'
assert 'error' in api('demo-next',demo,stage=1) and not view['live']
chosen=api('choose',demo,stage=1,option=0)
assert len(chosen['live'])==8 and all(r['result'] for r in chosen['live'])
for stage,option in enumerate((0,2,0,2,2,2),1):
    if stage>1: assert 'error' not in api('choose',demo,stage=stage,option=option)
    view=api('demo-next',demo,stage=stage)
    assert view['stage']==stage+1 and all(str(stage) in r['history'] for r in view['comparison'])
    if stage in (1,3):
        got=[r for r in view['comparison'] if r['history'][str(stage)].get('competition')=='Adjudicada']
        assert len(got)==1
a=next(r for r in view['comparison'] if r['key']=='amina')
assert a['history']['1']['status']=='outside' and 'Racisme' in a['history']['1']['factor']
assert a['history']['3']['status']=='outside' and a['history']['3']['selected']
marc=next(r for r in view['comparison'] if r['key']=='marc')
if marc['history']['3']['option']==0:
    assert marc['history']['3']['status']=='outside' and 'color de pell' in marc['history']['3']['factor']
assert 'error' not in api('vote',demo,option=0)
assert api('demo-next',demo,stage=vote_stage)['stage']==final_stage
host=api('create',variant=0)
player=api('join',code=host['code'])
api('next',host,stage=0)
api('choose',player,stage=1,option=1)
api('next',host,stage=1)
view=api('state',player)
assert view['n']==1 and len(view['comparison'])==8 and view['simulated_count']==7
print('OK · demo amb vuit personatges, rivals visibles després de triar i vot final')

alt=api('demo',variant=63)
view=api('state',alt)
assert view['variant']==63
for stage,option in enumerate((0,2,0,2,2,2),1):
    assert 'error' not in api('choose',alt,stage=stage,option=option)
    view=api('demo-next',alt,stage=stage)
    assert view['stage']==stage+1
assert view['me']['history']['2']['points']==1
assert view['me']['history']['6']['points']==3
assert 'error' not in api('vote',alt,option=1)
assert api('demo-next',alt,stage=vote_stage)['stage']==final_stage
one=api('create')
two=api('create')
assert api('state',one)['variant']!=api('state',two)['variant']
print('OK · escenaris alternatius a les sis rondes amb puntuació pròpia')
host=api('create',variant=0)
players=[api('join',code=host['code']) for _ in range(8)]
api('next',host,stage=0)
p=players[0]
assert not api('state',p)['live']
first=api('choose',p,stage=1,option=1)
assert len(first['live'])==8 and sum(r['result'] is not None for r in first['live'])==1
assert not api('state',players[1])['live']
api('next',host,stage=1)
assert 'candidatura simulada externa' in api('state',p)['me']['history']['1']['why']
print('OK · respostes visibles només després de triar, equips pendents i candidatura externa')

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
assert round_count==5
assert all(len(r["options"])==3 and sum(o["cost"]==0 for o in r["options"])>=2 for r in model["rounds"]+model["alternatives"])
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
    assert reset['stage']==0 and reset['n']==35 and reset['votes']==[0,0,0]
    assert reset['total']==sum(r['initialPoints'] for r in reset['comparison'])
    assert all(r['score']==r['initialPoints'] for r in reset['comparison'])
print('OK · 35 connexions, 175 decisions i vot final')
for variant in (0,31):
    demo=api('demo',variant=variant)
    state=api('state',demo)
    assert state['demo'] and state['variant']==variant and len(state['comparison'])==8
    assert not state['live'] and state['me']['profile']['key']=='amina'
    assert {r['key']:r['score'] for r in state['comparison']}=={'pau':5,'marta':4,'joan':3,'erik':3,'leila':1,'marc':1,'amina':1,'samira':0}
    for stage,index in enumerate((0,0,0,0,1),1):
        chosen=api('choose',demo,stage=stage,option=index)
        assert len(chosen['live'])==8 and all(x['result'] for x in chosen['live'])
        state=api('demo-next',demo,stage=stage)
        assert state['stage']==stage+1
    people={r['key']:r['history'] for r in state['comparison']}
    assert 'nom' in people['amina']['1']['factor']
    assert people['erik']['2']['factor'].startswith('Exclusió per nacionalitat')
    assert people['marc']['3']['status']=='outside' and 'color de pell' in people['marc']['3']['factor']
    assert people['erik']['3']['competition']=='Adjudicada'
    assert people['leila']['4']['factor']=='Llindar d’ingressos'
    assert people['samira']['5']['status']=='partial'
    assert 'error' not in api('vote',demo,option=1)
    assert api('demo-next',demo,stage=vote_stage)['stage']==final_stage
one=api('create')
two=api('create')
assert api('state',one)['variant']!=api('state',two)['variant']
solo=api('join',code=one['code'])
opened=api('next',one,stage=0)
assert opened['n']==1 and opened['simulated_count']==7
assert not api('state',solo)['live']
response=api('choose',solo,stage=1,option=0)
assert len(response['live'])==8
print('OK · cinc àmbits, cinc resultats diferenciats, simulació completa i equips visibles després de triar')

for variant in (0,31):
    session=api('demo',variant=variant)
    for stage,index in ((1,0),(2,0),(3,2)):
        current=api('choose',session,stage=stage,option=index)
        assert current['me']['history'][str(stage)]['option']==index
        result=api('demo-next',session,stage=stage)
    assert result['me']['history']['3']['points']==-1
    assert 'amistats' in result['me']['history']['3']['why']
print('OK · acollida per amistats: costa zero fitxes i resta un punt en totes dues versions')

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
for path in ('/','/docent','/health','/model.json'):
    with urllib.request.urlopen(url+path,timeout=70) as res: assert res.status==200
host=api('create')
with cf.ThreadPoolExecutor(max_workers=16) as pool:
    players=list(pool.map(lambda _:api('join',code=host['code']),range(35)))
    assert len({p['token'] for p in players})==35
    assert 'error' in api('join',code=host['code'])
    assert 'error' in api('next',players[0],stage=0)
    for stage in range(1,5):
        h=api('next',host,stage=stage-1)
        assert h['stage']==stage and h['done']==0
        assert len(h['comparison'])==35
        rs=list(pool.map(lambda p:api('choose',p,stage=stage,option=0 if stage==1 else 2),players))
        assert all(str(stage) in r['me']['history'] for r in rs)
        assert api('state',host)['done']==35
        view=api('state',players[0])
        assert view['rows'] is None and len(view['comparison'])==35
        assert all(str(stage) not in row['history'] for row in view['comparison'])
        assert not any('token' in row for row in view['comparison'])
        assert 'error' in api('choose',players[0],stage=stage,option=2)
    assert api('next',host,stage=4)['stage']==5
    results=list(pool.map(lambda item:api('vote',item[1],option=int(item[0]>24)),enumerate(players)))
    assert all(r['me']['vote'] is not None for r in results)
    assert api('state',host)['votes']==[25,10,0]
    final=api('next',host,stage=5)
    assert len(api('state',players[0])['comparison'][0]['history'])==4
    assert final['winner']==0 and final['stage']==6 and final['n']==35
    for key,points in [('amina',1),('marta',3)]:
        assert all(r['history']['1']['points']==points for r in final['rows'] if r['key']==key)
    assert final['total']==sum(r['score']+r['bonus'] for r in final['rows'])
    assert all(r['bonus']==(2 if r['key'] in ('joan','samira') else 0) for r in final['rows'])
    reset=api('reset',host)
    assert reset['stage']==0 and reset['total']==0 and reset['n']==35 and reset['votes']==[0,0,0]
print('OK · 35 clients concurrents, límit 35, control docent, 140 decisions, duplicats rebutjats, vot 25/10/0, resultat, bonificacions i reinici')

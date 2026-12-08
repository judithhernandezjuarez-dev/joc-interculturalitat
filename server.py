from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json, os, re, secrets, random, threading, time, copy
from pathlib import Path
from collections import Counter

ROOT=Path(__file__).parent
MODEL=json.loads((ROOT/'model.json').read_text())
ROOMS={}
LOCK=threading.Lock()
STAGES=['entrada','r1','r2','r3','r4','vot','final']
LIMIT=35

def act(data):
    now=time.time()
    for code, room in list(ROOMS.items()):
        if now-room['seen']>6*3600:
            del ROOMS[code]
    action=data.get('action')
    if action=='create':
        if len(ROOMS)>=128: raise ValueError('Servidor ocupat. Torneu-ho a provar més tard.')
        while True:
            code=''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789') for _ in range(6))
            if code not in ROOMS: break
        host=secrets.token_urlsafe(24)
        ROOMS[code]={'host':host,'seen':now,'stage':0,'players':{},'deck':[]}
        return {'code':code,'token':host}
    code=data.get('code','')
    room=ROOMS.get(code)
    if not room: raise ValueError('No trobem la partida. Reviseu el codi.')
    players=room['players']
    token=data.get('token')
    host=token==room['host']
    stage=room['stage']
    if action=='join':
        if stage!=0: raise ValueError('La partida ja ha començat.')
        if len(players)>=LIMIT: raise ValueError('La partida és plena.')
        if not room['deck']:
            room['deck']=random.sample(MODEL['profiles'],len(MODEL['profiles']))
        profile=room['deck'].pop()
        token=secrets.token_urlsafe(24)
        players[token]={'id':len(players)+1,'profile':profile,'cash':profile['cash'],
                        'score':0,'history':{},'vote':None}
        return {'code':code,'token':token}
    player=players.get(token)
    if not (host or player): raise ValueError('La sessió ha caducat. Torneu a entrar.')
    room['seen']=now
    if action=='next' and host and stage<6 and data.get('stage')==stage:
        room['stage']+=1
    elif action=='reset' and host and stage==6:
        profiles=[]
        while len(profiles)<len(players):
            profiles.extend(random.sample(MODEL['profiles'],len(MODEL['profiles'])))
        for p, profile in zip(players.values(),profiles):
            p.update(profile=profile,cash=profile['cash'],score=0,history={},vote=None)
        room.update(stage=0,deck=[])
    elif action=='choose' and player:
        option=data.get('option')
        if not (1<=stage<=4 and data.get('stage')==stage and type(option)==int and 0<=option<len(MODEL['rounds'][stage-1]['options'])):
            raise ValueError('La ronda ha canviat.')
        if stage in player['history']: raise ValueError('La decisió ja està registrada.')
        choice=MODEL['rounds'][stage-1]['options'][option]
        if player['cash']<choice['cost']: raise ValueError('No teniu prou fitxes.')
        effect=choice['effects'].get(player['profile']['key'],[0,choice['effect']])
        points=choice['points']+effect[0]
        player['cash']+=choice.get('gain',0)-choice['cost']
        player['score']+=points
        player['history'][stage]={'option':option,'points':points,'why':effect[1]}
    elif action=='vote' and player:
        option=data.get('option')
        if stage!=5 or type(option)!=int or not 0<=option<3:
            raise ValueError('La votació és tancada.')
        if player['vote'] is not None: raise ValueError('El vot ja està registrat.')
        player['vote']=option
    elif action!='state':
        raise ValueError('Acció no disponible.')
    stage=room['stage']
    counts=[sum(p['vote']==i for p in players.values()) for i in range(3)]
    winner=counts.index(max(counts)) if max(counts)>0 and counts.count(max(counts))==1 else None
    rows=[]
    for p in players.values():
        bonus=int(stage==6 and winner is not None and
                  p['profile']['key'] in MODEL['policies'][winner]['targets'])*2
        rows.append({'id':p['id'],'key':p['profile']['key'],'name':p['profile']['name'],
                     'score':p['score'],'bonus':bonus,'cash':p['cash'],'history':p['history']})
    closed_rows=[]
    for row in rows:
        profile=next(p for p in MODEL['profiles'] if p['key']==row['key'])
        history={i:v for i,v in row['history'].items() if i<stage}
        choices=[MODEL['rounds'][i-1]['options'][v['option']] for i,v in history.items()]
        spent=sum(o['cost']-o.get('gain',0) for o in choices)
        closed_rows.append({
            'id':row['id'],'key':row['key'],'name':row['name'],'initial':profile['cash'],
            'cash':profile['cash']-spent,'score':sum(v['points'] for v in history.values()),
            'bonus':row['bonus'],'history':history
        })
    return copy.deepcopy({'comparison':closed_rows,'stage':stage,'n':len(players),'votes':counts if host or stage==6 else None,
                          'winner':winner if stage==6 else None,
                          'done':sum(stage in p['history'] for p in players.values()) if stage<=4
                                 else sum(p['vote'] is not None for p in players.values()),
                          'rows':rows if host else None,
                          'total':sum(p['score']+p['bonus'] for p in rows),
                          'me':player,'bonus':next((r['bonus'] for r in rows if player and r['id']==player['id']),0)})

class Handler(BaseHTTPRequestHandler):
    def send(self,status,data,mime):
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path=self.path.split('?')[0]
        assets={'/':'game.html','/docent':'game.html','/model.json':'model.json'}
        if path=='/health':
            self.send(200,b'OK','text/plain')
        elif path in assets:
            self.send(200,(ROOT/assets[path]).read_bytes(),
                      'application/json' if path.endswith('.json') else 'text/html; charset=utf-8')
        else:
            self.send(404,b'Pagina no disponible','text/plain')

    def do_POST(self):
        if self.path!='/api':
            self.send(404,b'Ruta no disponible','text/plain')
            return
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=2048: raise ValueError('Petició no vàlida.')
            data=json.loads(self.rfile.read(size))
            if not isinstance(data,dict): raise ValueError('Petició no vàlida.')
            if any(not isinstance(data.get(k,''),str) for k in ('action','code','token')):
                raise ValueError('Petició no vàlida.')
            with LOCK:
                result=act(data)
            status=200
        except (ValueError,TypeError):
            status=400
            result={'error':str(__import__('sys').exc_info()[1]) if isinstance(__import__('sys').exc_info()[1],ValueError) else 'Petició no vàlida.'}
        self.send(status,json.dumps(result,ensure_ascii=False).encode(),'application/json; charset=utf-8')

    def log_message(self, fmt, *args):
        if self.command!='POST':
            super().log_message(fmt,*args)

class GameServer(ThreadingHTTPServer):
    request_queue_size=64

if __name__=='__main__':
    GameServer(('0.0.0.0',int(os.getenv('PORT','8000'))),Handler).serve_forever()

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json, os, re, secrets, random, threading, time, copy
from pathlib import Path
from collections import Counter

ROOT=Path(__file__).parent
MODEL=json.loads((ROOT/'model.json').read_text())
ROOMS={}
LOCK=threading.Lock()
ROUND_COUNT=len(MODEL['rounds'])
VOTE=ROUND_COUNT+1
FINAL=VOTE+1
VARIANTS=1<<ROUND_COUNT
LIMIT=35
NEXT_VARIANT=random.randrange(VARIANTS)

def take_variant(requested=None):
    global NEXT_VARIANT
    if type(requested)==int and 0<=requested<VARIANTS:
        return requested
    variant=NEXT_VARIANT
    NEXT_VARIANT=(NEXT_VARIANT+7)%VARIANTS
    return variant

def rounds_for(variant):
    return [MODEL['alternatives' if variant & (1<<i) else 'rounds'][i] for i in range(ROUND_COUNT)]

def resolve_competition(room, stage):
    if not 1<=stage<=ROUND_COUNT:
        return
    for option, choice in enumerate(room['rounds'][stage-1]['options']):
        rules=choice.get('competition')
        if not rules:
            continue
        entrants=[(p, p['history'][stage]) for p in room['players'].values()
                  if stage in p['history'] and p['history'][stage]['option']==option]
        if not entrants:
            continue
        ranked=[(p, result) for p,result in entrants if not result.get('blocked')]
        simulated=len(entrants)<2
        if simulated:
            ranked.append((None, {'points':rules['rival']}))
        random.shuffle(ranked)
        ranked.sort(key=lambda pair: pair[1]['points'],reverse=True)
        winner, best=ranked[0] if ranked else (None,None)
        selected=('Equip '+str(winner['id'])+' · '+winner['profile']['name'] if winner
                  else 'Una candidatura simulada externa' if best else None)
        winning_points=best['points'] if best else None
        first_place_tie=len(ranked)>1 and winning_points==ranked[1][1]['points']
        for player, result in entrants:
            won=player is winner
            result['status']='inside' if won else 'outside'
            result['competition']='Adjudicada' if won else 'No adjudicada'
            result['selected']=selected
            if result.get('blocked'):
                if simulated: result['why']+=' Hi ha participat una candidatura simulada externa, sense equip.'
                continue
            if won:
                tied=first_place_tie
                reason='Ha guanyat el sorteig de desempat.' if tied else ('El comitè ha prioritzat '+choice['rankCriterion']+'.')
                result['why']+=' '+rules['won']+' '+reason
            else:
                tied=winning_points==result['points']
                reason='El sorteig de desempat afavoreix una altra candidatura.' if tied else ('L’altra candidatura s’ha valorat millor segons '+choice['rankCriterion']+'.')
                penalty=min(2,max(0,result['points']))
                player['score']-=penalty
                result['points']-=penalty
                result['why']+=' '+rules['lost']+' '+reason
            if simulated:
                result['why']+=' Hi ha participat una candidatura simulada externa, sense equip.'



def play_simulated(room, code, stage):
    if not 1<=stage<=ROUND_COUNT:
        return
    choices={
        'marta':[0,0,0,0,0],'amina':[0,1,0,0,1],'leila':[2,2,0,0,2],
        'erik':[1,0,0,0,0],'joan':[1,2,1,1,1],'samira':[2,1,2,2,2],
        'marc':[0,0,0,0,0],'pau':[0,0,0,0,0]
    }
    options=room['rounds'][stage-1]['options']
    for token,p in room['players'].items():
        if not p.get('simulated') or stage in p['history']:
            continue
        option=choices[p['profile']['key']][stage-1]
        if p['cash']<options[option]['cost']:
            option=2
        act({'action':'choose','code':code,'token':token,'stage':stage,'option':option})


def fill_simulated(room):
    players=room['players']
    present={p['profile']['key'] for p in players.values()}
    for profile in MODEL['profiles']:
        if profile['key'] not in present:
            players[secrets.token_urlsafe(24)]={
                'id':len(players)+1,'profile':profile,'cash':profile['cash'],
                'score':0,'history':{},'vote':None,'simulated':True
            }


def advance_demo(room, code, token, stage):
    player=room['players'][token]
    if stage<=ROUND_COUNT and stage not in player['history']:
        raise ValueError('Trieu una opció abans de tancar la ronda.')
    if stage==VOTE:
        if player['vote'] is None:
            raise ValueError('Voteu abans de veure els resultats.')
        for bot,p in room['players'].items():
            if p.get('simulated') and p['vote'] is None:
                act({'action':'vote','code':code,'token':bot,'option':p['id']%3})
    act({'action':'next','code':code,'token':room['host'],'stage':stage})
    return act({'action':'state','code':code,'token':token})


def act(data):
    now=time.time()
    for code, room in list(ROOMS.items()):
        if now-room['seen']>6*3600:
            del ROOMS[code]
    action=data.get('action')
    if action in ('create','demo'):
        if len(ROOMS)>=128: raise ValueError('Servidor ocupat. Torneu-ho a provar més tard.')
        while True:
            code=''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789') for _ in range(6))
            if code not in ROOMS: break
        host=secrets.token_urlsafe(24)
        variant=take_variant(data.get('variant'))
        ROOMS[code]={'host':host,'seen':now,'stage':0,'players':{},'deck':[],
                     'variant':variant,'rounds':rounds_for(variant)}
        if action=='demo':
            room=ROOMS[code]
            room['deck']=[p for p in MODEL['profiles'] if p['key']=='amina']
            session=act({'action':'join','code':code})
            room.update(stage=1,demo=session['token'])
            fill_simulated(room)
            play_simulated(room,code,1)
            return session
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
    if action=='demo-next' and room.get('demo')==token and 1<=stage<=VOTE and data.get('stage')==stage:
        return advance_demo(room,code,token,stage)
    if action=='next' and host and stage<FINAL and data.get('stage')==stage:
        if stage==0 and len(players)<len(MODEL['profiles']):
            fill_simulated(room)
        resolve_competition(room,stage)
        room['stage']+=1
        play_simulated(room,code,room['stage'])
    elif action=='reset' and host and stage==FINAL:
        for simulated in [key for key,p in players.items() if p.get('simulated')]:
            del players[simulated]
        profiles=[]
        while len(profiles)<len(players):
            profiles.extend(random.sample(MODEL['profiles'],len(MODEL['profiles'])))
        for p, profile in zip(players.values(),profiles):
            p.update(profile=profile,cash=profile['cash'],score=0,history={},vote=None)
        variant=room['variant']^(VARIANTS-1)
        room.update(stage=0,deck=[],variant=variant,rounds=rounds_for(variant))
    elif action=='choose' and player:
        option=data.get('option')
        if not (1<=stage<=ROUND_COUNT and data.get('stage')==stage and type(option)==int and 0<=option<len(room['rounds'][stage-1]['options'])):
            raise ValueError('La ronda ha canviat.')
        if stage in player['history']: raise ValueError('La decisió ja està registrada.')
        choice=room['rounds'][stage-1]['options'][option]
        if player['cash']<choice['cost']: raise ValueError('No teniu prou fitxes.')
        effect=choice['effects'].get(player['profile']['key'],[0,choice['effect']])
        points=choice['points']+effect[0]
        player['cash']+=choice.get('gain',0)-choice['cost']
        player['score']+=points
        key=player['profile']['key']
        blocked=choice.get('blocked',{}).get(key)
        partial=choice.get('partial',{}).get(key)
        player['history'][stage]={
            'option':option,'points':points,'why':effect[1],
            'status':'outside' if blocked else 'partial' if partial else choice['status'],
            'blocked':blocked,'factor':blocked or partial,
        }
    elif action=='vote' and player:
        option=data.get('option')
        if stage!=VOTE or type(option)!=int or not 0<=option<3:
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
        bonus=int(stage==FINAL and winner is not None and
                  p['profile']['key'] in MODEL['policies'][winner]['targets'])*2
        rows.append({'id':p['id'],'key':p['profile']['key'],'name':p['profile']['name'],
                     'score':p['profile']['initialPoints']+p['score'],'bonus':bonus,'cash':p['cash'],'history':p['history'],
                     'simulated':bool(p.get('simulated'))})
    closed_rows=[]
    for row in rows:
        profile=next(p for p in MODEL['profiles'] if p['key']==row['key'])
        history={i:v for i,v in row['history'].items() if i<stage}
        choices=[room['rounds'][i-1]['options'][v['option']] for i,v in history.items()]
        spent=sum(o['cost']-o.get('gain',0) for o in choices)
        closed_rows.append({
            'id':row['id'],'key':row['key'],'name':row['name'],'initial':profile['cash'],'initialPoints':profile['initialPoints'],
            'cash':profile['cash']-spent,'score':profile['initialPoints']+sum(v['points'] for v in history.values()),
            'bonus':row['bonus'],'history':history,'simulated':row['simulated']
        })
    real_players=[p for p in players.values() if not p.get('simulated')]
    live=[]
    if 1<=stage<=ROUND_COUNT and (host or player and stage in player['history']):
        live=[{'id':r['id'],'key':r['key'],'name':r['name'],'simulated':r['simulated'],
               'result':r['history'].get(stage)} for r in rows]
    return copy.deepcopy({'live':live,'simulated_count':len(rows)-len(real_players),'variant':room['variant'],'demo':bool(room.get('demo')),'comparison':closed_rows,'stage':stage,'n':len(real_players),'votes':counts if host or stage==FINAL else None,
                          'winner':winner if stage==FINAL else None,
                          'done':sum(stage in p['history'] for p in real_players) if stage<=ROUND_COUNT
                                 else sum(p['vote'] is not None for p in real_players),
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
        assets={'/':'game.html','/docent':'game.html','/demo':'game.html','/model.json':'model.json'}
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

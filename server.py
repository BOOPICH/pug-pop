#!/usr/bin/env python3
"""PUG POP — two-player game. Python 3.9+, standard library only."""
import argparse, json, mimetypes, random, secrets, socket, threading, time, webbrowser, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
ROOT = Path(__file__).resolve().parent / 'public'
LOCK = threading.RLock()
ROOMS = {}
COLORS = ['cherry','lemon','mint','sky','berry','peach']

def now(): return time.time()
def token(): return secrets.token_urlsafe(24)
def room_code():
    while True:
        c=''.join(secrets.choice('23456789ABCDEFGHJKLMNPQRSTUVWXYZ') for _ in range(4))
        if c not in ROOMS: return c

def player(name): return {'token':token(), 'name':str(name or 'Игрок').strip()[:18] or 'Игрок', 'seen':now()}
def reset(r):
    deck=COLORS*2; random.SystemRandom().shuffle(deck)
    r.update(deck=deck, removed=[], picks=[], scores=[0,0], turn=r.get('next_start',0), phase='playing', deadline=0, outcome=None, first_until=0, event=None, seq=r.get('seq',0)+1)
    r['next_start']=1-r['turn']; r['round']=r.get('round',0)+1

def advance(r):
    if r['phase']!='resolving' or now()<r['deadline']: return
    a,b=r['picks']; match=r['deck'][a]==r['deck'][b]
    if match:
        r['removed']+= [a,b]; r['scores'][r['turn']]+=1
    else: r['turn']=1-r['turn']
    r['picks']=[]; r['deadline']=0; r['first_until']=0; r['outcome']=None; r['seq']+=1
    r['phase']='finished' if len(r['removed'])==len(r['deck']) else 'playing'
    r['event']={'id':r['seq'],'kind':'match' if match else 'miss','cells':[a,b]}

def view(r,i):
    advance(r)
    t=now(); r['players'][i]['seen']=t
    private = r['turn']==i
    reveal = {}
    if private and r.get('picks'):
        if len(r['picks'])==2:
            reveal={str(k):r['deck'][k] for k in r['picks']}
        elif t<r['first_until']:
            reveal={str(r['picks'][0]):r['deck'][r['picks'][0]]}
    return dict(code=r['code'], you=i, phase=r['phase'], players=[{'name':p['name'],'online':t-p['seen']<8} for p in r['players']], turn=r.get('turn',0), scores=r.get('scores',[0,0]), removed=r.get('removed',[]), picks=r.get('picks',[]) if private else [], reveals=reveal, outcome=r.get('outcome') if private else None, seq=r.get('seq',0), event=r.get('event'), round=r.get('round',0), count=12, canStart=len(r['players'])==2 and i==0 and r['phase'] in ('waiting','finished'))

class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,fmt,*args):
        if not self.path.startswith('/api/state'): super().log_message(fmt,*args)
    def send_data(self,status,body,ctype):
        self.send_response(status); self.send_header('Content-Type',ctype); self.send_header('Content-Length',str(len(body))); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.end_headers()
        try: self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError): pass
    def send_json(self,obj,status=200): self.send_data(status,json.dumps(obj,ensure_ascii=False).encode(),'application/json; charset=utf-8')
    def fail(self,msg,status=400): self.send_json({'error':msg},status)
    def auth(self,d):
        code=str(d.get('code','')).upper(); r=ROOMS.get(code)
        if r:
            for i,p in enumerate(r['players']):
                if secrets.compare_digest(p['token'],str(d.get('token',''))): return r,i
        return None,None
    def do_GET(self):
        u=urlparse(self.path)
        if u.path=='/api/state':
            d={k:v[0] for k,v in parse_qs(u.query).items()}
            with LOCK:
                r,i=self.auth(d)
                if r is None: return self.fail('Комната не найдена. Создай новую или подключись заново.',404)
                result=view(r,i)
            return self.send_json(result)
        target=(ROOT / (u.path.lstrip('/') or 'index.html')).resolve()
        if ROOT not in target.parents or not target.is_file(): return self.fail('Не найдено',404)
        typ=mimetypes.guess_type(target.name)[0] or 'application/octet-stream'
        if typ.startswith('text/') or typ=='application/javascript': typ+='; charset=utf-8'
        self.send_data(200,target.read_bytes(),typ)
    def do_POST(self):
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=8192: return self.fail('Неверный размер запроса',413)
            d=json.loads(self.rfile.read(n))
            if not isinstance(d,dict): raise ValueError()
        except Exception: return self.fail('Неверный запрос')
        path=urlparse(self.path).path
        with LOCK:
            if path=='/api/create':
                for c,r in list(ROOMS.items()):
                    if all(now()-p['seen']>86400 for p in r['players']): del ROOMS[c]
                if len(ROOMS)>=1000: return self.fail('Слишком много комнат. Попробуй позже.',503)
                c=room_code(); p=player(d.get('name','Игрок 1'))
                r={'code':c,'players':[p],'phase':'waiting','seq':0,'turn':0,'scores':[0,0],'round':0,'deadline':0}; ROOMS[c]=r
                result={'token':p['token'],'state':view(r,0)}
            elif path=='/api/join':
                r=ROOMS.get(str(d.get('code','')).strip().upper())
                if not r: return self.fail('Такой комнаты нет.',404)
                if len(r['players'])>=2: return self.fail('В комнате уже два игрока.',409)
                p=player(d.get('name','Игрок 2')); r['players'].append(p); r['seq']+=1
                result={'token':p['token'],'state':view(r,1)}
            else:
                r,i=self.auth(d)
                if r is None: return self.fail('Комната не найдена.',404)
                advance(r)
                if path=='/api/start':
                    if i!=0 or len(r['players'])!=2 or r['phase'] not in ('waiting','finished'): return self.fail('Пока нельзя начать игру.',409)
                    reset(r)
                elif path=='/api/pick':
                    k=d.get('cell')
                    if type(k) is not int or not 0<=k<12: return self.fail('Неверная клетка')
                    if r['phase']!='playing' or r['turn']!=i or k in r['removed'] or k in r['picks']: return self.fail('Сейчас нельзя выбрать этого мопса.',409)
                    r['picks'].append(k); r['seq']+=1
                    if len(r['picks'])==1: r['first_until']=now()+1.25
                    else:
                        a,b=r['picks']; match=r['deck'][a]==r['deck'][b]
                        r['phase']='resolving'; r['outcome']='match' if match else 'miss'; r['deadline']=now()+(1.30 if match else 1.65)
                else: return self.fail('Не найдено',404)
                result=view(r,i)
        return self.send_json(result)

if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('--port',type=int,default=int(os.environ.get('PORT','8765'))); ap.add_argument('--no-browser',action='store_true'); args=ap.parse_args()
    http=ThreadingHTTPServer(('0.0.0.0',args.port),Handler)
    print('PUG POP listening on port '+str(args.port),flush=True)
    if not args.no_browser and not os.environ.get('RENDER'): threading.Timer(.4,lambda:webbrowser.open(f'http://127.0.0.1:{args.port}')).start()
    try: http.serve_forever()
    except KeyboardInterrupt: pass
    finally: http.server_close()

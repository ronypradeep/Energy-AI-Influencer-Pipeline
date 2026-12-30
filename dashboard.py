"""Pulse local newsroom. Only complete videos are displayed."""
import datetime as dt
import email.utils, json, os, subprocess, sys, threading, time, uuid, webbrowser
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET
from sources import feeds,fetch,prepare,fresh
os.chdir(Path(__file__).resolve().parent)
episodes=Path('episodes')
lock=threading.Lock()
state=dict(busy=False,message='Ready to check feeds',stories=[],feeds=[],checked='',current=None)
def read(path):
    return Path(path).read_text(encoding='utf-8-sig')
def save(path,data):
    path=Path(path)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,indent=2),encoding='utf8')
    tmp.replace(path)
def update(**kw):
    with lock: state.update(kw)
def stamp():
    return dt.datetime.now().strftime('%d %b %Y, %H:%M:%S')
def info(key):
    folder=episodes/key
    return dict(json.loads(read(folder/'meta.json')),key=key,script=read(folder/'script.txt'),caption=read(folder/'caption.txt'))
def active(key):
    return bool(key and key==state['current'] and eligible(info(key)))

def eligible(r):
    return fresh(r['ts'],r['hours'])

def select(rows,prepare_story=prepare):
    for hours in (24,168):
        update(window=hours,message='Reviewing recent publisher reports…')
        candidates=[r for r in rows if fresh(r['ts'],hours) and (hours==24 or not fresh(r['ts'],24))]
        with ThreadPoolExecutor(max_workers=5) as pool:
            ready=[dict(r,hours=hours) for r in pool.map(prepare_story,candidates) if r and fresh(r['ts'],hours)]
        if ready:return ready
    return []

def refresh():
    update(window=24,message='Checking publisher feeds…',stories=[],current=None,feeds=[],checked='')
    with ThreadPoolExecutor(max_workers=8) as pool:
        results=list(pool.map(fetch,feeds))
    rows=sorted([r for group,_ in results for r in group],key=lambda r:r['ts'],reverse=True)
    unique={}
    for r in rows:unique.setdefault(r['url'],r)
    update(checked=stamp(),feeds=[msg for _,msg in results],message='Checking article text and selecting complete sentences…')
    stories=select(list(unique.values()))
    save('latest.json',stories)
    update(stories=stories)
    if not stories:
        update(message='No qualifying report found in the available feeds. No Reel generated.')
        return
    generate(stories[0])
def roundup(lead,stories):
    picked=[]
    for item in [lead,*stories]:
        if any(item['url']==x['url'] or item['title'].casefold()==x['title'].casefold() for x in picked):continue
        if eligible(item):picked.append(item)
        if len(picked)==3:break
    if len(picked)<2:return lead
    return dict(lead,parts=picked,ts=min(x['ts'] for x in picked),
                title=f"{len(picked)} stories · "+lead['title'],
                topic=' / '.join(dict.fromkeys(x['topic'] for x in picked)),
                origin=' / '.join(dict.fromkeys(x['origin'] for x in picked)))

def generate(r):
    if not eligible(r):raise ValueError('Story expired. Refresh to search again.')
    r=roundup(r,state['stories'])
    update(current=None,message='Preparing script · '+r['title'])
    key=dt.datetime.now().strftime('%Y%m%d-%H%M%S-')+uuid.uuid4().hex[:6]
    path=episodes/key
    src=Path('selected.txt')
    src.write_text('\n'.join([r['title'],r['url'],r['body']]),encoding='utf8')
    if 'parts' in r:
        src=Path('selected.json')
        save(src,r)
    with subprocess.Popen([sys.executable,'-u','pulse_auto.py','--file',str(src)],env=dict(os.environ,PULSE_JOB=key,PYTHONIOENCODING='utf-8'),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf8',errors='replace') as job:
        for line in job.stdout:
            print(line.strip(),flush=True)
            if line.startswith(('Generating local','Rendering Nova')):update(message=line.strip()+' · '+r['title'])
    if job.returncode or not (path/'reel.mp4').is_file():
        raise RuntimeError('Render failed. Check the terminal and studio.log for voice or FFmpeg errors.')
    if not eligible(r):
        (path/'reel.mp4').unlink(missing_ok=True)
        raise ValueError('Article expired during rendering. Refresh to check again.')
    with (path/'caption.txt').open('a',encoding='utf8') as f:
        if 'parts' not in r:f.write('\nPublished '+r['date'])
    save(path/'meta.json',dict(r,created=stamp()))
    update(current=key,message='Video ready for review')
def start(action):
    with lock:
        if state['busy']:return False
        state.update(busy=True,message='Starting…')
    def work():
        try:
            if action['mode']=='refresh':refresh()
            elif action['mode']=='story':generate(state['stories'][int(action['index'])])
            else:raise ValueError('Unknown action')
        except Exception as e:
            print(e,flush=True)
            update(message=str(e))
        finally:update(busy=False)
    threading.Thread(target=work,daemon=True).start()
    return True
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,data,mime='application/json',code=200):
        if not isinstance(data,bytes):data=json.dumps(data).encode()
        self.send_response(code)
        self.send_header('Content-Type',mime)
        self.send_header('Cache-Control','no-store')
        if mime=='video/mp4':
            size=len(data)
            self.send_header('Accept-Ranges','bytes')
            if code==206:
                a,b=self.bounds
                self.send_header('Content-Range',f'bytes {a}-{b}/{size}')
                data=data[a:b+1]
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        try:self.wfile.write(data)
        except ConnectionError:pass
    def valid(self):
        return self.headers.get('Host')==f'127.0.0.1:{self.server.server_port}'
    def do_POST(self):
        if not self.valid() or self.headers.get('Origin')!='http://'+self.headers['Host'] or self.path!='/run':
            return self.send_error(403)
        try:
            length=int(self.headers['Content-Length'])
            if not 0<length<100000:raise ValueError()
            action=json.loads(self.rfile.read(length))
            self.reply({'started':start(action)})
        except (KeyError,ValueError,TypeError):self.send_error(400)
    def do_GET(self):
        if not self.valid():return self.send_error(403)
        if self.path=='/':return self.reply(Path('index.html').read_bytes(),'text/html; charset=utf-8')
        if self.path=='/state':
            with lock:s=dict(state)
            s['stories']=[r['title']+' | '+r['date'] for r in s['stories'] if eligible(r)]
            if s['current'] and not active(s['current']):
                s.update(current=None,message='Article expired. Refresh to check for new reports.')
            s['episode']=info(s['current']) if s['current'] else None
            return self.reply(s)
        if self.path.startswith('/video/') and active(self.path[7:]):
            data=(episodes/self.path[7:]/'reel.mp4').read_bytes()
            ran=self.headers.get('Range')
            if ran:
                try:
                    a,b=ran.removeprefix('bytes=').split('-')
                    self.bounds=int(a),min(int(b or len(data)-1),len(data)-1)
                    if not 0<=self.bounds[0]<=self.bounds[1]:raise ValueError()
                except ValueError:return self.send_error(416)
            return self.reply(data,'video/mp4',206 if ran else 200)
        self.send_error(404)
if __name__=='__main__':
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    address='http://127.0.0.1:'+str(server.server_port)
    print('Open',address,'| Ctrl+C to stop',flush=True)
    def daily():
        while True:
            time.sleep(86400)
            while not start({'mode':'refresh'}):time.sleep(30)
    start({'mode':'refresh'})
    threading.Thread(target=daily,daemon=True).start()
    if '--no-browser' not in sys.argv:webbrowser.open(address)
    try:server.serve_forever()
    except KeyboardInterrupt:server.server_close()

from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.request import urlopen
from urllib.parse import urlsplit, parse_qs, urlencode
from pathlib import Path
import webbrowser, threading, json
from rds import RDS
rds=RDS()
ROOT=Path(__file__).resolve().parent
class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw): super().__init__(*a,directory=str(ROOT),**kw)
    def do_GET(self):
        u=urlsplit(self.path)
        if u.path not in ('/status','/tune'): return super().do_GET()
        try:
            target='/api/status'
            if u.path=='/tune':
                f=int(parse_qs(u.query)['f'][0]); assert 87500<=f<=108000
                rds.reset(f)
                target='/api/control?'+urlencode({'freq_khz':f})
            with urlopen('http://127.0.0.1:9090'+target,timeout=4) as r: data=r.read()
            if u.path=='/status':
                obj=json.loads(data); freq=obj.get('frequency_hz')
                if freq is not None and rds.freq!=freq/1000:rds.reset(freq/1000)
                obj['rds_text']=rds.snapshot(); data=json.dumps(obj).encode()
            self.send_response(200)
        except Exception as e:
            data=json.dumps({'error':str(e)}).encode(); self.send_response(502)
        self.send_header('Content-Type','application/json'); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(data)
if __name__=='__main__':
    server=ThreadingHTTPServer(('127.0.0.1',9092),Handler)
    print('UNO Q FM Radio: http://127.0.0.1:9092 — Ctrl+C per chiudere')
    threading.Timer(.5,lambda:webbrowser.open('http://127.0.0.1:9092/')).start()
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()

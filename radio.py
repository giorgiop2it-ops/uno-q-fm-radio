from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlsplit
from pathlib import Path
import webbrowser, threading, json, argparse
from rds import RDS
from tuner import Tuner
from scanner import Controller
ROOT=Path(__file__).resolve().parent

def make_handler(controller):
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self,*a,**kw): super().__init__(*a,directory=str(ROOT),**kw)
        def reply(self,obj,code=200):
            data=json.dumps(obj,allow_nan=False).encode(); self.send_response(code)
            self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data)
        def end_headers(self):
            self.send_header('Cache-Control','no-store'); super().end_headers()
        def do_GET(self):
            path=urlsplit(self.path).path
            if path=='/status':
                try: self.reply(controller.read())
                except Exception as e: self.reply({'error':str(e)},502)
            elif path=='/scan': self.reply(controller.snapshot())
            elif path in ('/','/index.html'):
                self.path='/index.html'; super().do_GET()
            else: self.send_error(404)
        def do_POST(self):
            try:
                if self.headers.get('Origin') not in (None,'http://127.0.0.1:9092','http://localhost:9092'): self.send_error(403); return
                n=int(self.headers.get('Content-Length','0'))
                if not 0<=n<=4096: raise ValueError('Richiesta non valida')
                body=json.loads(self.rfile.read(n) or b'{}'); path=urlsplit(self.path).path
                if path=='/tune': result=controller.tune(body['f'])
                elif path=='/volume': result=controller.volume(body['volume'])
                elif path=='/scan/start': result=controller.start(float(body.get('threshold',15)),int(body.get('step',100)))
                elif path=='/scan/stop': result=controller.stop()
                else: self.send_error(404); return
                self.reply(result)
            except (ValueError,KeyError,TypeError) as e: self.reply({'error':str(e)},400)
            except Exception as e: self.reply({'error':str(e)},502)
    return Handler

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--no-browser',action='store_true'); a=p.parse_args()
    controller=Controller(Tuner(),RDS()); server=ThreadingHTTPServer(('127.0.0.1',9092),make_handler(controller))
    if not a.no_browser: threading.Timer(.5,lambda:webbrowser.open('http://127.0.0.1:9092/')).start()
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally:
        controller.stop()
        if controller.worker: controller.worker.join(15)
        server.server_close()

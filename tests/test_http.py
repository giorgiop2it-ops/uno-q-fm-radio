import json, threading, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import urlopen, Request
from tuner import Tuner
from radio import make_handler
from scanner import Controller
from test_scanner import FakeTuner, FakeRDS

class HTTPTest(unittest.TestCase):
    def test_api_round_trip(self):
        t=FakeTuner(); c=Controller(t,FakeRDS(),.001)
        server=ThreadingHTTPServer(('127.0.0.1',0),make_handler(c));thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        base='http://127.0.0.1:'+str(server.server_port)
        def request(path,body=None):
            url=base+path
            if body is not None:url=Request(url,data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
            with urlopen(url,timeout=2) as res:return json.load(res)
        try:
            self.assertEqual(request('/status')['frequency_hz'],104700000)
            self.assertEqual(request('/tune',{'f':100600})['frequency_hz'],100600000)
            self.assertEqual(request('/volume',{'volume':45})['volume'],45)
            request('/scan/start',{});request('/scan/stop',{});c.worker.join(3)
            self.assertEqual(request('/scan')['phase'],'cancelled');self.assertEqual(t.v,45)
        finally:server.shutdown();server.server_close();thread.join()
    def test_upstream_json_post(self):
        received=[]
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                received.append((self.path,json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
                self.send_response(200);self.end_headers();self.wfile.write(b'{"ok":true}')
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            Tuner('http://127.0.0.1:'+str(server.server_port)).control(volume=0)
            self.assertEqual(received,[('/api/control',{'volume':0})])
        finally:server.shutdown();server.server_close();thread.join()

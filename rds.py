import socket, hashlib, threading, time, re
class RDS:
    def __init__(self,autostart=True):
        self.lock=threading.RLock(); self.freq=None; self.connected=False; self.paused=False; self.reset()
        if autostart: threading.Thread(target=self.run,daemon=True).start()
    def reset(self,freq=None):
        with self.lock:
            self.freq=freq; self.pi=''; self.ps={}; self.rt={}; self.ab=None; self.pty=None; self.tp=False; self.ta=None; self.last=0; self.ignore=time.monotonic()+1.5
    def set_frequency(self,freq,force=False):
        with self.lock:
            if force or freq!=self.freq: self.reset(freq)
    def suspend(self,value):
        with self.lock:
            self.paused=value
            self.reset(self.freq)
    def feed(self,line):
        with self.lock:
            if self.paused or time.monotonic()<self.ignore:return
            if re.fullmatch(r'P[0-9A-Fa-f]{4}',line):
                pi=line[1:].upper()
                if self.pi and self.pi!=pi:
                    self.reset(self.freq); self.ignore=0
                self.pi=pi; return
            if not re.fullmatch(r'R[0-9A-Fa-f]{14}',line):return
            b,c,d,e=[int(line[a:z],16) for a,z in [(1,5),(5,9),(9,13),(13,15)]]
            if e&3:return
            self.last=time.monotonic(); self.pty=(b>>5)&31; self.tp=bool(b&1024); g=b>>12; v=(b>>11)&1
            if g==0:
                self.ta=bool(b&16)
                if not e&48:self.ps[b&3]=d.to_bytes(2,'big')
            if g==2:
                ab=(v,(b>>4)&1)
                if ab!=self.ab:self.rt={}; self.ab=ab
                if not e&48 and (v or not e&12):self.rt[b&15]=(b'' if v else c.to_bytes(2,'big'))+d.to_bytes(2,'big')
    def snapshot(self):
        with self.lock:
            fresh=not self.paused and time.monotonic()-self.last<8
            raw=b''
            for i in range(16):
                if i not in self.rt:break
                raw+=self.rt[i]
            def decode(x):return ''.join(chr(c) if 32<=c<127 else ' ' if c<32 else bytes([c]).decode('latin1') for c in x).strip()
            return dict(connected=self.connected,pi=self.pi if fresh else '',ps=decode(b''.join(self.ps[i] for i in range(4))) if fresh and len(self.ps)==4 else '',rt=decode(raw.split(b'\r')[0]) if fresh else '',pty=self.pty if fresh else None,tp=self.tp if fresh else False,ta=self.ta if fresh else None)
    def run(self):
        while True:
            try:
                with socket.create_connection(('127.0.0.1',7373),timeout=6) as s:
                    with s.makefile('rb') as f:
                        salt=f.readline().strip(); s.sendall(hashlib.sha1(salt).hexdigest().encode()+b'\n'); reply=f.readline().strip()
                        if reply not in (b'a1',b'a2'):raise OSError('XDR auth')
                        self.connected=True
                        while True:
                            line=f.readline()
                            if not line:break
                            self.feed(line.decode('ascii','replace').strip())
            except OSError:pass
            self.connected=False; self.reset(self.freq); time.sleep(2)

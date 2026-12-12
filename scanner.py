import threading, time

class Controller:
    def __init__(self,tuner,rds,settle=1.5):
        self.tuner=tuner; self.rds=rds; self.settle=settle
        self.io=threading.RLock(); self.lock=threading.RLock(); self.cancel=threading.Event()
        self.scan={'phase':'idle','done':0,'total':206,'results':[],'error':'','frequency':None}
        self.last={}; self.worker=None
    def active(self):
        return self.scan['phase'] in ('running','stopping')
    def snapshot(self):
        with self.lock:
            return dict(self.scan,results=[dict(x) for x in self.scan['results']])
    def read(self):
        # Avoid blocking polls behind an in-flight retune, and never query the tuner during scanning.
        with self.lock:
            if self.active(): return dict(self.last,scan=self.snapshot(),rds_text={})
        with self.io:
            with self.lock:
                if self.active(): return dict(self.last,scan=self.snapshot(),rds_text={})
            s=self.tuner.status(); f=s['frequency_hz']//1000
            self.rds.set_frequency(f)
            with self.lock:
                self.last=s
                return dict(s,scan=self.snapshot(),rds_text=self.rds.snapshot())
    def tune(self,f):
        if not isinstance(f,int) or not 87500<=f<=108000: raise ValueError('Frequenza non valida')
        with self.io:
            with self.lock:
                if self.active(): raise ValueError('Ferma prima la scansione')
            self.rds.set_frequency(f,force=True)
            self.tuner.control(freq_khz=f)
            return self.read()
    def volume(self,v):
        if not isinstance(v,int) or not 0<=v<=100: raise ValueError('Volume non valido')
        with self.io:
            with self.lock:
                if self.active(): raise ValueError('Ferma prima la scansione')
            self.tuner.control(volume=v)
            return self.read()
    def start(self,threshold=15,step=100):
        if not 0<=threshold<=100 or step not in (50,100,200): raise ValueError('Parametri non validi')
        with self.lock:
            if self.active(): raise ValueError('Scansione già attiva')
            self.cancel.clear(); self.scan={'phase':'running','done':0,'total':len(range(87500,108001,step)), 'results':[],'error':'','frequency':None}
            self.worker=threading.Thread(target=self._run,args=(threshold,step),daemon=True); self.worker.start()
            return self.snapshot()
    def stop(self):
        with self.lock:
            if self.active(): self.cancel.set(); self.scan['phase']='stopping'
            return self.snapshot()
    def _run(self,threshold,step):
        original=None; volume=None; errors=[]
        # A single owner of tuner I/O until restoration is complete.
        with self.io:
            try:
                if self.cancel.is_set(): return
                s=self.tuner.status(); original=int(s['frequency_hz']//1000); volume=int(s['volume'])
                with self.lock: self.last=s
                self.rds.suspend(True)
                self.tuner.control(volume=0)
                if int(self.tuner.status()['volume'])!=0: raise RuntimeError('Mute non confermato: scansione annullata')
                for f in range(87500,108001,step):
                    if self.cancel.is_set(): break
                    with self.lock: self.scan['frequency']=f
                    self.tuner.control(freq_khz=f)
                    if self.cancel.wait(self.settle): break
                    s=self.tuner.status()
                    if self.cancel.is_set(): break
                    if s.get('frequency_hz')!=f*1000: raise RuntimeError('Sintonia non confermata: '+str(f))
                    with self.lock:
                        self.last=s; self.scan['done']+=1
                        if float(s.get('snr',0))>=threshold:
                            self.scan['results'].append({'f':f,'snr':s['snr'],'signal':s.get('signal',0)})
            except Exception as e: errors.append(str(e))
            finally:
                if original is not None:
                    try:
                        self.tuner.control(freq_khz=original)
                        time.sleep(self.settle)
                        if self.tuner.status().get('frequency_hz')!=original*1000: raise RuntimeError('frequenza non confermata')
                    except Exception as e: errors.append('Ripristino frequenza: '+str(e))
                if volume is not None:
                    try:
                        self.tuner.control(volume=volume)
                        if int(self.tuner.status()['volume'])!=volume: raise RuntimeError('volume non confermato')
                    except Exception as e: errors.append('Ripristino volume: '+str(e))
                self.rds.set_frequency(original,force=True); self.rds.suspend(False)
                with self.lock:
                    self.scan['error']='; '.join(errors)
                    self.scan['phase']='error' if errors else 'cancelled' if self.cancel.is_set() else 'completed'
                    self.scan['frequency']=None

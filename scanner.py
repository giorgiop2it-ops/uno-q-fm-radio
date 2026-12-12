import threading, time

class Controller:
    def __init__(self,tuner,rds,settle=1.5):
        self.tuner=tuner; self.rds=rds; self.settle=settle
        self.io=threading.RLock(); self.lock=threading.RLock(); self.cancel=threading.Event()
        self.scan={'phase':'idle','done':0,'total':206,'results':[],'error':'','frequency':None}
        self.last={}; self.worker=None; self.last_read=0; self.last_io_ms=None
    def active(self):
        return self.scan['phase'] in ('running','stopping')
    def snapshot(self):
        with self.lock:
            return dict(self.scan,results=[dict(x) for x in self.scan['results']])
    def _status(self):
        start=time.monotonic()
        try: return self.tuner.status()
        finally: self.last_io_ms=round((time.monotonic()-start)*1000)
    def _control(self,**params):
        start=time.monotonic()
        try:
            reply=self.tuner.control(**params)
            status=reply.get('status') if isinstance(reply,dict) else None
            return status if isinstance(status,dict) and 'frequency_hz' in status and 'volume' in status else self._status()
        finally: self.last_io_ms=round((time.monotonic()-start)*1000)
    def _view(self):
        return dict(self.last,scan=self.snapshot(),rds_text={} if self.active() else self.rds.snapshot(),io_ms=self.last_io_ms)
    def _remember(self,s):
        self.last=s; self.last_read=time.monotonic()
    def read(self):
        with self.lock:
            if self.active() or (self.last and time.monotonic()-self.last_read<.7): return self._view()
        if not self.io.acquire(blocking=False):
            with self.lock: return self._view()
        try:
            with self.lock:
                if self.active() or (self.last and time.monotonic()-self.last_read<.7): return self._view()
            s=self._status(); self.rds.set_frequency(s['frequency_hz']//1000)
            with self.lock:
                self._remember(s); return self._view()
        finally: self.io.release()
    def tune(self,f):
        if not isinstance(f,int) or not 87500<=f<=108000: raise ValueError('Frequenza non valida')
        with self.lock:
            if self.active(): raise ValueError('Ferma prima la scansione')
        with self.io:
            with self.lock:
                if self.active(): raise ValueError('Ferma prima la scansione')
            self.rds.set_frequency(f,force=True)
            s=self._control(freq_khz=f)
            with self.lock:
                self._remember(s); return self._view()
    def volume(self,v):
        if not isinstance(v,int) or not 0<=v<=100: raise ValueError('Volume non valido')
        with self.lock:
            if self.active(): raise ValueError('Ferma prima la scansione')
        with self.io:
            with self.lock:
                if self.active(): raise ValueError('Ferma prima la scansione')
            s=self._control(volume=v)
            with self.lock:
                self._remember(s); return self._view()
    def start(self,threshold=15,step=100):
        if not 0<=threshold<=100 or step not in (50,100,200): raise ValueError('Parametri non validi')
        with self.lock:
            if self.active(): raise ValueError('Scansione già attiva')
            self.cancel.clear(); self.scan={'phase':'running','done':0,'total':len(range(87500,108001,step)), 'results':[],'error':'','frequency':None,'threshold':threshold}
            self.worker=threading.Thread(target=self._run,args=(threshold,step),daemon=True); self.worker.start()
            return self.snapshot()
    def stop(self):
        with self.lock:
            if self.active(): self.cancel.set(); self.scan['phase']='stopping'
            return self.snapshot()
    def _run(self,threshold,step):
        original=None; volume=None; errors=[]; retuned=False; final_status=None
        # A single owner of tuner I/O until restoration is complete.
        with self.io:
            try:
                if self.cancel.is_set(): return
                s=self._status(); original=int(s['frequency_hz']//1000); volume=int(s['volume'])
                with self.lock: self._remember(s)
                self.rds.suspend(True)
                if self.cancel.is_set(): return
                muted=self._control(volume=0)
                if int(muted['volume'])!=0: raise RuntimeError('Mute non confermato: scansione annullata')
                for f in range(87500,108001,step):
                    if self.cancel.is_set(): break
                    with self.lock: self.scan['frequency']=f
                    retuned=True
                    self.tuner.control(freq_khz=f)
                    if self.cancel.wait(self.settle): break
                    s=self._status()
                    if self.cancel.is_set(): break
                    if s.get('frequency_hz')!=f*1000: raise RuntimeError('Sintonia non confermata: '+str(f))
                    with self.lock:
                        self._remember(s); self.scan['done']+=1
                        self.scan['results'].append({'f':f,'snr':s.get('snr',0),'signal':s.get('signal',0),'match':float(s.get('snr',0))>=threshold})
            except Exception as e: errors.append(str(e))
            finally:
                if original is not None and retuned:
                    try:
                        final_status=self._control(freq_khz=original)
                        if final_status.get('frequency_hz')!=original*1000: raise RuntimeError('frequenza non confermata')
                    except Exception as e: errors.append('Ripristino frequenza: '+str(e))
                if volume is not None:
                    try:
                        final_status=self._control(volume=volume)
                        if int(final_status['volume'])!=volume: raise RuntimeError('volume non confermato')
                    except Exception as e: errors.append('Ripristino volume: '+str(e))
                self.rds.set_frequency(original,force=True); self.rds.suspend(False)
                with self.lock:
                    if final_status is not None: self._remember(final_status)
                    self.last_read=0
                    self.scan['error']='; '.join(errors)
                    self.scan['phase']='error' if errors else 'cancelled' if self.cancel.is_set() else 'completed'
                    self.scan['frequency']=None

import threading, time, unittest
from scanner import Controller
class FakeTuner:
    def __init__(self): self.f=104700; self.v=80; self.commands=[]; self.fail=False; self.mute_fail=False
    def status(self): return dict(frequency_hz=self.f*1000,volume=self.v,snr=25,signal=100)
    def control(self,**kw):
        self.commands.append(kw)
        if 'volume' in kw and not self.mute_fail:self.v=kw['volume']
        if 'freq_khz' in kw:
            if self.fail and kw['freq_khz']!=104700: raise OSError('simulated failure')
            self.f=kw['freq_khz']
        return {}
class FakeRDS:
    def __init__(self):self.paused=False;self.f=None
    def suspend(self,b): self.paused=b
    def set_frequency(self,f,force=False):self.f=f
    def snapshot(self):return {}
class ScanTest(unittest.TestCase):
    def make(self,settle=.001):
        t=FakeTuner();r=FakeRDS();return t,r,Controller(t,r,settle)
    def finish(self,c):c.worker.join(5);self.assertFalse(c.worker.is_alive())
    def test_completion_and_restore(self):
        t,r,c=self.make();c.start();self.finish(c);s=c.snapshot();self.assertEqual((s['phase'],s['done'],len(s['results'])),('completed',206,206));self.assertEqual((t.f,t.v,r.paused),(104700,80,False));self.assertEqual(t.commands[0],{'volume':0});self.assertEqual(t.commands[-1],{'volume':80})
    def test_cancel_stops_sweep(self):
        t,r,c=self.make(.05);c.start();deadline=time.monotonic()+2
        while c.snapshot()['frequency'] is None and time.monotonic()<deadline:time.sleep(.001)
        c.stop();self.finish(c);self.assertEqual(c.snapshot()['phase'],'cancelled');self.assertLess(c.snapshot()['done'],206);self.assertEqual((t.f,t.v),(104700,80));self.assertLessEqual(len([x for x in t.commands if 'freq_khz' in x]),2)
    def test_error_restores(self):
        t,r,c=self.make();t.fail=True;c.start();self.finish(c);self.assertEqual(c.snapshot()['phase'],'error');self.assertEqual((t.f,t.v),(104700,80))
    def test_no_scan_if_mute_unconfirmed(self):
        t,r,c=self.make();t.mute_fail=True;c.start();self.finish(c);self.assertEqual(c.snapshot()['phase'],'error');self.assertEqual(c.snapshot()['done'],0);self.assertNotIn({'freq_khz':87500},t.commands)
    def test_reject_duplicate_scan(self):
        t,r,c=self.make(.05);c.start()
        with self.assertRaises(ValueError):c.start()
        c.stop();self.finish(c)
    def test_manual(self):
        t,r,c=self.make();self.assertEqual(c.tune(100600)['frequency_hz'],100600000);self.assertEqual(c.volume(55)['volume'],55)
    def test_weak_channels_are_retained(self):
        t,r,c=self.make();c.start(threshold=30,step=200);self.finish(c)
        s=c.snapshot();self.assertEqual(len(s['results']),s['done']);self.assertTrue(all(not x['match'] for x in s['results']))
    def test_stop_does_not_wait_for_settle(self):
        t,r,c=self.make(10);c.start();deadline=time.monotonic()+2
        while c.snapshot()['frequency'] is None and time.monotonic()<deadline:time.sleep(.001)
        self.assertIsNotNone(c.snapshot()['frequency'])
        try:
            with self.assertRaises(ValueError):c.tune(99900)
        finally:c.stop()
        c.worker.join(1);self.assertFalse(c.worker.is_alive());self.assertEqual((t.f,t.v),(104700,80))
    def test_control_response_and_shared_cache(self):
        class Counting(FakeTuner):
            reads=0
            def status(self):self.reads+=1;return super().status()
            def control(self,**kw):super().control(**kw);return {'status':FakeTuner.status(self)}
        t=Counting();c=Controller(t,FakeRDS());c.read();c.read();self.assertEqual(t.reads,1)
        self.assertEqual(c.tune(99900)['frequency_hz'],99900000);self.assertEqual(t.reads,1)
        c.read();self.assertEqual(t.reads,1)
if __name__=='__main__':unittest.main()

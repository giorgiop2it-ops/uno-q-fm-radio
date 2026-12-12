import unittest
from rds import RDS
class RDSTest(unittest.TestCase):
    def test_ps_and_rt_then_retune(self):
        r=RDS(autostart=False);r.set_frequency(104700);r.ignore=0;r.feed('P1234')
        for i,pair in enumerate([b'TE',b'ST',b' F',b'M ']):
            r.feed(f'R{i:04X}0000{int.from_bytes(pair,"big"):04X}00')
        self.assertEqual(r.snapshot()['ps'],'TEST FM')
        r.feed('R200048454C4C00');r.feed('R20014F0D202000');self.assertEqual(r.snapshot()['rt'],'HELLO')
        r.set_frequency(100600,force=True);self.assertEqual(r.snapshot()['ps'],'');self.assertEqual(r.snapshot()['rt'],'')
    def test_corrupt_block_d_dropped(self):
        r=RDS(autostart=False);r.ignore=0
        r.feed('R00000000414210');self.assertEqual(r.ps,{})
    def test_suspended_groups_dropped(self):
        r=RDS(autostart=False);r.suspend(True);r.ignore=0;r.feed('P1234');self.assertEqual(r.pi,'')

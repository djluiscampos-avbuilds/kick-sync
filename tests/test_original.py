import unittest
import numpy as np
from kick_sync.tracker import KickTracker, KickPattern
from kick_sync.sender import Sender


class TestOriginalTiming(unittest.TestCase):
    def test_straight_lead(self):
        tr = KickTracker(44100)
        tr._lock(1., .48)
        snd = Sender(tr)
        tr.t = 1.39
        target, hit = snd.due(1.39, 0, .09)
        self.assertAlmostEqual(hit, 1.48)
        self.assertAlmostEqual(target, 1.39)

    def test_repeats_and_return(self):
        for pattern, length in [([0,.24,.96],1.92),
                                ([0,.48,1.2,1.92,2.28,3.12],3.84)]:
            tr = KickTracker(44100)
            snd = Sender(tr)
            hits = [i*length+t for i in range(6) for t in pattern]
            for i,k in enumerate(hits[:-1]):
                tr.pattern.observe(k)
                if i < 2*len(pattern)-1:
                    continue
                tr.t = hits[i+1]-.09
                target, hit = snd.due(tr.t,0,.09)
                self.assertAlmostEqual(target, tr.t)
                self.assertAlmostEqual(hit, hits[i+1])
                snd.mark(hit)
                self.assertIsNone(snd.due(tr.t,0,.09))
            for j in range(6):
                tr.pattern.observe(hits[-1]+j*.48)
            self.assertIsNone(tr.pattern.next)

    def test_missing_hit_expires(self):
        p = KickPattern()
        for t in (0,.24,.96,1.92,2.16,2.88):
            p.observe(t)
        self.assertAlmostEqual(p.next,3.84)
        p.expire(4.05)
        self.assertIsNone(p.next)

    def test_quiet_releases_stale_lock(self):
        tr = KickTracker(44100)
        tr._lock(0,.48)
        tr.feed(np.zeros(22050))
        self.assertFalse(tr.locked)
        self.assertIsNone(Sender(tr).due(tr.t,0,.09))

    def test_stale_strength_recovery(self):
        sr = 44100
        tr = KickTracker(sr)
        tr._lock(0,.48)
        tr.kstr = 1e6
        x = np.random.default_rng(21).normal(0,.002,sr*6)
        t = np.arange(round(.22*sr))/sr
        kick = np.sin(2*np.pi*np.cumsum(46+110*np.exp(-t/.028))/sr)*np.exp(-t/.10)*.28
        for k in np.arange(2.94,5.8,.41):
            i = round(k*sr)
            x[i:i+len(t)] += kick
        snd = Sender(tr)
        out = []
        for i in range(0,len(x),256):
            tr.feed(x[i:i+256])
            if 2.7 < tr.t < 2.9:
                self.assertFalse(tr.locked)
            d = snd.due(tr.t,0,.09)
            if d and d[0] <= tr.t:
                snd.mark(d[1])
                out.append(d[1])
        self.assertTrue(tr.locked)
        self.assertTrue(any(4 < k < 4.6 for k in out),out)
        self.assertAlmostEqual(tr.period,.41,delta=.012)

    def test_break_in_middle_then_return(self):
        from scenario_test import kick, tone, SR
        sr=SR
        tr=KickTracker(sr)
        snd=Sender(tr)
        rng=np.random.default_rng(2)
        x=rng.normal(0,.002,round(sr*35))
        x[:sr]=0
        x[round(34.15*sr):]=0
        p=.48
        hits=[1+p*i for i in range(12)]
        for i in range(5):
            hits.extend([6.76+i*3.84+v for v in [0,.48,1.2,1.92,2.28,3.12]])
        hits.extend([25.96+p*i for i in range(18)])
        for k in hits:
            a=kick(rng,.5)
            j=round(k*sr);x[j:j+len(a)]+=a
        for k in np.arange(7.24,25.96,.96):
            a=tone(200,.13,.001,.045,.45)
            j=round(k*sr);x[j:j+len(a)]+=a
        out=[]
        planned=[]
        for i in range(0,len(x),256):
            tr.feed(x[i:i+256])
            d=snd.due(tr.t,0,.09)
            if d and d[0]<=tr.t:
                out.append(d[1])
                if tr.pattern.next is not None: planned.append(d[1]-d[0])
                snd.mark(d[1])

        self.assertGreater(len(planned), 10)
        np.testing.assert_allclose(planned,.090,atol=1e-7)
        for t in hits:
            if t >= 6.76:
                self.assertLess(min(abs(t-v) for v in out),.04)
        # First-cycle guesses can still be wrong. Once learned, reject snares.
        for v in out:
            if v >= 14.44:
                self.assertLess(min(abs(t-v) for t in hits),.04)
        self.assertIsNone(tr.pattern.next)

    def test_old_veto_cannot_block_recovered_hit(self):
        tr = KickTracker(44100)
        snd = Sender(tr)
        snd.sent_a = 71.162
        snd.last_flash = 69.0
        tr.t = 71.082
        tr.clear()
        tr._lock(70.91, .387)
        tr.t = 71.207
        target, hit = snd.due(tr.t, 0, .09)
        self.assertAlmostEqual(hit,71.297)
        self.assertAlmostEqual(target,71.207)

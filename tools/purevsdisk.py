"""Pure vs the disk: runs the disk's own sound engine and the Pure ROM's side by side, with the same songs and the same effects at the
same moments, and compares what each channel sounds like every frame (2 squares, triangle, noise, and the disk's extra channel vs N163 ch5).
usage: purevsdisk.py ROM singles|random [frames]"""
import sys, random, collections
from multiprocessing import Pool
from py65.devices.mpu6502 import MPU
import fdsmusic as fm, fdsmodel
from musiccmp import call
class Disk(bytearray):
    def __init__(s): super().__init__(0x10000); s.r = {}; s.trig = False; s.lin = 0; s.f = fdsmodel.FDS()
    def __setitem__(s, a, v):
        if isinstance(a, int):
            v &= 0xFF
            if 0x4000 <= a <= 0x4017: s.r[a] = v; s.trig |= a == 0x400B
            elif 0x4040 <= a <= 0x408A: s.f.write(a, v)
        super().__setitem__(a, v)
class Cart(bytearray):
    def __init__(s, P): super().__init__(0x10000); s.r = {}; s.trig = False; s.lin = 0; s.n = bytearray(128); s.na = 0; s.P = P
    def bump(s):
        if s.na & 0x80: s.na = 0x80 | ((s.na + 1) & 0x7F)
    def __getitem__(s, a):
        if isinstance(a, int) and 0x4800 <= a < 0x5000: v = s.n[s.na & 0x7F]; s.bump(); return v
        return super().__getitem__(a)
    def __setitem__(s, a, v):
        if isinstance(a, int):
            v &= 0xFF
            if 0x4000 <= a <= 0x4017: s.r[a] = v; s.trig |= a == 0x400B
            elif 0x4800 <= a < 0x5000: s.n[s.na & 0x7F] = v; s.bump(); return
            elif a >= 0xF800: s.na = v; return
            elif 0xF000 <= a: bytearray.__setitem__(s, slice(0xC000, 0xE000), s.P[(v & 63) * 0x2000:(v & 63) * 0x2000 + 0x2000]); return
            elif a >= 0x8000: return
        super().__setitem__(a, v)
def aud(m):
    # triangle linear counter, 4 steps a frame (the note's own length limit; $4008 = 0 only stops a held note)
    r = m.r; g = lambda a: r.get(a, 0); o = []; c8 = g(0x4008)
    m.rel = getattr(m, 'rel', False) or m.trig; m.trig = False; on = False
    for _ in range(4):
        if m.rel: m.lin = c8 & 127
        elif m.lin: m.lin -= 1
        if not c8 & 128: m.rel = False
        on |= m.lin > 0
    for b in (0x4000, 0x4004):
        p = g(b + 2) | (g(b + 3) & 7) << 8; v = g(b) & 15; o.append((v, g(b) >> 6, p) if v and p > 7 else 0)
    p = g(0x400A) | (g(0x400B) & 7) << 8; o.append(p if on and p > 1 else 0)
    o.append((g(0x400C) & 15, g(0x400E) & 0x8F) if g(0x400C) & 15 else 0); return o
OV = {}
def ovl(w):
    if not OV:
        for a, n in ((0, 'GROUND-0'), (1, 'TOWN-000'), (3, 'CASTLE-0'), (5, 'CASTLE-L')): OV[a] = bytes(fm.FS[n]['data'])
        e = fm.FS['ENDING-P']['data']; c = bytearray(OV[5]); c[0x1660:0x1660 + len(e)] = e; OV[5] = bytes(c)
    return OV[w]
E2C = {(0xEE, 4): (0xEE, 8)}                                     # same sound, renumbered on the cartridge
def go(job):
    rom, w, ev, N = job; P = rom; o = ovl(w)
    d = Disk(); bytearray.__setitem__(d, slice(0x6340, 0x6340 + 31936), bytes(fm.FS['MAIN-PRG']['data'])); bytearray.__setitem__(d, slice(0xC000, 0xC000 + len(o)), o)
    c = Cart(P); bytearray.__setitem__(c, slice(0x8000, 0xC000), P[6 * 0x4000:7 * 0x4000]); bytearray.__setitem__(c, slice(0xC000, 0x10000), P[-0x4000:]); bytearray.__setitem__(c, 0x707, w)
    A, B = MPU(memory=d), MPU(memory=c); bad = [[] for _ in range(5)]; snd = [0] * 5
    for f in range(N):
        for a, v in ev.get(f, ()):
            if a == 0xEC and SYNC: d.f.mpos = d.f.twpos = 0; d.f.__dict__.update(table=[0] * 32)
            bytearray.__setitem__(d, a, v); a2, v2 = E2C.get((a, v), (a, v)); bytearray.__setitem__(c, a2, v2)
        call(A, 0x6340); call(B, 0x9000); F, vol = d.f.tick()
        x, y = aud(d), aud(c)
        cv = c.n[0x67] & 15; cf = c.n[0x60] | c.n[0x62] << 8 | (c.n[0x64] & 3) << 16
        x.append((F, vol) if vol else 0); y.append((cf, cv) if cv else 0)
        for i in range(5):
            snd[i] += x[i] != 0
            if x[i] != y[i]: bad[i].append((f, x[i], y[i]))
    return job[1:3], bad, snd
SYNC = 'sync' in sys.argv       # start every extra-channel effect at the same vibrato phase (the disk's phase is left over from the last effect)
NM = ('sq1', 'sq2', 'tri', 'noise', 'fds')
SONGS = {w: [b for b in range(8) if ovl(w)[ovl(w)[b]]] for w in (0, 1, 3, 5)}
FXS = [(a, 1 << b) for a in (0xED, 0xEE, 0xEF) for b in range(8) if (a, 1 << b) not in ((0xEE, 8), (0xEE, 128))] + [(0xEC, v) for v in (2, 4, 8, 16, 32, 0xC0)]
def fx(w): return FXS + {1: [(0xEC, 0x60)], 3: [(0xEC, 0x80)], 5: [(0xEC, 0x80), (0xEC, 0x40)]}.get(w, [])
if __name__ == '__main__':
    rom = open(sys.argv[1], 'rb').read(); rom = rom[16:16 + rom[4] * 0x4000]; mode = sys.argv[2]; N = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3] != 'sync' else 420
    if mode == 'singles': jobs = [(rom, w, {2: [(0xEB, 1 << SONGS[w][0])] if m else [], 130: [e]}, N) for w in SONGS for e in fx(w) for m in (0, 1)]
    else:
        jobs = []
        for s in range(48):
            R = random.Random(s); w = R.choice(list(SONGS)); ev = {2: [(0xEB, 1 << R.choice(SONGS[w]))]}; f = 60
            while f < N: ev[f] = [R.choice(fx(w))]; f += R.choice((3, 9, 20, 45, 90, 200))
            jobs.append((rom, w, ev, N))
    tot = collections.Counter(); ex = {}; nb = 0
    with Pool(6) as p:
        for (w, ev), bad, snd in p.imap(go, jobs):
            nb += any(bad)
            for i in range(5):
                tot[NM[i], 'sounding'] += snd[i]; tot[NM[i], 'diff'] += len(bad[i])
                if bad[i]:
                    b = bad[i][0]; last = [(t, e) for t, e in sorted(ev.items()) if t <= b[0]][-1:]
                    k = (NM[i],) + (tuple(last[0][1]) if last else ()); ex.setdefault(k, []).append((w, len(bad[i]), b))
    print(len(jobs), 'runs,', nb, 'with any difference;', {n: (tot[n, 'diff'], tot[n, 'sounding']) for n in NM}, '(frames different, frames sounding)')
    for k, v in sorted(ex.items(), key=str)[:30]: print(k[0], [(hex(a), hex(b)) for a, b in k[1:]], len(v), 'runs, e.g. area/frames/first', v[0])

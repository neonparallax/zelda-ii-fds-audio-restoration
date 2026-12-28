"""Disk effects with the chip's own fast pitch wobble: M pitches per frame (average over each slot, EDGE) from the cycle-level model in fdsrender.py.
-> sfx_fast.pkl {(idx, area[, letter]): dict(ec, wave, frames=[(vol, [F]*M)])}. Played by the mapper 19 timer (build_v8.py, Z2_FAST=1)."""
import pickle, sys
from concurrent.futures import ProcessPoolExecutor
import fdsrender as R
M = 9; E1 = 5000; EDGE = [0] + [E1 + (29780 - E1) * j // (M - 1) for j in range(M)]   # cycles after the sound call: the timer is off until the split
EC = {0x02: (1, 0), 0x04: (2, 0), 0x10: (4, 0), 0x20: (5, 0), 0x40: (6, 3), 0x80: (7, 2), 0x60: (9, 1)}
FULL = {0x04}                               # spell: volume hardly changes, so it keeps the full-height wave and volume 0-7 (measured closer)
SLOW = {0x08: (3, 0), 0xC0: (8, 0)}         # wobble slow enough for one pitch per frame; here only for the finer volume
def one(a):
    """Volume 0-15 with a half-height wave (4-11, centered so volume steps don't thump) = same loudness as volume 0-7 with a full-height wave, twice the steps."""
    ec, v = a; idx, area = (EC | SLOW)[ec]; old = pickle.load(open('sfx_streams.pkl', 'rb'))[(idx, area) if v is None else (idx, area, v)]
    n = R.FR // 8; T = R.tracks(ec, area, 196, {0x7DC: (v - 1) & 0xFF} if v is not None else {}); p, g, w = T['disk']; fr = []
    full = ec in FULL; h = [int(x * 63) >> 2 if full else 4 + int(round(x * 7)) for x in w[::2]]; wave = bytes(h[i] | h[i + 1] << 4 for i in range(0, 32, 2))
    vol = [int(round(g[f * n:(f + 1) * n].mean() * (7 if full else 15))) for f in range(195)]; N = max(f for f in range(195) if vol[f]) + 1; N = min(N, 178 if ec in EC else 192)      # 178 = longest that fits below the timer code
    for f in range(N):
        q = p[f * n:(f + 1) * n]; P = [min(0x3FFFF, round(q[EDGE[j] // 8:EDGE[j + 1] // 8].mean() * 30)) for j in range(M)]
        fr.append((vol[f], P) if ec in EC else (min(0x3FFFF, round(q.mean() * 30)), vol[f]))
    return (idx, v), dict(ec=ec, wave=wave, frames=fr), len(old['frames'])
if __name__ == '__main__':
    jobs = [(e, None) for e in (EC | SLOW) if e != 0x60] + [(0x60, k) for k in range(16)]
    with ProcessPoolExecutor(6) as ex: L = list(ex.map(one, jobs))
    D = {k: d for k, d, _ in L}; print('frames, before -> now:', {'%02X' % d['ec']: (o, len(d['frames'])) for _, d, o in L})
    old = pickle.load(open('sfx_streams.pkl', 'rb')); out = {k: x for k in old if (x := D.get((k[0], k[2] if len(k) > 2 else None)))}
    pickle.dump(out, open('sfx_fast.pkl', 'wb')); print(len(D), 'streams', sum(len(x['frames']) for x in D.values()), 'frames')

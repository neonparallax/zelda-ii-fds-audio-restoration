"""Zelda II's 16 town text letters, take damage and blocked hit as drawn waves, searched for the least static.   ../../.venv/bin/python letters.py
Writes work/zelda2_letters.pkl: {'text', 'hurt' or 'blocked': {name: 16 streams or one, dict(kind='drawn', frames=[[(volume, pitch, 64-step waveform)] * parts])}}, as sfx_wave.pkl has them, waveforms packed two steps a byte, loudness for LV.
Scores: the first 6 frames of each letter (the next one cuts it off) and the whole letter, middle of 16: total dB / static / hiss above 3.4 kHz against the disk."""
import os, pickle, sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import numpy as np
import chip, compare as K, convert as V, measure as Q, games.zelda2 as G
LV = 10; SR = 48000; CPU = V.CPU
pack = lambda w: bytes(int(w[i]) | int(w[i + 1]) << 4 for i in range(0, len(w), 2))
unpack = lambda b: np.array([q for x in b for q in (x & 15, x >> 4)])
def item(k): it = dict(next(i for i in G.ITEMS if i['key'] == '60')); it['disk'] = dict(it['disk'], pokes=[(a, (k - 1) & 255 if a == 0x7DC else v) for a, v in it['disk']['pokes']]); return it
def make(clip, parts, only, hush=30, lv=LV, limit=11):
    V.calibrate(); x = Q.hp(clip['audio'].astype(float)) * V.SCALE * lv / V.LEVEL; out = []
    for a, b, c, _ in V.frames_of(clip)[:limit]:
        fr = []
        for i in range(parts):
            t0, t1 = a + i * V.FRAME / parts / CPU, a + (i + 1) * V.FRAME / parts / CPU; on = c[(c[:, 0] >= t0) & (c[:, 0] < t1) & (c[:, 2] > 0)] if len(c) else c
            if len(on) < 3: fr.append((0, 0, bytes(32), 64)); continue
            u = V.search(x[int(t0 * SR):int(t1 * SR)], t0, on[:, 1].mean(), 64, only, hush); L, s = u['wave']; fr.append((u['vol'], u['F'][0], pack(s), L))
        out.append(fr)
    while not any(p[0] for p in out[-1]): out.pop()
    return dict(kind='drawn', frames=out)
def play(st, secs):
    """The stream as the chip plays it with four channels on: a value every 60 CPU cycles."""
    o = []
    for fr in st['frames']:
        for v, F, w, *L in fr: n = V.FRAME // len(fr) // 60; w = unpack(w); L = L[0] if L else len(w); o.append((w[((np.arange(n) * F / 65536) % L).astype(int)] - 8.0) * v)
    o = np.concatenate(o + [np.zeros(int(secs * CPU / 60))]); c = np.concatenate([[0], np.cumsum(o)]); return np.diff(np.interp(np.arange(int(secs * SR)) / SR * CPU / 60, np.arange(len(c)), c))
def hiss(x, y): H = lambda z: (np.abs(np.fft.rfft(z)) ** 2)[int(3400 * len(z) / SR):].sum(); return float(10 * np.log10((H(y) + 1e-9) / (H(x) + 1e-9)))
def score(clip, st, L):
    x = Q.prepare(clip['audio'])[:L]; y = Q.prepare(play(st, .5)); y = y * 10 ** ((Q.loud(x, L) - Q.loud(y, L)) / 20); r = Q.diff(x, y); y = Q.shift(y, round(r['late'] * SR))[:L]; e = Q.added(x, y, L)[1]; return r['total'], 10 * np.log10((10 ** (e[14:] / 10)).sum() + 1e-9), hiss(x, y)
def main():
    with ThreadPoolExecutor(5) as ex: C = [r[0] for r in ex.map(lambda i: K.disk_run(G, i), [item(k) for k in range(16)] + [next(i for i in G.ITEMS if i['key'] == k) for k in ('10', '02')])]
    own = pickle.load(open(K.M.HERE.parents[1] / 'Zelda II FDS Audio/sfx_wave.pkl', 'rb')); out = {}
    with ProcessPoolExecutor(7) as ex:
        for key, C, req, limit, sets in (('text', C[:16], 0x60, 11, [(3, 8), (3, 30)]), ('hurt', C[16:17], 0x10, 99, [(1, 8), (4, 8)]), ('blocked', C[17:], 0x02, 99, [(2, 8), (3, 8), (4, 8), (4, 30)])):
            S = {'hack ' + n: q if isinstance(q, list) else [q] for n, q in own[req]['streams'].items() if (q[0] if isinstance(q, list) else q)['kind'] == 'drawn'}
            J = {(p, h): [ex.submit(make, c, p, [64], h, LV, limit) for c in C] for p, h in sets}; mine = {'%d a frame, hush %d' % n: [x.result() for x in j] for n, j in J.items()}; S.update(mine)
            for s in (s for q in mine.values() for s in q): s['frames'] = [[w[:3] for w in f] for f in s['frames']]
            out[key] = {n: q if key == 'text' else q[0] for n, q in mine.items()}; N = [max(4800, Q.length(Q.prepare(c['audio']))) for c in C]
            T = {n: [[ex.submit(score, c, s, L) for c, s, L in zip(C, q, M_)] for M_ in ([4800] * len(C), N)] for n, q in S.items()}
            for n, (a, b) in T.items():
                a, b = (np.array([x.result() for x in z]) for z in (a, b)); print('%s %-20s first 0.1 s: %.1f / %.0f / %+.1f   whole: %.1f / %.0f / %+.1f   worst %.1f   bytes %d' % (key, n, *np.median(a, 0), *np.median(b, 0), a[:, 0].max(), sum(len(w[2]) + 4 for s in S[n] for f in s['frames'] for w in f)))
    pickle.dump(out, open('work/zelda2_letters.pkl', 'wb'))
if __name__ == '__main__': main()

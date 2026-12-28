"""Draw a whole disk effect as N163 waveforms (1-4 new 64-step waves a frame), fitted together so that neighbouring waves join without a click (1.1j).
Before, every wave was fitted alone (convert.py's search), which lost bass below 250 Hz and left small jumps between waves.
The error is weighted: EX lifts the quiet ranges (0 = plain, -.5 = every range counts the same: too much, the loud middle suffers), LOW and HIGH weigh below 300 Hz and above 5.5-8 kHz.
usage: ../.venv/bin/python fitwaves.py  (about 40 s; the jobs and settings are in JOBS)"""
import sys, pickle, numpy as np
from mkwave import *
OV = 8
def unpack(b): return np.array([q for z in b for q in (z & 15, z >> 4)], float) - 8
def basis(F, n):
    """n output samples (48 kHz) of one wave from its start, as a mix of its NS (64) steps; the chip moves on once every 60 CPU cycles"""
    t = np.floor((np.arange(n * OV) + .5) / OV / 48000 * CPU / 60) * 60; i = (F * t / 60 / 65536 % NS).astype(int); M = np.zeros((n, NS)); np.add.at(M, (np.repeat(np.arange(n), OV), i), 1 / OV); return M
def whiten(X, floor, EX, LOW, HIGH, half=160):
    f = np.fft.rfftfreq(4096, 1 / 48000); P = np.zeros(len(f)); w = np.hanning(4096); X = np.pad(X, (0, max(0, 4608 - len(X))))
    for i in range(0, len(X) - 4096, 512): P += np.abs(np.fft.rfft(X[i:i + 4096] * w)) ** 2
    lf = np.log2(np.maximum(f, 20)); Ps = np.array([P[(lf > l - .25) & (lf < l + .25)].mean() for l in lf]); Ps /= Ps.max(); W = (Ps + 10 ** (floor / 10)) ** EX
    W[f < 300] *= LOW; W *= 1 + (HIGH - 1) * np.clip((f - 5500) / 2500, 0, 1); W[f < 45] *= .2; W[f > 15000] = W[(f > 14000) & (f < 15000)].mean()
    h = np.fft.irfft(W); return np.roll(h, 2048)[2048 - half:2049 + half] * np.hanning(2 * half + 1)
def fit(C, parts, gain=1.2, EX=-.12, LOW=1.5, HIGH=1.4, floor=-28, rounds=3):
    """C: disk clip; parts: waves in each frame -> stream, and the clip and its copy (48 kHz) for checks"""
    V.calibrate(); x = Q.hp(C['audio'].astype(float)) * V.SCALE * LV / V.LEVEL; f0 = V.frames_of(C)[0][0]
    T = [f0 + (i * FRAME + j * FRAME / n) / CPU for i, n in enumerate(parts) for j in range(n)] + [f0 + len(parts) * FRAME / CPU]; N = int(T[-1] * 48000) + 1; x = np.pad(x, (0, max(0, N - len(x)))); X = x[:N] * gain
    h = whiten(x[:N], floor, EX, LOW, HIGH); fl = lambda z: np.convolve(z, h); e = -fl(X); P = [None] * (len(T) - 1)
    def descend(q):
        a, b, F, v, s, A, Gm = q; n = min(len(A), len(e) - a); g = v * (A[:n].T @ e[a:a + n]); GG = Gm * v * v; dg = np.diag(GG); d = np.zeros(NS)
        for _ in range(300):
            up = np.where(s + d < 7, dg + 2 * g, 1e18); dn = np.where(s + d > -8, dg - 2 * g, 1e18); i, j = int(up.argmin()), int(dn.argmin())
            if min(up[i], dn[j]) >= -1e-6: break
            i, z = (i, 1) if up[i] <= dn[j] else (j, -1); d[i] += z; g += GG[:, i] * z
        s += d; e[a:a + n] += v * (A[:n] @ d)
    for sw in range(rounds):
        for i, (t0, t1) in enumerate(zip(T, T[1:])):
            a, b = int(round(t0 * 48000)), min(N, int(round(t1 * 48000))); base = NS * 65536 * 60 / ((t1 - t0) * CPU)
            if P[i]: q = P[i]; n = min(len(q[5]), len(e) - a); e[a:a + n] -= q[3] * (q[5][:n] @ q[4])
            best = None
            for F in (base * r for r in np.concatenate([np.arange(.96, 1.6, .08), np.arange(1.6, 16, .16)])) if sw == 0 else [P[i][2] * z for z in (1, .99, 1.01, .975, 1.025)]:
                F = int(F)
                if not 0 < F <= 0x3FFFF: continue
                M = basis(F, b - a); A = np.array([fl(M[:, c]) for c in range(NS)]).T; n = min(len(A), len(e) - a); Gm = A[:n].T @ A[:n]; r = -A[:n].T @ e[a:a + n]; s = np.linalg.solve(Gm + np.eye(NS) * (Gm.trace() / NS * 3e-2 + 1e-9), r)
                v = int(np.clip(np.ceil(np.abs(s).max() / 7.4), 1, 15)); z = np.clip(np.round(s / v), -8, 7); c = float(((e[a:a + n] + v * (A[:n] @ z)) ** 2).sum())
                if best is None or c < best[0]: best = (c, F, v, z, A, Gm)
            _, F, v, z, A, Gm = best; P[i] = [a, b, F, v, z, A, Gm]; n = min(len(A), len(e) - a); e[a:a + n] += v * (A[:n] @ z)
        for _ in range(2):
            for q in P: descend(q)
    y = np.zeros(N); out = []; k = 0
    for a, b, F, v, s, A, Gm in P: y[a:b] += basis(F, b - a) @ s * v
    for n in parts: out.append([(q[3], q[2], pack((q[4] + 8).astype(int))) for q in P[k:k + n]]); k += n
    return dict(kind='drawn', frames=out), x[:N], y
def rep(x, y):
    n = 1 << 16; f = np.fft.rfftfreq(n, 1 / 48000); X, Y = (np.abs(np.fft.rfft(z, n)) ** 2 for z in (x, y)); E = [60, 250, 500, 1000, 2000, 3000, 4500, 6500, 9000, 14000]
    return ' '.join('%+5.1f' % (10 * np.log10(Y[(f >= a) & (f < b)].sum() / X[(f >= a) & (f < b)].sum())) for a, b in zip(E, E[1:])) + ' | corr %.3f' % np.corrcoef(x, y)[0, 1]
def one(a): key, let, parts, kw = a; return fit(K.disk_run(G, item(key, let))[0], parts, **kw)
JOBS = {**{('60', k): ([4] * 11, dict(gain=1.2)) for k in range(16)}, ('02', None): ([3] * 30, dict(gain=1.0)), ('10', None): ([2] * 12, dict(gain=1.0)), ('20', None): ([4] * 22 + [2] * 48 + [1] * 22, dict(gain=1.25))}      # Game Over: 206 waves is all one bank holds, so the most at the start
if __name__ == '__main__':      # writes waves_fit.pkl, which mkwave.py reads
    with ProcessPoolExecutor(6) as ex: R = dict(zip(JOBS, ex.map(one, [(k, l, p, kw) for (k, l), (p, kw) in JOBS.items()])))
    for k, (st, x, y) in R.items(): print(k, rep(x, y), 'max volume', max(p[0] for f in st['frames'] for p in f))
    pickle.dump({k: r[0] for k, r in R.items()}, open('waves_fit.pkl', 'wb'))

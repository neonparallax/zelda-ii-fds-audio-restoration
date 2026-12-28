"""Compares two recordings of the same sound (disk = a, port = b). Nothing here knows how either chip works, except `trace`, which turns the
N163's own frequency register or Mesen's disk chip readings into Hz so a difference can be explained.
All differences are in dB. 'tone' = which frequencies sound, per 0.1 s; 'wobble' = how fast and how strongly they flutter; 'level' = loudness over time."""
import numpy as np
SR = 48000; CPU = 1789772.727; FLOOR = 40.0                                       # parts more than 40 dB under the loudest moment do not count
RATES = [(5, 12), (12, 25), (25, 45), (45, 80), (80, 160), (160, 360)]            # flutter speeds in Hz, compared separately
def hp(x, f0=45):
    X = np.fft.rfft(x, len(x) + 4800); f = np.fft.rfftfreq(len(x) + 4800, 1 / SR); return np.fft.irfft(X * (f / np.hypot(f, f0)) ** 2, len(x) + 4800)[:len(x)]
def lp(x, f0):
    X = np.fft.rfft(x, len(x) + 4800); f = np.fft.rfftfreq(len(x) + 4800, 1 / SR); return np.fft.irfft(X / (1 + 1j * f / f0), len(x) + 4800)[:len(x)]
def console(x, f0=6000, slope=28):
    """The lowpass Neon Parallax's NT Mini Noir puts on BOTH the disk and the N163 (his menu, 2026-12-26: 6000 Hz, rolloff 53 = 28 dB per decade by the manual). Shape near the cutoff is a guess."""
    X = np.fft.rfft(x, len(x) + 4800); f = np.fft.rfftfreq(len(x) + 4800, 1 / SR); return np.fft.irfft(X * np.minimum(1, (np.maximum(f, 1) / f0) ** (-slope / 20)), len(x) + 4800)[:len(x)]
def bank(n, lo, hi, nfft):
    m = lambda f: 2595 * np.log10(1 + f / 700); e = 700 * (10 ** (np.linspace(m(lo), m(hi), n + 2) / 2595) - 1); f = np.fft.rfftfreq(nfft, 1 / SR); B = np.zeros((n, len(f)))
    for i in range(n):
        l, c, h = e[i:i + 3]; w = np.minimum((f - l) / (c - l), (h - f) / (h - c)).clip(0); B[i] = w if w.sum() > 0 else (np.abs(f - c) == np.abs(f - c).min())
        B[i] /= B[i].sum()
    return B
def bands(x, nfft, hop, B, chunk=4096):
    x = np.pad(x, (nfft // 2, nfft)); n = (len(x) - nfft) // hop; w = np.hanning(nfft); out = []
    v = np.lib.stride_tricks.sliding_window_view(x, nfft)[::hop][:n]
    for i in range(0, n, chunk): out.append((np.abs(np.fft.rfft(v[i:i + chunk] * w, axis=1)) ** 2 / (w.sum() / 2) ** 2) @ B.T)
    return np.concatenate(out)
B1 = bank(48, 70, 12000, 4096); B2 = bank(20, 100, 10000, 256)
def rms(x, hop=480): n = len(x) // hop; return np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(1) + 1e-14)
def prepare(x, lowpass=None):
    x = hp(x.astype(float)); x = lp(x, lowpass) if lowpass else x; return x
def length(x):
    r = rms(x); m = r.max()
    return 0 if m < 1e-4 else int(np.nonzero(r > m * 10 ** (-FLOOR / 20))[0][-1] + 1) * 480
def lags(a, b, ms=60, keep=8):
    """Likely start differences (samples later b starts than a), best first: the peaks of the loudness-curve match (2 ms steps), and none."""
    h = 96; x, y = np.log(rms(a, h) + 1e-3), np.log(rms(b, h) + 1e-3); n = min(len(x), len(y), 750); x, y = x[:n] - x[:n].mean(), y[:n] - y[:n].mean(); k = int(ms / 2)
    c = {d: (x[max(0, -d):n - max(0, d)] * y[max(0, d):n - max(0, -d)]).mean() - abs(d) * 1e-5 for d in range(-k, k + 1)}
    pk = sorted((d for d in c if c[d] >= c.get(d - 1, -9e9) and c[d] >= c.get(d + 1, -9e9)), key=lambda d: -c[d])[:keep]
    return [d * h for d in dict.fromkeys(pk + [0])]
def shift(b, d): return b[d:] if d >= 0 else np.concatenate([np.zeros(-d), b])
def loud(x, n): B = bands(x[:n], 4096, 2400, B1); return 10 * np.log10(B.sum(1).mean() + 1e-14)
def diff(a, b, gain=0.0):
    """a, b prepared audio; gain = dB to add to b (the port's overall level). -> dict of differences and curves.
    A wobbling sound matches itself one wobble cycle early or late nearly as well, and the loudness curve alone picks between those by chance,
    so every likely start is scored in full and the best total counts. 'late' says how far b was moved."""
    best = {}; try_ = lambda d: best.update({d: _diff(a, b, gain, d)}); long = length(a) > 8 * SR
    for d in lags(a, b, keep=3 if long else 8): try_(d)
    if not long:
        for step in (384, 192, 96):                      # then 8, 4 and 2 ms either side of the best so far
            c = min(best, key=lambda d: best[d]['total'])
            for d in (c - step, c + step):
                if d not in best and abs(d) <= .06 * SR: try_(d)
    return min(best.values(), key=lambda r: r['total'])
def _diff(a, b, gain, d):
    na, nb = length(a), length(b); n = max(na, min(nb, len(a)), 4800); b = shift(b, d); g = 10 ** (gain / 20)
    a, b = (np.pad(z, (0, max(0, n - len(z))))[:n] for z in (a, b * g)); db = lambda P, top: (10 * np.log10(P + 1e-14)).clip(top - FLOOR) - (top - FLOOR)
    A, B = bands(a, 4096, 1200, B1), bands(b, 4096, 1200, B1); k = 4; m = max(1, len(A) // k)
    A, B = (np.array([Z[i * k:(i + 1) * k].mean(0) for i in range(m)]) for Z in (A, B)); top = 10 * np.log10(A.max() + 1e-14); A, B = db(A, top), db(B, top)
    w = np.maximum(A, B) ** 1.5 + 1e-9; tone_t = (np.abs(A - B) * w).sum(1) / w.sum(1); tw = w.sum(1); tone = (tone_t * tw).sum() / tw.sum()
    # flutter: loudness of each band every 1.33 ms, its speed spectrum in 0.17 s pieces
    a2, b2 = bands(a, 256, 64, B2), bands(b, 256, 64, B2); top = 10 * np.log10(a2.max() + 1e-14); a2, b2 = db(a2, top), db(b2, top); L = 128; m = max(1, 2 * len(a2) // L - 1); h = np.hanning(L)[:, None]; f = np.fft.rfftfreq(L, 64 / SR)
    P = lambda Z, i: np.abs(np.fft.rfft((z := np.pad(Z[i * L // 2:i * L // 2 + L], ((0, max(0, L - len(Z[i * L // 2:i * L // 2 + L]))), (0, 0)), mode='edge')) * h - z.mean(0) * h, axis=0)) / (h.sum() / 2)
    wob = np.zeros((m, len(RATES))); ma = wob.copy(); mb = wob.copy(); ww = np.zeros(m)
    for i in range(m):
        pa, pb = P(a2, i), P(b2, i); e = np.maximum(a2[i * L // 2:i * L // 2 + L].mean(0), b2[i * L // 2:i * L // 2 + L].mean(0)) ** 1.5 + 1e-9; ww[i] = e.sum(); e = e / e.sum()
        for j, (lo, hi) in enumerate(RATES):
            s = (f >= lo) & (f < hi); s = s if s.any() else np.arange(len(f)) == np.abs(f - (lo + hi) / 2).argmin(); x, y = np.sqrt((pa[s] ** 2).sum(0)), np.sqrt((pb[s] ** 2).sum(0)); wob[i, j] = (np.abs(x - y) * e).sum(); ma[i, j], mb[i, j] = (x * e).sum(), (y * e).sum()
    ww /= ww.sum(); wt = np.sqrt((wob ** 2).mean(1)); wobble = (wt * ww).sum()
    ra, rb = (20 * np.log10(rms(z, 2400)) for z in (a, b)); t = max(ra.max(), rb.max()); s = np.maximum(ra, rb) > t - 30; level = np.abs(ra - rb)[s].clip(0, 30).mean()
    return dict(total=float(np.sqrt(tone ** 2 + (1.5 * wobble) ** 2)), tone=float(tone), wobble=float(wobble), level=float(level), late=d / SR, secs=(na / SR, nb / SR), tone_t=tone_t, wobble_t=wt, rates=((ma * ww[:, None]).sum(0), (mb * ww[:, None]).sum(0)))
def trace(cap, regs=0x60, hz=5000):
    """(time, Hz, volume 0-1, wobble depth register or None) on an even grid, from a clipped capture."""
    T = len(cap['audio']) / SR; t = np.arange(0, T, 1 / hz)
    if cap['kind'] == 'fds':
        c = cap['chip']; i = np.searchsorted(c[:, 0], t).clip(0, len(c) - 1); return t, c[i, 1].clip(0) * CPU / 65536 / 64, c[i, 2].clip(0, 32) / 32 * np.array([1, 2 / 3, .5, .4])[c[i, 5].astype(int)], c[i, 4]
    r = {}; pts = [(0.0, 0, 0)]; ram = dict.fromkeys(range(0x40, 0x80), 0)
    for s, a, v in cap['writes']:
        if a >= 0x10000:
            ram[a - 0x10000] = v; k = regs - 0
            if a - 0x10000 in (k, k + 2, k + 4, k + 7, 0x7F) : pts.append((s, (ram[k] | ram[k + 2] << 8 | (ram[k + 4] & 3) << 16) * CPU / (15 * 65536 * ((ram[0x7F] >> 4 & 7) + 1) * (256 - (ram[k + 4] & 0xFC))), ram[k + 7] & 15))
    p = np.array(pts); i = np.searchsorted(p[:, 0], t, 'right') - 1; return t, p[i, 1], p[i, 2] / 15, None
# ---- what an ear notices first, in its own units (added after Neon Parallax's NT Mini comparison of Zelda II 1.1c, 2026-12-24)
EDGE = np.geomspace(60, 12000, 367)                                                # quarter half-steps
def _spec(x):
    X = np.abs(np.fft.rfft(x * np.hanning(len(x)), 32768)) ** 2; f = np.fft.rfftfreq(32768, 1 / SR); c = np.concatenate([[0], np.cumsum(X)])
    return np.sqrt(np.convolve(np.diff(np.interp(EDGE, f, c[:-1])), np.hanning(9) / 4.5, 'same').clip(0))
def alike(a, b): return float((a * b).sum() / (np.sqrt((a * a).sum() * (b * b).sum()) + 1e-12))
def slide(a, b):
    """How many half steps spectrum b lies above a, from the best overlap."""
    r = {d: alike(a[max(0, d):len(a) + min(0, d)], b[max(0, -d):len(b) + min(0, -d)]) for d in range(-48, 49)}; return -max(r, key=lambda d: r[d] - abs(d) * 1e-3) / 4
def pulse(x, L):
    """Regular beating of the loudness, 25-125 times a second: (depth 0-1, rate)."""
    r = rms(x[:L], 96); r = r / (np.convolve(np.pad(r, 25, 'edge'), np.ones(51) / 51, 'valid') + .1 * r.max() + 1e-9); f = np.fft.rfftfreq(len(r), .002); X = np.abs(np.fft.rfft((r - r.mean()) * np.hanning(len(r)))) / len(r) * 4; s = (f >= 25) & (f <= 125); return (float(X[s].max()), float(f[s][X[s].argmax()])) if s.any() else (0., 0.)
def octaves(x, L):
    X = np.abs(np.fft.rfft(x[:L])) ** 2; f = np.fft.rfftfreq(L, 1 / SR); return np.array([X[(f >= lo) & (f < 2 * lo)].sum() for lo in (62, 125, 250, 500, 1000, 2000, 4000)]) + 1e-9
def bright(x, L):
    X = np.abs(np.fft.rfft(x[:L])) ** 2; f = np.fft.rfftfreq(L, 1 / SR); s = (f > 60) & (f < 12000); return float(np.exp((np.log(f[s]) * X[s]).sum() / X[s].sum()))
B3 = bank(24, 100, 12000, 1024); B4 = bank(20, 150, 10000, 256)
def added(a, b, L):
    """What b (same loudness) has where a has nothing near it in pitch (one band either side) or time (20 ms), in dB against the whole sound. -> total, per band.
    This is static, buzz of the wrong kind and a ring that is not on the disk. -90 = nothing."""
    A, B = (bands(np.pad(z, (0, max(0, L - len(z))))[:L], 1024, 480, B3) for z in (a, b)); M = np.maximum.reduce([A, np.pad(A, ((0, 0), (1, 0)))[:, :-1], np.pad(A, ((0, 0), (0, 1)))[:, 1:]]); M = np.pad(M, ((2, 2), (0, 0))); M = np.maximum.reduce([M[i:len(M) - 4 + i] for i in range(5)])
    e = np.maximum(0, B - 2 * M).sum(0); return float(10 * np.log10(e.sum() / A.sum() + 1e-9)), 10 * np.log10(e / A.sum() + 1e-9)
def beat(a, b, L):
    """Does the fine loudness pattern (every 2 ms, 150 Hz-10 kHz) rise and fall together with the disk's? 1 = the same. Only for ranking versions of one sound."""
    A, B = (10 * np.log10(bands(np.pad(z, (0, L))[:L], 256, 96, B4) + 1e-14) for z in (a, b)); t = A.max(); A, B = (np.clip(z - t, -40, None).sum(1) for z in (A, B)); f = lambda z: z - np.convolve(z, np.ones(25) / 25, 'same'); return max(float(np.corrcoef(f(A)[20:-20], f(np.roll(B, d))[20:-20])[0, 1]) for d in range(-30, 31))      # any start within 60 ms: the total's own start can be one flutter off
B5 = bank(6, 3400, 14000, 1024)
def hiss(a, b, L):
    """Level above 3.4 kHz against the disk's, dB, both sounds equally loud; None when that range is under -65 dB of the whole on both, so that nobody hears it."""
    A, B = (bands(np.pad(z, (0, max(0, L - len(z))))[:L], 1024, 480, B5).sum(1).mean() for z in (a, b)); t = bands(np.pad(a, (0, max(0, L - len(a))))[:L], 1024, 480, B3).sum(1).mean()
    r = [10 * np.log10(x / t + 1e-12) for x in (A, B)]; return (None if max(r) < -65 else float(r[1] - max(r[0], -65))), r[0], r[1]
def tail(a, b, L):
    """How much louder b is than a while the disk's sound dies away (10 to 35 dB under its loudest), in dB."""
    x, y = (20 * np.log10(rms(np.pad(z, (0, L))[:L], 960) + 1e-6) for z in (a, b)); k = int(np.nonzero(x > x.max() - 10)[0][-1]) + 1; s = x[k:] > x.max() - 35; return float((y[k:] - x[k:])[s].mean()) if s.sum() > 1 else 0.0
def ear(ca, cb, plays, b, regs, starts=()):
    a = plays[0]
    """ca, cb = clips (disk, port); a, b = their prepared audio; starts = seconds at which the sound is started again."""
    L = max(4800, length(a)); o = {}; st = lambda x, y: 12 * np.log2(y / x)
    t, fa, va, _ = trace(ca, regs); tb, fb, vb, _ = trace(cb, regs); o['drawn'] = len({int(s * 60.1) for s, r, v in cb['writes'] if 0x10000 <= r < 0x10040}) > 3
    n = 250; k = min(len(fa), len(fb), int(L / SR * 5000)) // n; P = []
    for j in range(k):
        s = slice(j * n, j * n + n); u, w = va[s] > .03, vb[s] > .03
        if u.sum() > 50 and w.sum() > 50: P.append((np.percentile(fa[s][u], 98), np.percentile(fb[s][w], 98), fa[s][u].mean(), fb[s][w].mean()))
    if P and not o['drawn']: P = np.array(P).clip(1); o['top'] = float(np.median(st(P[:, 0], P[:, 1]))); o['peak'] = float(st(P[:, 0].max(), P[:, 1].max())); o['mean'] = float(np.median(st(P[:, 2], P[:, 3]))); o['top_t'] = st(P[:, 0], P[:, 1])
    W = 4800; at = range(0, max(1, L - W // 2), 2400); S = [(_spec(np.pad(a, (0, W))[s:s + W]), _spec(np.pad(b, (0, W))[s:s + W])) for s in at]; w = np.array([(x * x).sum() for x, _ in S]); d = np.array([slide(x, y) for x, y in S]); o['slide'] = float((np.abs(d) * w).sum() / w.sum()); o['alike'] = float((np.array([alike(x, y) for x, y in S]) * w).sum() / w.sum())
    o['pulse'] = pulse(a, L), pulse(b, L); o['loud'] = loud(b, L) - loud(a, L); o['bright'] = bright(a, L), bright(b, L); o['oct'] = 10 * np.log10(octaves(b, L) / octaves(a, L))
    q = []                                                                       # against every play of the disk; the middle one counts
    for p in plays:
        y = b * 10 ** ((loud(p, L) - loud(b, L)) / 20); y = shift(y, round(diff(p, y)['late'] * SR)); t, e = added(p, y, L); q.append((t, float(10 * np.log10((10 ** (e[14:] / 10)).sum() + 1e-9)), e, tail(p, y, L), beat(p, y, L), hiss(p, y, L)))
    m = lambda i: sorted(z[i] for z in q)[(len(q) - 1) // 2]; o['added'], o['static'], o['added_t'], o['tail'], o['beat'] = m(0), m(1), q[0][2], m(3), m(4); H = [z[5] for z in q]; o['hiss'], o['hiss_disk'], o['hiss_port'] = sorted(H, key=lambda h: h[2] - h[1])[(len(q) - 1) // 2]
    if len(starts) > 2:                                                          # started again and again: is every one the same?
        n = int((starts[1] - starts[0]) * SR); same = lambda x: float(np.mean([alike(_spec(x[int(p * SR):int(p * SR) + n]), _spec(x[int(q * SR):int(q * SR) + n])) for p, q in zip(starts, starts[1:])])); o['same'] = same(a), same(b)
    return o

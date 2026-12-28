"""A model of the ear, as sound-matching research uses it: pitch ranges as in the inner ear, loudness compressed as we hear it, then how fast and how deep each range wobbles.
After: gammatone bands (Glasberg and Moore), modulation bands (Dau; McDermott and Simoncelli), and the finding that wobbling synth sounds need a wobble measure, not only a
spectrum (Vahidi 2023, Han 2023). Every setting is from the books, none is fitted to Neon Parallax's verdicts.   ../../.venv/bin/python heard.py = test against his verdicts
Distances: 0 = the same, 1 = as different as silence. tone = average spectrum, course = loudness of every range over time, wobble = strength of every wobble speed (8-256 Hz) in every range."""
import numpy as np
SR = 48000; HOP = 40; NB = 40
def _erb(f): return 24.7 * (4.37 * f / 1000 + 1)
def _cf(lo=80, hi=12000, n=NB): e = np.linspace(21.4 * np.log10(4.37e-3 * lo + 1), 21.4 * np.log10(4.37e-3 * hi + 1), n); return (10 ** (e / 21.4) - 1) / 4.37e-3
CF = _cf(); RATE = np.array([8, 16, 32, 48, 64, 96, 128, 192, 256.])
def ear(x):
    """-> loudness of 40 pitch ranges, 1,200 times a second"""
    n = len(x); N = 1 << int(np.ceil(np.log2(n + 4800))); X = np.fft.fft(x, N); f = np.abs(np.fft.fftfreq(N, 1 / SR)); half = np.zeros(N); half[1:N // 2] = 2; k = n // HOP; out = np.zeros((NB, k))
    for i, c in enumerate(CF): h = (1 + ((f - c) / (1.019 * _erb(c))) ** 2) ** -2; e = np.abs(np.fft.ifft(X * h * half))[:k * HOP].reshape(k, HOP); out[i] = np.sqrt((e ** 2).mean(1))
    return out
def loud(E, ref): return (np.maximum(E / ref, 10 ** -3) - 10 ** -3) ** .6        # 60 dB under the peak of the disk's sound = not heard; loudness doubles every 10 dB
def wobble(A):
    """-> strength of every wobble speed in every range, averaged over time"""
    n = A.shape[1]; N = 1 << int(np.ceil(np.log2(n + 600))); X = np.fft.fft(A - A.mean(1, keepdims=True), N, 1); f = np.fft.fftfreq(N, HOP / SR); out = []
    for r in RATE: h = np.where(f > 0, 2 * np.exp(-.5 * ((f - r) / (r / 4)) ** 2), 0); out.append(np.sqrt((np.abs(np.fft.ifft(X * h, axis=1))[:, :n] ** 2).mean(1)))
    return np.array(out)
def distance(a, b, L, late=0):
    """a = disk, b = port, both prepared; made equally loud here. -> dict"""
    b = b[late:] if late >= 0 else np.r_[np.zeros(-late), b]; b = np.pad(b, (0, max(0, L - len(b))))[:L]; a = np.pad(a, (0, max(0, L - len(a))))[:L]; A = ear(a); ref = A.max(); B = ear(b); la = loud(A, ref)
    lo, hi = .02, 50.0
    for _ in range(30):
        g = (lo * hi) ** .5
        if loud(B * g, ref).sum() > la.sum(): hi = g
        else: lo = g
    lb = loud(B * g, ref); d = lambda x, y: float(np.abs(x - y).sum() / x.sum()); wa, wb = wobble(la), wobble(lb); s = lambda z: np.pad(np.cumsum(z, 1), ((0, 0), (1, 0))); ma, mb = ((s(z)[:, 24:] - s(z)[:, :-24]) / 24 for z in (la, lb))      # 20 ms
    return dict(tone=d(la.mean(1), lb.mean(1)), course=d(ma, mb), wobble=d(wa, wb), wa=wa, wb=wb)
def rank(x): x = np.asarray(x, float); u, i, c = np.unique(x, return_inverse=True, return_counts=True); return (np.cumsum(c) - (c - 1) / 2)[i]
def spearman(x, y): return float(np.corrcoef(rank(x), rank(y))[0, 1])
# how close Neon Parallax said it was, 5 = "very very close"; Claude's reading of his words, written down before any distance was computed
SAID = {('1.1c', 'text'): 0, ('1.1c', '02'): 4, ('1.1c', '10'): 5, ('1.1c', '20'): 2, ('1.1c', '04'): 3.5, ('1.1c', '80'): 5, ('1.1c', '40'): 5, ('1.1e', '04'): 3, ('1.1e', '10'): 3, ('1.1e', '02'): 1, ('1.1e', '20'): 4.5, ('1.1e', 'text'): 2}
def main():
    import compare as K, measure as Q, mesen as M, games.zelda2 as G
    R = {}; I = {i['key']: i for i in G.ITEMS}
    for (t, k), said in SAID.items():
        D = [Q.prepare(c['audio']) for c in K.disk_run(G, I[k])]; L = max(4800, Q.length(D[0])); b = Q.prepare(K.cart_run(G, I[k], M.HERE.parents[1] / (G._B % (t, t)))['audio']); g = Q.loud(D[0], L) - Q.loud(b, L); r = Q.diff(D[0], b, g); late = round(r['late'] * SR); q = distance(D[0], b, L, late); s = distance(D[0], D[-1], L)
        o = dict(total=r['total'], tone=q['tone'], course=q['course'], wobble=q['wobble'], both=q['course'] + q['wobble']); R[t, k] = o; print('%s %-5s said %.1f  total %.1f  tone %.2f  course %.2f  wobble %.2f   (disk against itself %.2f %.2f %.2f)' % (t, k, said, r['total'], q['tone'], q['course'], q['wobble'], s['tone'], s['course'], s['wobble']))
    keys = list(SAID); rng = np.random.default_rng(0)
    for m in ('total', 'tone', 'course', 'wobble', 'both'):
        v = [-R[k][m] for k in keys]; c = spearman(v, [SAID[k] for k in keys]); p = np.mean([spearman(v, rng.permutation([SAID[k] for k in keys])) >= c for _ in range(4000)])
        print('%-7s order agrees with his words %+.2f (chance gives this in %.1f%%), without town text 1.1c %+.2f;  pairs of one sound: blocked hit c nearer than e %s, Game Over e nearer %s, town text e nearer %s' % (m, c, 100 * p, spearman(v[1:], [SAID[k] for k in keys[1:]]), R['1.1c', '02'][m] < R['1.1e', '02'][m], R['1.1e', '20'][m] < R['1.1c', '20'][m], R['1.1e', 'text'][m] < R['1.1c', 'text'][m]))
if __name__ == '__main__': main()

"""Faults Neon Parallax named in Ear test 2 (2026-12-25) that the score did not have words for. Compares two recordings (disk, version) already lined up and equally loud.
  faults.py            what it says about every version of that test, next to his comments
Readings: end = how far the main tone of the last 40% is from the disk's, half steps ('the pitch dies at the end') | thin = bass below 200 Hz, dB against the disk ('thin', 'no bass presence')
| top = 5-10 kHz, dB, first half second ('not enough attack') | start = first 5 ms, dB (a soft start) | hash = noise above 7 kHz between the disk's own peaks, dB ('static')
| burst = the loudest 2 ms of that noise over its usual level, dB, against the disk ('crackly') | tail = noise an ear hears in the last 80 ms, sones ('crunch at the end')"""
import base64, io, json, re, sys, wave
from pathlib import Path
import numpy as np
import noise
MARK = dict(end=.25, thin=-2.5, top=-3.0, start=-5.0, hash=6.0, burst=8.0, tail=1.0)
db = lambda p: 10 * np.log10(p + 1e-12)
def _power(x, lo, hi): X = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2; f = np.fft.rfftfreq(len(x), 1 / 48000); return X[(f >= lo) & (f < hi)].sum() / len(x)
def _tone(x, near=None):
    n = 65536; X = np.abs(np.fft.rfft(x * np.hanning(len(x)), n)) ** 2; f = np.fft.rfftfreq(n, 1 / 48000); m = (f > 250) & (f < 8000)
    if near is None: near = f[m][X[m].argmax()]
    k = (f > near * 2 ** (-1.6 / 12)) & (f < near * 2 ** (1.6 / 12)); return near, (f[k] * X[k]).sum() / X[k].sum(), X[k].sum() / X[m].sum()
def _pieces(x):
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / 48000); X[f < 7000] = 0; y = np.fft.irfft(X, len(x)); y = y[:len(y) // 96 * 96].reshape(-1, 96); return db((y ** 2).mean(1))
def read(a, b):
    r = {}; L = int(np.nonzero(np.abs(a) > .03 * np.abs(a).max())[0][-1]); n, ta, sa = _tone(a[int(.6 * L):L]); _, tb, _ = _tone(b[int(.6 * L):L], n)
    if sa > .25: r['end'] = 12 * np.log2(tb / ta)
    r['thin'] = db(_power(b[:L], 50, 200)) - db(_power(a[:L], 50, 200)); h = min(L, 24000); r['top'] = db(_power(b[:h], 5000, 10000)) - db(_power(a[:h], 5000, 10000))
    r['start'] = db((b[:240] ** 2).mean()) - db((a[:240] ** 2).mean()); u, v = _pieces(a[:L]), _pieces(b[:L]); r['hash'] = np.median(v) - np.median(u); r['burst'] = np.percentile(v, 99.5) - np.percentile(u, 99.5)
    t = max(0, L - 3840); r['tail'] = noise.excess(np.r_[a[t:L], np.zeros(4800)], np.r_[b[t:L], np.zeros(4800)], L - t, 0)['mean']; return r
def words(r):
    M = MARK; o = []
    if abs(r.get('end', 0)) > M['end']: o.append('the last tone is %.1f half steps too %s' % (abs(r['end']), 'low' if r['end'] < 0 else 'high'))
    if r['thin'] < M['thin']: o.append('thin: %.0f dB less bass' % -r['thin'])
    if r['top'] < M['top']: o.append('dull start: %.0f dB less above 5 kHz' % -r['top'])
    if r['start'] < M['start']: o.append('the first 5 ms are %.0f dB too soft' % -r['start'])
    if r['hash'] > M['hash']: o.append('static between the notes: %.0f dB' % r['hash'])
    if r['burst'] > M['burst']: o.append('crackle: bursts %.0f dB over the disk' % r['burst'])
    if r['tail'] > M['tail']: o.append('crunch at the end: %.1f sones' % r['tail'])
    return o
def main():
    here = Path(__file__).parent; h = (here / 'Ear test 2 - zelda2.html').read_text(); C = json.loads(re.search(r'const C=(\{.*?\}),T=', h).group(1)); T = json.loads(re.search(r',T=(\[\[.*?\]\]),G=', h).group(1))
    key = json.loads((here / 'work/zelda2 ear test 2 key.json').read_text())['trials']; N = {}
    def dec(c): w = wave.open(io.BytesIO(base64.b64decode(C[c]))); return np.frombuffer(w.readframes(w.getnframes()), '<i2') / 32767
    for (_, d, a, b), (k, x, y) in zip(T, key): N[k, ' disk'] = dec(d); N[k, x] = dec(a); N[k, y] = dec(b)
    for (k, n), x in sorted(N.items()):
        if n != ' disk': r = read(N[k, ' disk'], x); print('%-5s%-15s' % (k, n), ' '.join('%s %5.1f' % z for z in r.items()), '|', '; '.join(words(r)))
if __name__ == '__main__': main()

"""How loud is the noise the port adds, to an ear? `static` (measure.py) asks how far the noise lies under the sound. An ear asks whether something covers it: under a low, pure tone nothing
does, and noise 40 or even 50 dB down is still plain in a quiet room. Here: sound at a normal listening level (LEVEL), 40 pitch ranges, threshold in quiet, compressed loudness; the port's
excess over the disk above 1.5 kHz, in sones.   ../../.venv/bin/python noise.py"""
import numpy as np
import heard as H
LEVEL = 75.0          # dB SPL of the disk's loudest moment: an assumption (a TV at normal volume)
def quiet(f): k = f / 1000; return 3.64 * k ** -.8 - 6.5 * np.exp(-.6 * (k - 3.3) ** 2) + 1e-3 * k ** 4      # threshold in quiet, dB SPL (Terhardt)
T = 10 ** (quiet(H.CF) / 10); HI = H.CF > 1500
def sones(E): return .063 * ((E + T[:, None]) ** .25 - T[:, None] ** .25)
def smooth(A, n=24): c = np.pad(np.cumsum(A ** 2, 1), ((0, 0), (1, 0))); return (c[:, n:] - c[:, :-n]) / n      # energy over 20 ms
def excess(a, b, L, late=None, level=LEVEL):
    """a = disk, b = port, both prepared and equally loud -> dict: mean, peak (the loudest 0.2 s) and per range, in sones"""
    if late is None: import measure as Q; late = round(Q.diff(a, b)['late'] * 48000)      # not lined up, the wobble of one falls between the other's and counts as noise. late = samples b comes after a; 0 = already lined up
    b = b[late:] if late >= 0 else np.r_[np.zeros(-late), b]; b = np.pad(b, (0, max(0, L - len(b))))[:L]; a = np.pad(a, (0, max(0, L - len(a))))[:L]
    A, B = smooth(H.ear(a)), smooth(H.ear(b)); k = 10 ** (level / 10) / A.sum(0).max(); D = np.maximum(0, sones(B * k) - sones(A * k) * 1.1)[HI]; t = D.sum(0); w = min(len(t), 240); c = np.r_[0, np.cumsum(t)]
    return dict(mean=float(t.mean()), peak=float(((c[w:] - c[:-w]) / w).max()), total=float(t.sum() / 1200), bands=D.mean(1))
def main():
    import compare as K, measure as Q, mesen as M, games.zelda2 as G, rows
    Z = M.HERE.parents[1] / 'Zelda II FDS Audio/builds'; J = []
    g = lambda t: Z / f'Test {t}/Zelda II - The Adventure of Link (FDS Audio Test {t}).nes'
    say = {('1.1c', '04'): 'missing power (no static named)', ('1.1e', '04'): 'static', ('1.1h', '04'): 'a lot of static', ('1.1c', '10'): 'very very close', ('1.1c', '40'): 'very very close', ('1.1c', '80'): 'very very close', ('1.1e', '10'): 'rings', ('1.1e', '20'): 'good',
        ('1.1h', '02'): 'blocked hit B, played in the game', ('1.1h', '20'): 'VERY close', ('1.1h', 'text'): 'very close', ('1.1e', 'text'): 'closer, needs work', ('1.1c', '02'): 'very close, pitch low', ('1.1e', '02'): 'weak'}
    I = {i['key']: i for i in G.ITEMS}; J = [(f'{t} {k}', I[k], g(t), s) for (t, k), s in say.items()]; v = M.WORK / 'zelda2_variants_1.1i.nes'
    J += [('1.1i spell A', rows.item('04', 0), v, 'slightly less white noise, still very noticeable'), ('1.1i spell B', rows.item('04', 1), v, 'more white noise than A'), ('1.1i dmg A', rows.item('10', 0), v, 'close, his pick'), ('1.1i hit C', rows.item('02', 3), v, 'very close now'), ('1.1i text B', rows.item('text', 1), v, 'thin'), ('1.1i over B', rows.item('20', 1), v, 'wins by a hair')]
    R = []
    for n, it, rom, s in J:
        D = [Q.prepare(c['audio']) for c in K.disk_run(G, it)]; L = max(4800, Q.length(D[0])); c = K.cart_run(G, it, rom); b = Q.prepare(c['exact']); gn = Q.loud(D[0], L) - Q.loud(b, L); r = Q.diff(D[0], b, gn); b = b * 10 ** (gn / 20); la = round(r['late'] * 48000); x = excess(D[0], b, L, la); y = excess(D[0], b, L, la, 65); st = Q.added(D[0], Q.shift(b, la), L)[1]; st = 10 * np.log10((10 ** (st[14:] / 10)).sum() + 1e-9)
        top = H.CF[HI][np.argsort(x['bands'])[::-1][:3]]; R.append((x['mean'], '%-13s %4.2fs  mean %.2f  loudest %.2f  sum %.2f | at 65 dB: %.2f | static %4.0f | mostly %s Hz | %s' % (n, L / 48000, x['mean'], x['peak'], x['total'], y['mean'], st, '/'.join('%d' % z for z in top), s)))
    for _, l in sorted(R, key=lambda z: -z[0]): print(l)
if __name__ == '__main__': main()

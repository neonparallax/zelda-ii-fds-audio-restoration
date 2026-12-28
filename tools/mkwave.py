"""All disk effects for make.py --wave -> sfx_wave.pkl, from recordings of the disk (../Tools/FDS Sound Match; about a minute the first time, cached there).
{request: dict(default, areas, variants = sound test columns, streams = {name: stream, or 16 streams for the town letters})}. Kinds of stream:
  fast   9 pitches a frame, one wave of `len` steps. 28 steps for the blocked hit: 32 steps stop at 3,729 Hz on the N163 (4 channels), the disk goes to 4,170
  pair   fast with 64 steps on two equally loud channels with the same pitch and phase, whose rounding errors fill each other in (spell; before 1.1i a quiet helper channel, `fine`, which only works when both stay exactly in step)
  jump   12 pitches a frame placed on the wobble's jumps, 32 or 16 steps each (blocked hit: 49 jumps a second between 4,000 and 30-260 Hz; even updates average them into false tones)
  drawn  1-4 new 64-step waves a frame, for wobble too fast for 9 pitches (town text, Link hurt, Game Over)
  slow   one pitch a frame (flute, raft)
LV = loudness: N163 volume for the disk's full volume. 7.5 until Test 1.1e; 10 (+2.5 dB) after Neon Parallax's verdict on the 1.1e levels."""
import os, pickle, sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import numpy as np
T = os.path.abspath('soundmatch' if os.path.isdir('soundmatch') else '../Tools/FDS Sound Match'); sys.path.append(T)      # the public copy carries soundmatch/
import compare as K, convert as V, measure as Q, games.zelda2 as G
CPU, FRAME, LV = V.CPU, V.FRAME, 10
NS = int(os.environ.get('Z2_STEPS', '64'))      # steps in a drawn wave; 48 for Hybrid's town text (text48.py)
pack = lambda w: bytes(int(w[i]) | int(w[i + 1]) << 4 for i in range(0, len(w), 2))
def drawn(clip, parts, lv=LV, limit=99):
    """each part: the 64-step wave and pitch that come closest to the recorded sound; the player starts every part at step 0"""
    V.calibrate(); x = Q.hp(clip['audio'].astype(float)) * V.SCALE * lv / V.LEVEL; out = []
    for a, b, c, _ in V.frames_of(clip)[:limit]:
        fr = []
        for i in range(parts):
            t0, t1 = a + i * FRAME / parts / CPU, a + (i + 1) * FRAME / parts / CPU; on = c[(c[:, 0] >= t0) & (c[:, 0] < t1) & (c[:, 2] > 0)] if len(c) else c
            if len(on) < 3: fr.append((0, 0, bytes(NS // 2))); continue
            p = on[:, 1].mean(); seg = x[int(t0 * 48000):int(t1 * 48000)]; best = None
            for n in range(1, 6):                      # n periods in the wave
                for q in np.arange(.6, 1.7, .006 if parts > 1 else .004) * p:
                    F = q * 60 / n * NS / 64
                    if F <= 0x3FFFF:
                        r = V.fold(seg, t0, F, NS, 0.)[1]
                        if best is None or r < best[0]: best = (r, F)
            F = int(best[1]); v, s = V.quant(V.fold(seg, t0, F, NS, 0.)[0]); fr.append((v, F, pack(s)))
        out.append(fr)
    while not any(p[0] for p in out[-1]): out.pop()
    return dict(kind='drawn', frames=out)
def fast(clip, L=32, fine=False, lv=LV, k=9, limit=177):
    """k pitches a frame; the volume register runs to 15 and the wave's height sets the loudness, so there are 15 volume steps"""
    fr = []; wave = None
    for a, b, c, w in V.frames_of(clip)[:limit]:
        if not len(c) or c[:, 2].max() <= 0: fr.append((0, [0] * k)); continue
        wave = wave or w; assert w == wave
        g = float((c[:, 2].clip(0, 32) * V.MV[c[:, 5].astype(int)]).mean()) / 32 * 15; v = min(15, int(g + .5)) or int(g > .2)
        F = V.slots(a, c, k, 30 * L / 32) if k > 1 else [int(c[:, 1].mean() * 30)]; fr.append((v, [min(0x3FFFF, y) for y in F]))
    while not fr[-1][0]: fr.pop()
    z = np.array(wave) / 62 * 2 - 1; z = z if L == 64 else z[::2] if L == 32 else np.interp(np.arange(L) * 64 / L, np.arange(64), z); z = z * lv / 2       # sample - 8, wanted
    s = np.clip(np.round(z + 8), 0, 15); st = dict(kind='fast', len=L, wave=pack(list(s) + [8] * (-L % 32)), frames=fr)
    if k == 1: return dict(kind='slow', wave=st['wave'], frames=[(F[0], v) for v, F in fr])
    if fine: f = np.clip(np.round((z + 8 - s) * 15) + 8, 0, 15); st.update(fine=True, wave=pack(s) + pack(f), frames=[(v | (16 if v > 6 else 0), F) for v, F in fr])      # fine wave: volume 1, right for main volume 15
    return st
def pair(clip, h=7.3, level=10, eps=1e-3):
    """fast with 64 steps on two equally loud channels (5 and 8): their waves are rounded so that the sum is right, with what is left where the disk has harmonics of its own.
    In step it has far less static than one channel, and unlike the old quiet helper (fine) it is no worse than one channel when the two slip apart. level = both volumes together"""
    st = fast(clip, 64); w = np.array(next(w for _, _, c, w in V.frames_of(clip) if len(c)), float) / 62 * 2 - 1; T = 2 * h * w; P = np.abs(np.fft.rfft(w)) ** 2; wt = 1 / (P / P.sum() + eps); wt[0] = 0; wt[-1] /= 2
    a = np.round(w * h).clip(-8, 7); X = np.array([a, np.round(T - a).clip(-8, 7)]); cost = lambda e: float((np.abs(np.fft.rfft(e)) ** 2 * wt).sum()); e = X.sum(0) - T; best = cost(e); r = np.random.default_rng(0)
    for _ in range(6):
        for i in r.permutation(64):
            for c in (0, 1):
                for d in (-1, 1):
                    if -8 <= X[c, i] + d <= 7:
                        e[i] += d; q = cost(e)
                        if q < best - 1e-9: best = q; X[c, i] += d
                        else: e[i] -= d
    fr = []
    for v, F in st['frames']: t = int(v * level / 15 + .5) or int(v > 0); hi = (t + 1) // 2; fr.append((hi | (0 if t % 2 else 16), F))      # bit 4: both volumes the same, else channel 8 one lower
    return dict(kind='fast', len=64, fine=True, wave=pack((X[0] + 8).astype(int)) + pack((X[1] + 8).astype(int)), frames=fr)
def two(clip):
    """pair, for only two of the chip's channels on (7 and 8): each is served twice as often, so half the pitch, and twice as loud, so half the volume"""
    st = pair(clip, level=5); st['two'] = True; st['frames'] = [(v, [f // 2 for f in F]) for v, F in st['frames']]; return st
def hit_c(clip):
    """Test 1.1c's blocked hit, louder: 1.1c's own wave at twice the height, volume two thirds"""
    st = fast(clip); w = next(w for _, _, c, w in V.frames_of(clip) if len(c)); st['wave'] = pack([2 * x - 8 for x in V.half(V.plain(w))]); st['frames'] = [(int(v * LV / 15 + .5), F) for v, F in st['frames']]; return st
def jump(clip, k=12, lv=LV):
    """k pitches a frame placed on the jumps of the wobble; 32 steps up to the N163's limit for them, above it 16 (from sample 32 on)"""
    fr = []; wave = None
    for a, b, c, w in V.frames_of(clip):
        if not len(c) or c[:, 2].max() <= 0: fr.append((0, [0], [(0, 32)])); continue
        wave = wave or w; assert w == wave
        g = float((c[:, 2].clip(0, 32) * V.MV[c[:, 5].astype(int)]).mean()) / 32 * 15; v = min(15, int(g + .5)) or int(g > .2); at = [t for t in V.jumps(a, c, k) if t < 28700]      # later ones would meet the next frame's work
        fr.append((v, at, [(f, 32) if f < 0x3FFFF else (g_, 16) for f, g_ in zip(V.slots(a, c, k, 30, at=at), V.slots(a, c, k, 15, at=at))]))
    while not fr[-1][0]: fr.pop()
    q = lambda z: list(np.clip(np.round((np.array(z) - np.mean(z)) / 7.5 * lv / 2 + 8), 0, 15))
    return dict(kind='jump', wave=pack(q(np.array(wave).reshape(32, 2).mean(1) / 4) + q(V.steps(V.soft(wave, 4000), 16)) + [8] * 80), frames=fr)
def louder(p, m):
    """drawn frames (volume, pitch, wave) played m times as loud; only the highest peaks are cut"""
    v, F, w = p; s = np.array([q for b in w for q in (b & 15, b >> 4)]) - 8.
    if not v: return p
    a = s * v * m; n = min(15, max(1, int(np.ceil(np.abs(a).max() / 7.4)))); return n, F, pack(np.clip(np.round(a / n + 8), 0, 15))
def item(k, letter=None, secs=None):
    it = dict([i for i in G.ITEMS if i['key'] == k][0])
    if secs: it['secs'] = secs
    if letter is not None: it['disk'] = dict(it['disk'], pokes=[(a, (letter - 1) & 255 if a == 0x7DC else v) for a, v in it['disk']['pokes']])      # the game counts up before it plays
    return it
if __name__ == '__main__':
    jobs = [item('60', k) for k in range(16)] + [item('20'), item('02'), item('10'), item('04', secs=3), item('40'), item('80', secs=3), item('08'), item('C0')]
    with ThreadPoolExecutor(5) as ex: C = [r[0] for r in ex.map(lambda i: K.disk_run(G, i), jobs)]
    TXT, C = C[:16], dict(zip(('20', '02', '10', '04', '40', '80', '08', 'C0'), C[16:])); V.calibrate()
    with ProcessPoolExecutor(6) as ex:
        t1 = [ex.submit(drawn, c, 1) for c in TXT]; h4 = ex.submit(drawn, C['10'], 4); t1, h4 = [x.result() for x in t1], h4.result()
    g = V.convert(C['20'], 'w64g'); w = None; over = []                           # Game Over: the converter's drawn waves with the highs put back
    while not g[-1]['vol']: g.pop()
    for x in g: w = x['wave'] or w; over.append([louder((x['vol'], x['F'][0], pack(w[1])), LV / 7.5)])
    if not os.path.exists('blocked_hush8.pkl'):                                   # the blocked hit A, made again from the disk recording
        import letters; b = letters.make(C['02'], 3, [64], 8, limit=99); b['frames'] = [[p[:3] for p in f] for f in b['frames']]; pickle.dump(b, open('blocked_hush8.pkl', 'wb'))
    over = {n: dict(kind='drawn', frames=[[louder(p[0], 10 ** (db / 20))] for p in over]) for n, db in (('A', 1), ('B', 2))}      # after Neon Parallax's "slightest volume increase"
    A4 = (0, 1, 2, 3); one_ = fast(C['04'], 64, lv=15); one = lambda st, a=A4: dict(default='A', areas=a, variants=['A'], streams={'A': st})
    W = pickle.load(open('waves_fit.pkl', 'rb'))                                    # 1.1j: fitwaves.py, whole sounds fitted together; A = 1.1i's, B = new
    out = {0x02: dict(default='A', areas=A4, variants=['A', 'B'], streams=dict(A=pickle.load(open('blocked_hush8.pkl', 'rb')), B=W['02', None])),
           0x10: dict(default='A', areas=A4, variants=['A'], streams=dict(A=W['10', None])),
           0x04: dict(default='T' if os.environ.get('Z2_SPELL2') == '1' else 'A', areas=A4, variants=['A', 'T'], streams=dict(A=pair(C['04']), T=two(C['04']), B=dict(one_, frames=[(int(v * 9 / 15 + .5) or int(v > 0), F) for v, F in one_['frames']]))),
           0x60: dict(default='B', areas=(1,), variants=['B'], streams=dict(B=[dict(kind='drawn', frames=W['60', k]['frames'] + a['frames'][11:]) for k, a in enumerate(t1)])),
           0x20: dict(default='B', areas=A4, variants=['A', 'B'], streams=dict(A=over['B'], B=W['20', None])), 0x40: one(fast(C['40']), (3,)), 0x80: one(fast(C['80']), (2, 3)), 0x08: one(fast(C['08'], k=1)), 0xC0: one(fast(C['C0'], k=1))}
    pickle.dump(out, open('sfx_wave.pkl', 'wb'))
    for k, q in out.items():
        for n, st in q['streams'].items(): st = st if isinstance(st, dict) else st[0]; print('%02X %s %-5s frames %d' % (k, n, st['kind'], len(st['frames'])), end='; ')
    print()

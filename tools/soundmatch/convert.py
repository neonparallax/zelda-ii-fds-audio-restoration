"""Disk sound -> Namco 163 data, for any FDS game. Input: Mesen recordings of the disk's own sound code (compare.disk_run). Output: one stream per sound.
  ../../.venv/bin/python convert.py zelda2 [--only 60,10] [--modes p1,p9,w32,w64,w128,mix]
tries each way of playing a sound on the N163, plays the result on Mesen's N163, scores it against the disk with the comparer and keeps the best.
Ways: pK  = the pitch is set K times a frame, each time to the disk's average over that slot (measured on the chip, so wobble and fades are in it);
            the waveform stays. Good up to about K x 25 Hz of wobble. p1 is what a plain once-a-frame driver does.
      sK  = the same with all 64 steps of the disk's waveform (32 bytes of N163 RAM instead of 16; pitches double).
      xK  = the pitch K times a frame, 32-step waveform, and its 16-step version only in slots above the 32-step ceiling (3728 Hz). F entries are then (F, 16 or 32).
      aK  = like xK, but the K moments are chosen per frame to fall on the disk's own pitch jumps (the cartridge timer can be set to any delay each time).
            u['at'] then lists them in CPU cycles after the sound call. A jump stays a jump instead of becoming a false tone in between.
      fK  = the pitch K times a frame, and the longest waveform (4-64 steps, in fours) whose ceiling the sound stays under: 28 steps reach 4261 Hz.
      dK  = fK with the moments chosen as in aK.
      eK  = the same with a 16-step waveform: plainer tone, but pitches up to 7456 Hz instead of 3728 (the N163's ceiling with four channels on).
      ..i (p9i, e9i) = the pitch at the middle of each slot, not its average: keeps the top and bottom of the wobble.
      ..b (p9b, s9b, mixb) = the waveform is first cleared of harmonics too high for the N163 at this effect's pitch.
      ..h (p9h, mixsh) = the waveform at half height and the volume doubled: twice the volume steps, half the waveform steps.
      wL  = one pitch a frame, and a new waveform of L samples a frame, folded from the recorded sound. Fast wobble is a tone color, and this draws it in.
      ..r (p9r, w64gr) = the 4-bit rounding chosen so that its error lands where it is heard least, instead of nearest value by value.
      ..g (w64g, mixg) = drawn waveforms with the highs that averaging loses put back at the disk's strength.
      ..q (w64q) = at least 32 steps for each turn of the main tone: fewer false highs, but coarser pitches to choose from.
      ..c (w64c, w64gc) = each drawn waveform turned to start where the last one stopped, so the change does not click.
      vL  = like wL with waveforms of up to L steps, but every frame is searched: length, turns, pitch and highs, each judged as the chip would play it.
      ..o (4v64o) = the samples of each drawn waveform are then moved one at a time for the least static (slow: minutes instead of seconds).
      yL  = s9b, but a frame with a steady tone gets a waveform of up to L steps that moves exactly one step per chip update: no jitter. For high steady tones.
      ..n (s9bn, y96n) = two voices: channel 7 plays what 4-bit rounding cut off channel 8 (two_voices.py). Less static on Neon Parallax's NT Mini. Not for v ways.
      ../2 (y96n/2) = the same way chosen for only two channels switched on: less static, only where nothing else plays on the N163 (simulated, no player yet).
      m.. (my96, m3v64) = mellow: the highs rolled off as on a real disk system. Further from the disk in Mesen and on the NT Mini by design, for sounds that are harsh.
      mix = per frame, wL where the wobble is too fast for pK, pK elsewhere (mixs: sK elsewhere).
Streams (work/<game>_streams.pkl): {key: dict(mode, frames=[dict(vol, F=[...], wave=None | (L, [4-bit samples]), zero=True | False)])}.
zero = the driver must set the channel's waveform position ($79/$7B/$7D for channel 8) to 0 this frame; drawn waveforms start at step 0 of
their frame, so they do not depend on where the game left the channel. F is for 4 active channels and is the 18-bit N163 value."""
import argparse, importlib, pickle, sys
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
import numpy as np
import two_voices
import chip, compare as K, measure as Q, mesen as M
CPU = M.CPU; FRAME = 29780; E1 = 5000                 # E1: first refresh after the sound call (the cartridge timer is off until the status-bar split)
LEVEL = 7.5                                            # N163 volume for the disk's full volume (as in the Zelda II and Doki Doki Panic builds)
UNIT = LEVEL * 15 / 63                                 # disk output steps (0-63 at full volume) -> N163 (sample - 8) x volume
TU = 60          # CPU cycles between two values of one channel: 15 x channels switched on
def edges(k): return [0] if k == 1 else [0] + [E1 + (FRAME - E1) * j // (k - 1) for j in range(k - 1)]
def frames_of(clip):
    """Per frame: chip readings (time, pitch in disk units, gain 0-32, wobble depth), and the 64-step waveform in force."""
    ch = clip['chip']; T = list(clip['ticks']) + [clip['ticks'][-1] + FRAME / CPU]; w = [0] * 64; W = iter(clip['writes'] + [(1e9, 0, 0)]); nx = next(W); out = []
    for a, b in zip(T, T[1:]):
        while nx[0] < b:
            if 0x4040 <= nx[1] < 0x4080: w[nx[1] - 0x4040] = nx[2] & 63
            nx = next(W)
        c = ch[(ch[:, 0] >= a) & (ch[:, 0] < b)]; out.append((a, b, c, tuple(w)))
    return out
MV = np.array([1, 2 / 3, 17 / 36, 14 / 36])
def plain(w): return [min(15, (w[2 * i] + w[2 * i + 1] + 4) >> 3) for i in range(32)]
def tiny(w): return [min(15, (sum(w[4 * i:4 * i + 4]) + 8) >> 4) for i in range(16)]
def steps(w, n):
    """64 steps -> n steps, each the average of its stretch, 0-15.75."""
    c = np.interp(np.linspace(0, 64, n + 1), np.arange(65), np.concatenate([[0], np.cumsum(w)])); return np.diff(c) * n / 64 / 4
def rounded(w, n, hz):
    """The 64-step disk waveform in n steps with shaped rounding."""
    m = steps(w, n); return shaped(m, hz * TU * 65536 * n / CPU, np.clip(np.round(m), 0, 15))
def soft(w, hz):
    """The waveform without what the N163 cannot play: it sets the channel 29,830 times a second, so tones above half of that come back as false ones."""
    X = np.fft.rfft(w); X[max(2, int(14900 * 60 / TU / max(hz, 1))) + 1:] = 0; return [max(0, min(63, int(round(z)))) for z in np.fft.irfft(X, 64)]
def lowered(x):
    """The gentle filter of a real Famicom's disk sound (one pole at 2 kHz), which the older NT Mini is said to leave out (Neon Parallax's Noir filters disk and N163 alike, see Calibration plan.md): the m ways."""
    X = np.fft.rfft(x); return np.fft.irfft(X / np.sqrt(1 + (np.fft.rfftfreq(len(x), 1 / 48000) / 2000) ** 2), len(x))
def full(w): return [min(15, (x + 2) >> 2) for x in w]
GAP = 420        # least CPU cycles between two pitch updates
def jumps(a, c, k):
    """The k update moments (first at 0, the others from E1 on) that leave the least pitch movement, in octaves, inside the slots."""
    t = (c[:, 0] - a) * CPU; g = np.arange(E1, FRAME, 140); x = np.log2(np.interp(np.arange(0, FRAME, 140), t, c[:, 1]).clip(40)); n = len(x); o = len(x) - len(g); C, D = np.concatenate([[0], np.cumsum(x)]), np.concatenate([[0], np.cumsum(x * x)])
    cost = lambda i, j: D[j] - D[i] - (C[j] - C[i]) ** 2 / (j - i); m = GAP // 140; J = np.arange(n + 1); best = np.full((k, n + 1), 1e18); back = np.zeros((k, n + 1), int)
    best[0, 1:] = cost(0, J[1:])
    for q in range(1, k):
        for j in range(o + m, n + 1):
            i = np.arange(o, j - m + 1); v = best[q - 1, i] + cost(i, j); z = int(v.argmin()); best[q, j], back[q, j] = v[z], i[z]
    q = int((best[:, n] + np.arange(k) * 1e-9).argmin()); e = []; j = n
    while q: j = back[q, j]; e.append(int(j) * 140); q -= 1
    return [0] + e[::-1]
def slots(a, c, k, mul=30, now=False, at=None):
    e = (at or edges(k)) + [FRAME]; t = (c[:, 0] - a) * CPU; F = []
    for x, y in zip(e, e[1:]):
        if now: m = (x + y) / 2; x, y = m - (y - x) / 8, m + (y - x) / 8
        s = c[(t >= x) & (t < y), 1]; F.append(int(min(0x3FFFF, round(mul * (TU / 60) * max(0, s.mean())))) if len(s) else (F[-1] if F else 0))
    return F
def fold(x, t0, F, L, ph):
    """Average the sound over one turn of an L-sample waveform played at F from phase ph -> waveform, leftover energy."""
    n = len(x); p = (ph + np.arange(n) / 48000 * CPU * F / TU / 65536) % L; b = p.astype(int) % L; s = np.bincount(b, x, L); c = np.bincount(b, minlength=L); ok = c > 0
    if not ok.any(): return np.zeros(L), 1.0
    w = np.where(ok, s / np.maximum(c, 1), 0)
    if not ok.all(): i = np.arange(L); w = np.interp(i, i[ok], w[ok], period=L)
    return w, float(((x - w[b]) ** 2).sum() / ((x ** 2).sum() + 1e-12))
def half(s): return [4 + (z >> 1) for z in s]           # values 4-11: as loud at volume 0-15 as the full wave is at 0-7.5, with twice the volume steps
def fill(wv, seg, F, L):
    """The averaged waveform loses what is not in step with it, mostly highs. Raise each of its tones to the strength the disk has around that pitch."""
    f0 = CPU * F / TU / 65536 / L; X = np.abs(np.fft.rfft(seg * np.hanning(len(seg)), 16384)) ** 2; f = np.fft.rfftfreq(16384, 1 / 48000); k = 16384 * len(seg) * .375 / 4; W = np.fft.rfft(wv)
    for h in range(1, L // 2):
        s = (f >= (h - .5) * f0) & (f < (h + .5) * f0); t = np.sqrt(X[s].sum() / k) * L / 2 / np.sinc(h / L) if s.any() else 0; m = abs(W[h])      # sinc: steps soften the top tones, made up for
        if t > m: W[h] = (W[h] / m if m > 1e-9 else 1) * t
    return np.fft.irfft(W, L)
def flat(f): return f[0] if isinstance(f, tuple) else f
def shaped(w, F, s):
    """w: ideal samples 0-15, s: rounded ones. Moves single samples a step up or down while that lowers the error as heard: weighted by the ear's
    sensitivity, and by how little the sound itself has there to cover it."""
    L = len(w); w = np.asarray(w, float); s = np.array(s, float); f = np.arange(L // 2 + 1) * CPU * F / TU / 65536 / L; W = np.abs(np.fft.rfft(w)); W[0] = 0
    k = f / 1000 + 1e-3; q = 10 ** (-(3.64 * k ** -.8 - 6.5 * np.exp(-.6 * (k - 3.3) ** 2) + 1e-3 * k ** 4) / 20); q = np.clip(q, 1e-3, None) * np.sinc(np.arange(L // 2 + 1) / L); q[0] = 0
    c = np.convolve(np.pad(W, 2, 'edge'), [.05, .3, 1, .3, .05], 'valid') + .02 * W.max(); G = (q / c) ** 2; D = np.fft.rfft(np.eye(L), axis=1); E = np.fft.rfft(s - w); best = (G * np.abs(E) ** 2).sum()
    for _ in range(40 * L):
        t = [(G * np.abs(E + g * D) ** 2).sum(1) + np.where((s + g < 0) | (s + g > 15), 1e30, 0) for g in (1, -1)]; g = 0 if t[0].min() <= t[1].min() else 1; j = int(t[g].argmin())
        if t[g][j] >= best * (1 - 1e-6): break
        s[j] += (1, -1)[g]; E = E + (1, -1)[g] * D[j]; best = t[g][j]
    return [int(z) for z in s]
# The change of waveform, position, pitch and volume must reach the chip together: register $F8 with auto-increment takes all eight in one go.
def join(out):
    """Turns each drawn waveform so that it starts where the one before stops. Otherwise the change is a click 60 times a second."""
    p = None
    for u in out:
        if u.get('zero') and u['vol'] and p:
            L, s = u['wave']; Lp, sp = p['wave']; t = np.arange(24) * 40.0; old = (np.array(sp)[((p['F'][0] * (FRAME + t) / TU / 65536) % Lp).astype(int)] - 8.0) * p['vol']      # the next 0.5 ms, had it run on
            n = (u['F'][0] * t / TU / 65536); v = (np.array(s) - 8.0) * u['vol']; r = min(range(L), key=lambda r: float((((old - v[((r + n) % L).astype(int)]) ** 2) * np.exp(-t / 250)).sum())); u['wave'] = (L, s[r:] + s[:r])
        p = u if u.get('zero') and u['vol'] else None
BE = np.geomspace(100, 14000, 29)
def bandp(z): X = np.abs(np.fft.rfft(z * np.hanning(len(z)), 4096)) ** 2; f = np.fft.rfftfreq(4096, 1 / 48000); c = np.concatenate([[0], np.cumsum(X)]); return np.diff(np.interp(BE, f, c[:-1]))
def steady(w, hz, most, v, two=False):
    """A steady tone without jitter: the waveform advances exactly one step per chip update (F = 65536), so the pitch comes from its length and the turns in it."""
    q_ = (1, 2) if TU == 30 else (1,)      # with two channels on a step may also last two chip updates
    q = [(abs(np.log2(CPU / TU * n / L / h / max(hz, 1))) + L * 1e-6 + (h - 1) * 1e-4, L, n, h) for h in q_ for L in range(20, most + 1, 4) for n in range(1, L // 4)]; c, L, n, h = min(q)
    if hz < 20 or c > .006: return None                         # 7 cents
    X = np.fft.rfft(np.array(w, float) - np.mean(w)); X[max(2, int(14900 * 60 / TU / hz)) + 1:] = 0; X[-1] = 0; t = np.arange(L) * n / L; k = np.arange(1, 32); z = 2 / 64 * (X[k][None] *  np.exp(2j * np.pi * k[None] * (t[:, None] + .5 / 64))).real.sum(1)
    z = z / 4 * v[1] / v[0] + 8
    if two: s = [int(q) for q in np.clip(np.round(z), 0, 15)]; return L, s, rest((z - 8) * v[0], s, v[0]), 65536 // h
    return L, shaped(z, 65536 // h, np.clip(np.round(z), 0, 15)), None, 65536 // h
def polish(seg, F, L, v, s, hush, steps_=120):
    """Moves single 4-bit samples of a drawn waveform up or down, always the one move that brings the played result nearest the disk (same cost as search).
    Rounding each sample by itself leaves an error spread over all highs; this puts the error where the disk has sound of its own. -> cost, volume, samples."""
    n_ = len(seg); T = np.arange(n_ + 1) / 48000 * CPU / TU; m = int(T[-1]) + 2; ix = ((np.arange(m) * F / 65536) % L).astype(int); O = np.zeros((m + 1, L)); O[np.arange(m) + 1, ix] = v; C = np.cumsum(O, 0); i = T.astype(int).clip(0, m - 1); fr = (T - i)[:, None]
    A = np.diff(C[i] * (1 - fr) + C[i + 1] * fr, axis=0) * 48000 / CPU * TU; A = A - A.mean(0); d = seg - seg.mean(); H = np.hanning(n_)[:, None]; f = np.fft.rfftfreq(4096, 1 / 48000); top_ = int(np.searchsorted(f, BE[-1])) + 2; lo = np.interp(BE, f, np.arange(len(f)))
    FA = np.fft.rfft(A * H, 4096, axis=0)[:top_].T; F1 = np.fft.rfft(H[:, 0] * seg.mean(), 4096)[:top_]
    def bands(X):
        c = np.concatenate([np.zeros((len(X), 1)), np.cumsum(np.abs(X) ** 2, 1)], 1); j = lo.astype(int).clip(0, top_ - 2); r = lo - j; return np.diff(c[:, j] * (1 - r) + c[:, j + 1] * r, axis=1)      # as bandp
    P = bandp(seg); tot = P.sum() + 1e-9; e0 = (seg ** 2).sum() + 1e-9; hi = BE[:-1] > 2000; s = np.array(s, float); g2 = (A ** 2).sum(0); e = A @ (s - 8) - d; X = (s - 8) @ FA + F1
    cost = lambda E, X: .5 * E / e0 + ((np.sqrt(bands(X)) - np.sqrt(P)) ** 2).sum(1) / tot + hush * np.maximum(0, bands(X) - 2 * P)[:, hi].sum(1) / tot
    best = float(cost(np.array([(e ** 2).sum()]), X[None])[0]); used = np.flatnonzero(np.bincount(ix, minlength=L)); g = np.repeat([1.0, -1.0], len(used)); J = np.tile(used, 2)
    for _ in range(steps_):
        c = cost((e ** 2).sum() + 2 * g * (e @ A)[J] + g2[J], X + g[:, None] * FA[J]) + np.where((s[J] + g < 0) | (s[J] + g > 15), 1e9, 0); k = int(c.argmin())
        if c[k] >= best * .999: break
        best = float(c[k]); s[J[k]] += g[k]; e = e + g[k] * A[:, J[k]]; X = X + g[k] * FA[J[k]]
    return best, v, [int(z) for z in s]
def search(seg, a, p, most, only=None, hush=30, fix=0):
    """Tries waveform lengths, turns per waveform and pitches, with and without the highs put back, each as the chip would really play it (4 bits, a value
    every 60 CPU cycles), and keeps the one nearest the disk. Sound above 2 kHz that the disk does not have counts `hush`-fold: it is heard as static."""
    n_ = len(seg); P = bandp(seg); tot = P.sum() + 1e-9; e0 = (seg ** 2).sum() + 1e-9; hi = BE[:-1] > 2000; T = np.arange(n_ + 1) / 48000 * CPU / TU; m = int(T[-1]) + 2; best = None; r = []
    for L in (only or [x for x in (32, 40, 48, 56, 64) if x <= most]):
        for n in (1, 2, 3, 4):
            if L / n < 14: continue
            q = [(fold(seg, a, k * p * (TU / 2) * (L / 32) / n, L, 0.0)[1], k) for k in np.arange(.60, 1.70, .006)]; q.sort(); r += [(z, L, n, k) for z, k in q[:3]]
    r.sort(); r = r[:24]; pool = []
    if most > 64:                                    # exactly one step per chip update: no jitter from steps falling between updates, the main static of high steady sounds
        r += sorted((fold(seg, a, 65536, L, 0.0)[1], L, 0, 0) for L in range(20, most + 1, 4))[:4]
    for _, L, n, k in r:
        F = int(min(0x3FFFF, round(k * p * (TU / 2) * (L / 32) / n))) if n else 65536; w0 = fold(seg, a, F, L, 0.0)[0]
        for w in (w0, fill(w0, seg, F, L)):
            v, s = quant(w)
            if not v: continue
            o = (np.array(s)[((np.arange(m) * F / 65536) % L).astype(int)] - 8.0) * v; c = np.concatenate([[0], np.cumsum(o)]); z = np.diff(np.interp(T, np.arange(m + 1), c)) * 48000 / CPU * TU; z = z - z.mean() + seg.mean(); Z = bandp(z)
            cost = .5 * ((z - seg) ** 2).sum() / e0 + ((np.sqrt(Z) - np.sqrt(P)) ** 2).sum() / tot + hush * np.maximum(0, Z - 2 * P)[hi].sum() / tot
            pool.append((cost, F, L, v, s))
            if best is None or cost < best[0]: best = (cost, dict(vol=v, F=[F], wave=(L, s), zero=True, left=cost, fine=rest(w, s, v)))
    for _, F, L, v, s in sorted(pool, key=lambda z: z[0])[:fix]:
        for v2 in {v, min(15, v + 1), min(15, v + 3)}:
            c, v2, s2 = polish(seg, F, L, v2, s if v2 == v else [int(z) for z in np.clip(np.round((np.array(s) - 8.0) * v / v2 + 8), 0, 15)], hush)
            if c < best[0]: best = (c, dict(vol=v2, F=[F], wave=(L, s2), zero=True, left=c))
    return best[1] if best else dict(vol=0, F=[int(p * (TU / 2))], wave=(32, [8] * 32), zero=True, left=0)
def rest(w, s, v): return [int(z) for z in np.clip(np.round(np.asarray(w) - (np.array(s) - 8.0) * v) + 8, 0, 15)]      # what 4-bit rounding cut off, for a second voice at volume 1
def quant(w):
    pk = np.abs(w).max(); v = int(np.clip(np.ceil(pk / 7.4), 1, 15)) if pk > .35 else 0
    return v, [int(z) for z in np.clip(np.round(w / max(v, 1) + 8), 0, 15)]
def convert(clip, mode):
    """mode ending in /2: for only TWO channels switched on ($7F = $10): the chip renews each twice as often. Pitch values and volumes come out halved; every frame says ch=2."""
    global TU; TU = 30 if mode.endswith('/2') else 60
    try:
        st = _one(clip, mode.removesuffix('/2'))
        if TU == 30:
            for f in st: f['ch'] = 2
        return st
    finally: TU = 60
def _one(clip, mode):
    mellow = mode[0] == 'm' and mode[:3] != 'mix'; mode = mode[1:] if mellow else mode; fine = mode.endswith('n'); mode = mode.rstrip('n').replace('o', '') if fine else mode; parts = int(mode[0]) if mode[0].isdigit() else 1; mode = mode.lstrip('123456789') if parts > 1 or mode[0] == '1' else mode
    """clip: a disk effect with chip readings. -> list of frames."""
    fix = 5 if 'o' in mode else 0; mode = mode.replace('o', ''); hush = 30 if 'q' in mode else 8; band = 'b' in mode; hf = 'h' in mode; qn = 'q' in mode; mode = mode.replace('q', ''); gf, rd, cl = 'g' in mode, 'r' in mode, 'c' in mode; mode = mode.replace('g', '').replace('r', '').replace('c', ''); now = 'i' in mode.replace('mix', ''); mode = mode.replace('mix', 'm!').replace('i', '').replace('m!', 'mix').replace('b', '').replace('h', ''); fr = frames_of(clip); ps = [c[c[:, 2] > 0, 1] for _, _, c, _ in fr]; top = float(np.percentile(np.concatenate(ps), 90)) * CPU / 65536 / 64 if sum(map(len, ps)) else 0
    scale = SCALE * (TU / 60); x = Q.hp(clip['audio'].astype(float)) * scale; x = lowered(x) if mellow else x; out = []; ph = 0.0; k = 9; L = 0
    if mode[0] == 'y': Y = int(mode[1:]); mode = 's9'; band = True
    else: Y = 0
    if mode[0] in 'psexafd': k = int(mode[1:])
    elif mode[0] in 'wv': L = int(mode[1:])
    else: L = 64      # mix, mixs
    S64 = mode[0] == 's' or mode == 'mixs'; LF = 32
    if mode[0] in 'fd': hi_ = max(float(c[c[:, 2] > 0, 1].max()) for _, _, c, _ in fr if (c[:, 2] > 0).any()); LF = max(8, min(64, int(0x3FFFF * 32 / (TU / 2) / hi_) // 4 * 4))
    last = None; rcache = {}; scache = {}
    for a, b, c, w in fr:
        if mellow and (c[:, 2] > 0).any(): h_ = c[c[:, 2] > 0, 1].mean() * CPU / 65536 / 64; X_ = np.fft.rfft(w); X_[1:] /= np.sqrt(1 + (np.arange(1, 33) * h_ / 2000) ** 2); w = tuple(int(z) for z in np.clip(np.round(np.fft.irfft(X_, 64)), 0, 63))
        w = tuple(soft(w, top)) if band else w
        if not len(c) or c[:, 2].max() <= 0: out.append(dict(vol=0, F=[flat(last['F'][-1]) if last else 0], wave=None, zero=False)); continue
        gain = float((c[:, 2].clip(0, 32) * MV[c[:, 5].astype(int)]).mean()); on = c[c[:, 2] > 0]; p = on[:, 1].mean(); u = None
        hz = 0; swing = float(np.percentile(on[:, 1], 95) - np.percentile(on[:, 1], 5)) / max(p, 1)
        if len(on) > 40 and swing > .02: z = np.interp(np.arange(on[0, 0], on[-1, 0], 1e-4), on[:, 0], on[:, 1]); X = np.abs(np.fft.rfft((z - z.mean()) * np.hanning(len(z)))); hz = float(np.fft.rfftfreq(len(z), 1e-4)[X.argmax()])
        if mode[0] == 'v':
            U = []; ph = 0.0
            for i in range(parts):                   # several new waveforms a frame
                s_, e_ = a + i * FRAME / parts / CPU, a + (i + 1) * FRAME / parts / CPU; q = on[(on[:, 0] >= s_) & (on[:, 0] < e_)]
                U.append(search(x[int(s_ * 48000):int(e_ * 48000)], s_, q[:, 1].mean(), L, hush=hush, fix=fix) if len(q) > 2 else dict(vol=0, F=[int(p * (TU / 2))], wave=(32, [8] * 32), zero=True, left=0))
            u = dict(U[0], parts=U) if parts > 1 else U[0]
        elif L and (mode[0] == 'w' or hz > 150):
            seg = x[int(a * 48000):int(b * 48000)]; best = None; ph = 0.0      # the driver restarts the waveform here
            for n in (1, 2, 3, 4):
                if L / n < (32 if qn else 16): continue
                for q in np.arange(.80, 1.25, .004) * p:
                    F = q * (TU / 2) * (L / 32) / n; wv, res = fold(seg, a, F, L, ph)
                    if best is None or res < best[0]: best = (res, F, wv)
            res, F, wv = best; F = int(min(0x3FFFF, round(F))); wv = fold(seg, a, F, L, ph)[0]; wv = fill(wv, seg, F, L) if gf else wv; v, s = quant(wv); s = shaped(wv / max(v, 1) + 8, F, s) if rd and v else s; u = dict(vol=v, F=[F], wave=(L, s), zero=True, left=res)
        if u is None:
            v = gain * LEVEL * (TU / 60) / 32 * (2 if hf else 1); E = mode[0] == 'e'; at = jumps(a, c, k) if mode[0] in 'ad' else None; F = slots(a, c, k, 60 if S64 else 15 if E else 30 * LF / 32, now, at); 
            if mode[0] in 'xa': G2 = slots(a, c, k, 15, now, at); F = [(f, 32) if f < 0x3FFFF else (g, 16) for f, g in zip(F, G2)]
            u = dict(vol=min(15, int(v + .5)) or int(v > .2), F=F, wave=(64, half(full(w)) if hf else full(w)) if S64 else (16, half(tiny(w)) if hf else tiny(w)) if E else (32, half(plain(w)) if hf else plain(w)), zero=False)
            if mode[0] in 'xa': m16 = steps(soft(w, 4000), 16); u['wave2'] = [int(z) for z in np.clip(np.round(m16), 0, 15)]      # up there only 3 harmonics fit under the N163's update rate
            if mode[0] in 'fd' and not rd: q_ = [int(z) for z in np.clip(np.round(steps(w, LF)), 0, 15)]; u['wave'] = (LF, half(q_) if hf else q_)
            if rd:
                n_ = 64 if S64 else 16 if E else LF
                if w not in rcache: rcache[w] = rounded(w, n_, top)
                u['wave'] = (n_, rcache[w])
        if Y and swing < .01 and 'left' not in u and u['vol']:
            y = scache.setdefault((w, round(p), u['vol']), 0) or steady(w, p * CPU / 65536 / 64, Y, (u['vol'], gain * LEVEL * (TU / 60) / 32), fine); scache[w, round(p), u['vol']] = y
            if y: u = dict(vol=u['vol'], F=[y[3]], wave=tuple(y[:2]), zero=False, **(dict(fine=y[2]) if fine else {}))
        if mode[0] in 'ad' and 'left' not in u: u['at'] = at
        if fine and 'left' not in u and 'fine' not in u and mode[0] in 'ps':
            n_ = u['wave'][0]; g_ = max(gain, 0) * LEVEL * (TU / 60) / 32; t_ = (np.array(steps(w, n_)) - 8) * g_; v_ = max(1, u['vol'])      # what both channels together should play
            s_ = np.clip(np.round(t_ / v_), -8, 7); u['wave'] = (n_, [int(z) + 8 for z in s_]); u['fine'] = [int(z) for z in np.clip(np.round(t_ - s_ * v_) + 8, 0, 15)]
            if rd: u['fine'] = [int(z) for z in shaped(t_ - s_ * v_ + 8, float(np.median([flat(z) for z in u['F']])), u['fine'])]      # rn: the error that is still left goes where it is heard least
        for g in u.get('parts', [u]) + [u]:
            if not fine: g.pop('fine', None)
            elif 'fine' not in g: g['fine'] = [8] * g['wave'][0]
        Ln = u['wave'][0]; e = u.get('at', edges(len(u['F']))) + [FRAME]; ph = (ph + sum(f * (y - s_) / TU / 65536 for f, s_, y in zip([flat(z) for z in u['F']], e, e[1:]))) % Ln
        out.append(u); last = u
    while out and out[-1]['vol'] == 0: out.pop()
    if cl: join(out)
    prev = None
    for u in out:                                      # a waveform is stored only when it changes
        if 'parts' in u: prev = None; continue
        if (u['wave'], u.get('fine')) == prev: u['wave'] = None
        elif u['wave']: prev = (u['wave'], u.get('fine'))
    return out + [dict(vol=0, F=[0], wave=None, zero=False)]
SCALE = None
def calibrate():
    """Mesen's output for one disk step, measured once: a square wave on the disk chip, then divided by its size."""
    global SCALE; SCALE = 32768 / (20 * MIX) * UNIT; return SCALE
MIX = 4.0       # its mixer: (disk steps) x 20 x 4, 16-bit
# ---- the same stream without an emulator: the player's register writes, timed as it makes them, through chip.py (proven against Mesen by check_chip.py)
def writes(st):
    """-> list of (CPU cycle, register, value) from the start of the sound; channel 8, and channel 7 for the `fine` part."""
    on = (st[0].get('ch', 4) - 1) << 4; W = [(0, 0x7F, on), (4, 0x77, 0)]; buf = 0; addr = 0; L = 32; duo = any(g.get('fine') for f in st for g in (f.get('parts') or [f])); fine = [8] * 32 if duo else None; lock = False
    for i, f in enumerate(st):
        P = f.get('parts') or [f]
        for j, g in enumerate(P):
            t = i * FRAME + j * FRAME // len(P) + 200; two = any(isinstance(F, tuple) for F in g['F'])
            if g['wave']:
                L, s = g['wave']; buf = 0 if L > 96 or two or 'fine' in g else buf ^ 0x60; addr = buf; by = [s[k] | s[k + 1] << 4 for k in range(0, L, 2)]
                if two: by += [0] * (32 - len(by)) + [g['wave2'][k] | g['wave2'][k + 1] << 4 for k in range(0, 16, 2)]
                fine = g.get('fine')
                if fine: by += [fine[k] | fine[k + 1] << 4 for k in range(0, L, 2)]
                for k, v in enumerate(by): W.append((t + 14 * k, addr // 2 + k, v))
                t0 = t; t += 14 * len(by)
            q = [F if isinstance(F, tuple) else (F, L) for F in g['F']]; e = g.get('at', edges(len(q))); base = i * FRAME + j * FRAME // len(P) + 200 + 14 * 32
            for n, ((F, l), o) in enumerate(zip(q, e)):
                c = base + o; a = addr + 64 if two and l == 16 else addr; r = {0: F & 255, 2: F >> 8 & 255, 4: F >> 16 & 3 | (256 - l) & 0xFC, 6: a}
                if n == 0:
                    if g['zero']: r.update({1: 0, 3: 0, 5: 0})
                    r[7] = on | g['vol']
                if not fine:
                    for k, (z, v) in enumerate(sorted(r.items())): W.append((c + 14 * k, 0x78 + z, v))
                if fine:                              # the second channel right behind the first, register by register, so that the two stay in step
                    r2 = {**{k: r[k] for k in (0, 2, 4)}, 6: a + L}
                    if n == 0: r2[7] = 0x31 if g['vol'] else 0x30      # bits 4-6 count only in channel 8's own register
                    if n == 0 and (g['zero'] or not lock): r.update({1: 0, 3: 0, 5: 0}); r2.update({1: 0, 3: 0, 5: 0}); lock = True; W += [(c - 100 + 15 * k, z, 0) for k, z in enumerate((0x78, 0x70, 0x7A, 0x72, 0x7C, 0x74))]      # stand still while the positions are set
                    o_ = [k for k in (1, 3, 5, 6, 0, 2, 4, 7) if k in r]
                    for k, z in enumerate(o_): W += [(c + 30 * k, 0x78 + z, r[z]), (c + 30 * k + 15, 0x70 + z, r2[z])]      # exactly 15 cycles later: that is when the chip serves channel 7
    W.sort(key=lambda w: w[0]); bad = two_voices.slips(W); assert not bad, 'the two voices could slip: ' + '; '.join(bad[:3]); return W
def simulate(st, secs, rounded=False):
    """-> a clip like Mesen's, with the audio the chip gives."""
    n = int(secs * 60); T = np.arange(K.T0 + n + 1) * FRAME; W = [(0, 0x10000 + r, 0) for r in range(128)] + [(1, 0x1007F, 0x30)] + [(int(T[K.T0]) + c, 0x10000 + r, v) for c, r, v in writes(st)]
    cap = dict(ticks=T, writes=W, chip=np.zeros((0, 6)), kind='n163', audio=np.zeros(int(T[-1] / CPU * 48000) + 10, np.float32), sr=48000); c = M.clip(cap, K.T0, K.T0 + n); c['audio'] = chip.replay(cap, K.T0, K.T0 + n, rounded) * .29; return c
# ---- the N163 player: an NSF that plays streams on channel 8 (four channels on), pitch refreshes timed as the cartridge's timer would do them
GAP = 210      # CPU cycles from one waveform's registers to the next one's, without the wait and the copying (measured)
def player(streams, start_at=0, auto=False, cart=False):
    """streams: list of frame lists -> NSF bytes; tick t of the play routine starts stream i when $FB = i + 1 is written before it."""
    from asm6502 import assemble
    data = bytearray(); start = []; D0 = 0x1000
    if any(f.get('ch', 4) != 4 for st in streams for f in st): raise SystemExit('this player keeps four channels on; /2 ways are only simulated so far')
    if any(f.get('fine') for st in streams for f in st): raise SystemExit('this player has one voice; two-voice sounds (modes ending in n) are played by two_voices.py')
    for st in streams:
        page = lambda: D0 + len(data); addr = 0; L = 32
        if page() & 0xFFF: data.extend(b'\0' * (-len(data) & 0xFFF))
        start.append(page() >> 12); buf = 0
        recs = [z for f in st for z in ([(g, j + 1 < len(f['parts']), len(f['parts'])) for j, g in enumerate(f['parts'])] if 'parts' in f else [(f, False, 1)])]
        for n_, (f, more, np_) in enumerate(recs):
            wv = b''
            if f['wave']: L, s = f['wave']; buf = 0 if L > 96 or any(isinstance(F, tuple) for F in f['F']) else buf ^ 0x60; wv = bytes(s[i] | s[i + 1] << 4 for i in range(0, L, 2)); addr = buf
            two = any(isinstance(F, tuple) for F in f['F']); a16 = addr + 64      # xK: the 16-step version sits 32 bytes further on
            if wv and two: t = f['wave2']; wv = wv.ljust(32, b'\0') + bytes(t[i] | t[i + 1] << 4 for i in range(0, 16, 2))
            q = [F if isinstance(F, tuple) else (F, L) for F in f['F']]
            e = f.get('at', edges(len(q))) + [0]; wt = [max(1, min(255, round((y - x - 118) / 104))) for x, y in zip(e, e[1:])]
            if more: wt = [max(1, round((FRAME / np_ - GAP - 16 * (len(recs[n_ + 1][0]['wave'][1]) // 2)) / 104))]      # until the next waveform of this frame
            r = bytes([(0xB0 if more else 0x30) | f['vol'], len(q) | (0x80 if f['zero'] else 0)]) + b''.join(bytes([F & 255, F >> 8 & 255, F >> 16 & 3 | (256 - l) & 0xFC, a16 if two and l == 16 else addr, t_]) for (F, l), t_ in zip(q, wt)) + bytes([a16 if two and q[0][1] == 16 else addr, addr // 2 | 0x80, len(wv)]) + wv
            if (page() & 0xFFF) + len(r) + 2 > 0xFFF: data.append(0xFF); data.extend(b'\0' * (-len(data) & 0xFFF))
            data.append(len(r) + 1); data.extend(r)
        data.append(0)
    # record: length, volume, n (+$80 = waveform position to 0), n x (lo mid hi wave-start, wait before the next), wave start, RAM address, bytes, wave
    src = '''
init:
  LDA #$80
  STA $F800
  LDX #$80
  LDA #$00
i0:
  STA $4800
  DEX
  BNE i0
  STA $00FA
  STA $00FB
  LDA #$7F
  STA $F800
  LDA #$30
  STA $4800
  LDA #AUTO
  STA $00FB
  RTS
play:
  LDA $00FB
  BEQ run
  TAX
  LDA TAB,X
  STA $00FC
  STA $5FF9
  LDA #$00
  STA $00FB
  STA $00F0
  LDA #$90
  STA $00F1
  LDA #$01
  STA $00FA
  LDX #$79
  JSR zero
  LDX #$7B
  JSR zero
  LDX #$7D
  JSR zero
  LDA #$7D
  STA $F800
  LDA #START
  STA $4800
run:
  LDA $00FA
  BNE go
  RTS
go:
  LDY #$00
  LDA ($F0),Y
  BNE go1
  STA $00FA
  LDA #$7F
  STA $F800
  LDA #$30
  STA $4800
  RTS
go1:
  CMP #$FF
  BNE go2
  INC $00FC
  LDA $00FC
  STA $5FF9
  LDA #$00
  STA $00F0
  LDA #$90
  STA $00F1
  JMP go
go2:
  STA $00F2
  INY
  LDA ($F0),Y
  STA $00F9
  AND #$7F
  STA $00F3
  INY
  LDA ($F0),Y
  STA $00F7
  AND #$7F
  STA $00F4
  STA $00F5
  ASL
  ASL
  ADC $00F4
  ADC #$03
  TAY
  LDA ($F0),Y
  STA $00F6
  INY
  LDA ($F0),Y
  STA $F800
  INY
  LDA ($F0),Y
  BEQ nowave
  TAX
  INY
wl:
  LDA ($F0),Y
  STA $4800
  INY
  DEX
  BNE wl
nowave:
  LDA $00F7
  BPL keep
  LDY #$03
  LDA #$F8
  STA $F800
  LDA ($F0),Y
  STA $4800
  INY
  LDA #$00
  STA $4800
  LDA ($F0),Y
  STA $4800
  INY
  LDA #$00
  STA $4800
  LDA ($F0),Y
  STA $4800
  INY
  LDA #$00
  STA $4800
  LDA ($F0),Y
  STA $4800
  INY
  LDA $00F3
  STA $4800
  LDA ($F0),Y
  STA $00F8
  INY
  JMP volset
keep:
  LDY #$03
  JSR pitch
  LDA #$7F
  STA $F800
  LDA $00F3
  STA $4800
volset:
  DEC $00F5
  BEQ done
  LDX $00F8
  JSR wait
more:
  JSR pitch
  DEC $00F5
  BEQ done
  LDX $00F8
  JSR wait
  JMP more
done:
  CLC
  LDA $00F0
  ADC $00F2
  STA $00F0
  LDA $00F1
  ADC #$00
  STA $00F1
  LDA $00F9
  BPL ret
  LDX $00F8
  JSR wait
  JMP go
ret:
  RTS
pitch:
  LDA #$78
  STA $F800
  LDA ($F0),Y
  STA $4800
  INY
  LDA #$7A
  STA $F800
  LDA ($F0),Y
  STA $4800
  INY
  LDA #$7C
  STA $F800
  LDA ($F0),Y
  STA $4800
  INY
  LDA #$7E
  STA $F800
  LDA ($F0),Y
  STA $4800
  INY
  LDA ($F0),Y
  STA $00F8
  INY
  RTS
zero:
  STX $F800
  LDA #$00
  STA $4800
  RTS
wait:
  LDA #$0E
w1:
  SEC
  SBC #$01
  BNE w1
  DEX
  BNE wait
  RTS
TAB:
  .byte 0,''' + ','.join(map(str, start)) + '\n'
    if cart: return src, bytes(data)                 # for versions_rom.py
    code, lab = assemble(src, 0x8000, dict(START=start_at, AUTO=int(auto))); assert len(code) < 0x1000
    w = lambda z: bytes([z & 255, z >> 8]); h = b'NESM\x1a\x01\x01\x01' + w(0x8000) + w(lab['init']) + w(lab['play']) + bytes(96) + w(16639) + bytes([0, 1, 0, 0, 0, 0, 0, 0]) + w(20000) + bytes([0, 0x10]) + bytes(4); assert len(h) == 128
    return h + code.ljust(0x1000, b'\0') + bytes(data) + b'\0' * (-len(data) & 0xFFF), lab['play']
def render(key, streams, secs, tag, start_at=0):
    if any(f.get('ch', 4) != 4 for st in streams for f in st): return [simulate(st, secs) for st in streams]
    if any(f.get('fine') for st in streams for f in st): return two_voices.play(streams, secs, K.CACHE / f'two_{tag}_{key}.nes')[0]
    p = K.CACHE / f'n163_{tag}_{key}_{start_at}.nsf'; b, play = player(streams, start_at); p.write_bytes(b); n = int(secs * 60); res = []
    for i in range(len(streams)): c = K.cached('n163', p, M.capture, ticks=K.T0 + n, hook=play, chip='n163', pokes=((K.T0, 0xFB, i + 1),)); res.append(M.clip(c, K.T0, K.T0 + n))
    return res
def size(st): return sum(2 + 3 * len(f['F']) + (len(f['wave'][1]) // 2 if f['wave'] else 0) for f in st)
def _convert(a): calibrate(); return convert(*a)
def _sim(a): return simulate(*a)
def _score(a):
    it, D, c = a; d = [Q.prepare(x['audio']) for x in D]; b = Q.prepare(c['audio']); L = max(4800, Q.length(d[0])); g = Q.loud(d[0], L) - Q.loud(b, L); r = K.score(d, b, g)
    _, info = K.why(it, D[0], c, 0x78, r); f, o = K.verdict(it, D[0], c, 0x78, r, g, d, b, info.get('wobble_hz', 0) < 400); r['ear'] = o; return r
def _own(a): d = [Q.prepare(x) for x in a]; return max((Q.diff(d[0], z)['total'] for z in d[1:]), default=0)
def main():
    ap = argparse.ArgumentParser(); ap.add_argument('game'); ap.add_argument('--only'); ap.add_argument('--mesen', action='store_true', help='play the streams in Mesen instead of chip.py'); ap.add_argument('--why', action='store_true', help='list the faults of every mode'); ap.add_argument('--modes', default='p9,s9,s9b,s9bn,y96n,x18i,v64,2v64,3v64,4v64'); A = ap.parse_args(); G = importlib.import_module('games.' + A.game); modes = A.modes.split(',')
    only = A.only.split(',') if A.only else None; items = [i for i in G.ITEMS if (i['key'] in only if only else i['kind'] == 'fx')]; calibrate()
    keys = [i['key'] for i in items]; secs = {i['key']: i['secs'] for i in items}; names = {i['key']: i['name'] for i in items}
    with ThreadPoolExecutor(8) as ex, ProcessPoolExecutor(8) as px:
        D = dict(zip(keys, ex.map(lambda i: K.disk_run(G, i), items))); jobs = [(k, m) for k in keys for m in modes]
        S = dict(zip(jobs, px.map(_convert, [(D[k][0], m) for k, m in jobs])))
        R = dict(zip(jobs, ex.map(lambda j: render(j[0], [S[j]], secs[j[0]], f'{A.game}_{j[1]}')[0], jobs) if A.mesen else px.map(_sim, [(S[j], secs[j[0]]) for j in jobs])))
        r = dict(zip(jobs, px.map(_score, [(next(i for i in items if i['key'] == k), D[k], R[k, m]) for k, m in jobs]))); own = dict(zip(keys, px.map(_own, [[c['audio'] for c in D[k]] for k in keys])))
    print('N163 result against the disk in dB, total (tone / wobble / level) and bytes'); print('%-24s %5s ' % ('', 'disk') + ''.join('%-24s' % m for m in modes)); best = {}
    for k in keys:
        print('%-24s %5.1f ' % (k + ' ' + names[k], own[k]) + ''.join('%-24s' % ('%4.1f (%.1f/%.1f/%.1f) %d' % (r[k, m]['total'], r[k, m]['tone'], r[k, m]['wobble'], r[k, m]['level'], size(S[k, m]))) for m in modes))
        print('%30s ' % 'top / static / beat / faults' + ''.join('%-24s' % (('%+.1f' % r[k, m]['ear']['top'] if 'top' in r[k, m]['ear'] else 'drawn') + ' / %.0f / %.2f / %d' % (r[k, m]['ear']['static'], r[k, m]['ear']['beat'], len(r[k, m]['ear']['faults']))) for m in modes))
        if A.why: print('\n'.join(f"      {m}: {'; '.join(r[k, m]['ear']['faults']) or 'close'}" for m in modes))
        b = min(modes, key=lambda m: 2 * len(r[k, m]['ear']['faults']) + r[k, m]['total'] + size(S[k, m]) * 1e-5); best[k] = dict(faults=r[k, b]['ear']['faults'], mode=b, frames=S[k, b], score=r[k, b]['total'])
    p = M.WORK / f'{A.game}_streams.pkl'; old = pickle.loads(p.read_bytes()) if only and p.exists() else {}; pickle.dump({**old, **best}, open(p, 'wb'))      # --only replaces only those effects
    print('\nKept for each sound (%s):' % ('played in Mesen' if A.mesen else 'played in our simulation'))
    for k, v in best.items():
        f = [x.split(':')[0] for x in v['faults']]; print('  %-24s %-5s %4.1f dB  %s' % (k + ' ' + names[k], v['mode'], v['score'], 'good' if not f and v['score'] < 2 else 'check by ear' + (': ' + ', '.join(f) if f else '')))
    print('Saved in work/%s_streams.pkl%s. Run export.py %s for the files (again, if you did before).' % (A.game, ' (only these; the others are unchanged)' if only else ', in place of the last run', A.game)); return best
if __name__ == '__main__': main()

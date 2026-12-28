"""Which sounds of a cartridge port differ most from the disk, and why. Both sides are recorded in Mesen 2 (mesen.py), no window.
  ../../.venv/bin/python compare.py zelda2 "NAME=path/to/rom.nes" ["NAME2=other.nes" ...] [--only 02,60] [--music] [--lowpass 2000]
Prints a ranked list and writes a listening page, work/<game> listen.html (or "listen music"): disk, each ROM, and the converter's best result if convert.py has been run. See README.md."""
import argparse, hashlib, importlib, pickle, sys, json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
import chip, disk, measure as Q, mesen as M
CACHE = M.WORK / 'cache'; T0 = 20; FADE_CENTS = 150
def cached(tag, src, fn, **kw):
    CACHE.mkdir(parents=True, exist_ok=True); h = hashlib.sha1((M.HERE / 'mesen.py').read_bytes() + Path(src).read_bytes() + repr(sorted(kw.items())).encode()).hexdigest()[:20]; p = CACHE / f'{h}.pkl'
    if p.exists(): return pickle.loads(p.read_bytes())
    r = fn(src, **kw); p.write_bytes(pickle.dumps(r)); return r
def disk_run(G, it, solo='exp', step=60):
    """Effects are played four times in one run: each later play starts with whatever the chip kept from the one before, which shows how much
    the disk differs from itself. -> list of clips; only the first has chip readings."""
    d = {**G.DISK, **it['disk']}; CACHE.mkdir(parents=True, exist_ok=True); p = CACHE / f"{G.__name__.split('.')[-1]}_{it['key']}.nsf"; disk.nsf(p, G.IMAGE, d['base'] + d['load'], d['entry'], d['stub'], d.get('patch', ()))
    n = int(it['secs'] * 60); at = [T0]
    if it['kind'] == 'fx' and solo == 'exp':
        for gap in (37, 44, 52): at.append(at[-1] + n + gap)
    c = cached('disk', p, M.capture, ticks=at[-1] + n, hook=d['stub'] + 1, solo=solo, step=(step if it['secs'] <= 8 else 400) if solo == 'exp' else 0, chip_ticks=(T0 - 1, T0 + n), pokes=tuple((t, *x) for t in at for x in d['pokes']) + tuple((t + f, a, v) for t in at for f, a, v in d.get('later', ())))
    return [M.clip(c, t, t + n) for t in at]
def score(plays, b, gain):
    """Against every play of the disk; the middle result, so one lucky or unlucky wobble phase does not decide."""
    r = sorted((Q.diff(a, b, gain) for a in plays), key=lambda r: r['total']); return r[(len(r) - 1) // 2]
def cart_run(G, it, rom, solo='exp'):
    k = {**G.CART, **it['cart']}
    if hasattr(G, 'find_hook'): k['hook'] = G.find_hook(rom) or k['hook']
    n = int(it['secs'] * 60) + (900 if it['cart'].get('boot') else 0)      # 'boot': the game starts this song by itself after power on
    c = cached('cart', rom, M.capture, ticks=T0 + n, hook=k['hook'], restore=k['restore'], chip=k['chip'], solo=solo, inputs=tuple(k['inputs']), arm=k['arm'], pokes=tuple((T0, *x) for x in k['pokes']) + tuple((T0 + f, a, v) for f, a, v in k.get('later', ())), hold=tuple(k['hold']))
    a = 0 if k.get('boot') else T0; r = M.clip(c, a, T0 + n)
    if k['chip'] == 'n163' and solo == 'exp': r['model'] = chip.replay(c, a, T0 + n, True); r['exact'] = chip.replay(c, a, T0 + n)
    return r
def why(it, a, b, regs, r):
    """Plain-language causes, from the registers and chip readings (effects only)."""
    out = []; t, fa, va, dep = Q.trace(a, regs); tb, fb, vb, _ = Q.trace(b, regs); fb, vb = (np.interp(t, tb, z) for z in (fb, vb))      # both clips start at the sound call, so no shift: the start picked for the score may be a wobble cycle off
    on = (va > .03) & (vb > .03)
    if on.sum() < 100: return ['almost never sound at the same time'], {}
    k = 83; m = len(t) // k * k; R = lambda z: z[:m].reshape(-1, k); O = R(on).mean(1) > .8; ca = 1200 * np.log2(np.maximum(R(fa), 20) / 440); cb = 1200 * np.log2(np.maximum(R(fb), 20) / 440)
    ma, mb = 1200 * np.log2(R(fa).mean(1).clip(20) / 440), 1200 * np.log2(R(fb).mean(1).clip(20) / 440); off = float(np.median(np.abs(ma - mb)[O])) if O.any() else 0
    x = (fa - np.convolve(fa, np.ones(1000) / 1000, 'same'))[on] ; X = np.abs(np.fft.rfft(x * np.hanning(len(x)))); rate = float(np.fft.rfftfreq(len(x), 1 / 5000)[3:][X[3:].argmax()]); swing = float(np.percentile(fa[on], 95) - np.percentile(fa[on], 5))
    regsw = [(s, v) for s, a_, v in b['writes'] if a_ == 0x10000 + regs]; span = on.sum() / 5000; ticks = np.floor(np.array([s for s, _ in regsw]) * 60.1) if regsw else np.zeros(1); per = float(np.median(np.unique(ticks, return_counts=True)[1])); waves = len({v for s, a_, v in b['writes'] if a_ == 0x10000 + regs + 6})
    info = dict(pitch_cents=off, wobble_hz=rate, swing_hz=swing, updates=per)
    d = dep[va > .03]; hasw = d.max() > 0 and swing > 15
    if hasw and per * 60.1 < 2.5 * rate: out.append(f'disk wobbles the pitch {rate:.0f} times a second, the ROM sets the pitch {per * 60:.0f} times a second')
    if hasw:
        g = np.array([z.mean() for z in np.array_split(dep[:len(d) + 0], max(1, len(d) // k))]); fade = (np.abs(np.diff(g)) > .2) & (np.abs(np.diff(g)) < 8)
        info['fade'] = int(fade.sum())
        if fade.sum() >= 4:
            sel = O & (R(dep).max(1) > R(dep).min(1)); e = float(np.median(np.abs(ma - mb)[sel])) if sel.any() else 0; info['fade_cents'] = e
            out.append(f'disk fades the wobble depth {g.max():.0f} -> {g[-1]:.0f} over about {int(fade.sum())} frames, ' + (f'the ROM does NOT follow it (average pitch {e:.0f} cents off meanwhile)' if e > FADE_CENTS else f'the ROM follows it ({e:.0f} cents)'))
    wl = len({int(s_ * 60.1) for s_, a_, v in b['writes'] if 0x10000 <= a_ < 0x10040})
    if wl > 3: return [f'the ROM changes the waveform ({wl} times), so it may draw fast wobble into it: go by the score, pitch readings do not apply'] + [z for z in out if 'pitch' not in z], info
    if off > 40: out.append(f'average pitch off by {off:.0f} cents')
    if abs(r['secs'][0] - r['secs'][1]) > .06: out.append('sounds for %.2f s, disk %.2f s' % (r['secs'][1], r['secs'][0]))
    return out, info
# Pass marks. Decided by verdicts so far: top, same, static (with hiss). total and slide never decided one but catch gross faults. pulse, loud, bright, added are only noted.
# Set from Neon Parallax's NT Mini verdicts on Zelda II 1.1c (check_ear.py): what he called very close stays under them, what he rejected does not.
# The total may reach 4.5: Neon Parallax called blocked hit 'very close' but for its pitch at 3.8, so the total alone says little below that.
MARK = dict(total=4.5, top=1.0, slide=1.0, same=.3, pulse=.1, loud=2.0, bright=.2, added=-22.0, static=-40.0, hiss=5.0)
def verdict(it, a, b, regs, r, gain, pa, pb, slow):      # pa = prepared audio of every disk play
    """-> list of faults an ear would notice (empty = close), and the readings. slow = the disk's wobble is slow enough (under 400 a second) to be heard as pitch."""
    d = it['disk'].get('later', ()); o = Q.ear(a, b, pa, pb, regs, [0] + [f / 60.1 for f, _, _ in d] if d and it['kind'] == 'fx' else ()); o['loud'] += gain; f = []; N = []; h = lambda z: '%.1f half steps too %s' % (abs(z), 'low' if z < 0 else 'high')
    if 'top' in o and abs(o['top']) > MARK['top'] and slow: f.append('top pitch ' + h(o['top']) + ' (at its highest point %s)' % h(o['peak']))
    if 'same' in o and o['same'][1] - o['same'][0] > MARK['same']: f.append('repeats sound identical (likeness %.2f, disk %.2f): machine gun' % (o['same'][1], o['same'][0]))
    if o['slide'] > MARK['slide']: f.append('tones %.1f half steps away on average' % o['slide'])
    if o['pulse'][1][0] - o['pulse'][0][0] > MARK['pulse']: N.append('chopped %.0f times a second' % o['pulse'][1][1])
    if abs(o['loud']) > MARK['loud']: N.append('%.1f dB too %s' % (abs(o['loud']), 'quiet' if o['loud'] < 0 else 'loud'))
    c = o['bright'][1] / o['bright'][0] - 1
    if abs(c) > MARK['bright']: N.append('%.0f%% too %s' % (abs(c) * 100, 'dull' if c < 0 else 'bright'))
    B = np.geomspace(140, 11000, 24)
    import noise; L_ = max(4800, Q.length(pa[0])); z_ = noise.excess(pa[0], pb * 10 ** (gain / 20), L_, round(r['late'] * 48000)); o['noise'] = z_['total']; o['noise_now'] = z_['mean']
    if o['noise'] > 3: N.append('noise an ear hears behind it: %.1f sones for %.1f s' % (o['noise_now'], L_ / 48000))      # provisional: the spell Neon Parallax heard static in reads 3.7 to 7
    import faults; l_ = round(r['late'] * 48000); x_ = pb * 10 ** (gain / 20); x_ = x_[l_:] if l_ >= 0 else np.r_[np.zeros(-l_), x_]; x_ = np.pad(x_, (0, max(0, L_ - len(x_))))[:L_]; y_ = np.pad(pa[0], (0, max(0, L_ - len(pa[0]))))[:L_]
    o['faults'] = faults.read(y_, x_)
    if it['kind'] == 'fx': N += ['ear test: ' + w for w in faults.words(o['faults'])]      # the faults Neon Parallax named in Ear test 2
    if o['static'] > MARK['static'] or (o['hiss'] or 0) > MARK['hiss']: f.append('static: sound above 2 kHz that the disk does not have, %.0f dB under the whole, mostly near %d Hz; above 3.4 kHz %+.0f dB' % (-o['static'], B[14 + int(np.argmax(o['added_t'][14:]))], o['hiss'] or 0))
    if o['added'] > MARK['added'] and o['added'] > o['static'] + 3: N.append('false tones, %.0f dB under the whole, mostly near %d Hz' % (-o['added'], B[int(np.argmax(o['added_t'][:14]))]))
    if r['total'] > MARK['total']: f.append('total over %.1f dB' % MARK['total'])
    o['faults'] = f; o['notes'] = N; return f, o
def first(x): r = Q.rms(x, 96); return int(np.argmax(r > .1 * r.max())) * 96
def main():
    ap = argparse.ArgumentParser(); ap.add_argument('game'); ap.add_argument('roms', nargs='+'); ap.add_argument('--only'); ap.add_argument('--music', action='store_true'); ap.add_argument('--lowpass', type=float); ap.add_argument('--console', action='store_true', help='both sides through the lowpass of the NT Mini Noir'); ap.add_argument('--jobs', type=int, default=8); A = ap.parse_args()
    G = importlib.import_module('games.' + A.game); roms = [(r.split('=', 1) if '=' in r else (Path(r).stem[-24:], r)) for r in A.roms]; only = A.only.split(',') if A.only else None
    items = [i for i in G.ITEMS if (i['key'] in only if only else i['kind'] == ('music' if A.music else 'fx'))]; P = lambda c, d: (Q.console if A.console else lambda x: x)(Q.prepare(c['audio'], A.lowpass if d else None))
    parts = [(i, s) for i in items for s in (('exp', 'apu') if i['kind'] == 'music' else ('exp',))]      # music: the disk channel and the console's own channels apart
    with ThreadPoolExecutor(A.jobs) as ex:
        D = {(i['key'], s): ex.submit(disk_run, G, i, s) for i, s in parts}; C = {(n, i['key'], s): ex.submit(cart_run, G, i, p, s) for n, p in roms for i, s in parts}
        D = {k: f.result() for k, f in D.items()}; C = {k: f.result() for k, f in C.items()}
    da = {k: [P(a, 1) for a in v] for k, v in D.items()}; ca = {k: P(c, 0) for k, c in C.items()}; res = {}; silent = [k for k in da if not Q.length(da[k][0])]
    for i, s in parts:
        if i['cart'].get('boot'):                     # line up on the first sound of the console channels, then the same cut for both parts
            for n, _ in roms:
                if s == 'exp': x, y = da[i['key'], 'apu'][0], ca[n, i['key'], 'apu']; cut = first(y) - first(x); ca[n, i['key'], 'exp'] = Q.shift(ca[n, i['key'], 'exp'], cut); ca[n, i['key'], 'apu'] = Q.shift(y, cut)
    parts = [(i, s) for i, s in parts if (i['key'], s) not in silent]
    if not parts: sys.exit('the disk is silent for all of these')
    for n, _ in roms:
        for s in ('exp', 'apu'):
            q = [Q.loud(da[i['key'], s][0], (L := max(4800, Q.length(da[i['key'], s][0])))) - Q.loud(ca[n, i['key'], s], L) for i, t in parts if t == s and Q.length(ca[n, i['key'], s])]; g = float(np.median(q)) if q else 0.0
            for i, t in parts:
                if t == s: r = score(da[i['key'], s], ca[n, i['key'], s], g); r['gain'] = g; res[n, i['key'], s] = r
    own = {(i['key'], s): max((Q.diff(da[i['key'], s][0], x) for x in da[i['key'], s][1:]), key=lambda r: r['total'], default=None) for i, s in parts}
    rk = sorted(parts, key=lambda p: -max(res[n, p[0]['key'], p[1]]['total'] for n, _ in roms)); print('difference from the disk in dB: total (tone / wobble / level). "disk itself" = the most the disk differs from its own first play in three repeats'); print('%-36s %-20s' % ('', 'disk itself (most)') + ''.join('%-24s' % n for n, _ in roms))
    f = lambda r: '%4.1f (%.1f/%.1f/%.1f)' % (r['total'], r['tone'], r['wobble'], r['level']) if r else '-'
    rep = []
    for i, s in rk:
        k = i['key'], s; label = i['name'] + ({'exp': ' (disk channel)', 'apu': ' (console)'}[s] if i['kind'] == 'music' else ''); print('%-36s %-20s' % (i['key'] + ' ' + label, f(own[k])) + ''.join('%-24s' % f(res[(n,) + k]) for n, _ in roms)); c = {}
        if i['kind'] == 'fx' and len(D[k][0]['chip']):
            for n, _ in roms:
                w, info = why(i, D[k][0], C[(n,) + k], G.CART['n163_reg'], res[(n,) + k]); c[n] = w; g = res[(n,) + k]['gain']; f_, o = verdict(i, D[k][0], C[(n,) + k], G.CART['n163_reg'], res[(n,) + k], g, da[k], ca[(n,) + k], info.get('wobble_hz', 0) < 400); res[(n,) + k]['ear'] = o
                print('   %s %s: %s  [%s, loudness %+.1f dB, brightness %+.0f%%, static %.0f, false tones %.0f dB, tail %+.1f dB, beat match %.2f, above 3.4 kHz %+.0f dB (disk %.0f, here %.0f)]' % ('OFF  ' if f_ else 'close', n, ('; '.join(f_) or 'nothing over the marks') + ('. Also (marks no verdict has tested): ' + '; '.join(o['notes']) if o['notes'] else ''), 'top pitch %+.1f, average %+.1f half steps' % (o['top'], o['mean']) if 'top' in o else 'waveform drawn, pitch not readable', o['loud'], (o['bright'][1] / o['bright'][0] - 1) * 100, o['static'], o['added'], o['tail'], o['beat'], o['hiss'] or 0, o['hiss_disk'], o['hiss_port']))
                if w: print('      %s: %s' % (n, '; '.join(w)))
        rep.append((i, s, label, c))
    mute = [k for k, s in silent if s == 'exp' and any(i['key'] == k and i['kind'] == 'music' for i in items)]
    if mute: print('the disk channel is silent in: ' + ', '.join(mute))
    M.WORK.mkdir(exist_ok=True); pickle.dump(dict(res=res, own=own), open(M.WORK / f'{A.game} last.pkl', 'wb')); listen(A, roms, rep, res, own, da, ca); return G, roms, rep, res, own, da, ca
def listen(A, roms, rep, res, own, da, ca):
    """One row per sound, worst first, all players matched in overall loudness. The page and its sounds stay in work/ (game audio: never upload)."""
    import wave, html; tag = f"{A.game} listen{' music' if A.music else ''}"; d = M.WORK / tag; d.mkdir(exist_ok=True); rows = []; conv = {}
    pk = M.WORK / f'{A.game}_streams.pkl'
    if pk.exists() and not A.music:
        import convert; best = pickle.loads(pk.read_bytes()); G = importlib.import_module('games.' + A.game)
        for i, s, _, _ in rep:
            if i['key'] in best and s == 'exp':
                b = best[i['key']]; x = Q.prepare(convert.render(i['key'], [b['frames']], i['secs'], A.game + '_best')[0]['audio']); a = da[i['key'], s][0]; L = max(4800, Q.length(a)); g = Q.loud(a, L) - Q.loud(x, L); conv[i['key']] = x, g, score(da[i['key'], s], x, g)
    def save(name, x, L, pk):
        with wave.open(str(d / (name + '.wav')), 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(Q.SR); w.writeframes((np.clip(x[:L] * .5 / pk, -1, 1) * 32767).astype('<i2').tobytes())
        return f'<audio controls preload="none" src="{html.escape(tag)}/{html.escape(name)}.wav"></audio>'
    heads = ['Disk'] + [n for n, _ in roms] + (['Converter'] if conv else [])
    for i, s, label, c in rep:
        k = i['key'], s; a = da[k][0]; L = min(len(a), Q.length(a) + 14400); pk_ = np.abs(a).max() + 1e-9; cells = [save(f'{k[0]} {s} disk', a, L, pk_)]
        for j, (n, _) in enumerate(roms): r = res[(n,) + k]; cells.append(save(f'{k[0]} {s} rom{j}', Q.shift(ca[(n,) + k], round(r['late'] * Q.SR)) * 10 ** (r['gain'] / 20), L, pk_) + f"<br>{r['total']:.1f} dB")
        if k[0] in conv: x, g, r = conv[k[0]]; cells.append(save(f'{k[0]} {s} conv', x * 10 ** (g / 20), L, pk_) + f"<br>{r['total']:.1f} dB")
        rows.append(f'<tr><th>{html.escape(label)}<br><small>{k[0]}</small></th>' + ''.join(f'<td>{z}</td>' for z in cells) + '</tr>')
    (M.WORK / (tag + '.html')).write_text('<!doctype html><meta charset="utf-8"><title>' + tag + '</title><style>body{font:15px system-ui;margin:2em}td,th{padding:8px;text-align:left;border-bottom:1px solid #ccc}audio{width:230px}</style><h1>' + tag + '</h1><p>Worst match first. Lower dB is closer to the disk; repeats of the disk itself differ by up to about 1 dB.</p><table><tr><th></th>' + ''.join(f'<th>{html.escape(h)}</th>' for h in heads) + '</tr>' + ''.join(rows) + '</table>')
    print('listening page:', M.WORK / (tag + '.html'))
if __name__ == '__main__': main()

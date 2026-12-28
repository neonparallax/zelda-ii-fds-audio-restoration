"""Release patches (BPS) for FDS Audio, checked. usage: patches.py 1.0  -> builds/1.0/patches/"""
import sys, os, zlib, hashlib, importlib.util
sp = importlib.util.spec_from_file_location('bps', 'bps.py'); bps = importlib.util.module_from_spec(sp); sp.loader.exec_module(bps)
from make import OUTNAME
V = sys.argv[1]; B = os.environ.get('Z2_DIR') or f'builds/{V}'; D = f'{B}/patches'; os.makedirs(D, exist_ok=True)
rd = lambda p: open(p, 'rb').read(); van, rx = rd('vanilla.nes'), rd('redux_plain.nes'); mine = rd('redux.nes') if os.path.exists('redux.nes') else None
for lab, base, name in (('FDS Audio', van, 'FDS Audio'), ('Hybrid Audio', van, 'Enhanced Audio'), ('Redux FDS Audio', rx, 'Redux + FDS Audio'), ('Redux Hybrid Audio', rx, 'Redux + Enhanced Audio')):
    dst = rd(f'{B}/' + OUTNAME[lab].format(V)); p = bps.make_any(base, dst); f = f'{D}/Zelda II - {name} {V}.bps'
    assert bps.apply(base, p) == dst
    for wrong in [w for w in (van, van[16:], rx, rx[16:], mine, dst) if w is not None]:
        if wrong == base: continue
        try: bps.apply(wrong, p); sys.exit('accepted a wrong ROM')
        except AssertionError as e: assert 'wrong source' in str(e), e
    open(f, 'wb').write(p)
    print(f'{os.path.basename(f)}  {len(p)} bytes  base {zlib.crc32(base):08X}  result {zlib.crc32(dst):08X}  sha1 {hashlib.sha1(dst).hexdigest()}  OK, refuses 5 wrong ROMs')

# second route for players who put Redux's own options on first (Neon Parallax, 2026-12-24): copies the player's ROM, adds only our bytes, no ROM check
import vcdiff
os.makedirs(f'{D}/For Redux with options', exist_ok=True)
for lab in ('Redux FDS Audio', 'Redux Hybrid Audio'):
    dst = rd(f'{B}/' + OUTNAME[lab].format(V)); p = vcdiff.make(rx, dst); f = f"{D}/For Redux with options/Zelda II - {lab.replace('Redux', 'Redux +').replace('Hybrid', 'Enhanced')} {V} (after Redux options).xdelta"
    assert vcdiff.apply(rx, p) == dst
    if lab == 'Redux Hybrid Audio' and mine: assert vcdiff.apply(mine, p) == rd(f'{B}/' + OUTNAME['Redux Hybrid Audio (Neon Parallax)'].format(V))
    open(f, 'wb').write(p); print(os.path.basename(f), len(p), 'bytes  OK')

"""Rebuild every current Zelda II N163 variant from the source ROMs and print CRC32s.

usage: python3 make.py "0.9"          # -> builds/0.9/ (Pure, Hybrid, Redux Hybrid)
       python3 make.py "0.9" --keep   # also keep the intermediate ROMs in work/

Inputs (git-ignored copies in this folder; originals in ../Source ROMs/):
  vanilla.nes  Zelda II - The Adventure of Link (USA), headered
  lnb.fds      Link no Bouken - The Legend of Zelda 2 (Japan) (Rev 1)  CRC 3024CAD5
  redux.nes    Neon Parallax's Redux build (2023-07-25, Original Title, Custom Options), SHA-1 39007daf...

Chain (each script writes its output to this folder; make.py runs them in order):
  0.1  mapper conversion  = vanilla + builds/Zelda II - N163 Conversion 0.1.ips   (no script survives; the IPS is the source)
       + fds_write_fix (0.9; Daira's leftover disk write, also applied to the Redux base)
  0.3o build_v3o.py       bass (not in Pure: Z2_NOBASS=1) + square stand-ins + faster CHR switch
  0.4  build_v4.py        FDS area music (pure|hybrid)            Z2_FREE=0xB090
  0.5b build_v5b.py       FDS title music (PRG -> 256KB)
  0.8  build_v8.py        recorded title voice + FDS-channel sound effects
       needs disk_title.pkl (mkref.py), sfx_streams.pkl (mksfx.py) and sfx_streams_hybrid.pkl (mksfx_hybrid.py),
       all regenerated here.
  Pure only: build_v3o without bass, and build_pure.py last (the disk's sound requests, jingle, song end).
  Redux: build_redux_conv.py -> build_v3o (Z2_SKIPCHR=1) -> build_v4 hybrid (Z2_FREE_END=0xB780) -> v5b -> v8.
"""
import os, sys, glob, shutil, subprocess, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
PY = sys.executable
NAME = 'Zelda II - The Adventure of Link (N163 {}).nes'      # intermediates
OUTNAME = {'FDS Audio': 'Zelda II - The Adventure of Link (FDS Audio {}).nes',                # names: Neon Parallax, 2026-12-24 (were Pure and Hybrid)
           'Hybrid Audio': 'Zelda II - The Adventure of Link (Enhanced Audio {}).nes',
           'Redux FDS Audio': 'Zelda II - The Adventure of Link (Redux + FDS Audio {}).nes',
           'Redux Hybrid Audio': 'Zelda II - The Adventure of Link (Redux + Enhanced Audio {}).nes',
           'Redux Hybrid Audio (Neon Parallax)': 'Zelda II - The Adventure of Link (Redux 2023-07-25, Original Title, Custom Options + Enhanced Audio {}).nes'}
HYBRID_SFX = '02,04,40,80,60'          # Neon Parallax's Hybrid picks (2026-12-08): $02 = Clang B via sfx_streams_hybrid.pkl
HYBRID12_SFX = '04,40,80'         # 1.2: town text (1.2b) and the shield block (1.2c, no more Clang B) are the cartridge's again (Neon Parallax, 2026-12-26)
PURE_SFX = '02,04,08,10,20,40,80,C0,60'

# CRC32 of the current builds (0.9b Pure / Hybrid / Redux Hybrid). After a refactor that should
# not change a variant, its CRC must stay the same.
BLOCK_ONCE = True      # Test 1.2d, Neon Parallax's trial (both Hybrids): the shield block plays through instead of starting over every frame. False = 1.2c's, as on the cartridge
SPELL_B = True      # Test 1.1m, Neon Parallax's trial: the spell with only two channels on (Spell B). False = Spell A (1.1l's); nothing else to change
REFERENCE = {'FDS Audio': '826FF1D7', 'Hybrid Audio': 'A4C8E75F', 'Redux FDS Audio': '65265035', 'Redux Hybrid Audio': '2EEF3636', 'Redux Hybrid Audio (Neon Parallax)': '09E5C4CF'}   # Redux Hybrid = on plain Redux (public, new in 1.0); Pure = disk sound only since 2026-12-23 (build_pure.py); 61994C07 before | 0.9b (2026-12-22); 0.9: F11095D9 / B6970203 / 1BBA2193; 0.8: 9F21D80D / 23DEAF2B / 8EF38CBB


def crc(path):
    return '%08X' % zlib.crc32(open(path, 'rb').read())


def run(*args, env=None):
    e = dict(os.environ, **(env or {}))
    r = subprocess.run([PY, *args], env=e, capture_output=True, text=True)
    if "fast effects" in r.stdout: print("  " + next(l for l in r.stdout.splitlines() if "fast effects" in l))
    if r.returncode:
        sys.exit(f'FAILED: {" ".join(args)}\n{r.stdout}{r.stderr}')


def ips_apply(src, patch, out):
    sys.path.insert(0, HERE)
    import ips
    open(out, 'wb').write(ips.apply(open(src, 'rb').read(), open(patch, 'rb').read()))


def fds_write_fix(path):
    """0.9: the Daira code (bank 1 $9D6B) still does the disk version's self-modifying write STA $95E6
    (it changed a table byte in FDS RAM). On MMC1 that write hits ROM and does nothing; on the N163,
    $9000-$97FF is the CHR register for PPU $0800-$0BFF, so it maps garbage into 1KB of sprite tiles
    until the next area load (Death Mountain glitch, Neon Parallax 2026-12-20). Replaced by 3 NOPs = what the
    cartridge game always did. Applied to both conversion bases, so every variant gets it."""
    rom = bytearray(open(path, 'rb').read())
    pat = bytes.fromhex('A9F6D002A9F58DE695')
    i = rom.find(pat)
    assert i > 0 and rom.find(pat, i + 1) < 0, path
    rom[i + 6:i + 9] = b'\xEA\xEA\xEA'
    open(path, 'wb').write(rom)


def fast(version, wave=False, variants=False):
    """make.py "Test 1.1a" --fast: FDS Audio only, disk effects refreshed by the mapper 19 timer (nothing else is rebuilt)."""
    before = set(glob.glob('*.nes'))
    ips_apply('vanilla.nes', 'builds/Zelda II - N163 Conversion 0.1.ips', 'z2_n163_m1.nes'); fds_write_fix('z2_n163_m1.nes')
    run('mkref.py', '5000', 'disk_title.pkl'); run('mksfx.py'); run('mksfx_fast.py')
    W = {'Z2_WAVE': '1'} if wave else {}
    if wave and SPELL_B: W['Z2_SPELL2'] = '1'; os.environ['Z2_SPELL2'] = '1'
    if variants: W['Z2_VARIANTS'] = '1'         # the build that build_soundtest_fix.py reads
    if wave and not os.path.exists('waves_fit.pkl'): run('fitwaves.py')      # about 40 s, once: the drawn waveforms fitted to the disk recording
    if wave: run('mkwave.py')
    run('build_v3o.py', '6', '4', 'w3pure', env={'Z2_NOBASS': '1', **W})
    run('build_v4.py', 'pure', 'w4pure', env={'Z2_03': NAME.format('Test w3pure'), 'Z2_FREE': '0xB090'})
    run('build_v5b.py', NAME.format('w4pure'), 'w5pure')
    run('build_v8.py', NAME.format('w5pure'), 'w8pure', 'disk_title.pkl', 'sfx_streams.pkl', PURE_SFX, env={'Z2_FAST': '1', **W})
    run('build_pure.py', NAME.format('w8pure'), NAME.format('w9pure'))
    out = os.environ.get('Z2_DIR') or os.path.join('builds', version); os.makedirs(out, exist_ok=True); dst = os.path.join(out, OUTNAME['FDS Audio'].format(version))
    shutil.copyfile(NAME.format('w9pure'), dst); print(crc(dst), os.path.basename(dst))
    if wave and '--hybrid' in sys.argv:         # Hybrid Audio with the 1.1 effects: bass kept, paused during the spell (Neon Parallax, 2026-12-26); Clang B; the cartridge's town text
        assert SPELL_B; run('mksfx_hybrid.py')
        run('build_v3o.py', '6', '4', 'w3hybrid', env=W)
        run('build_v4.py', 'hybrid', 'w4hybrid', env={'Z2_03': NAME.format('Test w3hybrid'), 'Z2_FREE': '0xB090'})
        run('build_v5b.py', NAME.format('w4hybrid'), 'w5hybrid')
        run('build_v8.py', NAME.format('w5hybrid'), 'w8hybrid', 'disk_title.pkl', 'sfx_streams_hybrid.pkl', HYBRID12_SFX, env={'Z2_FAST': '1', 'Z2_BASS': '1', 'Z2_ONCE': '1' if BLOCK_ONCE else '0', **W})
        dst = os.path.join(out, OUTNAME['Hybrid Audio'].format(version)); shutil.copyfile(NAME.format('w8hybrid'), dst); print(crc(dst), os.path.basename(dst))
    if wave and '--redux' in sys.argv:          # both Redux versions and Neon Parallax's own Redux copy, with the same sounds as the two above (build_v8.py moves two small Redux routines out of the timer code's place)
        def save(k, w): dst = os.path.join(out, OUTNAME[k].format(version)); shutil.copyfile(NAME.format(w), dst); print(crc(dst), os.path.basename(dst))
        run('mksfx_hybrid.py')
        for src, t, k in (('redux_plain.nes', 'wx', 'Redux Hybrid Audio'), ('redux.nes', 'wg', 'Redux Hybrid Audio (Neon Parallax)')):
            if not os.path.exists(src): continue        # redux.nes = a build with options, not needed for the public patches
            base = f'{t}_base.nes'; run('build_redux_conv.py', env={'Z2_REDUX': src, 'Z2_REDUX_OUT': base}); fds_write_fix(base)
            run('build_v3o.py', '6', '4', f'{t}3', env={'Z2_M1': base, 'Z2_SKIPCHR': '1', **W})
            run('build_v4.py', 'hybrid', f'{t}4', env={'Z2_03': NAME.format(f'Test {t}3'), 'Z2_FREE': '0xB090', 'Z2_FREE_END': '0xB780'})
            run('build_v5b.py', NAME.format(f'{t}4'), f'{t}5')
            run('build_v8.py', NAME.format(f'{t}5'), f'{t}8', 'disk_title.pkl', 'sfx_streams_hybrid.pkl', HYBRID12_SFX, env={'Z2_FAST': '1', 'Z2_BASS': '1', 'Z2_ONCE': '1' if BLOCK_ONCE else '0', **W}); save(k, f'{t}8')
        run('build_v3o.py', '6', '4', 'wp3', env={'Z2_M1': 'wx_base.nes', 'Z2_SKIPCHR': '1', 'Z2_NOBASS': '1', **W})
        run('build_v4.py', 'pure', 'wp4', env={'Z2_03': NAME.format('Test wp3'), 'Z2_FREE': '0xA000', 'Z2_FREE_END': '0xAC09'})
        run('build_v5b.py', NAME.format('wp4'), 'wp5')
        run('build_v8.py', NAME.format('wp5'), 'wp8', 'disk_title.pkl', 'sfx_streams.pkl', PURE_SFX, env={'Z2_FAST': '1', **W})
        run('build_pure.py', NAME.format('wp8'), NAME.format('wp9'), env={'Z2_CHORDS': '0xB6C0', 'Z2_ROAR': '0xA7E0'}); save('Redux FDS Audio', 'wp9')
    for f in set(glob.glob('*.nes')) - before - {'vanilla.nes', 'redux.nes', 'redux_plain.nes'}: os.remove(f)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    if '--fast' in sys.argv or '--wave' in sys.argv: return fast(sys.argv[1], '--wave' in sys.argv, '--variants' in sys.argv)      # --wave: as --fast, with mkwave.py's waveform streams
    version, keep = sys.argv[1], '--keep' in sys.argv
    for f in ('vanilla.nes', 'lnb.fds', 'redux.nes', 'redux_plain.nes'):
        if not os.path.exists(f):
            sys.exit(f'missing {f}: copy it from ../Source ROMs/ (see the docstring)')
    before = set(glob.glob('*.nes'))

    # shared inputs
    ips_apply('vanilla.nes', 'builds/Zelda II - N163 Conversion 0.1.ips', 'z2_n163_m1.nes')
    fds_write_fix('z2_n163_m1.nes')
    run('mkref.py', '5000', 'disk_title.pkl')
    run('mksfx.py')
    run('mksfx_hybrid.py')            # Clang B for $02 -> sfx_streams_hybrid.pkl

    # vanilla-based Pure and Hybrid
    run('build_v3o.py', '6', '4', 'w3hybrid')
    run('build_v3o.py', '6', '4', 'w3pure', env={'Z2_NOBASS': '1'})      # Pure: no bass; the stand-ins stay (Neon Parallax, 2026-12-23: a bug fix)
    for mode in ('pure', 'hybrid'):
        env = {'Z2_03': NAME.format(f'Test w3{mode}'), 'Z2_FREE': '0xB090'}
        run('build_v4.py', mode, f'w4{mode}', env=env)
        run('build_v5b.py', NAME.format(f'w4{mode}'), f'w5{mode}')
    run('build_v8.py', NAME.format('w5pure'), 'w8pure', 'disk_title.pkl', 'sfx_streams.pkl', PURE_SFX)
    run('build_pure.py', NAME.format('w8pure'), NAME.format('w9pure'))     # the disk's sound requests
    run('build_v8.py', NAME.format('w5hybrid'), 'w8hybrid', 'disk_title.pkl', 'sfx_streams_hybrid.pkl', HYBRID_SFX)

    # Redux Hybrid (public, on plain Redux) and Neon Parallax's own copy (Redux + his six options)
    for src, t in (('redux_plain.nes', 'wx'), ('redux.nes', 'wg')):
        base = f'{t}_base.nes'
        run('build_redux_conv.py', env={'Z2_REDUX': src, 'Z2_REDUX_OUT': base})
        fds_write_fix(base)
        run('build_v3o.py', '6', '4', f'{t}3', env={'Z2_M1': base, 'Z2_SKIPCHR': '1'})
        run('build_v4.py', 'hybrid', f'{t}4',
            env={'Z2_03': NAME.format(f'Test {t}3'), 'Z2_FREE': '0xB090', 'Z2_FREE_END': '0xB780'})
        run('build_v5b.py', NAME.format(f'{t}4'), f'{t}5')
        run('build_v8.py', NAME.format(f'{t}5'), f'{t}8', 'disk_title.pkl', 'sfx_streams_hybrid.pkl', HYBRID_SFX)

    # FDS Audio on plain Redux: the disk songs go where the cartridge's own songs were ($A000-$AC08, never read in this version),
    # because Redux's menu code takes the space they use on the original game; two small routines move for the same reason
    run('build_v3o.py', '6', '4', 'wp3', env={'Z2_M1': 'wx_base.nes', 'Z2_SKIPCHR': '1', 'Z2_NOBASS': '1'})
    run('build_v4.py', 'pure', 'wp4', env={'Z2_03': NAME.format('Test wp3'), 'Z2_FREE': '0xA000', 'Z2_FREE_END': '0xAC09'})
    run('build_v5b.py', NAME.format('wp4'), 'wp5')
    run('build_v8.py', NAME.format('wp5'), 'wp8', 'disk_title.pkl', 'sfx_streams.pkl', PURE_SFX)
    run('build_pure.py', NAME.format('wp8'), NAME.format('wp9'), env={'Z2_CHORDS': '0xB6C0', 'Z2_ROAR': '0xA7E0'})

    out = os.path.join('builds', version)
    os.makedirs(out, exist_ok=True)
    finals = {'FDS Audio': 'w9pure', 'Hybrid Audio': 'w8hybrid', 'Redux FDS Audio': 'wp9', 'Redux Hybrid Audio': 'wx8', 'Redux Hybrid Audio (Neon Parallax)': 'wg8'}
    print(f'Zelda II FDS Audio {version}')
    for label, tmp in finals.items():
        dst = os.path.join(out, OUTNAME[label].format(version))
        shutil.copyfile(NAME.format(tmp), dst)
        c = crc(dst)
        note = '' if c == REFERENCE[label] else f'   (differs from current reference {REFERENCE[label]})'
        print(f'  {c}  {os.path.basename(dst)}{note}')

    # tidy intermediates
    made = set(glob.glob('*.nes')) - before - {'vanilla.nes', 'redux.nes', 'redux_plain.nes'}
    if keep:
        os.makedirs('work', exist_ok=True)
        for f in made:
            shutil.move(f, os.path.join('work', f))
    else:
        for f in made:
            os.remove(f)


if __name__ == '__main__':
    main()

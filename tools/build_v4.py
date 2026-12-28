"""Zelda II N163 0.4: FDS area music on top of 0.3 (bass + stand-ins).
usage: build_v4.py pure|hybrid VERSION
FDS song data (Link no Bouken Rev 1 overlays) is copied into bank 6, pitch indexes remapped to the NES
pitch table, tempo sets +$10. New song tables per area set; per-song FDS-style vibrato via a mode table."""
import sys, hashlib
import fdsmusic as fm
from asm6502 import assemble
MODE, VERSION = sys.argv[1], sys.argv[2]
import os
rom = bytearray(open(os.environ.get('Z2_03', 'Zelda II - The Adventure of Link (N163 Test 0.3).nes'), 'rb').read())
B6 = 16 + 6 * 0x4000
def rd(a): return rom[B6 + a - 0x8000]
ORIG = bytes(rom[B6:B6 + 0x4000])
def old(a): return ORIG[a - 0x8000]     # the cartridge's own songs, also after new data was written over them
def wr(a, data):
    o = B6 + a - 0x8000; rom[o:o + len(data)] = bytes(data)
cl = bytearray(fm.FS['CASTLE-L']['data']); e = fm.FS['ENDING-P']['data']; cl[0xD660 - 0xC000:0xD660 - 0xC000 + len(e)] = e
fm.FS['GREAT+END'] = {'data': bytes(cl), 'addr': 0xC000}
SETS = [('overworld', 'GROUND-0', 0xA000), ('town', 'TOWN-000', 0xA3CA), ('palace', 'CASTLE-0', 0xA62F), ('great', 'GREAT+END', 0xA936)]
if MODE == 'pure':
    CHOICE = {s: 'FFFFFFFF' for s, _, _ in SETS}
    VMODE = {s: 0xFF for s, _, _ in SETS}
else:
    CHOICE = {'overworld': 'NNNFNNNN',    # bit3 = FDS battle (picked in East Hyrule)
              'town':      'NFNNNNNN',    # town theme FDS (keeps NES vibrato)
              'palace':    'NNNNNNNN',    # boss = NES arrangement...
              'great':     'NNNNNNNN'}
    VMODE = {'overworld': 0x08, 'town': 0x00, 'palace': 0x08, 'great': 0x00}   # ...with FDS-style vibrato
REMAP = {0x34: 0x36, 0x36: 0x38, 0x38: 0x3A, 0x3A: 0x34}
def remap(b): n = b & 0x3E; return (b & ~0x3E & 0xFF) | REMAP.get(n, n)
FREE = int(os.environ.get('Z2_FREE', '0xB050'), 16); FREE_END = int(os.environ.get('Z2_FREE_END', '0xBF70'), 16); pc = FREE
assert FREE >= 0xAC09 or MODE == 'pure', 'only pure leaves the cartridge songs ($A000-$AC08) unused'
def alloc(n):
    global pc
    a = pc; pc += n; assert pc <= FREE_END, 'out of space'; return a
report = []
newbase = {}
for sname, fname, oldbase in SETS:
    d, songs, hdrs = fm.songset(fname); d = bytearray(d)
    used = [i for i, c in enumerate(CHOICE[sname]) if c == 'F']
    hmap = {}
    if used:
        need = {h for i in used for h in songs[i][1]}
        pitched, noise = set(), set()
        for h in need:
            H = hdrs[h]
            for k in ('A', 'B', 'C'):
                if H[k]: pitched |= set(range(*H[k]))
            if H['D']: noise |= set(range(*H['D']))
        # noise only tests note-bits for zero, and the remap keeps zero/nonzero and durations, so shared bytes are safe
        for i in pitched: d[i] = remap(d[i])
        rs = sorted({(min(r[0] for r in (hdrs[h][k] for k in 'ABCD') if r), max(r[1] for r in (hdrs[h][k] for k in 'ABCD') if r)) for h in need})
        merged = []
        for a, b in rs:
            if merged and a <= merged[-1][1]: merged[-1][1] = max(merged[-1][1], b)
            else: merged.append([a, b])
        reloc = []
        for a, b in merged:
            na = alloc(b - a); wr(na, d[a:b]); reloc.append((a, b, na))
        for h in need:
            H = hdrs[h]; p = H['ptr'] - 0xC000
            np_ = next(na + (p - a) for a, b, na in reloc if a <= p < b)
            hmap[('F', h)] = bytes([H['set'] + 0x10, np_ & 0xFF, np_ >> 8, H['o1'], H['o2'], H['o3']])
    # NES song lists
    nes = []
    for bit in range(8):
        i = old(oldbase + bit); lst = []
        while old(oldbase + i): lst.append(old(oldbase + i)); i += 1
        nes.append(lst)
        for h in lst: hmap[('N', h)] = bytes(old(oldbase + h + k) for k in range(6))
    # build merged table
    lists = []
    for bit in range(8):
        src = CHOICE[sname][bit]
        lists.append([(src, h) for h in (songs[bit][1] if src == 'F' else nes[bit])])
    hdr_keys = []
    for L in lists:
        for k in L:
            if hmap[k] not in [hmap[x] for x in hdr_keys]: hdr_keys.append(k)
    uniq_lists = []
    for L in lists:
        if L not in uniq_lists: uniq_lists.append(L)
    off = 8; list_off = {}
    for L in uniq_lists: list_off[tuple(L)] = off; off += len(L) + 1
    hoff = {}
    for k in hdr_keys: hoff[hmap[k]] = off; off += 6
    assert off <= 256, (sname, off)
    tbl = bytearray([list_off[tuple(L)] for L in lists])
    for L in uniq_lists: tbl += bytes(hoff[hmap[k]] for k in L) + b'\x00'
    for k in hdr_keys: tbl += hmap[k]
    nb = alloc(len(tbl)); wr(nb, tbl); newbase[oldbase] = nb
    report.append(f"{sname}: {CHOICE[sname]} table {len(tbl)} bytes @{nb:04X}")
# repoint engine table operands ($9B80-$9C74)
for a in range(0x9B80, 0x9C74):
    op = rd(a)
    if op in (0xB9,):
        t = rd(a + 1) | rd(a + 2) << 8
        for old, nb in newbase.items():
            if old - 1 <= t <= old + 5:
                n = nb + (t - old); wr(a + 1, [n & 0xFF, n >> 8])
vm = [VMODE['overworld'], VMODE['town'], VMODE['town'], VMODE['palace'], VMODE['palace'], VMODE['great'], 0, 0]
src = f'''
vibw:
  LDX $0707
  LDA VMODE,X
  AND $07FB
  BNE fdsvib
  JMP $9097
fdsvib:
  LDA $07E3
  CMP #$26
  BCS vdone
  LDA $07E7
  LDX #$04
  LDY $E7
  STY $E8
  LSR
  LSR
  LSR
  BCS vplus
  LDA #$FF
  CLC
  ADC $E8
  BNE vstore
vplus:
  LDA #$01
  CLC
  ADC $E8
vstore:
  STA $4002,X
vdone:
  RTS
vib1:
  LDX $0707
  LDA VMODE,X
  AND $07FB
  BNE f1
  JMP $9089
f1:
  LDA $07E2
  CMP #$26
  BCS vdone
  LDA $07E6
  LDX #$00
  LDY $E6
  BNE f1w
  JMP fdsvib
f1w:
  STY $E8
  LSR
  LSR
  LSR
  BCS vplus
  LDA #$FF
  CLC
  ADC $E8
  BNE vstore
pickw0:
  LDY $E2
  CPY #$03
  BNE pk
  LDA $0706
  CMP #$02
  BNE pk
  LDY #$04
pk:
  LDA {newbase[0xA000] - 1},Y
  RTS
VMODE:
  .byte {",".join(map(str, vm))}
'''
ca = alloc(0)
code, lab = assemble(src, ca); alloc(len(code)); wr(ca, code)
assert bytes(rom[B6 + 0x9CC8 - 0x8000:B6 + 0x9CCB - 0x8000]) == bytes.fromhex('209790')
wr(0x9CC8, [0x20, lab['vibw'] & 0xFF, lab['vibw'] >> 8])
assert bytes(rom[B6 + 0x9D26 - 0x8000:B6 + 0x9D29 - 0x8000]) == bytes.fromhex('208990')
wr(0x9D26, [0x20, lab['vib1'] & 0xFF, lab['vib1'] >> 8])
if MODE == 'hybrid':
    assert bytes(rom[B6 + 0x9B85 - 0x8000:B6 + 0x9B8A - 0x8000]) == bytes([0xA4, 0xE2, 0xB9, (newbase[0xA000] - 1) & 0xFF, (newbase[0xA000] - 1) >> 8])
    wr(0x9B85, [0x20, lab['pickw0'] & 0xFF, lab['pickw0'] >> 8, 0xEA, 0xEA])
name = f'Zelda II - The Adventure of Link (N163 {VERSION}).nes'
open(name, 'wb').write(rom)
print(name, hashlib.sha1(rom).hexdigest()[:12], f'bank 6 used to ${pc:04X} of ${FREE_END:04X}'); print('\n'.join(report))

"""A listening ROM: several versions of a game's effects, on a Namco 163 cartridge (mapper 19). Not the hack: only a menu, the player of convert.py and the sounds.
  versions_rom.py ddp "out.nes" "Title" [--check]       which versions: VERSIONS in games/<game>.py = [(effect, name on screen, [ways, A first])], made by versions.py
Up / Down = choose, A = play. --check plays every line in Mesen through the menu and compares it with the version it should be."""
import importlib, pickle, re, sys, zlib
from pathlib import Path
import numpy as np
import chip, two_voices as T, convert as V, measure as Q, mesen as M
from asm6502 import assemble
FONT = {}
for l in (M.HERE.parent / 'soundtest_menu/font.txt').read_text().splitlines():
    a = l.split()
    if len(a) == 2 and len(a[1]) == 16: FONT[' ' if a[0] == 'space' else a[0]] = bytes.fromhex(a[1])
BANK = '''
bank:
  PHA
  LSR
  STA $E000
  PLA
  AND #$01
  ASL
  ASL
  ASL
  ASL
  ORA #$80
  STA $00F1
  RTS
'''
BOTH = '''
play:
  LDX $00FB
  BEQ pd
  LDA kind,X
  STA $0005
  LDA sub,X
  STA $00FB
  LDA #$00
  STA $00FA
  LDA #$77
  STA $F800
  LDA #$00
  STA $4800
  LDA #$7F
  STA $F800
  LDA #$30
  STA $4800
pd:
  LDA $0005
  BNE pt
  JMP playone
pt:
  JMP t_play
'''
MENU = '''
reset:
  .byte $78,$D8
  LDX #$FF
  .byte $9A
  LDA #$40
  STA $4017
  LDA #$00
  STA $2000
  STA $2001
  STA $4010
  STA $4015
  STA $5000
  STA $5800
v1:
  LDA $2002
  BPL v1
  LDA #$00
  TAX
r0:
  STA $0000,X
  STA $0300,X
  DEX
  BNE r0
  LDA #$FF
r1:
  STA $0200,X
  DEX
  BNE r1
v2:
  LDA $2002
  BPL v2
  LDA #$00
  STA $E000
  STA $8000
  LDA #$C1
  STA $E800
  LDA #$02
  STA $F000
  LDA #$01
  STA $8800
  LDA #$02
  STA $9000
  LDA #$03
  STA $9800
  LDA #$04
  STA $A000
  LDA #$05
  STA $A800
  LDA #$06
  STA $B000
  LDA #$07
  STA $B800
  LDA #$E0
  STA $C000
  STA $C800
  STA $D000
  STA $D800
  JSR init
  LDA $2002
  LDA #$3F
  STA $2006
  LDA #$00
  STA $2006
  LDX #$00
p0:
  LDA pal,X
  STA $2007
  INX
  CPX #$20
  BNE p0
  LDA #$20
  STA $2006
  LDA #$00
  STA $2006
  LDX #$00
''' + ''.join(f'''n{i}:
  LDA screen+{i * 256},X
  STA $2007
  INX
  BNE n{i}
''' for i in range(4)) + '''
  LDA #$3E
  STA $0201
  LDA #$00
  STA $0202
  LDA xpos
  STA $0203
  LDA ypos
  STA $0200
v3:
  LDA $2002
  BPL v3
  LDA #$00
  STA $2005
  STA $2005
  LDA #$80
  STA $2000
  LDA #$1E
  STA $2001
loop:
  LDA $0000
  BEQ loop
  LDA #$00
  STA $0000
  JSR play
  LDA $0001
  STA $0002
  LDA #$01
  STA $4016
  LDA #$00
  STA $4016
  LDX #$08
b0:
  LDA $4016
  LSR
  ROL $0001
  DEX
  BNE b0
  LDA $0002
  ORA $0001
  .byte $45,$02
  STA $0003
  AND #$80
  BEQ b1
  LDX $0004
  INX
  STX $00FB
b1:
  LDA $0003
  AND #$08
  BEQ b2
  LDX $0004
  BEQ b2
  DEX
  STX $0004
b2:
  LDA $0003
  AND #$04
  BEQ b3
  LDX $0004
  INX
  CPX #COUNT
  BEQ b3
  STX $0004
b3:
  LDX $0004
  LDA ypos,X
  STA $0200
  LDA xpos,X
  STA $0203
  JMP loop
nmi:
  PHA
  LDA #$00
  STA $2003
  LDA #$02
  STA $4014
  .byte $E6,$00
  PLA
irq:
  .byte $40
'''
def build(game, out, title, which='VERSIONS'):
    G = importlib.import_module('games.' + game); A = pickle.loads((M.WORK / f'{game}_versions.pkl').read_bytes()); text = {(2, 2): title.upper(), (4, 2): 'UP/DOWN CHOOSE   A PLAY'}; rows = []; y = 6; x = 2; wide = sum(len(w) for _, _, w in getattr(G, which)) > 22; scr = bytearray(b' ' * 960 + bytes(64)); x = 1 if wide else 2      # two columns when needed
    for k, name, ways in getattr(G, which):
        if wide and x == 1 and y + len(ways) > 28: x = 15; y = 6
        for i, m in enumerate(ways):
            t = '  %s %s' % (name.upper(), 'ABCDEF'[i] if len(ways) > 1 else ''); t = t.rstrip(); assert not wide or len(t) <= 16, t; text[y, x] = t; rows.append((k, m, y, t.strip(), x)); y += 1
    assert y <= 28, 'too many lines'
    miss = {c for t in text.values() for c in t} - set(FONT); assert not miss, miss
    for (r, c), t in text.items(): scr[r * 32 + c:r * 32 + c + len(t)] = t.encode()
    chr_ = bytearray(8192)
    for c, b in FONT.items(): chr_[ord(c) * 16:ord(c) * 16 + 8] = b
    duo = [any(g.get('fine') for f in A[k, m]['frames'] for g in (f.get('parts') or [f])) for k, m, *_ in rows]      # two-voice ways (s9bn, y96n) have their own player and an 8K bank each
    src, data = V.player([A[k, m]['frames'] for (k, m, *_), d in zip(rows, duo) if not d] or [[dict(vol=0, F=[0], wave=None, zero=False)]], cart=True); src = src.replace('STA $5FF9', 'JSR bank'); src = re.sub(r'  LDA #\$90\n  STA \$00F1\n', '', src); assert '5FF9' not in src and src.count('JSR bank') == 2
    db = lambda n, b: n + ':\n' + ''.join('  .byte ' + ','.join(map(str, b[i:i + 16])) + '\n' for i in range(0, len(b), 16)); pal = bytes([0x0F, 0x30, 0x10, 0x00] * 4 + [0x0F, 0x27, 0x27, 0x27] * 4)
    if any(duo):
        songs = [T.song(A[k, m]['frames']) for (k, m, *_), d in zip(rows, duo) if d]; data += bytes(-(0x1000 + len(data)) & 0x1FFF); b0 = (0x1000 + len(data)) >> 13; data += b''.join(z.ljust(0x2000, b'\0') for z in songs); assert src.count('\nplay:') == 1 and 'playone' not in src
        src = src.replace('\nplay:', '\nplayone:') + BOTH + T.routine('t_') + db('songbank', bytes(range(b0, b0 + len(songs)))) + db('songmode', bytes([0x30] * len(songs))) + db('kind', bytes([0] + duo)) + db('sub', bytes([0] + [duo[:i + 1].count(d) for i, d in enumerate(duo)]))
    code, lab = assemble(MENU + src + BANK + db('ypos', bytes(8 * r[2] - 1 for r in rows)) + db('xpos', bytes(8 * r[4] for r in rows)) + db('pal', pal) + db('screen', bytes(scr)), 0xE000, dict(START=0, AUTO=0, COUNT=len(rows), **(T.constants() if any(duo) else {})))
    assert len(code) < 0x1FF0 and 0x1000 + len(data) <= 0x3E000, (len(code), len(data)); size = 0x20000 if 0x1000 + len(data) <= 0x1E000 else 0x40000; prg = (bytes(0x1000) + data).ljust(size - 0x2000, b'\0') + code.ljust(0x1FFA, b'\0') + b''.join(lab[n].to_bytes(2, 'little') for n in ('nmi', 'reset', 'irq'))
    rom = b'NES\x1a' + bytes([size >> 14]) + b'\x10\x30\x10' + bytes(8) + prg + bytes(chr_) * 16; Path(out).write_bytes(rom); print('%s: %d lines, %d bytes of sound, CRC32 %08X' % (Path(out).name, len(rows), len(data), zlib.crc32(rom))); return G, A, rows, lab
def check(G, A, rows, lab, out, game):
    V.calibrate(); I = {i['key']: i for i in G.ITEMS}; bad = 0
    from concurrent.futures import ThreadPoolExecutor
    def one(j):
        k, m, *_ = rows[j]; n = int(I[k]['secs'] * 60); press = [(60 + 8 * i, 64 + 8 * i, 'down') for i in range(j)]; t = 80 + 8 * len(rows); c = M.capture(str(out), ticks=t + n + 5, hook=lab['play'], inputs=tuple(press + [(t, t + 4, 'a')]), chip='n163'); c = M.clip(c, t - 10, t + n)
        if any(g.get('fine') for f in A[k, m]['frames'] for g in (f.get('parts') or [f])):      # also when it is started again while it plays
            for more in ([], [(t + 30, t + 34, 'a')]):
                w = M.capture(str(out), ticks=t + n + 5, hook=lab['play'], inputs=tuple(press + [(t, t + 4, 'a')] + more), chip='n163'); s = T.slips([(a, b - 0x10000, v) for a, b, v in w['writes'] if b >= 0x10000 and a > w['ticks'][t - 10]])
                if not more: c = dict(audio=chip.replay(w, t - 10, t + n) * .29)      # V.render gives two-voice sounds through chip.py too: Mesen's own rounding would count as a difference
                if s: print('  %s%s: the voices could slip: %s' % (rows[j][3], ' started twice' if more else '', s[0])); return 99
        a = Q.prepare(V.render(k, [A[k, m]['frames']], I[k]['secs'], f'{game}_{m}')[0]['audio']); b = Q.prepare(c['audio']); s = int(np.nonzero(np.abs(b) > .1 * np.abs(b).max())[0][0]) - int(np.nonzero(np.abs(a) > .1 * np.abs(a).max())[0][0]); b = b[max(0, s):]; z = min(len(a), len(b)); return Q.diff(a[:z], b[:z])['total']
    with ThreadPoolExecutor(6) as ex: R = list(ex.map(one, range(len(rows))))
    for r, d in zip(rows, R): bad += d > 1; print('  %-18s %-7s differs from its version by %.2f dB%s' % (r[3], r[1], d, '' if d <= 1 else '  <-- LOOK'))
    print('OK: every line plays its own version' if not bad else '%d WRONG' % bad); return bad
if __name__ == '__main__':
    r = build(*sys.argv[1:4], *[a[8:] for a in sys.argv if a.startswith('--lines=')])
    if '--check' in sys.argv: sys.exit(check(*r, sys.argv[2], sys.argv[1]))

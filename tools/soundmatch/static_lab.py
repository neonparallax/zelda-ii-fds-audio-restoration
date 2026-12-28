"""A ROM that asks the console what makes the static: one effect (the spell) played by different methods, with nothing else running.
  static_lab.py "work/out.nes" [--check]
Lines: one voice / two voices, the second playing the rounding error of the first, every byte exactly 15 CPU cycles later / the same with only two of the chip's channels on (each served twice
as often, pitches and volumes halved so it is as loud). If TWO VOICES has less static than ONE VOICE, the console keeps the voices in step. SLIPPED is the same with the second voice half a turn off: what it
would sound like if it did not."""
import copy, re, sys, zlib
from pathlib import Path
import numpy as np
import compare as K, convert as V, measure as Q, mesen as M, noise, versions_rom as VR, games.zelda2 as G
from asm6502 import assemble
WAIT1, WAITN = 4800, 2912         # CPU cycles waited after the first pitch of a frame, and between the others (the pair of writes itself takes the rest)
PLAY = '''
init:
  RTS
play:
  LDA $00FB
  BEQ run
  TAX
  .byte $CA
  LDA songbank,X
  STA $E000
  LDA songmode,X
  STA $00F8
  LDA #$00
  STA $00FB
  STA $00F0
  LDA #$80
  STA $00F1
  STA $00FA
  LDA #$7F
  STA $F800
  LDA $00F8
  AND #$70
  STA $4800
  LDX #$05
s0:
  LDA stoplist,X
  STA $F800
  LDA #$00
  STA $4800
  LDA stoplist+6,X
  STA $F800
  LDA #$00
  STA $4800
  DEX
  BPL s0
  LDA $00F8
  AND #$01
  BEQ s1
  LDA #$75
  STA $F800
  LDA #$20
  STA $4800
s1:
  LDA #$7E
  STA $F800
  LDA #$00
  STA $4800
  LDA #$76
  STA $F800
  LDA #$40
  STA $4800
run:
  LDA $00FA
  BNE go
off:
  LDA #$7F
  STA $F800
  LDA $00F8
  AND #$70
  STA $4800
  LDA #$77
  STA $F800
  LDA #$00
  STA $4800
  RTS
go:
  LDY #$00
  LDA ($F0),Y
  CMP #$FF
  BNE g1
  LDA #$00
  STA $00FA
  JMP off
g1:
  STA $00F7
  INY
  LDA ($F0),Y
  STA $00F6
  INY
  LDA $00F7
  BPL g2
  LDA #$80
  STA $F800
  LDX #$40
w0:
  LDA ($F0),Y
  STA $4800
  INY
  DEX
  BNE w0
g2:
  LDA #$09
  STA $00F5
g3:
''' + ''.join(f'''  LDA #${a:02X}
  STA $F800
  LDA ($F0),Y
  TAX
  LDA #${a - 8:02X}
  STX $4800
  .byte $EA,$EA,$24,$00
  STA $F800
  STX $4800
  INY
''' for a in (0x78, 0x7A, 0x7C)) + '''  LDA $00F5
  CMP #$09
  BNE g4
  LDA #$7F
  STA $F800
  LDA $00F7
  AND #$0F
  ORA $00F8
  AND #$7F
  AND #$7E
  STA $00F4
  LDA $00F7
  AND #$01
  ORA $00F4
  STA $4800
  LDA #$77
  STA $F800
  LDA $00F6
  STA $4800
  LDX #W1
  JSR wait
  JMP g5
g4:
  CMP #$01
  BEQ g5
  LDX #WN
  JSR wait
g5:
  DEC $00F5
  BNE g3
  .byte $98
  CLC
  ADC $00F0
  STA $00F0
  LDA $00F1
  ADC #$00
  STA $00F1
  RTS
wait:
  LDA #$0E
x1:
  SEC
  SBC #$01
  BNE x1
  DEX
  BNE wait
  RTS
stoplist:
  .byte $78,$7A,$7C,$79,$7B,$7D,$70,$72,$74,$71,$73,$75
'''
def song(st, n_ch):
    """-> bytes: per frame volume (+$80 = new waves), second volume, 64 wave bytes, 9 pitches"""
    b = bytearray(); last = None
    for f in st:
        fine = f.get('fine') or [8] * 64
        if f['wave']: last = bytes(f['wave'][1][i] | f['wave'][1][i + 1] << 4 for i in range(0, 64, 2)) + bytes(fine[i] | fine[i + 1] << 4 for i in range(0, 64, 2))
        F = (f['F'] + [f['F'][-1]] * 9)[:9]; b += bytes([f['vol'] | (0x80 if f['wave'] else 0), 1 if f.get('fine') is not None or (f['wave'] is None and song.fine) else 0]) + (last if f['wave'] else b''); song.fine = bool(f.get('fine')) if f['wave'] else song.fine
        if not f['vol']: b[-1 - (64 if f['wave'] else 0)] = 0
        for x in F: x = x * n_ch // 4; b += bytes([x & 255, x >> 8 & 255, x >> 16 & 3 | 0xC0])
    b.append(0xFF); assert len(b) <= 0x2000, len(b); return bytes(b)
def make(D, m, n_ch):
    lv = V.LEVEL; V.LEVEL = lv * n_ch / 4
    try: return V.convert(D, m)
    finally: V.LEVEL = lv
ROWS = [('ONE VOICE', 's9b', 4, 0), ('TWO VOICES', 's9bn', 4, 0), ('TWO VOICES, SLIPPED', 's9bn', 4, 1), ('ONE VOICE, 2 CHANNELS', 's9b', 2, 0), ('TWO VOICES, 2 CHANNELS', 's9bn', 2, 0)]
def build(out):
    V.calibrate(); it = next(i for i in G.ITEMS if i['key'] == '04'); D = K.disk_run(G, it); text = {2: 'STATIC LAB: ZELDA II SPELL', 4: 'UP/DOWN CHOOSE   A PLAY'}; songs = []
    for i, (n, m, c, slip) in enumerate(ROWS): song.fine = False; songs.append(song(make(D[0], m, c), c)); text[7 + 2 * i] = '  ' + n
    scr = bytearray(b' ' * 960 + bytes(64)); miss = {c for t in text.values() for c in t} - set(VR.FONT); assert not miss, miss
    for r, t in text.items(): scr[r * 32 + 2:r * 32 + 2 + len(t)] = t.encode()
    chr_ = bytearray(8192)
    for c, b in VR.FONT.items(): chr_[ord(c) * 16:ord(c) * 16 + 8] = b
    db = lambda n, b: n + ':\n' + ''.join('  .byte ' + ','.join(map(str, b[i:i + 16])) + '\n' for i in range(0, len(b), 16)); pal = bytes([0x0F, 0x30, 0x10, 0x00] * 4 + [0x0F, 0x27, 0x27, 0x27] * 4)
    src = VR.MENU + PLAY + db('songbank', bytes(range(len(songs)))) + db('songmode', bytes((c - 1) << 4 | s for _, _, c, s in ROWS)) + db('ypos', bytes(8 * (7 + 2 * i) - 1 for i in range(len(ROWS)))) + db('xpos', bytes([16] * len(ROWS))) + db('pal', pal) + db('screen', bytes(scr))
    code, lab = assemble(src, 0xE000, dict(COUNT=len(ROWS), W1=round(WAIT1 / 104), WN=round(WAITN / 104))); prg = b''.join(s.ljust(0x2000, b'\0') for s in songs).ljust(0x1E000, b'\0') + code.ljust(0x1FFA, b'\0') + b''.join(lab[n].to_bytes(2, 'little') for n in ('nmi', 'reset', 'irq'))
    rom = b'NES\x1a\x08\x10\x30\x10' + bytes(8) + prg + bytes(chr_) * 16; Path(out).write_bytes(rom); print('%s CRC32 %08X, songs %s bytes' % (Path(out).name, zlib.crc32(rom), [len(s) for s in songs])); return it, D, lab
def check(it, D, lab, out):
    d = Q.prepare(D[0]['audio']); L = max(4800, Q.length(d)); n = int(it['secs'] * 60)
    for i, r in enumerate(ROWS):
        t = 200; c = K.M.capture(str(out), ticks=t + n + 5, hook=lab['play'], inputs=tuple([(60 + 8 * j, 64 + 8 * j, 'down') for j in range(i)] + [(t, t + 4, 'a')]), chip='n163'); import chip
        W = [(a, b - 0x10000, v) for a, b, v in c['writes'] if 0x10070 <= b < 0x10080]; pairs = [b[0] - a[0] for a, b in zip(W, W[1:]) if a[1] in (0x78, 0x7A, 0x7C) and b[1] == a[1] - 8 and a[0] > c['ticks'][t + 3]]
        hi = [a[0] for a in W if a[1] == 0x7C and c['ticks'][t + 10] < a[0] < c['ticks'][t + 12]]; gaps = sorted({round(y - x, -2) for x, y in zip(hi, hi[1:])})
        b = Q.prepare(chip.replay(c, t - 2, t + n)); g = Q.loud(d, L) - Q.loud(b, L); q = Q.diff(d, b, g); x = noise.excess(d, b * 10 ** (g / 20), L, round(q['late'] * 48000)); print('  %-24s total %.1f  noise %.2f  level %+.1f dB  bytes of the two voices apart: %s cycles, pitches apart: %s' % (r[0], q['total'], x['mean'], -g, sorted(set(pairs))[:6], gaps[:6]))
if __name__ == '__main__':
    r = build(sys.argv[1])
    if '--check' in sys.argv: check(*r, sys.argv[1])

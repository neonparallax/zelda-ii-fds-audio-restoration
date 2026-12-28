"""Zelda II N163 test 0.3: octave-down bass (ch8) + square stand-ins (ch7 for square 2, ch6 for square 1)
that keep the music playing while a sound effect holds a square channel.
4 N163 channels enabled (ch5 silent) so the chip's time-multiplexing lowers its overall level.
Input: z2_n163_m1.nes (mapper conversion 0.1). All state in N163 internal RAM $40-$46."""
import math, sys, hashlib
from asm6502 import assemble
BSTART, BFLOOR = int(sys.argv[1]) if len(sys.argv) > 1 else 6, int(sys.argv[2]) if len(sys.argv) > 2 else 4
VERSION = sys.argv[3] if len(sys.argv) > 3 else '0.3o'
NCH = 4
import os
rom = bytearray(open(os.environ.get('Z2_M1', 'z2_n163_m1.nes'), 'rb').read())
B6 = 16 + 6 * 0x4000
b6 = lambda a: rom[B6 + a - 0x8000]
def tables(scale):
    lo, mid, hi = [0] * 64, [0] * 64, [0] * 64
    for idx in range(0, 0x40, 2):
        T = (b6(0x918F + idx) & 7) << 8 | b6(0x9190 + idx)
        if T == 0: continue
        F = round(scale / (T + 1)); assert F < 1 << 18
        lo[idx], mid[idx], hi[idx] = F & 0xFF, (F >> 8) & 0xFF, F >> 16
    return lo, mid, hi
# N163: F = f * 15 * 65536 * 32 * NCH / CPU.  triangle f = CPU/(32(T+1)) (octave down: /2); square f = CPU/(16(T+1))
BLO, BMID, BHI = tables(15 * 65536 * NCH / 2)
SLO, SMID, SHI = tables(15 * 65536 * 2 * NCH)
def pack(s): return [s[2*i] | s[2*i+1] << 4 for i in range(16)]
bass = [max(0, min(15, round(7.5 + 7.5 * (0.7 * math.sin(2*math.pi*i/32) + 0.3 * (1 if i < 16 else -1))))) for i in range(32)]
duty = lambda n: [15 if i < n else 0 for i in range(32)]
WAVES = pack(bass) + pack(duty(4)) + pack(duty(8)) + pack(duty(16))     # $00 bass, $10 12.5%, $20 25%, $30 50%
DUTYADDR = [32, 64, 96, 64]                                               # wave start (in samples) per NES duty 0-3
if os.environ.get('Z2_WAVE') == '1':      # the three pulse waves overlap at $4A-$54 as 16-step waves, so $00-$3F can hold two 64-step effect waves
    assert len(WAVES) == 64; WAVES = bytes(64); DUTYADDR = [154, 152, 148, 152]; SLO, SMID, SHI = tables(15 * 65536 * NCH)
PW = '  LDA #$CA\n  STA $F800\n  LDA #$FF\n  LDX #$0A\npwl:\n  CPX #$06\n  BNE pw1\n  LDA #$00\npw1:\n  STA $4800\n  DEX\n  BPL pwl\n' if os.environ.get('Z2_WAVE') == '1' else ''
BW = os.environ.get('Z2_WAVE') == '1' and os.environ.get('Z2_NOBASS') != '1'      # Hybrid with the 1.1 effects (1.2a): the bass wave lives at $30-$3F; the spell needs channel 8 and all of $00-$3F, so the bass pauses for it.
# $47 = 1: the spell took the bass's channel and wave (set by build_v8.py's TWO0); while the spell plays the bass only keeps count. Then one sound tick puts the wave back ($47 = 2), the next the note ($48 = its number, $47 = 0).
if BW: assert os.environ.get('Z2_SPELL2') == '1'; WAVES = bytes(pack(bass))      # 16 bytes, at $30 only
TW = os.environ.get('Z2_SPELL2') == '1'      # 1.1m: while the spell has channels 7 and 8 ($7F bit 5 clear = two channels on), square 2's stand-in leaves channel 7 alone
TWG = '  JSR two7\n  BEQ two7s\n' if TW else ''; TWM = '  JSR two7\n  BEQ ms7\n' if TW else ''; TWE = 'ms7:\n' if TW else ''
TWS = 'two7:\n  LDA #$7F\n  STA $F800\n  LDA $4800\n  AND #$20\n  PHA\n  LDA #$40\n  STA $F800\n  PLA\n  RTS\ntwo7s:\n  LDA #$01\n  RTS\n' if TW else ''
SNLEN = '#$F0' if PW else '#$E0'
VOLMAP = [round(0.35 * s) for s in range(16)]
L = lambda v: ','.join(map(str, v))
IL = lambda a, b: [x for i in range(0, 64, 2) for x in (a[i], b[i])]      # note numbers are even: two tables share 64 bytes
T_ = lambda n, v: f'{n}:\n  .byte {L(v)}\n'
TABS = f'BLO:\n  .byte {BLO[0]}\n' + T_('BMID', IL(BLO, BMID)[1:]) + f'BHI:\n  .byte {BHI[0]}\n' + T_('SHI', IL(BHI, SHI)[1:]) + f'SLO:\n  .byte {SLO[0]}\n' + T_('SMID', IL(SLO, SMID)[1:]) if BW else ''.join(T_(n, v) for n, v in (('BLO', BLO), ('BMID', BMID), ('BHI', BHI), ('SLO', SLO), ('SMID', SMID), ('SHI', SHI)))
NX = lambda a: f'  LDA #${a:02X}\n  STA $F800\n'
# reading with the N163's counting address goes wrong while a cartridge sample plays (the sample's memory access makes the CPU repeat the read, and the address counts on): one step of silence now and then in 1.0's bass. Each cell by its own address:
MTR = (NX(0x42) + '  LDA $4800\n  CMP #$A5\n  BNE mdone\n' + NX(0x41) + '  LDX $4800\n' + NX(0x43) + '  LDY $4800\n' + NX(0x44) + '  LDA $4800\n') if BW else '  LDA #$C1\n  STA $F800\n  LDX $4800\n  LDA $4800\n  CMP #$A5\n  BNE mdone\n  LDY $4800\n  LDA $4800\n'
RD47 = '  LDA #$47\n  STA $F800\n  LDA $4800\n'
BSAVE = '  LDA #$48\n  STA $F800\n  STY $4800\n' if BW else ''
BG1 = RD47 + '  BNE benv\n  CLC\n' if BW else ''            # carry clear: a new note; set: the restore below, which only wants the registers
BG2 = RD47 + '  BNE brest2\n' if BW else ''
BINIT = '  STA $4800\n  STA $4800\n  LDA #$66\n  STA $F800\n  LDA #$00\n  STA $4800\n' if BW else ''      # $47, $48 and channel 5's wave address
BGV = RD47 + '  BEQ bvw\n  JMP bback\nbvw:\n' if BW else ''
BREST = '''bback:
  CMP #$01
  BNE bnote
  JSR two7
  BEQ bbx
  LDA #$B0
  STA $F800
  LDX #$F0
bwl:
  LDA WAVES-240,X
  STA $4800
  INX
  BNE bwl
  LDA #$47
  STA $F800
  LDA #$02
  STA $4800
bbx:
  JMP mdone
bnote:
  LDA #$48
  STA $F800
  LDY $4800
  SEC
  JMP breg
bregx:
  STX $4800
  LDA #$47
  STA $F800
  LDA #$00
  STA $4800
  JMP mdone
''' if BW else ''
src = f'''
; ---------- bass: doubles the area-music triangle on ch8 ----------
mytri:
  PHA
  JSR bass_note
  PLA
  JMP $906B
bass_note:
{'  AND #$3E' + chr(10) if BW else ''}  TAY
  JSR n163_init
{BSAVE}  LDA BLO,Y
  ORA BMID,Y
  ORA BHI,Y
  BEQ brest
{BG1}breg:
  LDA #$F8
  STA $F800
  LDA BLO,Y
  STA $4800
  LDA #$00
  STA $4800
  LDA BMID,Y
  STA $4800
  LDA #$00
  STA $4800
  LDA BHI,Y
  ORA #$E0
  STA $4800
  LDA #$00
  STA $4800
{'  LDA #$60' + chr(10) if BW else ''}  STA $4800
{'  BCS bregx' + chr(10) if BW else ''}  LDA #{BSTART + 0x30}
  STA $4800
benv:
  LDA #$41
  STA $F800
  LDA #$00
  STA $4800
  LDA #$43
  STA $F800
  LDA $07FB
  AND #$10
  BEQ bstac
  LDA #24
  BNE bsetlim
bstac:
  LDA #8
bsetlim:
  STA $4800
  JMP n163_done
brest:
{BG2}  LDA #$7F
  STA $F800
  LDA #$30
  STA $4800
brest2:
  LDA #$43
  STA $F800
  LDA #$00
  STA $4800
  JMP n163_done
; ---------- one-time setup: waves, channel count, silence ----------
n163_init:
  LDA #$42
  STA $F800
  LDA $4800
  CMP #$A5
  BEQ initdone
  LDA #${0xB0 if BW else 0x80:02X}
  STA $F800
  LDX #$00
wloop:
  LDA WAVES,X
  STA $4800
  INX
  CPX #${len(WAVES):02X}
  BNE wloop
  LDA #$67
  STA $F800
  LDA #$00
  STA $4800
  LDA #$6F
  STA $F800
  LDA #$00
  STA $4800
  LDA #$77
  STA $F800
  LDA #$00
  STA $4800
  LDA #$7F
  STA $F800
  LDA #$30
  STA $4800
{PW}  LDA #$C1
  STA $F800
  LDA #$FF
  STA $4800
  LDA #$A5
  STA $4800
  LDA #$00
  STA $4800
  STA $4800
  STA $4800
  STA $4800
{BINIT}initdone:
  LDA #$40
  STA $F800
  RTS
n163_done:
  LDA #$40
  STA $F800
  RTS
; ---------- per frame: bass envelope + silence when music stops ----------
mytick:
  JSR $9B18
{MTR}  BEQ mnostd
  JSR stdchk
mnostd:
  LDA $07FB
  BEQ mstop
  CPX #$FF
  BEQ mcap
  INX
mcap:
  LDA #$41
  STA $F800
  STX $4800
  TYA
  BEQ bsil
  CMP $4800
  BEQ bsil
  BCC bsil
  TXA
  LSR
  LSR
  CMP #{BSTART - BFLOOR}
  BCC bcalc
  LDA #{BFLOOR}
  BNE bsetvol
bcalc:
  EOR #$FF
  CLC
  ADC #{BSTART + 1}
  JMP bsetvol
bsil:
{'  JMP mdone' + chr(10) if PW and not BW else ''}  LDA #$00
bsetvol:
  ORA #$30
  TAX
{BGV}  LDA #$7F
  STA $F800
  STX $4800
mdone:
  LDA #$40
  STA $F800
  RTS
mstop:
{TWM}  LDA #$77
  STA $F800
  LDA #$00
  STA $4800
{TWE}  LDA #$6F
  STA $F800
  LDA #$00
  STA $4800
  LDA #$44
  STA $F800
  LDA #$00
  STA $4800
  JMP bsil
; stand-in flags ($44): bit1 = ch7 (square 2), bit0 = ch6 (square 1); silence once the square is free again
stdchk:
  PHA
  AND #$02
  BEQ sc1
  LDA $07FE
  BNE sc1
  LDA #$77
  STA $F800
  LDA #$00
  STA $4800
  PLA
  AND #$FD
  PHA
sc1:
  PLA
  PHA
  AND #$01
  BEQ sc2
  LDA $07FF
  ORA $07DF
  BNE sc2
  LDA #$6F
  STA $F800
  LDA #$00
  STA $4800
  PLA
  AND #$FE
  PHA
sc2:
  LDA #$44
  STA $F800
  PLA
  STA $4800
  RTS
; ---------- square stand-ins ----------
; note gates: called where the engine would skip a note because an effect holds the square.
; return Z=1 (not blocked: engine plays normally) or Z=0 (blocked: stand-in took the note)
g2n:
  LDA $07FE
  BNE g2nb
  RTS
g2nb:
{TWG}  LDY #$70
  LDA #$45
  JMP sn_note
g1n:
  LDA $07FF
  ORA $07DF
  BNE g1nb
  RTS
g1nb:
  LDY #$68
  LDA #$46
  JMP sn_note
; Y = channel base register, A = counter var address, X = note byte from the song
sn_note:
  PHA
  TXA
  PHA
  JSR n163_init
  PLA
  AND #$3E
  TAX
  PLA
  STA $F800
  LDA SLO,X
  ORA SMID,X
  ORA SHI,X
  BEQ snrest
  LDA $07FB
  AND #$04
  BEQ sncl
  LDA #$18
  BNE scnt
sncl:
  LDA #$2F
scnt:
  STA $4800
  TYA
  ORA #$80
  STA $F800
  LDA SLO,X
  STA $4800
  LDA #$00
  STA $4800
  LDA SMID,X
  STA $4800
  LDA #$00
  STA $4800
  LDA SHI,X
  ORA {SNLEN}
  STA $4800
  LDA #$00
  STA $4800
  JMP snok
snrest:
  LDA #$00
  STA $4800
snok:
  LDA #$40
  STA $F800
  LDA #$01
  RTS
; volume gates: called every frame at the engine's square-volume step
g2v:
  LDA $07FE
  BNE g2vb
  RTS
g2vb:
{TWG}  LDY #$70
  LDA #$45
  JMP sv_on
g1v:
  LDA $07FF
  ORA $07DF
  BNE g1vb
  RTS
g1vb:
  LDY #$68
  LDA #$46
  JMP sv_on
; A = counter var, Y = channel base
sv_on:
  STA $F800
  PHA
  LDA $4800
  BEQ svz
  PHA
  SEC
  SBC #$01
  STA $4800
  PLA
  LSR
svz:
  TAX
  PLA
  LDA $9135,X
  PHA
  AND #$0F
  TAX
  LDA VOLMAP,X
  PHA
  TYA
  ORA #$07
  STA $F800
  PLA
  STA $4800
  TYA
  ORA #$06
  STA $F800
  PLA
  LSR
  LSR
  LSR
  LSR
  LSR
  LSR
  TAX
  LDA DUTYADDR,X
  STA $4800
  TYA
  AND #$18
  LSR
  LSR
  LSR
  PHA
  LDA #$44
  STA $F800
  PLA
  ORA $4800
  STA $4800
  LDA #$40
  STA $F800
  LDA #$01
  RTS
{BREST}{TWS}WAVES:
  .byte {L(WAVES)}
DUTYADDR:
  .byte {L(DUTYADDR)}
VOLMAP:
  .byte {L(VOLMAP)}
{TABS}'''
if os.environ.get('Z2_NOBASS') == '1':
    # Pure (Neon Parallax, 2026-12-23): no added bass. The triangle hook only does the one-time N163 setup at the same moment;
    # the note length ($43) stays 0, so mytick keeps ch8 at volume 0. Stand-ins and channel count are unchanged.
    i, j = src.index('bass_note:\n') + len('bass_note:\n'), src.index('; ---------- one-time setup')
    src = src[:i] + '  JSR n163_init\n  JMP n163_done\n' + src[j:]
code, lab = assemble(src, 0xAC10)
o = B6 + 0xAC10 - 0x8000
assert 0xAC10 + len(code) <= 0xB090, len(code) + 0xAC10 - 0xB090
assert all(b == 0xFF for b in rom[o:o + len(code)])
rom[o:o + len(code)] = code
def put(a, expect, new):
    o = B6 + a - 0x8000; e = bytes.fromhex(expect)
    assert rom[o:o + len(e)] == e, (hex(a), rom[o:o + len(e)].hex())
    assert len(new) == len(e)
    rom[o:o + len(new)] = new
J = lambda l: bytes([0x20, lab[l] & 0xFF, lab[l] >> 8])
def bne(frm, to): return bytes([0xD0, (to - (frm + 2)) & 0xFF])
put(0x9D69, '206B90', J('mytri'))                         # triangle note -> bass
put(0x901F, '20189B', J('mytick'))                        # per-frame update
if os.environ.get('Z2_NOSTAND') != '1':      # Pure: effects cut the melody, as on the disk (Neon Parallax, 2026-12-23)
    put(0x9CA6, 'ADFE07D033', J('g2n') + bne(0x9CA9, 0x9CDE))  # square 2 note gate
    put(0x9CC3, 'ADFE07D016', J('g2v') + bne(0x9CC6, 0x9CDE))  # square 2 volume gate
    put(0x9CFE, 'ADFF070DDF07D036', J('g1n') + bne(0x9D01, 0x9D3C) + bytes([0x4C, 0x06, 0x9D]))  # square 1 note gate
    put(0x9D1E, 'ADFF070DDF07D016', J('g1v') + bne(0x9D21, 0x9D3C) + bytes([0x4C, 0x26, 0x9D]))  # square 1 volume gate
FX = 16 + 7 * 0x4000
SKIPCHR = os.environ.get('Z2_SKIPCHR') == '1'
def fput(a, expect, new):
    o = FX + a - 0xC000; e = bytes.fromhex(expect)
    assert rom[o:o + len(e)] == e, (hex(a), rom[o:o + len(e)].hex()); assert len(new) <= len(e)
    rom[o:o + len(new)] = new
if not SKIPCHR:
  chr_new = bytes.fromhex('29 1E 0A 0A 8D 00 80 09 01 8D 00 88 09 02 8D 00 98 09 04 8D 00 B8 49 01 8D 00 B0 49 02 8D 00 A0 4C B4 FF'.replace(' ',''))
  o = FX + 0xFEAA - 0xC000; assert rom[o] == 0x48 and rom[o + 0x21:o + 0x24] == bytes.fromhex('4CB4FF'), rom[o:o+0x24].hex()
  rom[o:o + 0x24] = chr_new + b'\xEA'
  o = FX + 0xFFB4 - 0xC000; assert rom[o:o + 16] == bytes.fromhex('49018D00A849078D0090684A4A4A4A60'), rom[o:o+16].hex()
  rom[o:o + 11] = bytes.fromhex('49018D00A849078D009060')
name = f'Zelda II - The Adventure of Link (N163 Test {VERSION}).nes'
open(name, 'wb').write(rom)
print(name, len(code), 'bytes', hashlib.sha1(rom).hexdigest()[:12], 'VOLMAP', VOLMAP)

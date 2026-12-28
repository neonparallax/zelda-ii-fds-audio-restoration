"""Zelda II N163 0.5: FDS title music. Input: a 0.4 ROM. Expands PRG to 256KB; slot 8 holds the FDS
title engine (Link no Bouken MAIN-PRG $C000-$DFFF, run in place at $C000) with its FDS register writes
redirected to shims, plus an FDS-channel model (volume envelope, modulation) driving N163 channel 5.
usage: build_v5.py IN.nes OUT_VERSION"""
import sys, hashlib
from asm6502 import assemble
from fdsparse import parse
src_rom, VERSION = sys.argv[1], sys.argv[2]
rom = bytearray(open(src_rom, 'rb').read()); assert rom[4] == 8
PRG = rom[16:16 + 0x20000]; CHR = rom[16 + 0x20000:]
FS = {x['name']: x for x in parse('lnb.fds')}
main = FS['MAIN-PRG']['data']
tb = bytearray(main[0xC000 - 0x6340:0xE000 - 0x6340]); assert len(tb) == 0x2000
T = {f'T{i}': 0x07DB + i for i in range(11)}
V = dict(PLO=0x30, PHI=0x31, HALT=0x32, VMODE=0x33, SPEED=0x34, GAIN=0x35, TLO=0x36, THI=0x37, MGAIN=0x38,
         MCNT=0x39, MFLO=0x3A, MFHI=0x3B, MACC0=0x3C, MACC1=0x3D, MACC2=0x3E, MPOS=0x3F, MV=0x40, TWPOS=0x41, MARK=0x42)
def NSET(a): return f'  LDA #${a:02X}\n  STA $F800\n'
def NLD(n): return NSET(V[n]) + '  LDA $4800\n'
def NST(n): return '  PHA\n' + NSET(V[n]) + '  PLA\n  STA $4800\n'
def t(n): return f'${T[n]:04X}'
REGS = [0x4080, 0x4082, 0x4083, 0x4084, 0x4085, 0x4086, 0x4087, 0x4088, 0x4089, 0x4040]
s = ''
for i, r in enumerate(REGS):
    s += f'sh{r:04X}:\n  PHP\n  PHA\n  TXA\n  PHA\n  TYA\n  PHA\n  LDY #{i}\n  JMP common\n'
s += f'''common:
  TSX
  LDA $0103,X
  STA {t('T0')}
  LDA $0102,X
  STA {t('T1')}
''' + ''.join(f'  CPY #{i}\n  BNE nx{i}\n  JMP h{r:04X}\nnx{i}:\n' for i, r in enumerate(REGS)) + 'done:\n  LDA #$40\n  STA $F800\n  PLA\n  TAY\n  PLA\n  TAX\n  PLA\n  PLP\n  RTS\n'
s += f'h4080:\n  LDA {t("T0")}\n  AND #$C0\n' + NST('VMODE') + f'  LDA {t("T0")}\n  BPL env80\n  AND #$3F\n' + NST('GAIN') + '  JMP done\nenv80:\n' + f'  AND #$3F\n' + NST('SPEED') + '  LDA #$00\n' + NST('TLO') + NST('THI') + '  JMP done\n'
s += f'h4082:\n  LDA {t("T0")}\n' + NST('PLO') + '  JMP done\n'
s += f'h4083:\n  LDA {t("T0")}\n  AND #$0F\n' + NST('PHI') + f'  LDA {t("T0")}\n  AND #$C0\n' + NST('HALT') + '  JMP done\n'
s += f'h4084:\n  LDA {t("T0")}\n  AND #$3F\n' + NST('MGAIN') + '  JMP done\n'
s += f'h4085:\n  LDA {t("T0")}\n  AND #$7F\n' + NST('MCNT') + '  JMP done\n'
s += f'h4086:\n  LDA {t("T0")}\n' + NST('MFLO') + '  JMP done\n'
s += f'h4087:\n  LDA {t("T0")}\n  AND #$8F\n' + NST('MFHI') + f'  LDA {t("T0")}\n  BPL h87x\n  LDA #$00\n' + NST('MACC0') + NST('MACC1') + NST('MACC2') + 'h87x:\n  JMP done\n'
s += 'h4088:\n' + NLD('MFHI') + '  BPL h88x\n' + NLD('TWPOS') + f'  STA {t("T2")}\n  CLC\n  ADC #$10\n  STA $F800\n  LDA {t("T0")}\n  AND #$07\n  STA $4800\n  LDA {t("T2")}\n  CLC\n  ADC #$01\n  AND #$1F\n' + NST('TWPOS') + 'h88x:\n  JMP done\n'
s += f'h4089:\n  LDA {t("T0")}\n  AND #$83\n' + NST('MV') + '  JMP done\n'
s += f'''h4040:
  LDA {t('T1')}
  LSR
  BCS w40x
  STA {t('T2')}
  LSR
  STA $F800
  LDA $4800
  STA {t('T3')}
  LDA {t('T0')}
  AND #$3F
  LSR
  LSR
  STA {t('T4')}
  LDA {t('T2')}
  AND #$01
  BNE w40h
  LDA {t('T3')}
  AND #$F0
  ORA {t('T4')}
  STA $4800
  JMP done
w40h:
  LDA {t('T4')}
  ASL
  ASL
  ASL
  ASL
  STA {t('T4')}
  LDA {t('T3')}
  AND #$0F
  ORA {t('T4')}
  STA $4800
w40x:
  JMP done
mul8:
  STA {t('T7')}
  LDA #$00
  LDX #$08
m8l:
  LSR {t('T7')}
  BCC m8s
  CLC
  ADC {t('T4')}
m8s:
  ROR
  ROR {t('T9')}
  DEX
  BNE m8l
  STA {t('T10')}
  RTS
fds_init:
''' + NLD('MARK') + f'''  CMP #$5A
  BEQ initok
  LDA #$80
  STA $F800
  LDX #$42
  LDA #$00
iz:
  STA $4800
  DEX
  BNE iz
  LDA #$80
''' + NST('HALT') + NST('MFHI') + NST('VMODE') + '''  LDA #$64
  STA $F800
  LDA #$E0
  STA $4800
  LDA #$6F
  STA $F800
  LDA #$00
  STA $4800
  LDA #$77
  STA $F800
  LDA #$00
  STA $4800
  LDA #$67
  STA $F800
  LDA #$00
  STA $4800
  LDA #$7F
  STA $F800
  LDA #$30
  STA $4800
  LDA #$5A
''' + NST('MARK') + '''initok:
  LDA #$40
  STA $F800
  RTS
fds_tick:
''' + NLD('VMODE') + '  BMI noenv\n' + NLD('HALT') + '  AND #$40\n  BNE noenv\n' + NLD('TLO') + f'  CLC\n  ADC #$8B\n  STA {t("T2")}\n' + NLD('THI') + f'  ADC #$0E\n  STA {t("T3")}\n' + NLD('SPEED') + f'''  CLC
  ADC #$01
  STA {t('T4')}
  LDA #232
  JSR mul8
  LDA {t('T9')}
  STA {t('T5')}
  LDA {t('T10')}
  STA {t('T6')}
envloop:
  LDA {t('T3')}
  CMP {t('T6')}
  BCC envdone
  BNE envsub
  LDA {t('T2')}
  CMP {t('T5')}
  BCC envdone
envsub:
  LDA {t('T2')}
  SEC
  SBC {t('T5')}
  STA {t('T2')}
  LDA {t('T3')}
  SBC {t('T6')}
  STA {t('T3')}
''' + NLD('VMODE') + '  AND #$40\n  BEQ envdec\n' + NLD('GAIN') + '  CMP #32\n  BCS envloop\n  CLC\n  ADC #$01\n' + NST('GAIN') + '  JMP envloop\nenvdec:\n' + NLD('GAIN') + '  BEQ envloop\n  SEC\n  SBC #$01\n' + NST('GAIN') + f'  JMP envloop\nenvdone:\n  LDA {t("T2")}\n' + NST('TLO') + f'  LDA {t("T3")}\n' + NST('THI') + 'noenv:\n'
s += NLD('MFHI') + f'  BPL modon\n  JMP nomod\nmodon:\n  AND #$0F\n  STA {t("T6")}\n' + NLD('MFLO') + f'''  STA {t('T4')}
  LDA #116
  JSR mul8
  LDA {t('T9')}
  STA {t('T2')}
  LDA {t('T10')}
  STA {t('T3')}
  LDA {t('T6')}
  STA {t('T4')}
  LDA #116
  JSR mul8
  LDA {t('T3')}
  CLC
  ADC {t('T9')}
  STA {t('T3')}
  LDA {t('T10')}
  ADC #$00
  STA {t('T8')}
''' + NLD('MACC0') + f'  CLC\n  ADC {t("T2")}\n  STA {t("T2")}\n' + NLD('MACC1') + f'  ADC {t("T3")}\n  STA {t("T3")}\n' + NLD('MACC2') + f'  ADC {t("T8")}\n  STA {t("T8")}\n  LDA {t("T2")}\n' + NST('MACC0') + '  LDA #$00\n' + NST('MACC1') + NST('MACC2') + f'''  LDA {t('T8')}
  BEQ steploop
  LDA #$FF
  STA {t('T3')}
steploop:
  LDA {t('T3')}
  BEQ nomod
''' + NLD('MPOS') + f'''  STA {t('T4')}
  LSR
  CLC
  ADC #$10
  STA $F800
  LDA $4800
  STA {t('T5')}
  LDA {t('T4')}
  CLC
  ADC #$01
  AND #$3F
''' + NST('MPOS') + NLD('MCNT') + f'''  LDX {t('T5')}
  CPX #$04
  BNE mcadd
  LDA #$00
  BEQ mcst
mcadd:
  CLC
  ADC DELTA,X
mcst:
  AND #$7F
''' + NST('MCNT') + f'''  DEC {t('T3')}
  JMP steploop
nomod:
''' + NLD('PLO') + f'  STA {t("T2")}\n' + NLD('PHI') + f'  STA {t("T3")}\n' + NLD('MGAIN') + f'''  BNE mgon
  JMP haveeff
mgon:
  STA {t('T4')}
''' + NLD('MCNT') + f'''  STA {t('T5')}
  AND #$40
  BEQ cpos
  LDA #$80
  SEC
  SBC {t('T5')}
  LDX #$01
  JMP cmul
cpos:
  LDA {t('T5')}
  LDX #$00
cmul:
  STX {t('T8')}
  JSR mul8
  LDA {t('T8')}
  BEQ tpos
  LDA #$00
  SEC
  SBC {t('T9')}
  STA {t('T9')}
  LDA #$00
  SBC {t('T10')}
  STA {t('T10')}
tpos:
  LDA {t('T9')}
  AND #$0F
  STA {t('T6')}
''' + ''.join(f'  LDA {t("T10")}\n  CMP #$80\n  ROR {t("T10")}\n  ROR {t("T9")}\n' for _ in range(4)) + f'''  LDA {t('T6')}
  BEQ norem
  LDA {t('T9')}
  AND #$80
  BNE norem
  LDA {t('T8')}
  BEQ addtwo
  LDA {t('T9')}
  SEC
  SBC #$01
  STA {t('T9')}
  LDA {t('T10')}
  SBC #$00
  STA {t('T10')}
  JMP norem
addtwo:
  LDA {t('T9')}
  CLC
  ADC #$02
  STA {t('T9')}
  LDA {t('T10')}
  ADC #$00
  STA {t('T10')}
norem:
  LDA {t('T10')}
  BNE negchk
  LDA {t('T9')}
  CMP #192
  BCC wrapdone
  DEC {t('T10')}
  JMP wrapdone
negchk:
  LDA {t('T9')}
  CMP #$C0
  BCS wrapdone
  INC {t('T10')}
wrapdone:
  LDA {t('T10')}
  STA {t('T8')}
  BEQ mpos
  LDA #$00
  SEC
  SBC {t('T9')}
  JMP mgot
mpos:
  LDA {t('T9')}
mgot:
  STA {t('T6')}
  LDA {t('T2')}
  STA {t('T4')}
  LDA {t('T6')}
  JSR mul8
  LDA {t('T9')}
  STA {t('T0')}
  LDA {t('T10')}
  STA {t('T1')}
  LDA {t('T3')}
  STA {t('T4')}
  LDA {t('T6')}
  JSR mul8
  LDA {t('T1')}
  CLC
  ADC {t('T9')}
  STA {t('T1')}
  LDA {t('T10')}
  ADC #$00
  STA {t('T5')}
  LDA {t('T8')}
  BEQ qpos
  LDA #$00
  SEC
  SBC {t('T0')}
  STA {t('T0')}
  LDA #$00
  SBC {t('T1')}
  STA {t('T1')}
  LDA #$00
  SBC {t('T5')}
  STA {t('T5')}
qpos:
  LDA {t('T0')}
  AND #$3F
  STA {t('T6')}
''' + ''.join(f'  LDA {t("T5")}\n  CMP #$80\n  ROR {t("T5")}\n  ROR {t("T1")}\n  ROR {t("T0")}\n' for _ in range(6)) + f'''  LDA {t('T6')}
  CMP #32
  BCC nornd
  INC {t('T0')}
  BNE nornd
  INC {t('T1')}
nornd:
  LDA {t('T2')}
  CLC
  ADC {t('T0')}
  STA {t('T2')}
  LDA {t('T3')}
  ADC {t('T1')}
  STA {t('T3')}
  BPL haveeff
  LDA #$00
  STA {t('T2')}
  STA {t('T3')}
haveeff:
  LDA {t('T2')}
  STA {t('T0')}
  LDA {t('T3')}
  STA {t('T1')}
  LDA #$00
  STA {t('T5')}
  STA {t('T4')}
''' + ''.join(f'  ASL {t("T0")}\n  ROL {t("T1")}\n  ROL {t("T5")}\n' for _ in range(5)) + f'''  ASL {t('T2')}
  ROL {t('T3')}
  ROL {t('T4')}
  LDA {t('T0')}
  SEC
  SBC {t('T2')}
  STA {t('T0')}
  LDA {t('T1')}
  SBC {t('T3')}
  STA {t('T1')}
  LDA {t('T5')}
  SBC {t('T4')}
  STA {t('T5')}
''' + NLD('HALT') + '  BMI vzero\n' + NLD('MV') + f'''  BMI vzero
  AND #$03
  TAX
  LDA MVTAB,X
  STA {t('T6')}
''' + NLD('GAIN') + f'''  CMP #33
  BCC gok
  LDA #32
gok:
  STA {t('T4')}
  LDA {t('T6')}
  JSR mul8
  LDA {t('T10')}
  CMP #16
  BCC vset
  LDA #15
  BNE vset
vzero:
  LDA #$00
vset:
  STA {t('T6')}
  LDA #$60
  STA $F800
  LDA {t('T0')}
  STA $4800
  LDA #$62
  STA $F800
  LDA {t('T1')}
  STA $4800
  LDA #$64
  STA $F800
  LDA {t('T5')}
  AND #$03
  ORA #$E0
  STA $4800
  LDA #$66
  STA $F800
  LDA #$00
  STA $4800
  LDA #$67
  STA $F800
  LDA {t('T6')}
  STA $4800
  LDA #$40
  STA $F800
  RTS
wavefast:
  LDA #$80
  STA $F800
  LDY #$00
wf1:
  LDA ($E4),Y
  AND #$3F
  LSR
  LSR
  STA {t('T4')}
  INY
  INY
  LDA ($E4),Y
  AND #$3C
  ASL
  ASL
  ORA {t('T4')}
  STA $4800
  INY
  INY
  CPY #$20
  BNE wf1
  LDY #$1F
wf2:
  LDA ($E4),Y
  AND #$3F
  LSR
  LSR
  STA {t('T4')}
  DEY
  DEY
  LDA ($E4),Y
  AND #$3C
  ASL
  ASL
  ORA {t('T4')}
  STA $4800
  DEY
  DEY
  BPL wf2
  LDA #$40
  STA $F800
  LDX #$3F
  LDY #$00
  RTS
modfast:
''' + NLD('TWPOS') + f'''  STA {t('T2')}
  LDY #$00
mf1:
  LDA ($E6),Y
  JSR mput
  INY
  CPY #$10
  BNE mf1
mf2:
  DEY
  LDA ($E6),Y
  JSR mput
  CPY #$00
  BNE mf2
  LDA #$40
  STA $F800
  RTS
mput:
  AND #$07
  TAX
  LDA {t('T2')}
  CLC
  ADC #$10
  STA $F800
  STX $4800
  LDA {t('T2')}
  CLC
  ADC #$01
  AND #$1F
  STA {t('T2')}
  RTS
DELTA:
  .byte 0,1,2,4,0,252,254,255
MVTAB:
  .byte 60,40,30,24
'''
CODE = 0xCA00
code, lab = assemble(s, CODE)
assert CODE + len(code) <= 0xE000, hex(CODE + len(code))
tb[CODE - 0xC000:CODE - 0xC000 + len(code)] = code
# redirect the title engine's FDS register writes ($C08A-$C63B code) to the shims
patched = 0
for a in range(0xC08A, 0xC63C):
    o = a - 0xC000; op = tb[o]
    if op in (0x8D, 0x9D) and o + 2 < len(tb):
        r = tb[o + 1] | tb[o + 2] << 8
        if op == 0x8D and r in REGS[:-1]: tgt = lab[f'sh{r:04X}']
        elif op == 0x9D and r == 0x4040: tgt = lab['sh4040']
        else: continue
        tb[o:o + 3] = bytes([0x20, tgt & 0xFF, tgt >> 8]); patched += 1
# 0.5b: replace the bulk wave / mod-table load loops with direct N163 loaders (the per-write shims
# cost ~180 cycles each and pushed the NMI past the title screen's sprite-0 split on section starts)
assert tb[0x2FF:0x301] == bytes.fromhex('A000') and tb[0x315:0x317] == bytes.fromhex('A910')
tb[0x2FF:0x315] = bytes([0x20, lab['modfast'] & 0xFF, lab['modfast'] >> 8, 0x4C, 0x15, 0xC3]) + b'\xEA' * (0x16 - 6)
assert tb[0x361:0x363] == bytes.fromhex('A000') and tb[0x37C:0x37E] == bytes.fromhex('A5E8')
tb[0x361:0x37C] = bytes([0x20, lab['wavefast'] & 0xFF, lab['wavefast'] >> 8, 0x4C, 0x7C, 0xC3]) + b'\xEA' * (0x1B - 6)
# trampoline in bank 6, replacing the NES title engine entry at $8000
B6 = 6 * 0x4000
tr = f'''tramp:
  LDA $FF
  AND #$7F
  STA $2000
  LDA #$10
  STA $F000
  JSR ${lab['fds_init']:04X}
  JSR $C15C
  JSR ${lab['fds_tick']:04X}
  LDA #$0E
  STA $F000
  LDA $FF
  STA $2000
  RTS
'''
b6 = PRG[B6:B6 + 0x4000]
fe = 0x3F6F
while b6[fe] == 0xFF: fe -= 1
TR = 0x8000 + ((fe + 0x10) & ~0x0F)
trc, tl = assemble(tr, TR)
assert TR + len(trc) <= 0xBF70 and all(x == 0xFF for x in b6[TR - 0x8000:TR - 0x8000 + len(trc)])
PRG[B6 + TR - 0x8000:B6 + TR - 0x8000 + len(trc)] = trc
assert PRG[B6:B6 + 5] == bytes.fromhex('A9FF8D1740')
PRG[B6:B6 + 3] = bytes([0x4C, TR & 0xFF, TR >> 8])
# assemble the 256KB PRG: slots 0-7 original (7 = fixed bank copy), slot 8 = title bank + empty, 9-14 empty, 15 = fixed bank
new = bytearray(b'\xFF' * 0x40000)
new[0:0x20000] = PRG
new[8 * 0x4000:8 * 0x4000 + 0x2000] = tb
new[15 * 0x4000:16 * 0x4000] = PRG[7 * 0x4000:8 * 0x4000]
hdr = bytearray(rom[:16]); hdr[4] = 16
out = bytes(hdr) + bytes(new) + bytes(CHR)
import json; json.dump({k: v for k, v in lab.items()}, open("v5b_labels.json", "w"))
name = f'Zelda II - The Adventure of Link (N163 {VERSION}).nes'
open(name, 'wb').write(out)
print(name, hashlib.sha1(out).hexdigest()[:12], f'shim+model {len(code)} bytes, {patched} FDS writes redirected, trampoline @{TR:04X}')

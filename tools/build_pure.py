"""Pure only, last step (Neon Parallax, 2026-12-23: "exactly what we got on FDS"): make the game ask for the disk's sounds where the cartridge
version changed them. Sites come from soundsites.py (cartridge vs disk code); details in the notes file, "Pure = disk".
usage: build_pure.py IN.nes OUT.nes   (Z2_CHORDS, Z2_ROAR: other free spots for two routines, for Redux)
          (IN = build_v8 output with $10 and $20 routed to the recorded disk effects)"""
import sys, os
from asm6502 import assemble
import fdsmusic as fm
rom = bytearray(open(sys.argv[1], 'rb').read()); FX = rom[4] - 1
# $E000-$FFFF is bank 15, but $C000-$DFFF runs from bank 7 (N163 slot register $F000 = $0E): fixed-bank code is patched in the copy that runs
def off(b, a):
    if b == FX: return 16 + (FX if a >= 0xE000 else 7) * 0x4000 + a - 0xC000
    return 16 + b * 0x4000 + a - 0x8000
def put(b, a, expect, new):
    o = off(b, a); e = bytes.fromhex(expect); n = bytes(new) if not isinstance(new, str) else bytes.fromhex(new)
    assert rom[o:o + len(e)] == e, (b, hex(a), rom[o:o + len(e)].hex()); assert len(n) <= len(e)
    rom[o:o + len(e)] = n + b'\xEA' * (len(e) - len(n))
def code(b, a, src):
    c, l = assemble(src, a); o = off(b, a); assert all(v == 0xFF for v in rom[o - 4:o + len(c) + 4]), (b, hex(a))
    rom[o:o + len(c)] = c; return l
J = lambda l: bytes([0x20, l & 0xFF, l >> 8])
# 1. recorded cartridge samples ($E9) -> the disk's extra-channel effects
put(FX, 0xE0A4, 'A90185E9', 'A91085EC'); put(FX, 0xE314, 'A90185E9', 'A91085EC')
put(5, 0x98A9, 'A90185E9', 'A91085EC'); put(5, 0x9AEE, 'A90185E9', 'A91085EC')
put(FX, 0xCA49, 'A90285E9', 'A92085EC')
# 2. three palace bosses: the disk also plays $20 every 256 (one: 128) frames; the cartridge dropped it
roar = lambda pre, asl='': f'w:\n{pre}  LDA $12\n{asl}  BNE r\n  LDA #$20\n  STA $EC\nr:\n  RTS\n'
put(5, 0xA3FA, 'A512D000', J(code(5, 0xBE00, roar(''))['w']))
put(4, 0xB4BB, '203BB5', J(code(4, int(os.environ.get('Z2_ROAR', '0xA7A0'), 16), roar('  JSR $B53B\n'))['w']))
put(4, 0xB1DE, 'A5120AD000', J(code(4, 0xA7C0, roar('', '  ASL\n'))['w']))
# 3. sounds only the cartridge has: leaving a side area to the overworld ($EE=$04), a boss attack ($EE=$10)
put(FX, 0xCF9D, 'A0048CE905', 'A0008CE905')
put(4, 0xBD14, 'A91085EE', 'EAEAEAEA')
# 4. the rising scenery (bank 0 $8ED8): one long cartridge effect -> the disk's $ED=$02 at every step
put(0, 0x8EEB, 'AD9F04D007A91085EC8D9F04', '4CF78E' + 'EE6307A90285ED60')
put(0, 0x8F54, 'EE6307', '20EE8E')
# 5. music request 4 comes straight away on the disk; the cartridge plays effect $EE=$02 first
put(0, 0x90E1, 'C904D005A90285EE6085EB60', '85EB60')
# 6. effect $EE=$02: the disk's chords instead of the cartridge's sweep (both 80 frames, then music 4)
d = fm.FS['MAIN-PRG']['data']; D = lambda a, n: [d[a - 0x6340 + i] for i in range(n)]
per = lambda i: tuple(D(0x6500 + i, 2)); N6 = off(6, 0x918F); npt = {tuple(rom[N6 + i:N6 + i + 2]): i for i in range(0x3E, -1, -2)}
B = lambda v: ','.join(map(str, v)); P = lambda a: B([0] + [npt[per(i)] for i in D(a + 1, 7)])
l = code(6, int(os.environ.get('Z2_CHORDS', '0xBD00'), 16), f'''start:
  JSR $93C3
  LDA #$50
  STA $07F7
  LDA #$07
  STA $07F6
  LDX #$9F
  LDY #$7F
  JSR $9031
  JSR $9038
  LDA #$60
  STA $4008
tick:
  LDA $07F7
  LDY $07F6
  CMP TIME,Y
  BNE same
  LDA SQ1,Y
  JSR $9042
  LDY $07F6
  LDA SQ2,Y
  JSR $9067
  LDY $07F6
  LDA TRI,Y
  JSR $906B
  DEC $07F6
same:
  LDA $07F7
  CMP #$01
  BNE done
  JSR $9B43
  LDA #$01
  STA $4008
  LDA #$04
  STA $EB
done:
  JMP $953C
TIME:
  .byte {B([0] + D(0x663B, 7))}
SQ1:
  .byte {P(0x6641)}
SQ2:
  .byte {P(0x6648)}
TRI:
  .byte {P(0x664F)}
''')
put(6, 0x942B, '20C393', bytes([0x4C, l['start'] & 0xFF, l['start'] >> 8]))
put(6, 0x9447, 'ADF707', bytes([0x4C, l['tick'] & 0xFF, l['tick'] >> 8]))
# 7. effect reset ($EF=$01): the disk only stops its extra channel; the cartridge also cut square 1 and noise
put(6, 0x92A3, '8EE1078EFA078EE0078EDF07A2108E00408E0C40A20F8E1540D03F', 'ADFF074CFD92')
# 8. Great Palace song $40 plays once on the disk (16 seconds, until the game asks again); the cartridge loops it
put(6, 0x9B2E, '295F', '291F')
open(sys.argv[2], 'wb').write(rom); print('pure ok')

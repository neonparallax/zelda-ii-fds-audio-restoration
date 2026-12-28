"""Zelda II Redux (Neon Parallax's 2023-07-25 build) -> Namco 163 conversion base (equivalent of z2_n163_m1 + 0.8 CHR switch).
1) undo Redux's 'FDS Battle Theme in East Hyrule' (IcePenguin) - the N163 Hybrid plays the real FDS battle theme there;
2) mapper conversion with a fixed-bank layout that avoids Redux's code at $FF4C-$FF6F;
3) Redux's overworld tile animation (bank 0 $AA40, direct MMC1 CHR writes) -> our CHR switch."""
import hashlib
H = 16
base = open('vanilla.nes', 'rb').read()
import os
SRC, OUT = os.environ.get('Z2_REDUX', 'redux.nes'), os.environ.get('Z2_REDUX_OUT', 'redux_n163_base.nes')
rom = bytearray(open(SRC, 'rb').read())
# Neon Parallax's Redux (six options), or plain Redux 3.0 as downloaded (2023-07-25; public release base)
assert os.environ.get('Z2_ANY') or hashlib.sha1(rom).hexdigest()[:8] in ('39007daf', '42ac8055'), SRC
def off(b, a): return H + b * 0x4000 + a - (0xC000 if b == 7 else 0x8000)
# ---- 1) revert the battle-theme changes (vanilla bytes) ----
BT = {0: [(0x8891, 0x8895), (0xA8F0, 0xA916)],
      6: [(0x9489, 0x948D), (0x9DC0, 0x9DD6), (0xA000, 0xA3B9), (0xB072, 0xB3D4)],
      7: [(0xC436, 0xC439), (0xCBAA, 0xCBAD), (0xCBC8, 0xCBCD), (0xFEAA, 0xFECC)]}
for b, rs in BT.items():
    for s, e in rs: rom[off(b, s):off(b, e)] = base[off(b, s):off(b, e)]
assert all(x == 0xFF for x in rom[off(7, 0xFEAA):off(7, 0xFED0)])
# ---- 2) mapper conversion ----
rom[6], rom[7] = 0x32, 0x10   # mapper 19 (Namco 163), battery
def put(b, a, hexs, expect=None):
    d = bytes.fromhex(hexs.replace(' ', ''))
    if expect is not None: assert rom[off(b, a):off(b, a) + len(expect)] == expect, (b, hex(a), rom[off(b, a):off(b, a) + len(expect)].hex())
    rom[off(b, a):off(b, a) + len(d)] = d
for b in range(7):   # banked copies of the MMC1 routines
    put(b, 0xBF9D, '4C 9D FF', base[off(b, 0xBF9D):off(b, 0xBF9D) + 3])
    put(b, 0xBFB1, '4C AA FE', base[off(b, 0xBFB1):off(b, 0xBFB1) + 3])
    put(b, 0xBFCC, '4C CC FF', base[off(b, 0xBFCC):off(b, 0xBFCC) + 3])
V = lambda a, n: base[off(7, a):off(7, a) + n]
# reset: MMC1 register resets -> N163 setup (PRG-RAM write enable, $C000 window = fixed bank 14)
put(7, 0xFF81, 'A9 40 8D 00 F8 A9 0E 8D 00 F0 EA EA', V(0xFF81, 12))
# mirroring ($FF9D): bit0 = MMC1 H/V; NT regs $C000=$E0 (set in CHR tail), $C800/$D000 by bit0, $D800=$E1
put(7, 0xFF9D, '4A A9 E0 69 00 8D 00 D0 49 01 8D 00 C8 09 01 8D 00 D8 60', V(0xFF9D, 19))
# CHR switch: $FFB1 -> $FEAA (8 x 1KB from the MMC1 8KB value), tail at $FFB4, $C000 nametable reg, RTS at $FFC4
put(7, 0xFFB1, '4C AA FE', V(0xFFB1, 3))
put(7, 0xFEAA, '29 1E 0A 0A 8D 00 80 09 01 8D 00 88 09 02 8D 00 98 09 04 8D 00 B8 49 01 8D 00 B0 49 02 8D 00 A0 4C B4 FF')
put(7, 0xFFB4, '49 01 8D 00 A8 49 07 8D 00 90 A9 E0 8D 00 C0 EA', V(0xFFB4, 16))
assert rom[off(7, 0xFFC4)] == 0x60
# PRG switch ($FFCC): 16KB MMC1 bank n -> 8KB 2n at $8000, 2n+1 at $A000 (|$C0 keeps CHR-RAM disabled); returns A>>4
put(7, 0xFFCC, '48 29 07 0A 8D 00 E0 09 C1 8D 00 E8 68 4A 4A 4A 4A 60', V(0xFFCC, 18))
# ---- 3) Redux overworld animation (bank 0): same 4 CHR banks through our CHR switch ----
assert rom[off(0, 0xAA40):off(0, 0xAA4C)] == bytes.fromhex('A51229304A4A4A4AA8B970AA')
put(0, 0xAA40, 'A5 12 29 30 4A 4A 4A 4A A8 B9 70 AA 4C B1 FF')
rom[off(0, 0xAA4F):off(0, 0xAA68)] = b'\xFF' * (0xAA68 - 0xAA4F)
put(0, 0xAA70, '10 1A 1C 1E', bytes.fromhex('10101010'))
open(OUT, 'wb').write(rom)
print(OUT, hashlib.sha1(rom).hexdigest()[:12])

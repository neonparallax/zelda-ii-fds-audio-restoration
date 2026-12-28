"""Reference FDS-channel model at frame resolution (what the 6502 shim must reproduce).
Feeds on per-frame FDS register write lists; returns per-frame (N163 freq F, N163 volume, wave32)."""
MV = [60, 40, 30, 24]          # master volume -> N163 scale factor (/256), calibrated: gain 32 @100% ~ vol 7.5
class FDS:
    def __init__(s):
        s.plo = s.phi = 0; s.halt = 0x80; s.vmode = 0x80; s.speed = 0; s.gain = 0; s.timer = 0
        s.mgain = 0; s.mcnt = 0; s.mflo = 0; s.mfhi = 0x80; s.macc = 0; s.mpos = 0; s.mv = 0
        s.twpos = 0; s.table = [0] * 32; s.wave = [0] * 32
    def write(s, a, v):
        if 0x4040 <= a < 0x4080:
            x = a - 0x4040
            if x % 2 == 0: s.wave[x // 2] = (v & 0x3F) >> 2
        elif a == 0x4080:
            s.vmode = v & 0xC0; 
            if v & 0x80: s.gain = v & 0x3F
            else: s.speed = v & 0x3F; s.timer = 0
        elif a == 0x4082: s.plo = v
        elif a == 0x4083: s.phi = v & 0x0F; s.halt = v & 0xC0
        elif a == 0x4084: s.mgain = v & 0x3F
        elif a == 0x4085: s.mcnt = v & 0x7F
        elif a == 0x4086: s.mflo = v
        elif a == 0x4087:
            s.mfhi = v & 0x8F
            if v & 0x80: s.macc = 0
        elif a == 0x4088:
            if s.mfhi & 0x80: s.table[s.twpos] = v & 7; s.twpos = (s.twpos + 1) & 31
        elif a == 0x4089: s.mv = v & 0x83
    def tick(s):
        # volume envelope (units of 8 CPU cycles; 29780/8 ~ 3723 per frame; period (speed+1)*232)
        if not (s.vmode & 0x80) and not (s.halt & 0x40):
            s.timer += 3723; per = (s.speed + 1) * 232
            while s.timer >= per:
                s.timer -= per
                if s.vmode & 0x40: s.gain = min(32, s.gain + 1)
                else: s.gain = max(0, s.gain - 1)
            s.timer &= 0xFFFF
        pitch = s.phi << 8 | s.plo
        if not (s.mfhi & 0x80):
            freq = (s.mfhi & 0x0F) << 8 | s.mflo
            s.macc += freq * 116
            steps = s.macc >> 8; s.macc &= 0xFF
            for _ in range(steps):
                e = s.table[s.mpos >> 1]; s.mpos = (s.mpos + 1) & 63
                c = s.mcnt - 128 if s.mcnt & 64 else s.mcnt
                c = 0 if e == 4 else c + [0, 1, 2, 4, 0, -4, -2, -1][e]
                s.mcnt = c & 0x7F
        eff = pitch
        if s.mgain:
            c = s.mcnt - 128 if s.mcnt & 64 else s.mcnt
            temp = c * s.mgain; rem = temp & 0xF; temp >>= 4
            if rem > 0 and not (temp & 0x80): temp += -1 if c < 0 else 2
            if temp >= 192: temp -= 256
            elif temp < -64: temp += 256
            p = pitch * temp; rem = p & 0x3F; p >>= 6
            if rem >= 32: p += 1
            eff = max(0, pitch + p)
        vol = 0
        if not (s.halt & 0x80) and not (s.mv & 0x80):
            vol = min(15, (min(s.gain, 32) * MV[s.mv & 3]) >> 8)
        return (eff * 30) & 0x3FFFF, vol

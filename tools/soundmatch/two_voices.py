"""Two N163 voices for one sound: channel 8 plays it, channel 7 plays what 4-bit rounding cut off, at volume 1. Neon Parallax's NT Mini, 2026-12-25 (Static Lab 0.1): clearly less static than one voice.
Converter modes ending in n (s9bn, y96n). It only works while both voices stand at the same step of their waveforms, so:
  slips(writes) -> list of reasons why they could come apart; empty = they cannot. convert.py calls it on every stream, build() on what the player really wrote in Mesen.
  build(streams, out) -> a listening ROM (up to 11 sounds, one 8K bank each); names = lines on the screen. Good for pitch ways (one waveform, pitch 9 times a frame), not for new waveforms every frame (vL)."""
import zlib
from pathlib import Path
A = 15          # CPU cycles between a byte for channel 8 and the same byte for channel 7: the chip serves 7 one turn after 8
def slips(W):
    """W = (cycle, register, value) in order of time"""
    bad = []; last = {}; W = [w for w in W if 0x70 <= w[1] < 0x80]; P8 = {(c, r, v) for c, r, v in W if r in (0x78, 0x7A, 0x7C)}; P7 = {(c, r, v) for c, r, v in W if r in (0x70, 0x72, 0x74)}
    on = min((c for c, r, v in W if r == 0x77 and v & 15), default=None)
    if on is None: return []                                    # the second voice is never heard
    # pitches stopped just before the positions are set need no twin: the voices start again from 0 anyway
    free = set(); wait = []
    for c, r, v in W:
        if r in (0x78, 0x7A, 0x7C, 0x70, 0x72, 0x74):
            if v and (r & 7 != 4 or v & 3): wait = []
            else: wait.append((c, r, v))
        elif r in (0x71, 0x73, 0x75, 0x79, 0x7B, 0x7D): free |= set(wait)
    reg = {}
    for c, r, v in sorted(P8 - free):
        if (c + A, r - 8, v) not in P7: bad.append('cycle %d: $%02X = %02X has no twin 15 cycles later' % (c, r, v))
    for c, r, v in sorted(P7 - free):
        if (c - A, r + 8, v) not in P8: bad.append('cycle %d: $%02X = %02X does not follow channel 8 by 15 cycles' % (c, r, v))
    for c, r, v in W:
        if r in (0x71, 0x73, 0x75, 0x79, 0x7B, 0x7D):
            q = 0x70 if r < 0x78 else 0x78
            if reg.get(q, 1) or reg.get(q + 2, 1) or reg.get(q + 4, 1) & 3: bad.append('cycle %d: position $%02X written while its pitch is not 0' % (c, r))
            if v: bad.append('cycle %d: position $%02X not set to 0' % (c, r))
            reg['set', r] = c
        reg[r] = v
    if any(('set', r) not in reg for r in (0x71, 0x73, 0x75, 0x79, 0x7B, 0x7D)): bad.append('the positions of the two voices are never set to 0')
    return bad
def song(st):
    """-> bytes per frame: volume (+$80 = new waveforms), second volume, [second waveform's place, bytes, both waveforms], 9 pitches with the length in them"""
    b = bytearray(); L = 64; fine = False
    for f in st:
        assert 'parts' not in f and not any(isinstance(F, tuple) for F in f['F']), 'two voices: only for ways that keep one waveform (s9bn, y96n)'
        w = b''
        if f['wave']:
            L, s = f['wave']; q = f.get('fine') or [8] * L; fine = any(z != 8 for z in q); assert L <= 96
            w = bytes(s[i] | s[i + 1] << 4 for i in range(0, L, 2)) + bytes(q[i] | q[i + 1] << 4 for i in range(0, L, 2)); w = bytes([L, len(w)]) + w
        b += bytes([f['vol'] | (0x80 if w else 0), 1 if fine and f['vol'] else 0]) + w
        for x in (f['F'] + [f['F'][-1]] * 9)[:9]: b += bytes([x & 255, x >> 8 & 255, x >> 16 & 3 | (256 - L) & 0xFC])
    b.append(0xFF); assert len(b) <= 0x2000, f'{len(b)} bytes: longer than one 8K bank'; return bytes(b)
def routine(prefix=''):
    """The player as 6502 text (labels init, play ...; prefix is put before each). It needs songbank / songmode tables and the constants W1, WN; $FB = sound number + 1 starts one."""
    import re, static_lab as SL
    a = '  LDA #$80\n  STA $F800\n  LDX #$40\nw0:'; assert SL.PLAY.count(a) == 1
    play = SL.PLAY.replace(a, '  LDA #$76\n  STA $F800\n  LDA ($F0),Y\n  STA $4800\n  INY\n  LDA #$80\n  STA $F800\n  LDA ($F0),Y\n  TAX\n  INY\nw0:')
    a = '$78,$7A,$7C,$79,$7B,$7D,$70,$72,$74,$71,$73,$75'; assert play.count(a) == 1      # Static Lab 0.1 set the positions before it stopped the pitches; used from the last to the first, both halves in one turn
    play = play.replace(a, '$7D,$7B,$79,$7C,$7A,$78,$75,$73,$71,$74,$72,$70')
    if prefix:
        for l in re.findall(r'^(\w+):', play, re.M): play = re.sub(r'(?<![\w$#])%s(?!\w)' % l, prefix + l, play)
    return play
def constants(): import static_lab as SL; return dict(W1=round(SL.WAIT1 / 104), WN=round(SL.WAITN / 104))
def build(streams, out, title='TWO VOICES', names=None):
    import versions_rom as VR; from asm6502 import assemble
    names = [n.upper() for n in names or [f'SOUND {i + 1}' for i in range(len(streams))]]; songs = [song(s) for s in streams]; assert len(songs) <= 11
    play = routine()
    text = {2: title.upper(), 4: 'UP/DOWN CHOOSE   A PLAY', **{7 + 2 * i: '  ' + n for i, n in enumerate(names)}}; scr = bytearray(b' ' * 960 + bytes(64)); miss = {c for t in text.values() for c in t} - set(VR.FONT); assert not miss, miss
    for r, t in text.items(): scr[r * 32 + 2:r * 32 + 2 + len(t)] = t.encode()
    chr_ = bytearray(8192)
    for c, b in VR.FONT.items(): chr_[ord(c) * 16:ord(c) * 16 + 8] = b
    db = lambda n, b: n + ':\n' + ''.join('  .byte ' + ','.join(map(str, b[i:i + 16])) + '\n' for i in range(0, len(b), 16)); pal = bytes([0x0F, 0x30, 0x10, 0x00] * 4 + [0x0F, 0x27, 0x27, 0x27] * 4); n = len(songs)
    src = VR.MENU + play + db('songbank', bytes(range(n))) + db('songmode', bytes([0x30] * n)) + db('ypos', bytes(8 * (7 + 2 * i) - 1 for i in range(n))) + db('xpos', bytes([16] * n)) + db('pal', pal) + db('screen', bytes(scr))
    code, lab = assemble(src, 0xE000, dict(COUNT=n, **constants())); prg = b''.join(s.ljust(0x2000, b'\0') for s in songs).ljust(0x1E000, b'\0') + code.ljust(0x1FFA, b'\0') + b''.join(lab[k].to_bytes(2, 'little') for k in ('nmi', 'reset', 'irq'))
    rom = b'NES\x1a\x08\x10\x30\x10' + bytes(8) + prg + bytes(chr_) * 16; Path(out).write_bytes(rom); return lab['play'], zlib.crc32(rom)
def play(streams, secs, out, title='TWO VOICES', names=None):
    """Builds the ROM, plays every line in Mesen and stops if the voices could slip. -> clips"""
    import chip, compare as K; hook, crc = build(streams, out, title, names); n = int(secs * 60); t = 200; res = []
    for i in range(len(streams)):
        c = K.M.capture(str(out), ticks=t + n + 5, hook=hook, inputs=tuple([(60 + 8 * j, 64 + 8 * j, 'down') for j in range(i)] + [(t, t + 4, 'a')]), chip='n163')
        bad = slips([(a, b - 0x10000, v) for a, b, v in c['writes'] if b >= 0x10000 and a > c['ticks'][t - 6]])
        if bad: raise SystemExit(f'{Path(out).name} line {i + 1}: the two voices could slip:\n  ' + '\n  '.join(bad[:5]))
        r = K.M.clip(c, t - 4, t + n); r['audio'] = chip.replay(c, t - 4, t + n) * .29; res.append(r)
    return res, crc

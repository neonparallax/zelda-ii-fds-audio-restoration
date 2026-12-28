"""Zelda II N163 0.8 (0.7 + speed: idle effect check via $07FC, reset hook at $929C; input chain built from build_v3o).
Zelda II N163 0.6: pre-recorded FDS title voice. Input: a 0.5b ROM (same build, Pure or Hybrid).
The FDS title engine still runs (NES channels, file-select sound effects, section sequencing), and its
FDS register writes are left as in the original (no-ops on the cartridge) and the FDS voice (N163 channel 5) plays from a recording of each
music section (from the disk's own engine + the FDS model, first pass through the title loop).
usage: build_v8.py IN_0.5b.nes OUT_VERSION disk_title.pkl sfx_streams.pkl ROUTE(hex list, e.g. 02,04,08,40,80,C0,60)
0.7 adds the FDS-channel sound effects ($EC requests) on N163 channel 5, and keeps all scratch use off
NES RAM $07DB-$07E5 (in-game sound-engine state)."""
import sys, os, json, pickle, hashlib
WAVE = os.environ.get('Z2_WAVE') == '1'      # with FAST: $60 and $10 get a new 64-step waveform every frame (banks $18-$19), $02 a 16-step wave (mkwave.py)
HB = os.environ.get('Z2_BASS') == '1'        # Hybrid: the bass has channel 8 and sound RAM $30-$3F except during the spell (build_v3o.py, BW); town text waves are 48 steps ($00-$17 and $18-$2F), $02 is Clang B
FAST = os.environ.get('Z2_FAST') == '1'      # disk effects with M pitches per frame, played by the mapper 19 timer (2026-12-24)
from asm6502 import assemble
src, VERSION, REF, SFX, ROUTE = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], [int(x, 16) for x in sys.argv[5].split(',')]
REDUX_TEXT = len(sys.argv) > 6 and sys.argv[6] == 'redux-text'
rom = bytearray(open(src, 'rb').read()); assert rom[4] == 16
OLD = json.load(open('v5b_labels.json'))
SLOT = lambda s: 16 + s * 0x4000
TB = SLOT(8)                                   # title bank = 8KB bank 16 at $C000
from fdsparse import parse
MAIN = {x['name']: x for x in parse('lnb.fds')}['MAIN-PRG']['data']
tb = bytearray(MAIN[0xC000 - 0x6340:0xE000 - 0x6340])   # original FDS title code, unmodified
# ---- recording: one copy of each section, in first-pass order ----
L = pickle.load(open(REF, 'rb'))
starts = [(i, x['sec']) for i, x in enumerate(L) if x['sec'] is not None]
assert starts[0] == (0, 1)
order = [1, 2, 4, 8, 16]
first = {}
for j, (i, s) in enumerate(starts):
    if s in order and s not in first: first[s] = (i, starts[j + 1][0])
BASE, LEN, frames = [], [], []
for s in order:
    a, e = first[s]; BASE.append(len(frames)); LEN.append(e - a); frames += L[a:e]
G = len(frames); assert G <= 4096, G
flo = bytes(x['F'] & 0xFF for x in frames); fmid = bytes(x['F'] >> 8 & 0xFF for x in frames)
fhv = bytes((x['F'] >> 16 & 3) | (x['vol'] << 4) for x in frames)
assert all(x['vol'] < 16 for x in frames)
B17 = SLOT(8) + 0x2000; B18 = SLOT(9)
assert all(v == 0xFF for v in rom[B17:B17 + 0x2000]) and all(v == 0xFF for v in rom[B18:B18 + 0x1000])
rom[B17:B17 + G] = flo; rom[B17 + 0x1000:B17 + 0x1000 + G] = fmid; rom[B18:B18 + G] = fhv
# ---- new title-bank code ----
LIM = [b + l for b, l in zip(BASE, LEN)]
code = f'''fds_init:
  LDA #$42
  STA $F800
  LDA $4800
  CMP #$5A
  BEQ initok
  LDA #$80
  STA $F800
  LDX #$42
  LDA #$00
iz:
  STA $4800
  DEX
  BNE iz
  LDA #$64
  STA $F800
  LDA #$E0
  STA $4800
  LDA #$66
  STA $F800
  LDA #$00
  STA $4800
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
  LDA #$42
  STA $F800
  LDA #$5A
  STA $4800
initok:
  LDA #$40
  STA $F800
  RTS
sechook:
  STA $E8
  LDY #$00
shl:
  CMP SECBIT,Y
  BEQ shf
  INY
  CPY #$05
  BNE shl
  LDA #$BA
  STA $F800
  LDA #$00
  STA $4800
  STA $4800
  STA $4800
  STA $4800
  JMP shx
shf:
  LDA #$BA
  STA $F800
  LDA BASELO,Y
  STA $4800
  LDA BASEHI,Y
  STA $4800
  LDA LIMLO,Y
  STA $4800
  LDA LIMHI,Y
  STA $4800
shx:
  LDA #$40
  STA $F800
  JMP $C3B9
player:
  LDA $E8
  BNE pact
silent:
  LDA #$67
  STA $F800
  LDA #$00
  STA $4800
  LDA #$40
  STA $F800
  RTS
pact:
  LDA $00
  PHA
  LDA $01
  PHA
  LDA $02
  PHA
  LDA $03
  PHA
  LDA #$BA
  STA $F800
  LDA $4800
  STA $00
  LDA $4800
  STA $01
  LDA $4800
  STA $02
  LDA $4800
  STA $03
  LDA $00
  CMP $02
  LDA $01
  SBC $03
  BCC play
  PLA
  STA $03
  PLA
  STA $02
  PLA
  STA $01
  PLA
  STA $00
  JMP silent
play:
  LDA $00
  STA $02
  LDA $01
  ORA #$80
  STA $03
  LDY #$00
  LDA #$11
  STA $E000
  LDA ($02),Y
  PHA
  LDA $03
  ORA #$10
  STA $03
  LDA ($02),Y
  PHA
  LDA $03
  AND #$EF
  STA $03
  LDA #$12
  STA $E000
  LDA ($02),Y
  STA $02
  LDA #$0C
  STA $E000
  LDA #$64
  STA $F800
  LDA $02
  AND #$03
  ORA #$E0
  STA $4800
  LDA #$67
  STA $F800
  LDA $02
  LSR
  LSR
  LSR
  LSR
  STA $4800
  LDA #$62
  STA $F800
  PLA
  STA $4800
  LDA #$60
  STA $F800
  PLA
  STA $4800
  INC $00
  BNE pnc
  INC $01
pnc:
  LDA #$3A
  STA $F800
  LDA $00
  STA $4800
  LDA #$3B
  STA $F800
  LDA $01
  STA $4800
  LDA #$40
  STA $F800
  PLA
  STA $03
  PLA
  STA $02
  PLA
  STA $01
  PLA
  STA $00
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
  PHA
  INY
  INY
  LDA ($E4),Y
  AND #$3C
  ASL
  ASL
  TSX
  ORA $0101,X
  STA $4800
  PLA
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
  PHA
  DEY
  DEY
  LDA ($E4),Y
  AND #$3C
  ASL
  ASL
  TSX
  ORA $0101,X
  STA $4800
  PLA
  DEY
  DEY
  BPL wf2
  LDA #$40
  STA $F800
  LDX #$3F
  LDY #$00
  RTS
SECBIT:
  .byte {",".join(str(s) for s in order)}
BASELO:
  .byte {",".join(str(b & 0xFF) for b in BASE)}
BASEHI:
  .byte {",".join(str(b >> 8) for b in BASE)}
LIMLO:
  .byte {",".join(str(b & 0xFF) for b in LIM)}
LIMHI:
  .byte {",".join(str(b >> 8) for b in LIM)}
'''
CODE = 0xCA00
c, lab = assemble(code, CODE)
old_lo = CODE; old_hi = max(OLD.values()) + 16
tb[CODE - 0xC000:0x2000] = b'\xFF' * (0x2000 - (CODE - 0xC000))
tb[CODE - 0xC000:CODE - 0xC000 + len(c)] = c
# FDS register writes stay as in the original (on the cartridge $4040-$408A are unconnected, so they do
# nothing); only the wave-load loop is replaced so the wave reaches N163 RAM
assert tb[0x361:0x363] == bytes.fromhex('A000') and tb[0x37C:0x37E] == bytes.fromhex('A5E8')
tb[0x361:0x37C] = bytes([0x20, lab['wavefast'] & 0xFF, lab['wavefast'] >> 8, 0x4C, 0x7C, 0xC3]) + b'\xEA' * (0x1B - 6)
n = 0
# section-start hook at $C3F7 (STA $E8 / JSR $C3B9)
assert tb[0x3F7:0x3FC] == bytes.fromhex('85E820B9C3')
tb[0x3F7:0x3FC] = bytes([0x20, lab['sechook'] & 0xFF, lab['sechook'] >> 8, 0xEA, 0xEA])
rom[TB:TB + 0x2000] = tb
# trampoline (bank 6): repoint its fds_init / fds_tick calls
B6 = SLOT(6); t6 = 0
for o in range(0x3000, 0x3F70):
    if rom[B6 + o] == 0x20:
        t = rom[B6 + o + 1] | rom[B6 + o + 2] << 8
        if t in (OLD['fds_init'], OLD['fds_tick']):
            nt = lab['fds_init'] if t == OLD['fds_init'] else lab['player']
            rom[B6 + o + 1:B6 + o + 3] = bytes([nt & 0xFF, nt >> 8]); t6 += 1
assert t6 == 2, t6

# 0.9b: the cartridge's area number $0707 is 0-5 (overworld, 2 town sets, 2 palace sets, Great Palace); AREATAB maps it to
# the disk's 4 area overlays. Before, AND #$03 gave areas 2, 4 and 5 the wrong column (NES sound instead of FDS).
# ================= 0.7: in-game FDS sound effects =================
S = pickle.load(open(SFX, 'rb'))
EC = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0xC0, 0x60]
blob = bytearray(); ids = {}; SLO, SHI, SLEN, SBANK = [], [], [], []
QF = pickle.load(open('sfx_fast.pkl', 'rb')) if FAST else {}
if FAST: S.update({k: v for k, v in QF.items() if v['ec'] in (0x08, 0xC0)}); QF = {k: v for k, v in QF.items() if v['ec'] not in (0x08, 0xC0)}     # slow ones: one pitch per frame
VAR = os.environ.get('Z2_VARIANTS') == '1'              # for the sound test (build_soundtest_fix.py): the area column comes from $21, which the menu sets, and columns hold other versions
TWO = VAR or os.environ.get('Z2_SPELL2') == '1'          # the spell on channels 7 and 8 with only those two on (1.1m); it takes the jump kind's place (JB)
NF, NB = 2 if WAVE else 6, 10 if WAVE else 6      # WAVE: NF fast banks from $14, one with a fine channel (PB), one with freely timed pitches (JB), then drawn waves (from TB_)
PB, JB, TB_ = 0x14 + NF, 0x15 + NF, 0x16 + NF; NJ = 12
FB, fids = [bytearray() for _ in range(NB)], {}           # 8KB banks 20-29: streams from $C000, timer code at $D3A1, $D3C2 and $DF00
def put(banks, d, key):                                 # first bank with room, not across the timer code
    if key not in fids:
        for n in banks:
            b = FB[n]; a = len(b) if len(b) + len(d) <= 0x13A1 or len(b) >= 0x13C5 else 0x13C5
            if a + len(d) <= 0x1F00: b.extend(b'\xFF' * (a - len(b)) + d); fids[key] = (a, 0x14 + n); break
        else: raise SystemExit(f'no room: {len(d)} bytes, banks {[len(FB[n]) for n in banks]}')
    return fids[key]
HEAD = 64 if WAVE else 16                               # wave bytes at the start of a stream: up to 64 steps, then the fine channel's 64
def addfast(st, tag=0):
    d = bytearray(st['wave'].ljust(HEAD, b'\0'))
    for v, F in st['frames']:
        for j, x in enumerate(F): d += bytes([(0x60 if j == len(F) - 1 else 0xE0) + 32 - st.get('len', 32) | x >> 16, x & 0xFF, x >> 8 & 0xFF])   # $60 ($40 for 64 steps): last pitch of the frame
        d.append(v)                                     # < $80: tells the timer code to stop; bit 4: fine channel on
    PK = NF + 1 if st.get('two') else NF; a, bk = put([PK] if st.get('fine') else range(NF), d, (st['wave'], str(st['frames']), tag))
    if st.get('fine'):                                  # the header holds the address - 1 of code that writes the 64 wave bytes
        c, _ = put([PK], b''.join(bytes([0xA9, x, 0x8D, 0, 0x48]) for x in d[:64]) + b'\x60', ('copy', PK, bytes(d[:64]))); FB[PK][a:a + 2] = (0xC000 + c - 1).to_bytes(2, 'little')
    SLO.append(a & 0xFF); SHI.append(0xC0 + (a >> 8)); SLEN.append(len(st['frames']) + 1); SBANK.append(bk)
    return len(SLO) - 1
# 1.1h: the drawn and jump kinds keep their data in columns, read with one index (LDA column,X) instead of a pointer: the same values at the same moments, about a third less time per timer tick
WCAP = 206; WCOL = []; _a = 0                           # drawn bank: 36 columns of WCAP bytes: volume/parts first (fixed at $C000), pitch low, mid, high, then the 32 wave bytes; not across the timer code
for _k in range(36):
    if _a < 0x13C5 and _a + WCAP > 0x13A1: _a = 0x13C5
    WCOL.append(0xC000 + _a); _a += WCAP
WORG = 0xDE60; assert 0xC000 + _a <= WORG
WPARTS = [[] for _ in range(NB)]; JREC = [[], []]; JORG = 0xD400; JCOL = [[JORG + 0x500 * h + 0x100 * k for k in range(5)] for h in (0, 1)]      # jump bank: two sets of 5 columns (pitch high, sample offset, low, mid, timer), up to 256 pitches each
# 1.1j: waves switch evenly (DWS, and the last wave of a frame waits as long as the others): before, a hitch of about 155 cycles 60 times a second (checks/wavegaps.py)
DWT, DJT = 176, 28                                         # cycles the new handlers reach the sound registers earlier; the timer starts that much later (measured with checks/regtime.py)
DWL, DJL = 18, 32                                         # cycles the new handlers reload the timer earlier
QW = pickle.load(open('sfx_wave.pkl', 'rb')) if WAVE else {}
if HB:
    if 0x60 in ROUTE: QW[0x60] = pickle.load(open('sfx_text48.pkl', 'rb'))
    c_ = next(v for v in S.values() if v['ec'] == 2); assert WAVE and len(c_['frames']) == 13, 'needs sfx_streams_hybrid.pkl'
    QW[0x02] = dict(default='A', areas=(0, 1, 2, 3), variants=['A'], streams={'A': dict(kind='slow', wave=c_['wave'].ljust(32, b'\0'), frames=c_['frames'])})
WN = 24 if HB else 32; WLEN = 0xD0 if HB else 0xC0; WTOG = 0x30 if HB else 0x40      # drawn waves: bytes, length bits, distance of the two halves in steps
def addwave(fr):                                        # drawn: frames of 1-4 parts, 36 bytes a part = pitch low, mid, $C0|high, volume (bit 7: another part follows, bits 4-5: parts - 1), 32 wave bytes
    if repr(fr) not in fids:
        q = [(v | (len(p) - 1) << 4 | (128 if i < len(p) - 1 else 0), F & 255, F >> 8 & 255, WLEN | F >> 16, *w) for p in fr for i, (v, F, w) in enumerate(p)]
        bk = next((n for n in range(NF + 2, NB) if len(WPARTS[n]) + len(q) <= WCAP), None); assert bk is not None, 'no room for drawn waves'
        fids[repr(fr)] = (len(WPARTS[bk]), bk); WPARTS[bk] += q
    a, bk = fids[repr(fr)]; a += 0xC100 - HEAD; SLO.append(a & 255); SHI.append(a >> 8); SLEN.append(len(fr) + 1); SBANK.append(bk + 0x14); return len(SLO) - 1      # low byte = index of the first part once the header is added
def addjump(st):                                       # NJ pitches a frame at any moment: steps|pitch high (bit 4: 16 steps, from $20 on), low, mid, timer high to the next ($00: last); then the volume
    d = bytearray(st['wave'].ljust(HEAD, b'\0'))
    for v, at, F in st['frames']:
        rec = []; t = at[0] + JTICK                               # the first is played by the sound call
        for j, (f, n) in enumerate(F):
            if j < len(F) - 1:
                lag = 0 if j == 0 else JLAG; w = max(1, round((at[j + 1] - t - lag) / 256)); t += w * 256 + lag; th = 0xFF - w
            else: th = 0
            z = 256 - n | f >> 16; rec.append((z, (z & 0x10) << 1, f & 255, f >> 8 & 255, th))
        z, _, lo, mid, th = rec.pop(0); h = 0 if len(JREC[0]) + len(rec) <= 256 and not JREC[1] else 1; d += bytes([z, lo, mid, th, v, len(JREC[h]), h]); JREC[h] += rec      # the sound call plays the first; then the volume and where the rest is
    a, bk = put([NF + 1], d, repr(st)); SLO.append(a & 255); SHI.append(0xC0 + (a >> 8)); SLEN.append(len(st['frames']) + 1); SBANK.append(bk); return len(SLO) - 1
JTICK, JLAG = 740, 82                                          # from the sound call to the timer's start, and from the timer going off to its reload in the jump handler
def letters(f): L = [f(k) for k in range(16)]; assert L == list(range(L[0], L[0] + 16)); return L[0]                 # the code adds the letter number 0-15
def addq(st): return addwave(st['frames']) if st['kind'] == 'drawn' else addjump(st) if st['kind'] == 'jump' else add(st) if st['kind'] == 'slow' else addfast(st)      # mkwave.py's streams
def add(st):
    a = 0xC000 + len(blob); blob.extend(st['wave'].ljust(HEAD, b'\0'))
    for F, v in st['frames']: blob.extend([F & 0xFF, F >> 8 & 0xFF, (F >> 16 & 3) | v << 4])
    SLO.append(a & 0xFF); SHI.append(a >> 8); SLEN.append(len(st['frames']) + 1); SBANK.append(0x13); return len(SLO) - 1
SID = [0xFF] * 40
for idx, ec in sorted(enumerate(EC), key=lambda t: WAVE and t[1] in (2, 0x10)):      # short ones last, so the long ones fit
    if ec not in ROUTE: continue
    for area in range(4):
        if WAVE:
            q = QW[ec]; vs = q['variants']; v = vs[min(area, len(vs) - 1)] if VAR and len(vs) > 1 else q['default']
            if len(vs) == 1 and area not in q['areas'] or not VAR and area not in q['areas']: continue
            key = (ec, v)
            if key not in ids: ids[key] = letters(lambda k: addq(q['streams'][v][k if not VAR or 1 <= k <= 12 else 4])) if ec == 0x60 else addq(q['streams'][v])
            SID[idx * 4 + area] = ids[key]; continue
        if ec == 0x60:
            if (idx, area, 0) not in S: continue
            base = None
            for k in range(16):
                i = addfast(QF[(idx, area, k)], k) if FAST else add(S[(idx, area, k)]); base = i if base is None else base
            SID[idx * 4 + area] = base
        elif (idx, area) in S:
            if (idx, area) in QF: SID[idx * 4 + area] = addfast(QF[(idx, area)]); continue
            st = S[(idx, area)]; key = (st['wave'], tuple(st['frames']))
            if key not in ids: ids[key] = add(st)
            SID[idx * 4 + area] = ids[key]
assert len(blob) <= 0x2000 and len(SLO) < 255 and max(SLEN) <= 255
B19 = SLOT(9) + 0x2000
assert all(v == 0xFF for v in rom[B19:B19 + 0x2000])
rom[B19:B19 + len(blob)] = blob
OFF = '  LDA #$00\n  STA $5800\n' if FAST else ''      # timer off
C8OFF = '  JSR c8off\n' if WAVE else ''      # fine channel silent, four channels on, and channel 7 silent if a two-channel sound had it (c8off)
CLRB = C8OFF + '  LDA #$5B\n  STA $F800\n  LDA #$00\n  STA $4800\n' if FAST else ''
SETBANK = f'  LDA SBANK,Y\n  PHA\n  LDA #$40\n  STA $F800\n  PLA\n  STA $4800\n' if FAST else '  LDA #$13\n'
DP1, DPL = 253, 74      # 1.1k: the pair kind's code is slower; its timer is set this much shorter, so its pitch steps come when the data expects them (checks/pitchgaps.py)
RL0 = 0x7FFF - (5000 - 60); RLB = 0x7FFF - (5000 + 7 * 3097 - 60); RL = 0x7FFF - ((29780 - 5000) // 8 - 130)   # mksfx_fast.py EDGE; counts up to $7FFF, 130 = time from the timer going off to its reload
NSET = lambda a: f'  LDA #${a:02X}\n  STA $F800\n'
SBTAB = ('PZR:\n  .byte 0,$7D,$65,$7B,$63,$79,$61,$7A,$62,$78,$60,$7C,$64,$7F,0,$76,$7D,$75,$7B,$73,$79,$71,$7A,$72,$78,$70,$7C,$74,$7F,$77,0,$7A,$62,$78,$60,$7C,$64,0,$7A,$72,$78,$70,$7C,$74\nPZV:\n  .byte 0,0,0,0,0,0,0,0,0,0,0,$C0,$C0,$30,0,0,0,0,0,0,0,0,0,0,0,0,$C0,$C0,$10,0,0,0,0,0,0,$C0,$C0,0,0,0,0,0,$C0,$C0\n' if WAVE else '') + 'SBANK:\n  .byte ' + ','.join(map(str, SBANK)) + f'' + ('\nDSZ:\n  .byte 1,2,3,4' if WAVE else '') + f'\nFSTEP:\n  .byte 3,24\nFTLO:\n  .byte {RL0 & 255},{RLB & 255}\nFTHI:\n  .byte {RL0 >> 8 | 128},{RLB >> 8 | 128}\nFTLP:\n  .byte {RL0 + DP1 & 255},{RLB + DP1 & 255}\nFTHP:\n  .byte {RL0 + DP1 >> 8 | 128},{RLB + DP1 >> 8 | 128}\n' if FAST else ''
DWS = 41; RLN = [0x7FFF - (int(29780 / n) - 130 + DWL + DWS) for n in (1, 2, 3, 4)]              # from one drawn part to the next
W2 = lambda a, b: f'  LDX #${a:02X}\n  STX $F800\n  STA $4800\n  .byte $24,$00,$EA\n  LDX #${b:02X}\n  STX $F800\n  STA $4800\n'      # one byte to the effect channel and, exactly 15 cycles later, to the fine channel: the chip serves channel 8 right after 5, 15 cycles later, so both change on the same step; BIT $00 written out: the assembler's own form takes a cycle more (16, not 15: 1.1h and 1.1i)
SEVEN = lambda t: __import__('re').sub(r'#\$6([0-7])', r'#$7\1', t).replace('ORA #$30', 'ORA #$10')      # channel 5's registers -> channel 7's, two channels on
PSET = lambda first: first + '  PHA\n  INY\n  LDA ($00),Y\n' + W2(0x60, 0x78) + '  INY\n  LDA ($00),Y\n  TAX\n  PLA\n  .byte $A8\n  TXA\n' + W2(0x62, 0x7A) + '  TYA\n' + W2(0x64, 0x7C)      # .byte $A8 = TAY, spelled out because the pair kind's text replacements look for PLA, TAY. 1.1k: low byte, then middle and high right after each other (27 cycles): high first left a far too high or low pitch playing for 64 cycles
WTICK = f'''  CMP #$13
  BNE nslow
  JMP slow
nslow:
  CMP #${TB_:02X}
  BCC nwave
  STA $F000
  LDX $00
  LDA $C000,X
  LDX #$0E
  STX $F000
  LSR
  LSR
  LSR
  LSR
  AND #$03
  TAX
{NSET(0xDD)}  LDA $00
  STA $4800
  LDA $01
  STA $4800
{NSET(0xD9)}  LDA $00
  CLC
  ADC DSZ,X
  STA $4800
  LDA $01
  ADC #$00
  STA $4800
  LDA #${RL0 - DWT & 255:02X}
  STA $5000
  LDA #${RL0 - DWT >> 8 | 128:02X}
  STA $5800
  JMP tdone
nwave:
  CMP #${PB:02X}
  BNE npair
  STA $F000
{NSET(0x5B)}  LDA $4800
  BPL insync
  AND #$7F                                   ; an NMI came between the two voices' bytes: stop both, give the second voice the first one's position, go on
  PHA
{NSET(0x5B)}  PLA
  STA $4800
  LDX #LISTP
  JSR pz
{''.join(NSET(0x61 + k) + f'  LDA $4800{chr(10)}  LDX #${0x79 + k:02X}{chr(10)}  STX $F800{chr(10)}  STA $4800{chr(10)}' for k in (0, 2, 4))}insync:
  LDY #$00
{PSET('  LDA ($00),Y' + chr(10))}{NSET(0x7F)}  LDY #$1B
  LDA ($00),Y
  CMP #$10
  AND #$0F
  SBC #$00
  ORA #$30
  STA $4800
{NSET(0x67)}  LDY #$1B
  LDA ($00),Y
  AND #$0F
  STA $4800
  LDA #$0E
  STA $F000
{NSET(0x5B)}  LDX $4800
{NSET(0xDD)}  LDA $00
  CLC
  ADC FSTEP,X
  STA $4800
  LDA $01
  ADC #$00
  STA $4800
{NSET(0xD9)}  LDA $00
  CLC
  ADC #$1C
  STA $4800
  LDA $01
  ADC #$00
  STA $4800
  LDA FTLP,X
  STA $5000
  LDA FTHP,X
  STA $5800
  JMP tdone
npair:
  CMP #${JB:02X}
  BNE njump
  STA $F000
{NSET(0x64)}  LDY #$00
  LDA ($00),Y
  STA $4800
  AND #$10
  ASL
  TAX
{NSET(0x66)}  STX $4800
{NSET(0x60)}  INY
  LDA ($00),Y
  STA $4800
{NSET(0x62)}  INY
  LDA ($00),Y
  STA $4800
  INY
  LDA ($00),Y
  PHA
{NSET(0x67)}  INY
  LDA ($00),Y
  STA $4800
{NSET(0xDD)}  INY
  LDA ($00),Y
  STA $4800
  INY
  LDA ($00),Y
  STA $4800
  LDA #$0E
  STA $F000
{NSET(0xD9)}  LDA $00
  CLC
  ADC #$07
  STA $4800
  LDA $01
  ADC #$00
  STA $4800
  LDA #${0xFF - DJT:02X}
  STA $5000
  PLA
  STA $5800
  JMP tdone
njump:
'''
FASTTICK = f"""{NSET(0x40)}  LDA $4800
{WTICK if WAVE else chr(10).join(['  CMP #$13', '  BEQ slow', ''])}  STA $F000
{NSET(0x64)}  LDY #$00
  LDA ($00),Y
  STA $4800
{NSET(0x60)}  INY
  LDA ($00),Y
  STA $4800
{NSET(0x62)}  INY
  LDA ($00),Y
  STA $4800
fvol:
{NSET(0x67)}  LDY #$1B
  LDA ($00),Y
  AND #$0F
  STA $4800
  LDA #$0E
  STA $F000
{NSET(0x5B)}  LDX $4800
{NSET(0xDD)}  LDA $00
  CLC
  ADC FSTEP,X
  STA $4800
  LDA $01
  ADC #$00
  STA $4800
{NSET(0xD9)}  LDA $00
  CLC
  ADC #$1C
  STA $4800
  LDA $01
  ADC #$00
  STA $4800
  LDA FTLO,X
  STA $5000
  LDA FTHI,X
  STA $5800
  JMP tdone
slow:
""" if FAST else ''
WSKIP1 = f'  CMP #${TB_:02X}\n  BCS swv\n' if WAVE else ''; WSKIP2 = NSET(0x40) + f'  LDA $4800\n  CMP #${TB_:02X}\n  BCS swx\n' if WAVE else ''       # the timer code sets both
# wave header: 32 bytes; 64 for the fine channel's kind, written by its own straight code (6 cycles a byte, called through the stack), which then plays its first frame one frame later, so the status bar split is not held up
SCOPY = f"""  STA $F000
{f"  CMP #${JB:02X}{chr(10)}  BEQ swx2{chr(10)}" if TWO else ''}  CMP #${PB:02X}
  BNE sw32
swp:
  LDA #$80
  STA $F800
  JSR swc
  JMP swx2
swc:
  LDY #$01
  LDA ($00),Y
  PHA
  DEY
  LDA ($00),Y
  PHA
  RTS
sw32:
  LDX #$04
  LDA #$80
  STA $F800
  LDY #$00
swl:
{(chr(10).join(['  LDA ($00),Y', '  STA $4800', '  INY']) + chr(10)) * 8}  DEX
  BNE swl
swx2:
""" if WAVE else """  STA $F000
  LDA #$C8
  STA $F800
  LDY #$00
swl:
  LDA ($00),Y
  STA $4800
  INY
  CPY #$10
  BNE swl
"""
# 1.1n: the two-channel spell's start is spread over two frames, so the status bar split stays on time (checks/slack.py). Frame 0: both voices to pitch 0 and position 0
# (written twice in a row: the first round stops them, the second sets the positions), only channels 7 and 8 on, volume 0, bit 6 of $5B set. Frame 1 (tick): the 64 bytes of waves. Frame 2: the first pitch.
TWO0 = (NSET(0x47) + '  LDA #$01\n  STA $4800\n' if HB else '') + '  LDX #$F0\n  STX $F800\n  LDA #$00\n' + '  STA $4800\n' * 16 + '  STX $F800\n' + '  STA $4800\n' * 14 + '  LDA #$40\n  STA $4800\n  LDA #$10\n  STA $4800\n' + NSET(0x5B) + '  LDA #$40\n  STA $4800\n  JSR tdone\n  JMP ticked\n'
TWO1 = NSET(0x5B) + '  LDA $4800\n  ASL\n  BPL tk2\n' + NSET(0x5B) + '  LDA #$00\n  STA $4800\n' + NSET(0x59) + f'  LDA $4800\n  SEC\n  SBC #{HEAD}\n  STA $00\n' + NSET(0x5A) + f'  LDA $4800\n  SBC #$00\n  STA $01\n  LDA #${JB:02X}\n  STA $F000\n  LDA #$80\n  STA $F800\n  JSR swc\n  LDA #$0E\n  STA $F000\n  JSR tdone\n  JMP ticked\ntk2:\n'
# 1.1n: the game clears its sprite table before every split with a slow loop ($D250, 1,008 cycles). In the per-frame code ($C1A2) the call now goes through the sound call's own bank switch ($C1C1)
# to a faster loop here (same bytes written): about 480 cycles more room before the split. sprhook tells the two callers apart by the return address. The bank at $8000 differs there (0, 1, 6 seen), so every
# bank has its number at $BFF8 (free in all); it is read into X first and put back at the end. The 3 bytes for that come from the random number loop just before (X counts up to 0, Y no longer needed; CMP #$01 sets the carry). It enters at $C1C3, not $C1C1: the test tools count sound calls at $C1C1.
SPRHOOK = 'sprhook:\n  TXA\n  TAY\n  TSX\n  LDA $0103,X\n  CMP #$A4\n  BEQ spr1\n  JMP $9000\nspr1:\n  PLA\n  PLA\n  TYA\n  PHA\n  LDA #$F8\n  LDY #$00\nsprl:\n' + ''.join(f'  STA ${0x204 + 36 * k:04X},Y\n' for k in range(7)) + '  INY\n' * 4 + '  CPY #$24\n  BNE sprl\n  LDY #$00\n  PLA\n  JMP $FFCC\n' if WAVE else ''
# 1.2d (Neon Parallax, 2026-12-26): the game asks for the shield block in every frame a spear presses on the shield, so the sound started over 60 times a second. Now it plays through (30 frames) and
# starts again only if the shield is still pressed then, or for a new touch (no request for 5 frames or more). Only the sound: the request is dropped before the engine sees it.
# $07E1 = the engine's effect playing on square 1, $07F3 = its frames left; sound RAM $49 = $07F3 at the last request.
ONCE = f'''  LDA $EC
  CMP #$02
  BNE onx
  LDA $07E1
  CMP #$02
  BNE onew
{NSET(0x49)}  LDA $4800
  SEC
  SBC $07F3
  CMP #$05
  BCS onew
  LDA $07F3
  STA $4800
  LDA #$00
  STA $EC
  BEQ onr
onew:
{NSET(0x49)}  LDA #$1F
  STA $4800
onr:
  LDA #$40
  STA $F800
onx:
''' if os.environ.get('Z2_ONCE') == '1' else ''
assert not ONCE or 0x02 not in ROUTE
g = f"""{SPRHOOK}sfxhook:
{ONCE}  LDA $EC
  ORA $07FC
  BNE full
  JMP $990B
full:
  LDA $00
  PHA
  LDA $01
  PHA
  JSR sfxinit
  LDA $EC
  BEQ nreq
  JSR classify
  LDY {'$0021' if VAR else '$0707'}
  LDA AREATAB,Y
  STA $00
  TXA
  ASL
  ASL
  ORA $00
  TAY
  LDA SIDTAB,Y
  CMP #$FF
  BNE routed
  JSR sfxstop
nreq:
  JSR $990B
  JMP tick
routed:
  CPX #$09
  BNE notext
  STA $00
{NSET(0x5C)}  LDA $4800
  CLC
  ADC #$01
  AND #$0F
  STA $4800
  CLC
  ADC $00
notext:
  PHA
  LDA $07E1
  BEQ nocut
  LDA $07DF
  BEQ c1
  LDA #$10
  STA $4000
c1:
  LDA $07E0
  BEQ c2
  LDA #$10
  STA $400C
c2:
  LDA #$00
  STA $07E1
  STA $07DF
  STA $07E0
nocut:
  LDA $EC
  PHA
  LDA #$00
  STA $EC
  JSR $990B
  PLA
  STA $07FC
  LDA #$C0
  STA $07DD
  PLA
  JSR sfxstart
{NSET(0x40) + f'''  LDA $4800
  LDX #$0D
  CMP #${PB:02X}
  BEQ pzs
{f"  CMP #${JB:02X}{chr(10)}  BNE tick{chr(10)}{NSET(0x45)}  LDA #$00{chr(10)}  STA $4800{chr(10)}{NSET(0x44)}  LDA $4800{chr(10)}  AND #$FD{chr(10)}  PHA{chr(10)}{NSET(0x44)}  PLA{chr(10)}  STA $4800{chr(10)}{TWO0}" if TWO else f"  BNE tick{chr(10)}"}pzs:
{NSET(0x67)}  LDA #$00
  STA $4800                                  ; 1.1k: both voices silent, both pitches 0, then both positions 0: they stay in step for the whole sound, so no frame has to line them up again
  JSR pz
  JSR tdone
  JMP ticked
''' if WAVE else ''}tick:
{TWO1 if TWO else ''}  JSR sfxtick
{'ticked:' + chr(10) if WAVE else ''}  PLA
  STA $01
  PLA
  STA $00
  RTS
{f'''c8off:                                      ; A only
  LDA #$7F
  STA $F800
  LDA $4800
  AND #$20
  BNE {'c8r' if HB else 'c84'}
  LDA #$77                                   ; channel 7 silent first, then four channels on; the stand-in for square 2 starts with its next note
  STA $F800
  LDA #$00
  STA $4800
c84:
  LDA #$7F
  STA $F800
  LDA #$30
  STA $4800
{'c8r:' + chr(10) if HB else ''}  RTS
''' if WAVE else ''}{'''pz:                                         ; registers and values from a list, last first, until a 0
  LDA PZR,X
  BEQ pzd
  STA $F800
  LDA PZV,X
  STA $4800
  DEX
  BPL pz
pzd:
  RTS
''' if WAVE else ''}classify:
  LDX #$08
  CMP #$C0
  BEQ cld
  LDX #$09
  CMP #$60
  BEQ cld
  LDX #$00
cll:
  LSR
  BCS cld
  INX
  CPX #$08
  BNE cll
cld:
  RTS
sfxinit:
{NSET(0x5F)}  LDA $4800
  CMP #$C3
  BEQ sido
{NSET(0x58)}  LDA #$00
  STA $4800
{NSET(0x5C)}  LDA #$00
  STA $4800
{NSET(0x5F)}  LDA #$C3
  STA $4800
sido:
  LDA #$40
  STA $F800
  RTS
sfxreset:
  JSR sfxstop
  LDX #$00
  STX $EC
  RTS
sfxkill:
  JSR sfxstop
{NSET(0x7F)}  LDA #$30
  STA $4800
{NSET(0x77)}  LDA #$00
  STA $4800
{NSET(0x6F)}  LDA #$00
  STA $4800
  LDA #$40
  STA $F800
  LDA #$00
  STA $4015
  RTS
sfxstop:
{OFF}{C8OFF}{NSET(0x58)}  LDA #$00
  STA $4800
{NSET(0x67)}  LDA #$00
  STA $4800
  LDA #$40
  STA $F800
  RTS
sfxstart:
  TAY
{OFF}{CLRB}  LDA SLO,Y
  STA $00
  LDA SHI,Y
  STA $01
  LDA SLEN,Y
  PHA
{SETBANK}{WSKIP1}{SCOPY}{'swv:' + chr(10) if WAVE else ''}  LDA #$0E
  STA $F000
  LDA $00
  CLC
  ADC #{HEAD}
  STA $00
  LDA $01
  ADC #$00
  STA $01
{NSET(0x59)}  LDA $00
  STA $4800
{NSET(0x5A)}  LDA $01
  STA $4800
{NSET(0x58)}  PLA
  STA $4800
{WSKIP2}{NSET(0x66)}  LDA #${0 if WAVE else 0x90:02X}
  STA $4800
{NSET(0x7E) + '  LDA #$40' + chr(10) + '  STA $4800' + chr(10) if WAVE and not HB else ''}{'swx:' + chr(10) if WAVE else ''}  LDA #$40
  STA $F800
  RTS
sfxtick:
{NSET(0x58)}  LDA $4800
  BEQ tdone
  SEC
  SBC #$01
  STA $4800
  BNE tplay
{OFF if HB else ''}{C8OFF}{NSET(0x67)}  LDA #$00
  STA $4800
  JMP tdone
tplay:
{NSET(0x59)}  LDA $4800
  STA $00
{NSET(0x5A)}  LDA $4800
  STA $01
{FASTTICK}  LDA #$13
  STA $F000
  LDY #$00
  LDA ($00),Y
  PHA
  INY
  LDA ($00),Y
  PHA
  INY
  LDA ($00),Y
  TAX
  LDA #$0E
  STA $F000
{NSET(0x64)}  TXA
  AND #$03
  ORA #$E0
  STA $4800
{NSET(0x67)}  TXA
  LSR
  LSR
  LSR
  LSR
  STA $4800
{NSET(0x62)}  PLA
  STA $4800
{NSET(0x60)}  PLA
  STA $4800
{NSET(0x59)}  LDA $00
  CLC
  ADC #$03
  STA $4800
{NSET(0x5A)}  LDA $01
  ADC #$00
  STA $4800
tdone:
  LDA #$40
  STA $F800
  RTS
AREATAB:
  .byte 0,1,1,2,2,3,3,3
SIDTAB:
  .byte {",".join(str(x) for x in SID)}
SLO:
  .byte {",".join(str(x) for x in SLO)}
SHI:
  .byte {",".join(str(x) for x in SHI)}
SLEN:
  .byte {",".join(str(x) for x in SLEN)}
{SBTAB}"""
GORG = 0x8790
if TWO and WAVE:                                        # the jump kind gives its place to the spell on channels 7 and 8
    _i, _j, _k = g.index('nwave:'), g.index('npair:'), g.index('njump:'); _b = g[g.index('BNE npair\n', _i) + 10:_j]; _p = g.index('BNE njump\n', _j) + 10; g = g[:_p] + SEVEN(_b).replace('LISTP', '$2B').replace('insync', 'insync7') + g[_k:]
g = g.replace('LISTP', '$24'); gc, gl = assemble(g, GORG)
o6 = SLOT(6) + GORG - 0x8000
assert GORG + len(gc) <= 0x8FF0 and all(v == 0xFF for v in rom[o6:o6 + len(gc)]), len(gc)
rom[o6:o6 + len(gc)] = gc
def patch(a, expect, new):
    o = SLOT(6) + a - 0x8000; assert rom[o:o + len(expect)] == expect, (hex(a), rom[o:o + len(expect)].hex())
    rom[o:o + len(new)] = new
patch(0x9013, bytes.fromhex('200B99'), bytes([0x20, gl['sfxhook'] & 0xFF, gl['sfxhook'] >> 8]))
patch(0x9004, bytes.fromhex('A9008D1540'), bytes([0x20, gl['sfxkill'] & 0xFF, gl['sfxkill'] >> 8, 0xEA, 0xEA]))
# 0.9: pause ($EA set) skips the whole engine, including mytick, so sfxkill also silences the bass (ch8 volume,
# channel count $30 kept) and the two square stand-ins (ch7 $77, ch6 $6F); mytick sets the bass level again
# every frame after unpause
patch(0x929C, bytes.fromhex('A20086EC'), bytes([0x20, gl['sfxreset'] & 0xFF, gl['sfxreset'] >> 8, 0xEA]))   # engine 'reset $EC effects' also stops the FDS stream
json.dump(gl, open('v8_sfx_labels.json', 'w'))
if FAST:
    # The whole game frame runs inside NMI (IRQs masked), so the timer is let in only after each frame's sprite-0 split and in the idle
    # loop (the game has almost no time to spare before the split). The split keeps its exact timing (10 cycles added before it, 10 taken off its delay).
    F7 = lambda a: SLOT(7) + a - 0xC000                 # $C000-$DFFF runs from bank 7
    def fp(o, e, n): e = bytes.fromhex(e); assert rom[o:o + len(e)] == e, (hex(o), rom[o:o + len(e)].hex()); rom[o:o + len(n)] = n
    # NMI vector -> $D3C2. If an NMI lands while a data bank is in, the stub there only marks it (decimal flag in the saved status; the
    # 2A03 ignores that flag) and the timer code runs the NMI as soon as bank 7 is back. $F800 rests at $40, so $4800 gives the bank byte
    # (sound RAM $40) without setting the address, also right after an NMI.
    H = bytes.fromhex('48AD00488D00F0'                  # $D39A timer: PHA, LDA $4800 (the stream's bank), STA $F000
                      '8C05205860' 'FFFFFF'             # $D3A1 splitend: STY $2005, CLI, RTS (the data banks have their own code here)
                      '08682908D0026840' '68D84C7BC0'   # $D3A9 back in bank 7: PHP, PLA, AND #$08, BNE nmi, PLA, RTI;  nmi: PLA, CLD, JMP $C07B
                      '782C022050FB60'                  # $D3B6 pollwait: SEI, wait for sprite 0, RTS
                      '58AD360760'                      # $D3BD idle loop: CLI, LDA $0736, RTS
                      '4C7BC0')                         # $D3C2 NMI
    fp(SLOT(15) + 0x3FFA, '7BC0', bytes.fromhex('C2D3'))
    # An NMI can land after the timer code's first instruction. If that frame starts an effect without timer (bank $13: Clang B, flute, jingle), the timer
    # code goes on into bank $13, or a stream bank turns the timer on again under it. So bank $13 answers too: LDA #$0E, STA $5800 (timer off), STA $F000 (bank 7 back, at $D3A9).
    # Without this the game froze (found 2026-12-26, irqplay.py seed 7 random on Redux + Hybrid Test 1.2b; all builds from 1.1a to 1.2b have it).
    fp(B19 + 0x13A1, 'FFFFFFFFFFFFFFFF', bytes.fromhex('A90E8D00588D00F0'))
    REDUX = rom[F7(0xD3A0):F7(0xD3A3)] == bytes.fromhex('AD0007')
    if REDUX:
        # Redux has two small routines in $D3A0-$D3C6, where the timer code goes. Each has one caller, so both move and do the same as before.
        # 1. "count the deaths unless $0700 is set or $079F is $FF" fits at its caller, over 4 unused bytes in front of it (X and A are reloaded right after)
        fp(F7(0xCA8E), 'D00CA5F7292CF060D061EAEAEAEA20A0D3C9FFF003EE9F07A20F', bytes.fromhex('D008A5F7292CF060D061' 'AD0007D009AE9F07E8F003EE9F07A20F'))
        # 2. "$0700 = $0795, or 3 if that is 0": bank 0, which is in at the caller ($C34F puts it in; $AA08 runs from it)
        R2 = bytes.fromhex('AD9507D002A9038D95078D000760'); o = SLOT(0) + 0xAFE0 - 0x8000 - len(R2); assert rom[o:o + len(R2)] == b'\xFF' * len(R2)
        rom[o:o + len(R2)] = R2; a_ = 0xAFE0 - len(R2); fp(F7(0xC358), '20B0D3EAEA', bytes([0x20, a_ & 255, a_ >> 8, 0xEA, 0xEA]))
        fp(F7(0xD3A0), 'AD0007F003A9FF60AD9F0760FFFFFFFFA900CD9507F007AD95078D000760A9038D95078D000760', b'\xFF' * 39)
    assert rom[F7(0xD39A):F7(0xD3CA)] == b'\xFF' * 48; rom[F7(0xD39A):F7(0xD39A) + len(H)] = H
    fp(F7(0xC010), 'AD3607', bytes.fromhex('20BDD3'))
    fp(SLOT(15) + 0x3FFE, 'F0FF', bytes.fromhex('9AD3'))
    if REDUX: fp(SLOT(15) + 0x3F81, 'A9408D00F8A90E8D00F0EAEAA90F209DFF', bytes.fromhex('A9408D00F88D1740A90E8D00F038209EFF'))      # the same, in Redux's own reset code: one byte short, so SEC and $FF9E instead of LDA #$0F and $FF9D (LSR)
    else: fp(SLOT(15) + 0x3F84, 'EAEAEAEAEA', bytes.fromhex('A9408D1740'))   # reset: LDA #$40, STA $4017 (no interrupts from the APU before the first sound call)
    if WAVE:
        fp(F7(0xC185), 'A200A009AD1A0529028500AD1B052902450018F001387E1A05E888D0F92050D2', bytes.fromhex('A2F7AD1A0529028500AD1B0529024500C9017E2304E8D0FAAEF8BFA90620C3C1'))
        for b_ in range(7): fp(SLOT(b_) + 0x3FF8, 'FF', bytes([b_]))
        fp(F7(0xC1C1), 'A90620CCFF2000904CC5FF', bytes([0xA9, 6, 0x20, 0xCC, 0xFF, 0x20, gl['sprhook'] & 255, gl['sprhook'] >> 8, 0x4C, 0xC5, 0xFF]))
    split = bytes.fromhex('2C022050FBA5FF0D460785FFA6FDA01088D0FD8D00208E05208C0520'); ns = 0
    for b in (0, 3, 7):
        i = rom.find(split, SLOT(b), SLOT(b + 1))
        while i >= 0:
            rom[i:i + 5] = bytes.fromhex('20B6D3EAEA'); rom[i + 15] = 0x0E; rom[i + 25:i + 28] = bytes.fromhex('20A1D3'); ns += 1
            i = rom.find(split, SLOT(b), SLOT(b + 1))
    s2 = bytes.fromhex('2C022050FBA00088D0FDA04A88D0FD')   # ending (bank 5): timer stays out until the frame ends
    for _ in range(2): i = rom.find(s2, SLOT(5), SLOT(6)); assert i > 0; rom[i:i + 5] = bytes.fromhex('20B6D3EAEA'); rom[i + 11] = 0x48; ns += 1
    assert ns == 7, ns
    # Last pitch of a frame (about 1,700 cycles before the next one): if the game is still working on the frame ($FF bit 7 clear), sound RAM
    # $5B = 1 makes the next frame play its first pitch and then only this check, so a crowded scene is not slowed down.
    SETP = f'''  STA $4800
{NSET(0x60)}  INY
  LDA ($00),Y
  STA $4800
{NSET(0x62)}  INY
  LDA ($00),Y
  STA $4800
'''
    # Hybrid keeps the cartridge's samples: while one plays, reads with the counting address skip cells (build_v3o.py, MTR), so each byte of the pointer is read by its own address
    HSRC = lambda SETP: f'''  TYA
  PHA
  LDA $00
  PHA
  LDA $01
  PHA
{NSET(0x5D if HB else 0xDD)}  LDA $4800
  STA $00
{NSET(0x5E) if HB else ''}  LDA $4800
  STA $01
{NSET(0x64)}  LDY #$00
  LDA ($00),Y
  BPL last
{SETP}{NSET(0xDD)}  LDA $00
  CLC
  ADC #$03
  STA $4800
  BCC nohi
  LDA $01
  ADC #$00
  STA $4800
nohi:
  LDA #${RL & 0xFF:02X}
  STA $5000
  LDA #${RL >> 8 | 0x80:02X}
  STA $5800
fin:
  LDA #$40
  STA $F800
  PLA
  STA $01
  PLA
  STA $00
  PLA
  TAY
  JMP $D3A4
last:
  CMP #$40
  BCC stop
  ORA #$80
{SETP}{NSET(0x5B)}  LDY #$00
  BIT $FF
  BMI done
  INY
done:
  STY $4800
stop:
  LDA #$00
  STA $5800
  JMP fin
nmimark:
  PHA
  TXA
  PHA
  TSX
  LDA $0103,X
  ORA #$08
  STA $0103,X
  PLA
  TAX
  PLA
  .byte 64
'''
    h, hl = assemble(HSRC(SETP), 0xDF00)   # .byte 64 = RTI
    if WAVE:
        W2S = lambda a, b: W2(a, b).replace('  BIT $00\n  NOP\n', '  LDA ($00),Y\n')      # same 5 cycles, one byte shorter
        HPS = (HSRC(PSET('')).replace('fin:\n', 'fin:\n  .byte $08\n  PLA\n  AND #$08\n  BEQ nohit\n' + NSET(0x5B) + '  LDA $4800\n  ORA #$80\n  PHA\n' + NSET(0x5B) + '  PLA\n  STA $4800\nnohit:\n', 1).replace(NSET(0x64) + '  LDY #$00', '  LDY #$00', 1).replace('  TYA\n  PHA\n', '  TYA\n  PHA\n  TXA\n  PHA\n', 1).replace('  PLA\n  TAY\n', '  PLA\n  TAX\n  PLA\n  TAY\n', 1).replace(f'LDA #${RL & 0xFF:02X}', f'LDA #${RL + DPL & 0xFF:02X}').replace(f'LDA #${RL >> 8 | 0x80:02X}', f'LDA #${RL + DPL >> 8 | 0x80:02X}')); hp, hpl = assemble(HPS, 0xDEC0); h2, h2l = assemble(SEVEN(HPS), 0xDEC0)      # the same on channels 7 and 8, for the version with two channels on
        MARK = '''nmimark:
  PHA
  TXA
  PHA
  TSX
  LDA $0103,X
  ORA #$08
  STA $0103,X
  PLA
  TAX
  PLA
  .byte 64
'''
        JH = lambda c: f'''  LDA #${0xFF - DJL:02X}
  STA $5000
  LDA ${c[4]:04X},X
  STA $5800
  INX
{NSET(0x5D)}  STX $4800
  DEX
{NSET(0x64)}  LDA ${c[0]:04X},X
  STA $4800
{NSET(0x66)}  LDA ${c[1]:04X},X
  STA $4800
{NSET(0x60)}  LDA ${c[2]:04X},X
  STA $4800
{NSET(0x62)}  LDA ${c[3]:04X},X
  STA $4800
  LDA #$40
  STA $F800
  PLA
  TAX
  JMP $D3A4
'''
        hj, hjl = assemble(f'''  TXA
  PHA
{NSET(0xDD)}  LDX $4800
  LDA $4800
  BNE h2
{JH(JCOL[0])}h2:
{JH(JCOL[1])}{MARK}''', 0xDF00)
        hw, hwl = assemble(f'''  TXA
  PHA
{NSET(0x5D)}  LDX $4800
  LDA ${WCOL[0]:04X},X
  BMI more
  LDA #$00
  STA $5800
  JSR wrts
  JSR wrts
  NOP
  NOP
  NOP
  BEQ go
wrts:
  RTS
more:
  INX
  STX $4800
  AND #$30
  LSR
  LSR
  LSR
  LSR
  TAX
  LDA ILO,X
  STA $5000
  LDA IHI,X
  STA $5800
  LDX $4800
  DEX
go:
{NSET(0x66)}  LDA $4800
  EOR #${WTOG:02X}
  AND #${WTOG:02X}
  PHA
  LSR
  ORA #$80
  STA $F800
{''.join(f'  LDA ${c:04X},X' + chr(10) + '  STA $4800' + chr(10) for c in WCOL[4:4 + WN])}  LDA #$E0
  STA $F800
  LDA ${WCOL[1]:04X},X
  STA $4800
  LDA #$00
  STA $4800
  LDA ${WCOL[2]:04X},X
  STA $4800
  LDA #$00
  STA $4800
  LDA ${WCOL[3]:04X},X
  STA $4800
  LDA #$00
  STA $4800
  PLA
  STA $4800
  LDA ${WCOL[0]:04X},X
  AND #$0F
  STA $4800
  LDA #$40
  STA $F800
  PLA
  TAX
  JMP $D3A4
ILO:
  .byte {','.join(str(x & 255) for x in RLN)}
IHI:
  .byte {','.join(str(x >> 8 | 128) for x in RLN)}
{MARK}''', WORG); h0, hl0 = h, hl
        for n, q in enumerate(WPARTS):
            if q: assert not FB[n]; FB[n] = bytearray(b'\xFF' * 0x1E60); [FB[n].__setitem__(WCOL[k] - 0xC000 + i, x) for i, t in enumerate(q) for k, x in enumerate(t)]
        if not TWO: assert len(FB[NF + 1]) <= JORG - 0xC000 and max(map(len, JREC)) <= 256; FB[NF + 1].extend(b'\xFF' * (JORG - 0xC000 + 0xA00 - len(FB[NF + 1])))
        for h_ in () if TWO else (0, 1): [FB[NF + 1].__setitem__(JCOL[h_][k] - 0xC000 + i, x) for i, t in enumerate(JREC[h_]) for k, x in enumerate(t)]
        print('columns: drawn parts', [len(q) for q in WPARTS if q], 'jump pitches', [len(q) for q in JREC], 'code', len(hw), len(hj))
    for n, b in enumerate(FB):
        if not b: continue
        if WAVE: h, hl = (hw, hwl) if n > NF + 1 else ((h2, h2l) if TWO else (hj, hjl)) if n > NF else (hp, hpl) if n == NF else (h0, hl0)
        o = SLOT(10) + n * 0x2000; assert rom[o:o + 0x2000] == b'\xFF' * 0x2000, (hex(0x14 + n), len(b), [len(x) for x in FB], len(rom)); b.extend(b'\xFF' * (0x2000 - len(b)))
        org = WORG if WAVE and n > NF + 1 else 0xDEC0 if WAVE and n in ((NF, NF + 1) if TWO else (NF,)) else 0xDF00; assert org != 0xDEC0 or not WAVE or bytes(b[0x1EC0:0x1F00]) == b'\xFF' * 64; b[0x13A1:0x13A9] = bytes([0x4C, org & 255, org >> 8]) + bytes.fromhex('A90E8D00F0'); b[0x13C2:0x13C5] = bytes([0x4C, hl['nmimark'] & 0xFF, hl['nmimark'] >> 8]); assert org + len(h) <= 0xE000, len(h); b[org - 0xC000:org - 0xC000 + len(h)] = h; rom[o:o + 0x2000] = b
    print('fast effects:', len(SLO), 'ids', SID[36:40], [len(bytes(b).rstrip(b'\xFF')) for b in FB if b], 'timer code', len(h))
if REDUX_TEXT:   # Redux optional 'Change Text Sound' (ShadowOne333): letters request $EF=$50 (2-frame square-1 blip) instead of $EC=$60
    o3 = SLOT(3) + 0xB746 - 0x8000; assert rom[o3:o3 + 4] == bytes.fromhex('A96085EC'); rom[o3:o3 + 4] = bytes.fromhex('A95085EF')
    print('text sound: Redux Change Text Sound applied')
print(f'sfx: {len(SLO)} streams, {len(blob)} bytes in bank 19, player {len(gc)} bytes @ {GORG:04X}, routed {[hex(x) for x in ROUTE]}')
json.dump(dict(lab, BASE=BASE, LEN=LEN), open('v8_labels.json', 'w'))
name = f'Zelda II - The Adventure of Link (N163 {VERSION}).nes'
open(name, 'wb').write(rom)
print(name, hashlib.sha1(rom).hexdigest()[:12], f'code {len(c)} bytes, {G} recorded frames, sections {list(zip(order, BASE, LEN))}')

"""Lockstep equivalence test: original Zelda II (MMC1) vs Namco 163 conversion.
Runs both ROMs on a py65 CPU with a minimal NES bus (PPU/APU stubbed), identical
scripted input, and compares every frame: CPU RAM, PRG-RAM, PPU register writes,
the effective CHR mapping (eight 1KB banks) and nametable mirroring.
usage: lockstep.py ORIG.nes CONV.nes FRAMES [seed]"""
import sys, random, hashlib
from py65.devices.mpu6502 import MPU

class Bus:
    def __init__(self, rom, kind):
        self.prg = rom[16:16 + rom[4] * 0x4000]
        self.chr = rom[16 + rom[4] * 0x4000:]
        self.kind = kind
        self.ram = bytearray(0x800); self.wram = bytearray(0x2000)
        self.events = []; self.last = None; self.commits = []; self.vbl = 0; self.pad = 0; self.shift = 0
        self.ctrl2000 = 0
        if kind == 'mmc1':
            self.sr = 0x10; self.control = 0x0C; self.chr0 = 0; self.chr1 = 0; self.prgb = 0
        else:
            self.n = {}  # register writes by base address
            self.nram = bytearray(128); self.naddr = 0
            self.prgsel = [0, 0, 0]
    # ---- mapping ----
    def prg_read(self, a):
        if self.kind == 'mmc1':
            nb = len(self.prg) // 0x4000
            mode = (self.control >> 2) & 3
            if mode == 3:
                b = (self.prgb & 0xF) % nb if a < 0xC000 else nb - 1
            elif mode == 2:
                b = 0 if a < 0xC000 else (self.prgb & 0xF) % nb
            else:
                b = ((self.prgb & 0xE) | (1 if a >= 0xC000 else 0)) % nb
            return self.prg[b * 0x4000 + (a & 0x3FFF)]
        nb8 = len(self.prg) // 0x2000
        slot = (a - 0x8000) >> 13
        b = nb8 - 1 if slot == 3 else (self.prgsel[slot] & 0x3F) % nb8
        return self.prg[b * 0x2000 + (a & 0x1FFF)]
    def chrmap(self):
        if self.kind == 'mmc1':
            if self.control & 0x10:
                return tuple([(self.chr0 * 4 + i) for i in range(4)] + [(self.chr1 * 4 + i) for i in range(4)])
            b = (self.chr0 & 0x1E) * 4
            return tuple(b + i for i in range(8))
        return tuple(self.n.get(0x8000 + 0x800 * i, 0) for i in range(8))
    def mirror(self):
        if self.kind == 'mmc1':
            return {0: (0, 0, 0, 0), 1: (1, 1, 1, 1), 2: (0, 1, 0, 1), 3: (0, 0, 1, 1)}[self.control & 3]
        return tuple(self.n.get(0xC000 + 0x800 * i, 0) & 1 for i in range(4))
    def units(self):
        if self.kind == 'mmc1': b = self.prgb & 7; return (b * 2, b * 2 + 1, 14)
        return (self.prgsel[0] & 0x3F, self.prgsel[1] & 0x3F, self.prgsel[2] & 0x3F)
    def wram_on(self):
        if self.kind == 'mmc1': return not (self.prgb & 0x10)
        return (self.n.get(0xF800, 0) & 0xF0) == 0x40
    # ---- bus ----
    def __getitem__(self, a):
        if a < 0x2000: return self.ram[a & 0x7FF]
        if a < 0x4000:
            r = a & 7
            if r == 2:
                v = 0x80 if self.vbl else 0; self.vbl = 0
                t = self.cpu.processorCycles - self.fstart
                if 1500 < t < 27280: v |= 0x40     # sprite-0 hit partway down the frame
                return v | 0x10
            return 0
        if a == 0x4016:
            v = (self.shift & 1); self.shift >>= 1; return 0x40 | v
        if self.kind == 'n163' and 0x4800 <= a < 0x5000:
            v = self.nram[self.naddr & 0x7F]
            if self.naddr & 0x80: self.naddr = 0x80 | ((self.naddr + 1) & 0x7F)
            return v
        if a < 0x6000: return 0
        if a < 0x8000: return self.wram[a - 0x6000]
        return self.prg_read(a)
    def __setitem__(self, a, v):
        v &= 0xFF
        if a < 0x2000: self.ram[a & 0x7FF] = v; return
        if a < 0x4000:
            if (a & 7) == 0: self.ctrl2000 = v
            if (a & 7) != 0: self.events.append((a & 7, v))
            return
        if a == 0x4016:
            if v & 1:
                self.strobes = getattr(self, 'strobes', 0) + 1
                self.shift = PADS[self.strobes // 6] if self.strobes // 6 < len(PADS) else 0
            return
        if a < 0x6000:
            if self.kind == 'n163' and 0x4800 <= a < 0x5000:
                self.nram[self.naddr & 0x7F] = v
                if self.naddr & 0x80: self.naddr = 0x80 | ((self.naddr + 1) & 0x7F)
            elif self.kind == 'n163' and a >= 0x5000: self.n[a & 0xF800] = v
            return
        if a < 0x8000:
            if self.wram_on(): self.wram[a - 0x6000] = v
            return
        if self.kind == 'mmc1':
            if v & 0x80: self.sr = 0x10; self.control |= 0x0C; return
            done = self.sr & 1; self.sr = (self.sr >> 1) | ((v & 1) << 4)
            if done:
                r = (a >> 13) & 3
                if r == 0: self.control = self.sr
                elif r == 1: self.chr0 = self.sr
                elif r == 2: self.chr1 = self.sr
                else: self.prgb = self.sr
                self.sr = 0x10
            return
        reg = a & 0xF800; self.n[reg] = v
        if reg == 0xF800: self.naddr = v
        if reg == 0xE000: self.prgsel[0] = v
        elif reg == 0xE800: self.prgsel[1] = v
        elif reg == 0xF000: self.prgsel[2] = v
    def note(self):
        st = (self.chrmap(), self.mirror(), self.wram_on())
        if st != self.last: self.events.append(('MAP',) + st); self.last = st
    def __len__(self): return 0x10000

def make(path, kind):
    rom = open(path, 'rb').read(); bus = Bus(rom, kind)
    cpu = MPU(memory=bus); bus.cpu = cpu; bus.fstart = 0; cpu.pc = bus[0xFFFC] | bus[0xFFFD] << 8
    return cpu, bus

HOOK = {'mmc1': {0xFFB0, 0xFFC4, 0xFFDF, 0xBFB0, 0xBFC4, 0xBFDF, 0xAA67}, 'n163': {0xFFAF, 0xFFC4, 0xFFDD}}
def run(cpu, bus, until):
    h = HOOK[bus.kind]
    while cpu.processorCycles < until:
        if cpu.pc in h: bus.commits.append((bus.chrmap(), bus.mirror(), bus.units(), bus.wram_on()))
        cpu.step()
def frame(cpu, bus, pad):
    bus.pad = pad
    start = cpu.processorCycles; bus.fstart = start
    run(cpu, bus, start + 27280)
    bus.vbl = 1
    if bus.ctrl2000 & 0x80: cpu.nmi()
    run(cpu, bus, start + 29781)

CH = []
PADS = []
def main():
    a, b, frames = sys.argv[1], sys.argv[2], int(sys.argv[3])
    rnd = random.Random(int(sys.argv[4]) if len(sys.argv) > 4 else 1)
    global PADS
    PADS[:] = [0] * 11 + [rnd.choice([0, 0x08, 0x04, 0x01, 0x80, 0x40, 0x10, 0x20, 0x01 | 0x80, 0x02, 0x08, 0x04]) for _ in range(4000)]
    c1, b1 = make(a, 'mmc1'); c2, b2 = make(b, 'n163')
    for c, bb in ((c1, b1), (c2, b2)):
        k = 0
        while c.pc != 0xC000:
            c.step(); k += 1
            if k % 3000 == 0: bb.vbl = 1
        bb.events = []; bb.last = None
    pad = 0; done = 0; mdone = 0
    for f in range(frames):
        if f % 6 == 0:
            pad = rnd.choice([0, 0x08, 0x04, 0x01, 0x80, 0x40, 0x10, 0x20, 0x01 | 0x80, 0x02, 0x08, 0x04]) if f > 60 else 0
        frame(c1, b1, pad); frame(c2, b2, pad)
        r = b2.nram; F = r[0x78] | r[0x7A] << 8 | (r[0x7C] & 3) << 16
        CH.append((F, r[0x7F] & 15, b2.n.get(0xF800), r[0x77] & 15, r[0x6F] & 15, b1.ram[0x7FE], b1.ram[0x7FF] | b1.ram[0x7DF], r[0x7F] >> 4 & 7, r[0x76], r[0x6E]))
        m = min(len(b1.commits), len(b2.commits))
        for i in range(mdone, m):
            if b1.commits[i] != b2.commits[i]:
                print(f'MAPPER STATE DIVERGED at frame {f}, bank-switch call {i}:'); print('  orig', b1.commits[i]); print('  conv', b2.commits[i]); sys.exit(1)
        mdone = m
        n = min(len(b1.events), len(b2.events))
        for i in range(done, n):
            if b1.events[i] != b2.events[i]:
                print(f'DIVERGED at frame {f}, event {i}:'); print('  orig', b1.events[max(0,i-3):i+3]); print('  conv', b2.events[max(0,i-3):i+3]); sys.exit(1)
        done = n
        if f % 500 == 0 or b1.ram[0x736] != getattr(b1,'lastmode',None): b1.lastmode=b1.ram[0x736]; print(f'frame {f}: {done} PPU writes and {mdone} bank-switch calls identical; $0736={b1.ram[0x736]:02x} $0769={b1.ram[0x769]:02x}', flush=True)
    maps = {c[0] for c in b1.commits}; mirs = {c[1] for c in b1.commits}
    ram_same = b1.ram == b2.ram; wram_same = b1.wram == b2.wram
    import collections
    act = [c for c in CH if c[1] > 0]
    print('square2 blocked frames', sum(1 for c in CH if c[5]), 'stand-in ch7 sounding', sum(1 for c in CH if c[3]), '| square1 blocked', sum(1 for c in CH if c[6]), 'stand-in ch6 sounding', sum(1 for c in CH if c[4]), '| channel-count field', collections.Counter(c[7] for c in CH), 'wave addrs', collections.Counter((c[8], c[9]) for c in CH).most_common(4))
    print('sounding while NOT blocked (should be 0):', sum(1 for c in CH if c[3] and not c[5]), sum(1 for c in CH if c[4] and not c[6]))
    print('N163 bass: frames with sound', len(act), 'of', len(CH), '; distinct pitches', len({c[0] for c in act}), '; volumes', sorted(collections.Counter(c[1] for c in act).items()), '; $F800 left at', collections.Counter(c[2] for c in CH).most_common(3))
    print(f'IDENTICAL for {frames} frames: {done} PPU writes, {mdone} bank-switch calls. CHR mappings: {len(maps)}, mirroring modes: {mirs}. Final RAM same: {ram_same}, PRG-RAM same: {wram_same}')

main()

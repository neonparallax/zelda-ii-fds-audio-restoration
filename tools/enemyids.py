"""Enemy ids the game's own area data uses, per side-view bank (pointer tables of 63 maps into the $7000 copy). usage: enemyids.py ROM"""
import sys
rom = open(sys.argv[1], 'rb').read(); B = lambda b, a: 16 + b * 0x4000 + a - 0x8000
for b in (1, 2, 3, 4, 5):
    for t in (0x85A1, 0xA07E):
        P = [rom[B(b, t + 2 * i)] | rom[B(b, t + 2 * i + 1)] << 8 for i in range(63)]
        out = [i for i, p in enumerate(P) if not 0x7000 <= p < 0x7400]
        if len(out) > 1: continue                       # not a table
        if out: print('bank', b, hex(t), 'map', out, 'points into ROM'); P = [p for p in P if 0x7000 <= p < 0x7400]
        ids = set()
        for p in P:
            o = B(b, 0x88A0) + p - 0x7000; n = rom[o]
            if 1 <= n < 0x40: ids |= {rom[o + k] & 0x3F for k in range(2, n, 2)}
        print('bank', b, hex(t), ' '.join('%02X' % i for i in sorted(ids)))

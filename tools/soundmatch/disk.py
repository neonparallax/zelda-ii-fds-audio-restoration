"""FDS disk images: list the files, and wrap a game's own sound code as an NSF so Mesen can play any song or effect on request (no BIOS, no menu).
The NSF holds the disk's bytes unchanged plus a few of ours at a free address: init = RTS, play = JMP to the game's sound routine."""
from pathlib import Path
def files(path):
    d = Path(path).read_bytes(); d = d[16:] if d[:4] == b'FDS\x1a' else d; out = []
    for s in range(0, len(d) // 65500):
        side = d[s * 65500:(s + 1) * 65500]; p = 58
        while p + 16 < len(side) and side[p] == 3:
            size = side[p + 13] | side[p + 14] << 8
            out.append(dict(side=s, id=side[p + 2], name=side[p + 3:p + 11].decode('latin1').rstrip('\0 '), addr=side[p + 11] | side[p + 12] << 8, type=side[p + 15], data=side[p + 17:p + 17 + size]))
            p += 17 + size
    return out
def nsf(path, image, load, entry, stub=0x6000, patch=()):
    """load: file names or (side, index) pairs, loaded in order. stub: 8 free bytes in $6000-$DFFF. patch: [(address, bytes)] on top."""
    fs = files(image); m = bytearray(0x10000)
    for n in load:
        f = next(x for i, x in enumerate(fs) if (x['name'] == n if isinstance(n, str) else (x['side'], i - next(k for k, y in enumerate(fs) if y['side'] == x['side'])) == tuple(n)))
        m[f['addr']:f['addr'] + len(f['data'])] = f['data']
    for a, b in patch: m[a:a + len(b)] = b
    m[stub] = 0x60; m[stub + 1:stub + 4] = bytes([0x4C, entry & 255, entry >> 8]); w = lambda x: bytes([x & 255, x >> 8])
    h = b'NESM\x1a\x01\x01\x01' + w(0x8000) + w(stub) + w(stub + 1) + bytes(96) + w(16639) + bytes([2, 3, 4, 5, 6, 7, 0, 1]) + w(20000) + bytes([0, 4]) + bytes(4); assert len(h) == 128
    Path(path).write_bytes(h + bytes(m[0x6000:0xE000])); return path
if __name__ == '__main__':
    import sys
    for f in files(sys.argv[1]): print('side %d  id %02X  %-9s $%04X  %5d bytes  %s' % (f['side'], f['id'], f['name'], f['addr'], len(f['data']), {0: 'program', 1: 'graphics', 2: 'nametable'}.get(f['type'], f['type'])))

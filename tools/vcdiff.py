"""VCDIFF (xdelta, RFC 3284) patches that carry the player's own ROM over: every byte our build shares with plain Redux is COPIED from the
same place in the player's file (fixed bank 7 -> bank 15 and CHR moved up by 0x20000), every other byte is ours. No checksums, so it also applies
to a Redux that already has some of Redux's own options. make(src, fin) -> patch; apply(rom, patch) is an independent little decoder for tests."""
H = 16; B7, TOP, CHR = H + 0x1C000, H + 0x3C000, H + 0x40000      # file offsets: bank 7 in Redux, bank 15 and the CHR in our 256 KB PRG layout
def origin(i):
    if i < H + 0x20000: return i
    return None if i < TOP else i - 0x20000
def plan(src, fin, least=5):
    P = [origin(i) if origin(i) is not None and src[origin(i)] == fin[i] else None for i in range(len(fin))]
    i = 0
    while i < len(P):                                              # a few equal bytes inside our own code are ours, not Redux's
        if P[i] is None: i += 1; continue
        j = i
        while j < len(P) and P[j] is not None: j += 1
        if j - i < least and i and j < len(P):
            for k in range(i, j): P[k] = None
        i = j
    return P
def num(n):
    o = [n & 127]; n >>= 7
    while n: o.append(n & 127 | 128); n >>= 7
    return bytes(reversed(o))
def make(src, fin):
    P = plan(src, fin); data, inst, addr = bytearray(), bytearray(), bytearray(); i = 0; N = len(fin)
    while i < N:
        j = i
        if P[i] is not None:
            while j < N and P[j] is not None and P[j] - P[i] == j - i: j += 1
            inst += b'\x13' + num(j - i); addr += num(P[i])         # COPY, address mode 0 (offset in the source)
        else:
            r = i
            while r < N and P[r] is None and fin[r] == fin[i]: r += 1
            if r - i >= 16: j = r; inst += b'\x00' + num(j - i); data.append(fin[i])      # RUN
            else:
                while j < N and P[j] is None and not (j + 16 <= N and P[j:j + 16] == [None] * 16 and len(set(fin[j:j + 16])) == 1): j += 1
                inst += b'\x01' + num(j - i); data += fin[i:j]      # ADD
        i = j
    body = num(N) + b'\x00' + num(len(data)) + num(len(inst)) + num(len(addr)) + data + inst + addr
    return b'\xD6\xC3\xC4\x00\x00' + b'\x01' + num(len(src)) + num(0) + num(len(body)) + body
def apply(rom, p):
    assert p[:5] == b'\xD6\xC3\xC4\x00\x00' and p[5] == 1; k = 6
    def rd():
        nonlocal k; v = 0
        while True:
            b = p[k]; k += 1; v = v << 7 | b & 127
            if b < 128: return v
    size, pos, ln = rd(), rd(), rd(); end = k + ln; N = rd(); assert p[k] == 0; k += 1; assert pos == 0 and len(rom) >= size
    nd, ni, na = rd(), rd(), rd(); d, k = k, k + nd; e, a = k + ni, k + ni; assert a + na == end == len(p); out = bytearray()
    while k < e:
        op = p[k]; k += 1; n = rd()
        if op == 0x13: s, k = k, a; q = rd(); a, k = k, s; assert q + n <= size; out += rom[q:q + n]
        elif op == 0: out += p[d:d + 1] * n; d += 1
        else: assert op == 1; out += p[d:d + n]; d += n
    assert len(out) == N; return bytes(out)

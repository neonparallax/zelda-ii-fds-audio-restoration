"""Plays a cartridge run's logged N163 register writes through our own model of the chip.
Why: Mesen adds the channels, divides by their number and drops the remainder. That rounding is part of Mesen, not of the chip (which plays one channel at a time),
so quiet sounds get static in Mesen that the console would not have. rounded=True does as Mesen does (check_chip.py proves it equals Mesen); False leaves the rounding out."""
import numpy as np
CPU = 1789773; SR = 48000
def replay(cap, t0, t1, rounded=False, phase=16):
    """cap = whole capture; t0, t1 = ticks to return phase = CPU cycles (0-59 with four channels): which channel's turn it is, which nobody outside the chip can see.
    A pitch changes in three writes, and whether a half-written pitch is played for one step depends on it. -> audio at 48 kHz, -1..1 of (4-bit sample x volume, averaged over the channels)."""
    a, b = int(cap['ticks'][t0]) + phase, int(cap['ticks'][min(t1, len(cap['ticks']) - 1)]) + phase; lead = 4000; W = [(c + phase, r - 0x10000, v) for c, r, v in cap['writes'] if r >= 0x10000]
    i = 0; ramp = np.zeros(128, np.int64); s0 = max(0, a // 15 - lead); end = b // 15 + 1; N = end - s0; out = np.full((8, N), np.nan); n_ch = np.ones(N, np.int64); u = 0      # from power on: a waveform's position runs on for ever
    while u < end:
        nx = min(end, W[i][0] // 15 + 1) if i < len(W) else end
        if u < s0 < nx: nx = s0
        if nx > u:
            n = int(ramp[0x7F] >> 4 & 7) + 1; keep = u >= s0
            if keep: n_ch[u - s0:nx - s0] = n
            for j in range(n):                       # channel 8 first, then 7 ...
                r = 0x78 - 8 * j; first = u + (j - u) % n; k = len(range(first, nx, n))
                if not k: continue
                F = int(ramp[r] | ramp[r + 2] << 8 | (ramp[r + 4] & 3) << 16); L = (256 - int(ramp[r + 4] & 0xFC)) << 16; p = int(ramp[r + 1] | ramp[r + 3] << 8 | ramp[r + 5] << 16); e = (p + F * k) % L; ramp[r + 1], ramp[r + 3], ramp[r + 5] = e & 255, e >> 8 & 255, e >> 16 & 255
                if keep: pos = (((p + F * np.arange(1, k + 1)) % L >> 16) + int(ramp[r + 6])) & 255; by = ramp[pos >> 1]; out[7 - j, first - s0:nx - s0:n] = (np.where(pos & 1, by >> 4, by & 15) - 8) * int(ramp[r + 7] & 15)
            if keep:
                for j in range(n, 8): out[7 - j, u - s0:nx - s0] = 0
            u = nx
        while i < len(W) and W[i][0] // 15 + 1 <= u: ramp[W[i][1]] = W[i][2]; i += 1
    for j in range(8):                               # every channel holds its last value
        z = out[j]; ok = ~np.isnan(z); ix = np.maximum.accumulate(np.where(ok, np.arange(N), 0)); out[j] = np.nan_to_num(z[ix])
    y = out.sum(0) / n_ch
    if rounded: y = np.trunc(y)
    c = np.concatenate([[0], np.cumsum(y)]); t = (np.arange(round(b / CPU * SR) - round(a / CPU * SR) + 1) + round(a / CPU * SR)) / SR * CPU / 15 - s0; return (np.diff(np.interp(t, np.arange(N + 1), c)) * SR / CPU * 15 / 120).astype(np.float32)

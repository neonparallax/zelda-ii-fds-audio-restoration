"""Make sfx_streams_hybrid.pkl: sfx_streams.pkl (from mksfx.py) with effect $02 replaced by "Clang B".

$02 is the enemy-contact sound (enemy or projectile touching Link). Neon Parallax found our 1.0 conversion of the FDS one too harsh (a conversion bug, found 2026-12-24; the disk's own is not) and
picked Clang B on 2026-12-08 (see "Zelda II contact sound - comparison.html" in Ω Research):
metallic wave (odd partials 1,3,5,7,9), 13 frames, alternating 1050/1480 Hz for the first 6 frames,
then ringing at 1050 Hz; volume 7,7,6,6,5,4,4,3,3,2,2,1,1. Same sound in all four areas.
The values below are the stream exactly as it was built in chat (F = N163 frequency word, vol 0-15;
wave = 32 four-bit samples packed two per byte).
"""
import pickle

LO, HI = 73820, 104051                     # 1050 Hz, 1480 Hz
CLANG_B = dict(
    ec=0x02,
    frames=[(LO, 7), (HI, 7), (LO, 6), (HI, 6), (LO, 5), (HI, 4),
            (LO, 4), (LO, 3), (LO, 3), (LO, 2), (LO, 2), (LO, 1), (LO, 1)],
    wave=bytes.fromhex('dd99bca8acc9ff8d2266435753360072'),
)

streams = pickle.load(open('sfx_streams.pkl', 'rb'))
n = 0
for key, s in streams.items():
    if s['ec'] == 0x02:
        streams[key] = dict(CLANG_B); n += 1
assert n == 4, n                           # one per area: overworld, town, palace, Great Palace
pickle.dump(streams, open('sfx_streams_hybrid.pkl', 'wb'))
print('sfx_streams_hybrid.pkl: Clang B in', n, 'areas')

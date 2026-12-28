"""Record FDS-channel sound effects ($EC programs) from the disk engine + fdsmodel.
Output sfx_streams.pkl: {(idx, area): dict(ec, frames=[(F,vol)], wave=16 bytes)}"""
import pickle, fdssfx as fx, fdsmodel as fm
EC = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0xC0, 0x60]          # NES dispatch order: bit0..7, $C0, $60
OVL = {0: 'GROUND-0', 1: 'TOWN-000', 2: 'CASTLE-0', 3: 'CASTLE-L'}          # $0707: overworld, town, palace, great palace
ROUTE_AREAS = {0x02: (0, 1, 2, 3), 0x04: (0, 1, 2, 3), 0x08: (0, 1, 2, 3), 0xC0: (0, 1, 2, 3),
               0x10: (0, 1, 2, 3), 0x20: (0, 1, 2, 3),            # used by Pure only (build_pure.py)
               0x80: (2, 3), 0x40: (3,), 0x60: (1,)}
out = {}
for idx, ec in enumerate(EC):
    for area in ROUTE_AREAS.get(ec, ()):
      for var in (range(16) if ec == 0x60 else (None,)):
        r = fx.run(ec, (OVL[area],), frames=200, pre={0x7DC: (var - 1) & 0xFF} if var is not None else {})
        m = fm.FDS(); fr = []; wave = None
        for l, busy in r:
            for a, v in l:
                if a >= 0x4040: m.write(a, v)
            F, vol = m.tick(); fr.append((F, vol))
            if wave is None: wave = bytes(m.wave[2 * k] | m.wave[2 * k + 1] << 4 for k in range(16))
            assert bytes(m.wave[2 * k] | m.wave[2 * k + 1] << 4 for k in range(16)) == wave, 'wave changes mid-effect'
        last = max(i for i, x in enumerate(fr) if x[1])
        key = (idx, area) if var is None else (idx, area, var)
        out[key] = dict(ec=ec, frames=fr[:last + 1], wave=wave)
        print(f'${ec:02X} area {area}{"" if var is None else " letter %d" % var}: {last + 1} frames, peak vol {max(v for F, v in fr)}, first F {fr[0][0]}')
pickle.dump(out, open('sfx_streams.pkl', 'wb'))

"""Stray mapper writes: jumps straight to any side-view area (from a saved in-game state) and logs every CPU write to $8000-$DFFF
that does not come from the fixed bank (the mapper routines). Two sweeps per area group: every enemy id 00-2F poked into slots 1-2,
and every map number 0-62 with its own enemies. usage: mapwrites.py ROM ids|maps [group ...]   groups: west east town2 town1 pal1 pal2 gp
A Daira (ids 17/18, west) in a 0.8 build is the positive control: it must report 9D6E -> 95E6."""
import sys, os
from multiprocessing import Pool
import mesen_z2 as m
G = dict(west=(0,0,1,38), east=(0,2,2,38), town1=(1,0,3,2), town2=(2,2,3,2), pal1=(3,0,4,1), pal2=(4,2,4,1), gp=(5,2,5,1))
SEQ = [('start',300),('down',340),('down',360),('down',380),('start',400),('a',460),('a',480),('select',500),('select',520),('select',540),('start',580),('start',640),('start',700)]
REDUX_SEQ = [('start',300),('start',400),('a',460),('a',480),('start',540),('start',620)]
LUA = '''
local W = emu.memType.nesMemory
local seen = {}
local play = 0
emu.addEventCallback(function()
 if not loaded then return end
 if frame == 10 then for _,e in ipairs({{0x707,%d},{0x706,%d},{0x769,%d},{0x561,%d},{0x736,0}}) do emu.write(e[1],e[2],W) end end
 local mode = emu.read(0x736, W)
 if frame > 10 and %d == 0 and mode >= 0x12 and mode <= 0x15 then emu.write(0x561, %d, W) end  -- overworld areas: the game picks the map itself
 if frame > 10 then emu.write(0x774, 0xFF, W) end
 local id = %d
 if frame > 20 and mode == 0x0B then play = play + 1 end
 if id >= 0 and play == 15 and mode == 0x0B then for i = 0, 1 do emu.write(0xA1+i, id, W); emu.write(0xB6+i, 1, W); emu.write(0xC2+i, 0x60, W)
   emu.write(0x4E+i, (emu.read(0x4D, W) + 0x38 * (i + 1)) %% 256, W); emu.write(0x3C+i, emu.read(0x3B, W), W); emu.write(0x2A+i, emu.read(0x29, W), W) end end
end, emu.eventType.startFrame)
emu.addMemoryCallback(function(a, v)
 if not loaded or frame < 11 then return end
 local pc = emu.getState()['cpu.pc']
 if pc >= 0xE000 then return end
 local k = string.format('%%04X->%%04X', pc, a)
 if not seen[k] then seen[k] = true; print('W ' .. k .. ' f' .. frame .. ' mode' .. emu.read(0x736, W)) end
end, emu.callbackType.write, 0x8000, 0xDFFF)
emu.addEventCallback(function() if frame == N - 1 then print('END ' .. emu.read(0x736, W) .. ' ' .. emu.read(0xA1, W) .. ' ' .. emu.read(0x707, W)) end end, emu.eventType.endFrame)
'''
def lua(g, mp, id_):
    w, r, b, dm = G[g]; mp = dm if mp is None else mp
    return LUA % (w, r, b, mp, w, mp, -1 if id_ is None else id_)
def start_state(rom):
    """In play in the North Palace. Mesen keeps the battery save between runs, so slot 1 may or may not exist yet."""
    for seq in ([('start',300),('start',400)], SEQ, REDUX_SEQ, [('start',300),('start',400)]):
        q = m.run(rom, [(f, f + 5, b) for b, f in seq], 1300, dumps=[1200, 1290], save_at=1295); d = q['dumps']
        if d[1290][0x736] == 0x0B and d[1290][0x12] != d[1200][0x12]: return q['state']
    sys.exit('could not reach the game: ' + rom)
def job(a):
    rom, st, g, mp, id_ = a
    inp = [(f, f + 6, 'b' if (f // 20) % 3 else 'b,down') for f in range(70, 380, 20)] + [(200, 380, 'right')]
    q = m.run(rom, inp, 380, state_in=st, extra_lua=lua(g, mp, id_))
    return (g, mp, id_), [l[2:] for l in q['log'] if l.startswith('W ')], [l for l in q['log'] if l.startswith('END')]
def main():
    rom, what, groups = sys.argv[1], sys.argv[2], sys.argv[3:] or list(G)
    st = start_state(rom)
    ids = range(0x30) if what == 'ids' else [None]; maps = range(63) if what == 'maps' else [None]
    with Pool(max(2, os.cpu_count() - 2)) as p: R = p.map(job, [(rom, st, g, mp, i) for g in groups for mp in maps for i in ids], chunksize=2)
    print(os.path.basename(rom), what, len(R), 'runs; ended in play:', sum(bool(e) and e[0].split()[1] == '11' for _, _, e in R), '; no result:', sum(not e for *_, e in R))
    for (g, mp, i), w, e in R:
        if w: print(' ', g, 'map %s' % mp if mp is not None else 'id %02X' % i, w[:4], '+%d' % (len(w) - 4) if len(w) > 4 else '', e)
if __name__ == '__main__': main()

"""Mesen 2 headless helper for Zelda II N163 (runs mapper 19; Mesen has no file access: results via stdout).
run(rom, inputs, n, shots=(), dumps=(), state_in=None, save_at=None, extra_lua='') ->
  dict(shots={frame: (240,256,3) uint8}, dumps={frame: bytes 0x800 CPU RAM}, state=hex savestate, log=[lines])
inputs: list of (frame_from, frame_to, 'a,b,start,...').  Frames count from script start (after state load)."""
import os, subprocess, tempfile, numpy as np
import shutil, sys
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'Tools'))
from mesen_bridge import private_mesen      # each run has its own Mesen with an empty Saves folder: Neon Parallax's saves are never touched
LUA = r'''
local N = %(n)d
local inputs = {%(inputs)s}
local shots = {%(shots)s}
local dumps = {%(dumps)s}
local SAVE_AT = %(save_at)s
local STATE = %(state)s
local frame = 0
local loaded = (STATE == nil)
function hex2bin(h) return (h:gsub('..', function(c) return string.char(tonumber(c, 16)) end)) end
function bin2hex(s) return (s:gsub('.', function(c) return string.format('%%02x', string.byte(c)) end)) end
local want_save = false
emu.addMemoryCallback(function()
  if not loaded then emu.loadSavestate(hex2bin(STATE)); loaded = true end
  if want_save then want_save = false; print("STATE " .. bin2hex(emu.createSavestate())) end
end, emu.callbackType.exec, 0x8000, 0xFFFF)
%(extra)s
emu.addEventCallback(function()
  local pad = {}
  for _, e in ipairs(inputs) do
    if frame >= e[1] and frame < e[2] then for b in string.gmatch(e[3], '[^,]+') do pad[b] = true end end
  end
  emu.setInput(pad, 0)
end, emu.eventType.inputPolled)
emu.addEventCallback(function()
  if not loaded then return end
  frame = frame + 1
  if shots[frame] then
    local buf = emu.getScreenBuffer(); local t = {}
    for i = 1, #buf do t[#t + 1] = string.format("%%06x", buf[i] %% 16777216) end
    print("SHOT " .. frame .. " " .. table.concat(t))
  end
  if dumps[frame] then
    local t = {}
    for a = 0, 0x7FF do t[#t + 1] = string.format('%%02x', emu.read(a, emu.memType.nesMemory)) end
    print("RAM " .. frame .. " " .. table.concat(t))
  end
  if SAVE_AT == frame then want_save = true end
  if frame >= N and not want_save then emu.stop(0) end
end, emu.eventType.endFrame)
'''
def run(rom, inputs, n, shots=(), dumps=(), state_in=None, save_at=None, extra_lua='', sav=None):
    lua = tempfile.mktemp(prefix='z2m_', suffix='.lua')
    open(lua, 'w').write(LUA % dict(n=n, inputs=','.join('{%d,%d,"%s"}' % i for i in inputs),
        shots=','.join('[%d]=true' % s for s in shots), dumps=','.join('[%d]=true' % s for s in dumps),
        save_at=save_at if save_at else 'nil', state='"%s"' % state_in if state_in else 'nil', extra=extra_lua))
    exe, lock = private_mesen()
    if sav: d = os.path.join(os.path.dirname(exe), 'Saves'); os.makedirs(d, exist_ok=True); shutil.copy(sav, os.path.join(d, os.path.splitext(os.path.basename(rom))[0] + '.sav'))
    try: p = subprocess.run([exe, '--testRunner', '--timeout=1800', os.path.abspath(rom), lua], capture_output=True, text=True, timeout=1900)      # Mesen's own limit is 100 s and it quits without a word
    finally: lock.close()
    os.remove(lua)
    res = dict(shots={}, dumps={}, state=None, log=[])
    for l in p.stdout.splitlines():
        if l.startswith('SHOT '):
            _, f, h = l.split(' '); res['shots'][int(f)] = np.frombuffer(bytes.fromhex(h), dtype='u1').reshape(240, 256, 3)
        elif l.startswith('RAM '):
            _, f, h = l.split(' '); res['dumps'][int(f)] = bytes.fromhex(h)
        elif l.startswith('STATE '): res['state'] = l[6:]
        else: res['log'].append(l)
    return res
def sheet(shots, path, cols=4):
    from PIL import Image
    ks = sorted(shots); rows = (len(ks) + cols - 1) // cols
    im = Image.new('RGB', (256 * cols, 240 * rows))
    for i, k in enumerate(ks): im.paste(Image.fromarray(shots[k]), ((i % cols) * 256, (i // cols) * 240))
    im.save(path); return path

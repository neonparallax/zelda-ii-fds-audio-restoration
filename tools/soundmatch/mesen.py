"""Runs Mesen 2's own emulation core without a window or sound output and records what its sound chips do.
Nothing here models a sound chip: the audio, the register writes and the pitch readings all come out of Mesen.

capture(rom, ticks, solo='exp'|'apu'|'all', hook=0x6340, pokes=[...], ...) -> dict(audio=48 kHz float array, sr, writes=[...], ticks=[...], chip=[...])
  A "tick" is one call of the game's sound routine (hook = its address), so disk game, NSF and cartridge ROM are timed the same way.
  pokes: [(tick, address, value)] written just before that call; hold: [(address, value)] written before every call from tick `hold_from` on.
  mute: tick from which only the poked sound should be heard (nothing is done to the sound; it is only stored as the start mark)."""
import ctypes as C, json, os, shutil, subprocess, sys, tempfile, wave
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; WORK = HERE / 'work'
CORE = Path.home() / 'Library/Application Support/Mesen2/MesenCore.dylib'      # put there by the Mesen app in ../Mesen (2.1.1)
BIOS = Path(os.environ.get('FDS_BIOS') or HERE.parent / 'disksys.rom')      # your own FDS BIOS
CPU = 1789772.727; CH = dict(sq1=0, sq2=1, tri=2, noise=3, dmc=4, fds=5, mmc5=6, vrc6=7, vrc7=8, n163=9, s5b=10)
PORTS = (988, 1980); NESPAD = 6; PAL = 12024      # byte offsets in Mesen's NES settings (as are the numbers in _core)
SOLO = {'all': tuple(CH), 'exp': ('fds', 'n163'), 'apu': ('sq1', 'sq2', 'tri', 'noise', 'dmc')}

# Mesen's default sound settings (AudioConfig), with silence detection and track length off: they would restart an NSF in the middle
AUDIO_CFG = bytes.fromhex('0000000000000000010100006400000080bb00003c000000000000004b0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000780000000000000003000000')
LUA = r'''
local P = {%(pokes)s}; local HOLD = {%(hold)s}; local INP = {%(inputs)s}
local HOOK, RESTORE, NTICK, HOLD_FROM, STEP, CH0, CH1, MAXF, N163 = %(hook)d, %(restore)d, %(ticks)d, %(hold_from)d, %(step)d, %(chip0)d, %(chip1)d, %(maxf)d, %(n163)s
local mem = emu.memType.nesMemory; local tick, frame, saved = 0, 0, {}
local ARM = %(arm)s
local armed = ARM == nil
local out = {}
local function cyc() return emu.getState()["cpu.cycleCount"] end
local function flush() if #out > 0 then print(table.concat(out, "\n")); out = {} end end
local function put(s) out[#out + 1] = s; if #out > 400 then flush() end end
local toggle
local function w(a, v) put(string.format("W %%d %%X %%d", cyc(), a, v)); toggle() end
emu.addMemoryCallback(w, emu.callbackType.write, 0x4000, 0x4013)
emu.addMemoryCallback(w, emu.callbackType.write, 0x4015, 0x4015)
emu.addMemoryCallback(w, emu.callbackType.write, 0x4017, 0x4017)
if N163 then
  emu.addMemoryCallback(w, emu.callbackType.write, 0x4800, 0x4800)
  emu.addMemoryCallback(function(a) put("R") end, emu.callbackType.read, 0x4800, 0x4800)
  emu.addMemoryCallback(w, emu.callbackType.write, 0xF800, 0xFFFF)
else emu.addMemoryCallback(w, emu.callbackType.write, 0x4040, 0x408A) end
emu.addMemoryCallback(function()
  if not armed then armed = ARM(); if not armed then return end end
  put(string.format("T %%d %%d", tick, cyc()))
  for _, p in ipairs(P) do if p[1] == tick then emu.write(p[2], p[3], mem) end end
  if tick >= HOLD_FROM then for _, p in ipairs(HOLD) do if RESTORE >= 0 and not saved[p[1]] then saved[p[1]] = emu.read(p[1], mem) end; emu.write(p[1], p[2], mem) end end
  tick = tick + 1
  if tick > NTICK then flush(); print("END"); emu.stop(0) end
end, emu.callbackType.exec, HOOK, HOOK)
if RESTORE >= 0 then emu.addMemoryCallback(function() for a, v in pairs(saved) do emu.write(a, v, mem) end; saved = {} end, emu.callbackType.exec, RESTORE, RESTORE) end
-- chip readings: every STEP instructions while tick is in CH0..CH1; the callback exists only then (it is slow)
local cb, cnt, PRE = nil, 0, nil
local function sample0()
  cnt = cnt + 1; if cnt < STEP then return end; cnt = 0
  local s = emu.getState()
  %(sample)s
end
local bad = false
local function sample() local ok, e = pcall(sample0); if not ok and not bad then bad = true; print('ERR ' .. tostring(e)) end end
function toggle()      -- never called from an exec callback: Mesen walks that list while it runs
  if STEP == 0 then return end
  if not cb and tick > CH0 and tick <= CH1 then cb = emu.addMemoryCallback(sample, emu.callbackType.exec, 0, 0xFFFF)
  elseif cb and tick > CH1 then emu.removeMemoryCallback(cb, emu.callbackType.exec, 0, 0xFFFF); cb = nil end
end
emu.addEventCallback(toggle, emu.eventType.endFrame)
emu.addEventCallback(function()
  local pad = {}
  for _, e in ipairs(INP) do if frame >= e[1] and frame < e[2] then for b in string.gmatch(e[3], '[^,]+') do pad[b] = true end end end
  emu.setInput(pad, 0)
end, emu.eventType.inputPolled)
emu.addEventCallback(function() frame = frame + 1
  if frame > MAXF then flush(); if not stopped then stopped = true; print("TIMEOUT tick " .. tick) end; emu.stop(1) end end, emu.eventType.endFrame)
%(extra)s
'''
def _core(job):
    """Child process: one emulator run. Prints the script's log on stdout."""
    L = C.CDLL(str(job['core'])); s = lambda x: C.c_char_p(str(x).encode())
    class Nes(C.Structure): _align_ = 4; _fields_ = [('b', C.c_uint32 * (14184 // 4))]
    class Emu(C.Structure): _fields_ = [('v', C.c_uint32 * 4)]
    L.GetNesConfig.restype = Nes; L.SetNesConfig.argtypes = [Nes]; L.SetEmulationConfig.argtypes = [Emu]; L.SetEmulationFlag.argtypes = [C.c_int, C.c_bool]
    L.InitDll(); cfg = L.GetNesConfig(); b = bytearray(bytes(cfg)); u = lambda o: int.from_bytes(b[o:o + 4], 'little')
    assert u(12016) == 241 and u(14116) == 100, 'Mesen settings layout changed (not 2.1.1?): offsets in mesen.py need updating'
    for k, i in CH.items(): b[14072 + 4 * i:14076 + 4 * i] = (100 if k in job['on'] else 0).to_bytes(4, 'little')
    for o in PORTS: b[o:o + 4] = NESPAD.to_bytes(4, 'little')
    for i in range(64):                                            # rough colors, only for screen checks
        h, l = i & 15, i >> 4; y = (.3, .55, .8, .95)[l] if h < 14 else 0; import math
        c = [max(0, min(255, int(255 * (y * (1 if h else 1.1) + (.25 * math.cos((h - 1) * math.pi / 6 - p) if 0 < h < 13 else 0) - (.3 if h == 13 else 0))))) for p in (4.2, 6.3, 2.1)]
        b[PAL + 4 * i:PAL + 4 * i + 4] = (0xFF000000 | c[0] << 16 | c[1] << 8 | c[2]).to_bytes(4, 'little')
    b[11996:12000] = (1).to_bytes(4, 'little'); b[11920] = 1       # RAM starts as zeros; disk sides are switched automatically
    L.SetNesConfig(Nes.from_buffer_copy(bytes(b))); L.SetEmulationConfig(Emu((C.c_uint32 * 4)(0, 0, 100, 0)))   # speed 0 = as fast as possible
    class Aud(C.Structure): _align_ = 8; _fields_ = [('b', C.c_uint64 * (len(AUDIO_CFG) // 8))]
    L.SetAudioConfig.argtypes = [Aud]; L.SetAudioConfig(Aud.from_buffer_copy(AUDIO_CFG))
    L.InitializeEmu(s(job['home']), None, None, True, True, True, True); L.Pause()
    L.SetEmulationFlag(0x10, True); L.LoadRom.restype = C.c_bool
    if not L.LoadRom(s(job['rom']), s('')): print('NOLOAD', flush=True); os._exit(2)
    sid = L.LoadScript(s('cap'), s(job['home']), C.c_char_p(job['lua'].encode()), -1)
    L.WaveRecord(s(job['wav'])); L.SetEmulationFlag(4, True); L.Resume()
    import time; t = time.time()
    while L.IsRunning() and time.time() - t < job['timeout']: time.sleep(.02)
    L.WaveStop(); buf = C.create_string_buffer(20000); L.GetScriptLog(sid, buf, 20000)
    if buf.value: print('LOG ' + buf.value.decode(errors='replace').replace('\n', '\nLOG '))
    sys.stdout.flush(); C.CDLL(None).fflush(None); os._exit(0)

SAMPLE = r"""if not PRE then PRE = s["mapper.fdsAudio.mod.gain"] and "mapper.fdsAudio." or "mapper.audio." end        -- cycle, pitch now, volume, set pitch, wobble depth
  local off = s[PRE .. "haltWaveform"] or s[PRE .. "waveWriteEnabled"]; local f = s[PRE .. "volume.frequency"]
  put(string.format("S %d %d %d %d %d %d", s["cpu.cycleCount"], f + s[PRE .. "mod.output"], off and 0 or s[PRE .. "volume.gain"], f, s[PRE .. "mod.gain"], s[PRE .. "masterVolume"]))"""
def capture(rom, ticks, hook, chip='fds', solo='exp', pokes=(), hold=(), hold_from=0, restore=-1, inputs=(), arm=None, step=0, chip_ticks=(0, 10**6), maxf=None, extra='', timeout=600):
    """See the top of the file. chip: 'fds' or 'n163' (which registers to log). step: read the chip every `step` CPU instructions (0 = never).
    (Disk chip only: the N163 has no pitch of its own making, so its register writes say everything.)
    arm: Lua condition that must hold before tick 0 (e.g. 'frame >= 900' once a cartridge game has reached play)."""
    j = lambda L: ','.join('{%s}' % ','.join('"%s"' % x if isinstance(x, str) else str(x) for x in t) for t in L)
    lua = LUA % dict(pokes=j(pokes), hold=j(hold), inputs=j(inputs), hook=hook, restore=restore, ticks=ticks, hold_from=hold_from, step=step if chip == 'fds' else 0, chip0=chip_ticks[0], chip1=chip_ticks[1],
        maxf=maxf or ticks * 3 + 6000, n163='true' if chip == 'n163' else 'false', arm='function() return %s end' % arm if arm else 'nil',
        sample=SAMPLE, extra=extra)
    out, audio, err = run(rom, lua, SOLO[solo], timeout)
    if 'END' not in out[-3:]: raise RuntimeError('Mesen run did not finish: %s %s' % ([l for l in out if l[:2] not in ('W ', 'S ', 'T ', 'R')][-8:], err[-400:]))
    T, W, S, port = [], [], [], 0; log = []
    for l in out:
        if l[:2] == 'T ': _, n, c = l.split(); T.append(int(c))
        elif l[:2] == 'W ':
            _, c, a, v = l.split(); c, a, v = int(c), int(a, 16), int(v)
            if a >= 0xF800: port = v; continue
            if a == 0x4800:
                W.append((c, 0x10000 | port & 127, v))           # N163 sound RAM byte n is logged as address $10000 + n
                if port & 128: port = 128 | (port + 1) & 127
            else: W.append((c, a, v))
        elif l == 'R':
            if port & 128: port = 128 | (port + 1) & 127
        elif l[:2] == 'S ': S.append(tuple(float(x) for x in l.split()[1:]))
        elif l != 'END' and 'Uninitialized memory' not in l: log.append(l)
    if any(b <= a for a, b in zip(T, T[1:])): raise RuntimeError('the machine restarted during the run')
    if audio is None or len(audio) < T[-1] / CPU * 48000 - 4800: raise RuntimeError('recording is shorter than the run')
    return dict(audio=audio, sr=48000, ticks=np.array(T, np.int64), writes=W, chip=np.array(S, float).reshape(-1, 6), log=log, kind=chip)
def clip(cap, t0, t1):
    """The part of a capture from tick t0 to t1, with times in seconds from t0. The recording starts with the machine, so audio time = CPU time."""
    a, b = cap['ticks'][t0], cap['ticks'][min(t1, len(cap['ticks']) - 1)]; sr = cap['sr']; i, k = round(a / CPU * sr), round(b / CPU * sr)
    c = cap['chip']; m = (c[:, 0] >= a) & (c[:, 0] < b) if len(c) else slice(0); c = c[m].copy()
    if len(c): c[:, 0] = (c[:, 0] - a) / CPU
    return dict(audio=cap['audio'][i:k], sr=sr, chip=c, kind=cap['kind'], writes=[((t - a) / CPU, r, v) for t, r, v in cap['writes'] if a <= t < b], ticks=(cap['ticks'][t0:t1] - a) / CPU)
def run(rom, lua, on, timeout=300, keep=None):
    WORK.mkdir(exist_ok=True); d = Path(tempfile.mkdtemp(prefix='run_', dir=WORK)); fw = d / 'Firmware'; fw.mkdir()
    if BIOS.exists(): shutil.copy(BIOS, fw / 'disksys.rom')
    job = dict(core=str(CORE), home=str(d), rom=str(Path(rom).resolve()), lua=lua, wav=str(d / 'a.wav'), on=list(on), timeout=timeout)
    (d / 'job.json').write_text(json.dumps(job))
    p = subprocess.run([sys.executable, str(HERE / 'mesen.py'), str(d / 'job.json')], capture_output=True, text=True, errors='replace', timeout=timeout + 60)
    a = None
    if (d / 'a.wav').exists():
        try:
            with wave.open(str(d / 'a.wav')) as f: sr = f.getframerate(); a = np.frombuffer(f.readframes(f.getnframes()), '<i2').reshape(-1, 2)[:, 0].astype(np.float32) / 32768
        except wave.Error: pass
    shutil.rmtree(d, ignore_errors=True)
    return p.stdout.splitlines(), a, p.stderr
if __name__ == '__main__': _core(json.loads(Path(sys.argv[1]).read_text()))

"""Reference FDS title voice from the disk's own engine + fdsmodel: per call (F, vol, wave16, e8, section-start)."""
import sys, pickle
import fdstitle as ft, fdsmodel as fm
N=int(sys.argv[1]); out=sys.argv[2]
m=ft.Mem()
for i,b in enumerate(ft.FS['MAIN-PRG']['data']): bytearray.__setitem__(m,0x6340+i,b)
cpu=ft.MPU(memory=m); bytearray.__setitem__(m,0xEA,1)
sec=[None]; ostep=cpu.step
def step():
    if cpu.pc==0xC3F7: sec[0]=cpu.a
    ostep()
cpu.step=step
model=fm.FDS(); L=[]
for f in range(N):
    m.log=[]; sec[0]=None; ft.call(cpu,0xC15C)
    for a,v in m.log:
        if a>=0x4040: model.write(a,v)
    F,vol=model.tick()
    w=model.wave; wave=bytes(w[2*k]|w[2*k+1]<<4 for k in range(16))
    L.append(dict(F=F,vol=vol,wave=wave,e8=m[0xE8],sec=sec[0]))
pickle.dump(L,open(out,'wb'))
print([(i,x['sec']) for i,x in enumerate(L) if x['sec'] is not None])

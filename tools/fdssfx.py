"""Run the disk's resident sound engine ($6340) for one $EC effect request; return per-frame writes."""
from py65.devices.mpu6502 import MPU
from fdsparse import parse
FS={x['name']:x for x in parse('lnb.fds')}
class Mem(bytearray):
    def __init__(s): super().__init__(0x10000); s.log=[]
    def __setitem__(s,a,v):
        if isinstance(a,int) and 0x4000<=a<=0x408A and a not in (0x4014,0x4016): s.log.append((a,v&0xFF))
        super().__setitem__(a,v&0xFF if isinstance(a,int) else v)
def call(cpu,addr):
    m=cpu.memory; bytearray.__setitem__(m,0x1FF,0xFF); bytearray.__setitem__(m,0x1FE,0xFE)
    cpu.sp=0xFD; cpu.pc=addr; n=0
    while cpu.pc!=0xFFFF and n<200000: cpu.step(); n+=1
def load(m,name):
    f=FS[name]
    for i,b in enumerate(f['data']): bytearray.__setitem__(m,f['addr']+i,b)
def run(ec, overlays=(), frames=400, warm=2, pre={}):
    m=Mem(); load(m,'MAIN-PRG')
    for o in overlays: load(m,o)
    cpu=MPU(memory=m); out=[]
    for f in range(warm): m.log=[]; call(cpu,0x6340)
    for a,v in pre.items(): bytearray.__setitem__(m,a,v)
    bytearray.__setitem__(m,0xEC,ec)
    for f in range(frames):
        m.log=[]; call(cpu,0x6340); out.append((m.log, m[0x7FC]))
    return out

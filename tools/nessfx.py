"""Run the cartridge sound engine ($9000, bank 6) for one request; return per-frame APU writes."""
from py65.devices.mpu6502 import MPU
rom=open('base.nes','rb').read(); prg=rom[16:16+0x20000]
class Mem(bytearray):
    def __init__(s): super().__init__(0x10000); s.log=[]
    def __setitem__(s,a,v):
        if isinstance(a,int) and 0x4000<=a<=0x4017 and a not in (0x4014,0x4016): s.log.append((a,v&0xFF))
        super().__setitem__(a,v&0xFF if isinstance(a,int) else v)
def call(cpu,addr):
    m=cpu.memory; bytearray.__setitem__(m,0x1FF,0xFF); bytearray.__setitem__(m,0x1FE,0xFE)
    cpu.sp=0xFD; cpu.pc=addr; n=0
    while cpu.pc!=0xFFFF and n<200000: cpu.step(); n+=1
def run(var, val, frames=300, warm=2, area=0, region=0):
    m=Mem()
    for i,b in enumerate(prg[6*0x4000:7*0x4000]): bytearray.__setitem__(m,0x8000+i,b)
    for i,b in enumerate(prg[7*0x4000:8*0x4000]): bytearray.__setitem__(m,0xC000+i,b)
    bytearray.__setitem__(m,0x707,area); bytearray.__setitem__(m,0x706,region)
    cpu=MPU(memory=m); out=[]
    for f in range(warm): m.log=[]; call(cpu,0x9000)
    bytearray.__setitem__(m,var,val)
    for f in range(frames):
        m.log=[]; call(cpu,0x9000); out.append(list(m.log))
    return out
def sq1(out):
    """per-frame square-1 volume (constant-volume nibble) and period"""
    vol=0; per=0; res=[]
    for l in out:
        for a,v in l:
            if a==0x4000: vol=v&15
            elif a==0x4002: per=per&0x700|v
            elif a==0x4003: per=per&0xFF|(v&7)<<8
        res.append((vol,per))
    return res

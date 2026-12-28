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
def run(req,frames):
    m=Mem()
    for i,b in enumerate(FS['MAIN-PRG']['data']): bytearray.__setitem__(m,0x6340+i,b)
    cpu=MPU(memory=m); out=[]
    bytearray.__setitem__(m,0xEA,req)
    for f in range(frames):
        m.log=[]; call(cpu,0xC15C); out.append(m.log)
    return out
if __name__=='__main__':
    for req in (1,2,4,8):
        fr=run(req,4000)
        active=[i for i,f in enumerate(fr) if any(a<0x4014 or a>=0x4040 for a,v in f)]
        nw=sum(len(f) for f in fr[:active[-1]+1]) if active else 0
        fds=sum(1 for f in fr for a,v in f if a>=0x4040)
        print(f'req {req}: last active frame {active[-1] if active else None}, writes {nw}, FDS writes {fds}')
def find_loop(fr, minp=60):
    n=len(fr); key=[tuple(f) for f in fr]
    for P in range(minp, n//2):
        # find earliest start s such that key[s:s+P*?] repeats till end
        s=n-2*P
        if key[n-P:]!=key[n-2*P:n-P]: continue
        # extend start backwards
        while s>0 and key[s-1]==key[s-1+P]: s-=1
        return s,P
    return None

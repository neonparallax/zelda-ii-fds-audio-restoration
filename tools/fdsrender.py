"""Audio of one disk effect, three ways: 'disk' (chip stepped every 8 CPU cycles), 'port' (what the ROMs do: one pitch per frame, 4-bit wave),
'fast' (proposed: pitch refreshed every IRQ cycles; if the wobble is faster than that, its average over the interval)."""
import sys,numpy as np,fdssfx as fx,fdsmodel as fm
OV={0:'GROUND-0',1:'TOWN-000',2:'CASTLE-0',3:'CASTLE-L'}; FR=29780; Q=8; IRQ=2340; MV=[1,2/3,.5,.4]
def modout(pt,c,g):
    if not g: return pt
    t=c*g; r=t&15; t>>=4
    if r>0 and not t&0x80: t+=-1 if c<0 else 2
    if t>=192: t-=256
    elif t<-64: t+=256
    p=pt*t; r=p&63; p>>=6; p+=r>=32; return max(0,pt+p)
def tracks(ec,area,frames=130,pre={}):
    r=fx.run(ec,(OV[area],),frames=frames,pre=pre); m=fm.FDS(); port=fm.FDS(); w6=[0]*64; pitch=[];gain=[];pp=[];pv=[]; ma=mt=me=0; msp=0; mmode=0x80
    for l,b in r:
        for a,v in l:
            if a==0x4084:                          # wobble depth: bit 7 = set now, else fade up (bit 6) or down from the current depth
                if v&128: m.write(a,v)
                msp=v&63; mmode=v&0xC0; me=0; port.write(a,v)
            elif a>=0x4040: m.write(a,v); port.write(a,v)
            if 0x4040<=a<0x4080: w6[a-0x4040]=v&63
            if a==0x4087 and v&128: ma=0
            if a==0x4080 and not v&128: mt=0
        for _ in range(FR//Q):
            if not m.vmode&128 and not m.halt&0x40:
                mt+=Q
                if mt>=(m.speed+1)*8*232:
                    mt=0; m.gain=min(32,m.gain+1) if m.vmode&64 and m.gain<32 else (max(0,m.gain-1) if not m.vmode&64 else m.gain)
            if not mmode&128 and not m.halt&0x40:
                me+=Q
                if me>=(msp+1)*8*232:
                    me=0; m.mgain=m.mgain+(m.mgain<32) if mmode&64 else max(0,m.mgain-1)
            if not m.mfhi&128:
                ma+=((m.mfhi&15)<<8|m.mflo)*Q
                while ma>=65536:
                    ma-=65536; e=m.table[m.mpos>>1]; m.mpos=(m.mpos+1)&63; c=m.mcnt-128 if m.mcnt&64 else m.mcnt; m.mcnt=(0 if e==4 else c+[0,1,2,4,0,-4,-2,-1][e])&127
            c=m.mcnt-128 if m.mcnt&64 else m.mcnt; off=m.halt&128 or m.mv&128
            pitch.append(modout(m.phi<<8|m.plo,c,m.mgain)); gain.append(0 if off else min(m.gain,32)*MV[m.mv&3]/32)
        F,vol=port.tick(); pp.append(F/30); pv.append(vol/7)
    n=FR//Q; pitch=np.array(pitch,float); gain=np.array(gain); k=IRQ//Q; L=len(pitch)//k*k
    avg=np.repeat(pitch[:L].reshape(-1,k).mean(1),k); snap=np.repeat(pitch[:L:k],k)
    fast=(m.mfhi&15)<<8|m.mflo
    w4=[(w6[2*i]>>2) for i in range(32) for _ in (0,1)]
    return dict(disk=(pitch,gain,np.array(w6)/63),port=(np.repeat(pp,n),np.repeat(pv,n),np.array(w4)/15),fast=(avg,np.repeat(pv,n)[:L],np.array(w4)/15),snap=(snap,np.repeat(pv,n)[:L],np.array(w4)/15))
def audio(t):
    p,g,w=t; ph=np.cumsum(p*Q)/65536; x=(w[ph.astype(np.int64)%64]-w.mean())*g[:len(p)]
    sr=1789773/Q; h=np.sinc(np.arange(-60,61)*2*16000/sr)*np.hamming(121); h/=h.sum(); x=np.convolve(x,h,'same')
    return np.interp(np.arange(0,len(x),sr/44100),np.arange(len(x)),x)
def spec(x):
    n=2048; h=512; f=np.array([np.abs(np.fft.rfft(x[i:i+n]*np.hanning(n))) for i in range(0,len(x)-n,h)]); b=np.unique(np.geomspace(4,740,40).astype(int))
    return np.log10(np.array([[r[a:c].mean() for a,c in zip(b,b[1:])] for r in f])+.3)
if __name__=='__main__':
    ec,ar=int(sys.argv[1],16),int(sys.argv[2]); T=tracks(ec,ar); A={k:audio(v) for k,v in T.items()}; d=spec(A['disk']); 
    print('$%02X'%ec,' '.join('%s %.3f'%(k,np.abs(spec(A[k])[:len(d)]-d[:len(spec(A[k]))]).mean()) for k in('port','snap','fast')),'(difference from disk, lower is closer)')
    np.save(sys.argv[3]+'/r%02X.npy'%ec,np.array([np.pad(A[k],(0,len(A['disk'])-len(A[k]))) for k in('disk','port','snap','fast')]))

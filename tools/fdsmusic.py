from fdsparse import parse
FS={x['name']:x for x in parse('lnb.fds')}
MAIN=FS['MAIN-PRG']['data']
DUR=[MAIN[0x660F-0x6340+i] for i in range(0x40)]
def durof(b,base): return DUR[base+((b&1)<<2|(b>>7)<<1|((b>>6)&1))]
def songset(name):
    d=FS[name]['data']; R=lambda a:d[a-0xC000]
    songs=[]
    for bit in range(8):
        i=d[bit]; lst=[]
        while d[i]: lst.append(d[i]); i+=1
        songs.append((d[bit],lst))
    hdrs={}
    for s,lst in songs:
        for h in lst:
            if h not in hdrs:
                hb=d[h:h+6]; ptr=hb[1]|hb[2]<<8
                hdrs[h]=dict(set=hb[0],ptr=ptr,o1=hb[3],o2=hb[4],o3=hb[5])
    # parse streams
    for h,H in hdrs.items():
        p=H['ptr']-0xC000; base=H['set']
        # stream A (sq2): until 0
        a=p; total=0
        while d[a]: total+=durof(d[a],base); a+=1
        H['A']=(p,a+1); H['len']=total
        for key,off in (('B',H['o1']),('C',H['o2'])):
            if off==0: H[key]=None; continue
            s=p+off; t=0; q=s
            while t<total:
                t+=durof(d[q],base); q+=1
            H[key]=(s,q); H[key+'exact']=(t==total)
        if H['o3']:
            s=p+H['o3']; q=s
            while d[q]: q+=1
            H['D']=(s,q+1)
        else: H['D']=None
    return d,songs,hdrs
if __name__=='__main__':
    for n in ['GROUND-0','TOWN-000','CASTLE-0','CASTLE-L']:
        d,songs,hdrs=songset(n)
        lo=min(H['ptr'] for H in hdrs.values()); 
        ends=[max(r[1] for r in (H['A'],H['B'],H['C'],H['D']) if r) for H in hdrs.values()]
        print(n,'songs',[(s,len(l)) for s,l in songs],'headers',len(hdrs),'table bytes',max(hdrs)+6,'data $%04X-$%04X'%(lo,0xC000+max(ends)), 'inexact',[hex(h) for h,H in hdrs.items() if (H['B'] and not H['Bexact']) or (H['C'] and not H['Cexact'])])

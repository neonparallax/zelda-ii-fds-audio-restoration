import sys
def parse(path):
    d=open(path,'rb').read()
    if d[:4]==b'FDS\x1a': d=d[16:]
    sides=[d[i:i+65500] for i in range(0,len(d),65500)]
    files=[]
    for s,side in enumerate(sides):
        p=0
        assert side[0]==1, side[:4]
        p=56
        assert side[p]==2; nfiles=side[p+1]; p+=2
        while p<len(side) and side[p]==3:
            h=side[p:p+16]; num,fid=h[1],h[2]; name=h[3:11]; addr=h[11]|h[12]<<8; size=h[13]|h[14]<<8; typ=h[15]
            p+=16; assert side[p]==4; data=side[p+1:p+1+size]; p+=1+size
            files.append(dict(side=s,num=num,id=fid,name=name.decode('latin1'),addr=addr,size=size,type=typ,data=data))
    return files
if __name__=='__main__':
    for f in parse(sys.argv[1]):
        print(f"side {f['side']} #{f['num']:2d} id {f['id']:02x} {f['name']!r:12} load ${f['addr']:04X} size {f['size']:5d} type {['PRG','CHR','NT'][f['type']] if f['type']<3 else f['type']}")

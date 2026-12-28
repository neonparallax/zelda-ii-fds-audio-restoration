def apply(rom, patch):
    rom=bytearray(rom); p=patch; assert p[:5]==b'PATCH'; i=5
    while True:
        if p[i:i+3]==b'EOF': break
        off=int.from_bytes(p[i:i+3],'big'); n=int.from_bytes(p[i+3:i+5],'big'); i+=5
        if n==0:
            rl=int.from_bytes(p[i:i+2],'big'); v=p[i+2]; i+=3; chunk=bytes([v])*rl
        else: chunk=p[i:i+n]; i+=n
        if off+len(chunk)>len(rom): rom.extend(b'\0'*(off+len(chunk)-len(rom)))
        rom[off:off+len(chunk)]=chunk
    return rom

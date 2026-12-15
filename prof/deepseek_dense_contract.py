"""Canonical native layout for dense candidates; not the production DMA ABI."""
def pack(fmt,raw,scale_plane,m,n,m_start,k_offset,rows):
    if fmt not in (0,1,2) or not 1<=rows<=16 or m<=0 or not 0<n<=20480 or m_start<0 or m_start%16 or k_offset%512 or n%32 or not 0<=k_offset<n or m_start+rows>m:
        raise ValueError('geometry')
    width=1 if fmt==0 else 2;k=min(512,n-k_offset)
    if len(raw)!=m*n*width:raise ValueError('weight size')
    if fmt==0 and len(scale_plane)!=((m+31)//32)*(n//32):raise ValueError('scale size')
    memory=[bytearray([255])*8192 for _ in range(4)]+[bytearray([255])*256]
    touched=set()
    for r in range(rows):
        for j in range(k):
            bank=r//4 if fmt==0 else (r//2)%4
            word=j if fmt==0 else (r//8)*512+j
            lane=r%4 if fmt==0 else r%2
            src=((m_start+r)*n+k_offset+j)*width
            dst=word*4+lane*width
            memory[bank][dst:dst+width]=raw[src:src+width];touched.add((bank,word))
    if fmt==0:
        for g in range(k//32):
            # Full N stride and global output-row block, even on M16/K-tail.
            memory[4][g]=scale_plane[(m_start//32)*(n//32)+k_offset//32+g]
            touched.add((4,g//4))
    return [(b,w,int.from_bytes(memory[b][w*4:w*4+4],'little')) for b,w in sorted(touched)]

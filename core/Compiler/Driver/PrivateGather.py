"""Bounded four-lane gather: private 32-byte table, four byte offsets."""
from StaticLink import require

REGS=(1,2,8,9) # RCX,RDX,R8,R9

def encode(table,offsets):
    import ScalarFP as fp
    import PackedSSE2 as packed
    require(all(type(x) is int and -(1<<31)<=x<=-32 for x in (table,offsets)),
            'private gather home')
    code=b''.join(fp.word_mem(True,r,5,offsets+8*i) for i,r in enumerate(REGS))
    # Unsigned compare (rejects negative signed offsets) before any reads.
    for r in REGS:
        code+=fp.rex(1,b=r)+b'\x83'+fp.modrm(3,7,r)+b'\x18\x76\x02\x0f\x0b'
    for i,r in enumerate(REGS):
        dest=(0,15,10,15)[i]
        code+=fp.mem(b'',1,b'\x8b',0,5,table,index=r)+fp.bits_in('f64',dest,0)
        if i&1:code+=packed.integer('punpcklqdq',0 if i==1 else 10,15)
    return code

"""Executable specification of the specialised unsigned qword folds."""
import PackedSSE2 as packed

OPS=('vbytesum','vpopcount32','vpopcount64')

def mask(seed,spreads):
    i,m,s=packed.integer,packed.move,packed.shift
    code=i('pcmpeqd',15,15)+s(16,'logical',15,seed)
    for count in spreads:
        code+=m(14,15)+s(16,'left',14,count)+i('por',15,14)
    return code

def split(op):
    i,m,s=packed.integer,packed.move,packed.shift
    sad=i('pxor',15,15)+i('psadbw',0,15)
    if op=='vbytesum':return sad
    code=s(64,'left',0,32)+s(64,'logical',0,32) if op=='vpopcount32' else b''
    code+=mask(15,(2,4,8))+m(13,0)+s(64,'logical',13,1)+i('pand',13,15)+i('psubq',0,13)
    code+=mask(14,(4,8))+m(13,0)+s(64,'logical',13,2)+i('pand',0,15)+i('pand',13,15)+i('paddq',0,13)
    code+=mask(12,(8,))+m(13,0)+s(64,'logical',13,4)+i('paddq',0,13)+i('pand',0,15)
    return code+sad

def native_prefix(op):
    import ScalarFP as fp
    import WideVector as w
    if op=='vbytesum':return b''
    table=bytes(x.bit_count() for x in range(16))
    def literal(reg,data):
        return b'\x48\xb8'+data+fp.bits_in('f64',reg,0)
    return (literal(14,table[:8])+literal(13,table[8:])+packed.integer('punpcklqdq',14,13)+
            literal(15,b'\x0f'*8)+packed.integer('punpcklqdq',15,15)+
            w.insert(14,14,14,1)+w.insert(15,15,15,1))

def native_body(op):
    import WideVector as w
    vi,q=w.vpi,w.qshift
    sad=vi('pxor',15,15,15)+vi('psadbw',0,0,15)
    if op=='vbytesum':return sad
    code=q('left',0,0,32)+q('logical',0,0,32) if op=='vpopcount32' else b''
    return (code+q('logical',13,0,4)+vi('pand',12,0,15)+vi('pand',13,13,15)+
            w.rr(2,1,0,12,14,12)+w.rr(2,1,0,13,14,13)+vi('paddb',0,12,13)+sad)

"""Cycle 71 executable reference: checked FP conversion and bounded x87.
Raw Monad encoder and model are separate from this host reference.
"""
from StaticLink import require
import struct
import WideVector as wide
import QwordVector as qword

SCALAR=('uitofp','fptoui','sin','cos')
VECTOR=('vqsitofp','vquitofp','vqfptosi','vqfptoui')
OPS=SCALAR+VECTOR
PREC={'f32':(23,127,255,31),'f64':(52,1023,2047,63)}
MASK=(1<<64)-1

def vector_types(op,t):
    # JSON type names the result, as for other represented expressions.
    require(op in VECTOR and t in ('v2i64','v4i64','v2f64','v4f64'),'qword conversion shape')
    to=op in ('vqsitofp','vquitofp')
    require(t.endswith('f64') if to else t.endswith('i64'),'qword conversion result')
    return t[:2]+('i64' if to else 'f64'),t,to

def check(expr,params,locals_):
    import ScalarFP as fp
    op,t=expr['op'],expr.get('type')
    fp.record(expr,('op','type','arg'),op)
    if op in VECTOR:src,dst,_=vector_types(op,t)
    else:
        require(t in PREC,'float conversion width')
        src='i64' if op=='uitofp' else t;dst='i64' if op=='fptoui' else t
    require(fp.lookup(expr['arg'],params,locals_)==src,'float conversion input')
    return dst

def unsigned_model(t,bits):
    frac,bias,emask,sign=PREC[t]
    require(type(bits) is int and 0<=bits<1<<(sign+1),'float bit width')
    exp=(bits>>frac)&emask
    if exp<bias:return 0
    if exp>=bias+64 or bits>>sign:return MASK
    m=(bits&((1<<frac)-1))|(1<<frac);shift=exp-bias-frac
    return m<<shift if shift>=0 else m>>-shift

def integer_model(t,bits,signed=False,rounding='nearest'):
    frac,bias,_,sign=PREC[t]
    require(type(bits) is int and 0<=bits<=MASK,'integer bit width')
    require(rounding in ('nearest','zero','up','down'),'rounding mode')
    value=bits-(1<<64) if signed and bits>>63 else bits
    if not value:return 0
    negative=value<0;m=abs(value);e=m.bit_length()-1
    if e<=frac:q=m<<(frac-e)
    else:
        d=1<<(e-frac);q,r=divmod(m,d)
        inc=bool(r) and ((rounding=='nearest' and (r*2>d or r*2==d and q&1)) or
                         (rounding=='up' and not negative) or (rounding=='down' and negative))
        q+=int(inc)
    if q==1<<(frac+1):q>>=1;e+=1
    return (int(negative)<<sign)|((e+bias)<<frac)|(q&((1<<frac)-1))

def trunc_signed_model(bits):
    # Independent mathematical CVTT result for binary64 with default masks.
    frac,bias,emask,sign=PREC['f64'];exp=(bits>>frac)&emask
    if exp<bias:return 0
    if exp>=bias+64:return 1<<63
    m=(bits&((1<<frac)-1))|(1<<frac);shift=exp-bias-frac
    m=m<<shift if shift>=0 else m>>-shift
    v=-m if bits>>sign else m
    return v&MASK if -(1<<63)<=v<1<<63 else 1<<63

def choose(cond,yes,no):
    # Invert the branch, skip the true arm plus five-byte JMP.
    require(type(cond) is int and 0<=cond<=15,'branch predicate')
    return bytes([15,128+(cond^1)])+struct.pack('<i',len(yes)+5)+yes+b'\xe9'+struct.pack('<i',len(no))+no

def literal(r,bits):
    require(r in (0,1,2) and 0<=bits<=MASK,'conversion immediate')
    return bytes([0x48,0xb8+r])+struct.pack('<Q',bits)

def u_to_fp(t,dst):
    import ScalarFP as fp
    low=fp.from_signed(t,dst,0)
    high=bytes.fromhex('48 89 c1 83 e1 01 48 d1 e8 48 09 c8')+low+fp.scalar_rr(t,'add',dst,dst)
    return bytes.fromhex('48 85 c0')+choose(12,high,low)

def u_from_bits(t):
    frac,bias,emask,sign=PREC[t]
    imm=lambda op,n:bytes([0x81,op])+struct.pack('<I',n)
    invalid=literal(0,MASK)
    mantissa=(literal(2,(1<<frac)-1)+bytes.fromhex('48 21 d0 48 0f ba e8')+bytes([frac])+
              imm(0xe9,bias+frac)+choose(12,bytes.fromhex('f7 d9 48 d3 e8'),bytes.fromhex('48 d3 e0')))
    positive=bytes.fromhex('48 0f ba e0')+bytes([sign])+choose(2,invalid,mantissa)
    exp=imm(0xf9,bias+64)+choose(3,invalid,positive)
    return (bytes.fromhex('48 89 c1 48 c1 e9')+bytes([frac])+imm(0xe1,emask)+imm(0xf9,bias)+
            choose(2,bytes.fromhex('31 c0'),exp))

def private(offset):
    require(type(offset) is int and -1048576<=offset<=-8 and offset%8==0,'conversion private home')
    return offset

def trig(t,op,source):
    import ScalarFP as fp
    frac,bias,emask,sign=PREC[t]
    load=fp.scalar_mem(t,'load',0,5,source)
    extract=fp.bits_out(t,0,0)
    guard=bytes.fromhex('48 0f ba f0')+bytes([sign])+literal(1,(bias+63)<<frac)+bytes.fromhex('48 39 c8')
    x87=b'\xd9' if t=='f32' else b'\xdd'
    finite=(bytes.fromhex('48 83 ec 10')+fp.scalar_mem(t,'store',0,4,0)+x87+b'\x04\x24'+
            bytes([0xd9,0xfe if op=='sin' else 0xff])+x87+b'\x1c\x24'+
            fp.scalar_mem(t,'load',0,4,0)+bytes.fromhex('48 83 c4 10'))
    invalid=literal(0,(emask<<frac)|(1<<(frac-1)))+fp.bits_in(t,0,0)
    return load+extract+guard+choose(2,finite,invalid)

def avx2_int(t,op,source):
    import ScalarFP as fp
    l=int(t.startswith('v4'))
    rr=lambda opcode,dst,left,right:wide.rr(1,1,opcode,dst,left,right,wide=l)
    broadcast=lambda n:literal(0,n)+fp.bits_in('f64',13,0)+wide.rr(2,1,0x59,13,None,13,wide=l)
    high=0x4530000080000000 if op=='vqsitofp' else 0x4530000000000000
    return (wide.mem(1,2,0x6f,0,None,5,source,wide=l)+wide.rr(1,1,0x73,2,15,0,32,wide=l)+
            broadcast(0xffffffff)+rr(0xdb,14,0,13)+broadcast(high)+rr(0xef,15,15,13)+rr(0x5c,15,15,13)+
            broadcast(0x4330000000000000)+rr(0xeb,14,14,13)+rr(0x5c,14,14,13)+rr(0x58,14,15,14)+
            rr(0xef,13,13,13)+wide.rr(2,1,0x29,13,0,13,wide=l)+rr(0xdf,0,13,14)+
            (wide.finish() if l else wide.ZERO_UPPER))

def encode(expr,address,mode):
    import ScalarFP as fp
    op,t=expr['op'],expr['type']
    source=private(address(expr['arg']))
    if op=='uitofp':return fp.word_mem(True,0,5,source)+u_to_fp(t,0)
    if op=='fptoui':return fp.scalar_mem(t,'load',0,5,source)+fp.bits_out(t,0,0)+u_from_bits(t)
    if op in ('sin','cos'):return trig(t,op,source)
    src,_,to=vector_types(op,t)
    n=2 if t.startswith('v2') else 4
    qword.home(source,t[:2]+'i64')
    if mode==wide.AVX2 and to:return avx2_int(t,op,source)
    code=b''
    for i in range(n):
        code+=fp.word_mem(True,0,5,source+8*i)
        if to:
            code+=(fp.from_signed('f64',14,0) if op=='vqsitofp' else u_to_fp('f64',14))+fp.bits_out('f64',0,14)
        elif op=='vqfptosi':code+=fp.bits_in('f64',14,0)+fp.to_signed('f64',0,14)
        else:code+=u_from_bits('f64')
        dst=0 if i<2 else 10
        code+=fp.bits_in('f64',15 if i%2 else dst,0)
        if i%2:code+=fp.packed.integer('punpcklqdq',dst,15)
    return code

def fold_literal(expr,facts):
    """Fold only operations whose value and FP exception policy allow it."""
    op=expr['op']
    if op not in OPS:return None
    arg=expr['arg'];b=facts.get(arg[1]) if arg[0]=='v' else None
    if b is None:return None
    t=expr['type']
    if op=='uitofp':
        lo=integer_model(t,b,False,'down');hi=integer_model(t,b,False,'up')
        if lo!=hi:return None
        return t,lo
    if op=='fptoui':return 'i64',unsigned_model(t,b)
    if op in ('sin','cos'):
        frac,bias,emask,sign=PREC[t]
        magnitude=b&((1<<sign)-1)
        if magnitude>=((bias+63)<<frac):return t,(emask<<frac)|(1<<(frac-1))
        if magnitude==0:return t,b if op=='sin' else bias<<frac
        return None
    if op=='vqfptosi':return None
    n=int(t[1]);lanes=qword.unpack(b,n);result=[]
    for a in lanes:
        if op=='vqfptoui':result.append(unsigned_model('f64',a))
        else:
            signed=op=='vqsitofp'
            lo=integer_model('f64',a,signed,'down');hi=integer_model('f64',a,signed,'up')
            if lo!=hi:return None
            result.append(lo)
    return t,qword.pack(result)

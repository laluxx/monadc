"""Checked independent qword vector selector; canonical home boundary."""
from StaticLink import require
import MagicDivide as magic
import WideVector as wide

DIV={'vqudiv':'iudiv','vqurem':'iurem','vqsdiv':'isdiv','vqsrem':'isrem'}
SHIFT={'vqshl':('ishl',71),'vqlshr':('ilshr',69),'vqashr':('iashr',69)}
OPS=(*DIV,*SHIFT,'vqdivconst')
LANES={'v2i64':2,'v4i64':4}

def check(expr,params,locals_):
    import ScalarFP as fp
    op,t=expr['op'],expr.get('type')
    require(t in LANES,'qword operation width')
    def typed(k):require(fp.lookup(expr[k],params,locals_)==t,'qword operand width')
    if op=='vqdivconst':
        fp.record(expr,('op','type','kind','arg','divisor'),op)
        require(expr['kind'] in magic.OPS and type(expr['divisor']) is int and 0<=expr['divisor']<1<<(64*LANES[t]),'packed divisor literal')
        typed('arg')
    else:
        fp.record(expr,('op','type','left','right'),op)
        typed('left');typed('right')
    return t

def home(offset,t):
    n=LANES[t]*8
    require(type(offset) is int and -1048576<=offset<=-n and offset%n==0,'qword canonical home')
    return offset

def pack(lanes):
    return sum(v<<(64*i) for i,v in enumerate(lanes))

def unpack(bits,n):
    return [(bits>>(64*i))&magic.MAX for i in range(n)]

def model(op,a,b):
    if op in DIV:return magic.model(DIV[op],a,b)
    if op=='vqshl':return (a<<b)&magic.MAX if b<64 else 0
    if op=='vqlshr':return a>>b if b<64 else 0
    signed=a if a<magic.SIGN else a-magic.MOD
    return (signed>>min(b,64))&magic.MAX

def encode(expr,address,mode):
    import ScalarFP as fp
    op,t=expr['op'],expr['type']
    n=LANES[t];l=int(n==4)
    a=home(address(expr['arg'] if op=='vqdivconst' else expr['left']),t)
    b=None if op=='vqdivconst' else home(address(expr['right']),t)
    if mode==wide.AVX2 and op in SHIFT:
        load=lambda dst,off:wide.mem(1,2,0x6f,dst,None,5,off,wide=l)
        xor=lambda dst,left,right:wide.rr(1,1,0xef,dst,left,right,wide=l)
        code=load(0,a)+load(15,b)
        if op=='vqashr':
            code+=xor(14,14,14)+wide.rr(2,1,0x37,14,14,0,wide=l)+xor(0,0,14)
        code+=wide.rr(2,1,SHIFT[op][1],0,0,15,wide=l,w=1)
        if op=='vqashr':code+=xor(0,0,14)
        return code+(wide.finish() if l else wide.ZERO_UPPER)
    if mode==wide.AVX2 and op=='vqdivconst':
        kind=expr['kind'];ds=unpack(expr['divisor'],n);d=ds[0];mag=magic.magnitude(kind,d);plan=magic.plan(mag)
        if all(x==d for x in ds) and d!=0 and not (kind.startswith('is') and d==magic.MAX) and magic.valid(mag,plan) and plan.mode in ('identity','shift'):
            alu=lambda opcode,dst,left,right:wide.rr(1,1,opcode,dst,left,right,wide=l)
            xor=lambda dst,left,right:alu(0xef,dst,left,right)
            sub=lambda dst,left,right:alu(0xfb,dst,left,right)
            code=wide.mem(1,2,0x6f,0,None,5,a,wide=l)
            signed=kind.startswith('is');rem=kind.endswith('rem')
            if signed:
                code+=xor(14,14,14)+wide.rr(2,1,0x37,14,14,0,wide=l)+xor(0,0,14)+sub(0,0,14)
            if rem:
                code+=fp.word_bits(mag-1)+fp.bits_in('f64',15,0)+wide.rr(2,1,0x59,15,None,15,wide=l)+alu(0xdb,0,0,15)
            elif plan.post:
                code+=wide.rr(1,1,0x73,2,0,0,plan.post,wide=l)
            if signed:
                code+=xor(0,0,14)+sub(0,0,14)
                if d>=magic.SIGN and not rem:code+=xor(15,15,15)+sub(0,15,0)
            return code+(wide.finish() if l else wide.ZERO_UPPER)
    code=b''
    for i in range(n):
        code+=fp.word_mem(True,0,5,a+i*8)
        if op=='vqdivconst':
            code+=magic.encode(expr['kind'],(expr['divisor']>>(64*i))&magic.MAX)
        else:
            code+=fp.word_mem(True,1,5,b+i*8)
            if op in DIV: code+=fp.WORD_BINARY[DIV[op]]
            else:
                code+=(bytes.fromhex('48 89 c2 48 c1 fa 3f') if op=='vqashr' else bytes.fromhex('31 d2'))
                code+=fp.WORD_BINARY[SHIFT[op][0]]+bytes.fromhex('48 83 f9 40 48 0f 43 c2')
        dst=0 if i<2 else 10
        code+=fp.bits_in('f64',15 if i%2 else dst,0)
        if i%2:code+=fp.packed.integer('punpcklqdq',dst,15)
    return code

"""Checked exact reciprocal division reference (Cycle 52).
The certificate is independent of the plan constructor and uses unbounded ints.
"""
from dataclasses import dataclass
import struct
from StaticLink import require

MOD, MAX, SIGN = 1<<64, (1<<64)-1, 1<<63
OPS = ('iudiv','iurem','isdiv','isrem')

@dataclass(frozen=True)
class Plan:
    mode: str
    multiplier: int = 0
    post: int = 0

def valid(d, p):
    if not isinstance(p,Plan) or not (type(d) is int and 0<=d<=MAX): return False
    if p.mode=='hardware': return True
    if p.mode=='identity': return d==1
    if type(p.post) is not int or not 0<=p.post<=63: return False
    if p.mode=='shift': return d==1<<p.post
    if p.mode not in ('multiply','add') or type(p.multiplier) is not int or not 0<p.multiplier<MOD or d<2: return False
    add=p.mode=='add'
    power=1<<(64+p.post+int(add))
    product=d*(p.multiplier+(MOD if add else 0))
    return power<=product<power+d and MAX*(product-power)<power

def plan(d):
    require(type(d) is int and 0<=d<=MAX,'divisor width')
    if not d: return Plan('hardware')
    if d==1: return Plan('identity')
    post=(d-1).bit_length()
    if d==1<<post: return Plan('shift',post=post)
    post-=1
    power=1<<(64+post)
    p=Plan('multiply',(power+d-1)//d,post)
    if not valid(d,p): p=Plan('add',(2*power+d-1)//d-MOD,post)
    return p if valid(d,p) else Plan('hardware')

def quotient(n,d,p):
    require(type(n) is int and 0<=n<=MAX and valid(d,p),'invalid reciprocal')
    if p.mode=='identity': return n
    if p.mode=='shift': return n>>p.post
    if p.mode=='hardware': return None
    h=(n*p.multiplier)>>64
    return (h+((n-h)>>1) if p.mode=='add' else h)>>p.post

def magnitude(op,d):
    return MOD-d if op.startswith('is') and d>=SIGN else d

def model(op,n,d):
    require(op in OPS and type(n) is int and type(d) is int and 0<=n<=MAX and 0<=d<=MAX,'word division')
    if d==0 or (op.startswith('is') and n==SIGN and d==MAX): return None
    a,b=magnitude(op,n),magnitude(op,d)
    q,r=divmod(a,b)
    neg=op.startswith('is') and ((n>=SIGN) if op.endswith('rem') else (n>=SIGN)!=(d>=SIGN))
    return (-(r if op.endswith('rem') else q) if neg else (r if op.endswith('rem') else q))&MAX

def shift(r,n):
    if not n: return b''
    return bytes([0x48,0xd1,0xe8+r]) if n==1 else bytes([0x48,0xc1,0xe8+r,n])

def imm9(n): return b'\x49\xb9'+struct.pack('<Q',n)

def encode(op,bits,proposal=None):
    import ScalarFP as fp
    require(op in OPS and type(bits) is int and 0<=bits<=MAX,'constant division')
    signed,rem=op.startswith('is'),op.endswith('rem')
    d=magnitude(op,bits)
    p=plan(d) if proposal is None else proposal
    if not bits or (signed and bits==MAX) or not valid(d,p) or p.mode=='hardware':
        return b'\x48\xb9'+struct.pack('<Q',bits)+fp.WORD_BINARY[op]
    prefix=bytes.fromhex('49 89 c0 49 c1 f8 3f 4c 31 c0 4c 29 c0') if signed else b''
    suffix=bytes.fromhex('4c 31 c0 4c 29 c0') if signed else b''
    if signed and not rem and bits>=SIGN: suffix+=b'\x48\xf7\xd8'
    if p.mode=='identity': code=b'\x31\xc0' if rem else b''
    elif p.mode=='shift': code=imm9(d-1)+b'\x4c\x21\xc8' if rem else shift(0,p.post)
    else:
        code=b'\x49\x89\xc2'+imm9(p.multiplier)+b'\x49\xf7\xe1'
        if p.mode=='add': code+=bytes.fromhex('4c 89 d0 48 29 d0 48 d1 e8 48 01 c2')
        code+=shift(2,p.post)
        code+=imm9(d)+bytes.fromhex('49 0f af d1 4c 89 d0 48 29 d0') if rem else b'\x48\x89\xd0'
    return prefix+code+suffix

def fact(arg,facts):
    return facts.get(arg[1]) if arg[0]=='v' else None

def specialize(expr,facts):
    if expr['op'] in OPS:
        bits=fact(expr['right'],facts)
        if bits is not None:
            return dict(op='idivconst',type='i64',kind=expr['op'],arg=expr['left'],divisor=bits)
    import QwordVector as qword
    if expr["op"] in qword.DIV:
        bits=fact(expr["right"],facts)
        if bits is not None:
            return dict(op="vqdivconst",type=expr["type"],kind=qword.DIV[expr["op"]],arg=expr["left"],divisor=bits)
    import FloatConvert as convert
    folded=convert.fold_literal(expr,facts)
    if folded is not None:return dict(op='bits',type=folded[0],bits=folded[1])
    return expr

def observe(expr,t,facts,index):
    # Only checked immutable literals/copies; private loads and block
    # arguments are unknown, even when a preceding store has a literal.
    bits=None
    if t in ('i64','f32','f64','v2i64','v4i64','v2f64','v4f64'):
        if expr['op']=='bits': bits=expr['bits']
        elif expr['op']=='copy': bits=fact(expr['arg'],facts)
        elif expr['op']=='vsplat64' and t in ('v2i64','v4i64'):
            word=fact(expr['arg'],facts)
            if word is not None:bits=word*sum(1<<(64*i) for i in range(2 if t=='v2i64' else 4))
    if bits is None:
        import FloatConvert as convert
        folded=convert.fold_literal(expr,facts)
        if folded is not None and folded[0]==t:bits=folded[1]
    facts[index]=bits

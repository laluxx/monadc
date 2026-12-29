"""Executable specification of the local V256 SSE2/AVX/AVX2 route.

Feature selection uses target observations. CLI obtains them from actual
CPUID/XGETBV; synthetic observations are useful to check encoding but are
not a license to execute on a CPU that lacks the selected feature.
Every wide macro leaves XMM0/XMM10 (low/high), with no live upper YMM state.
"""
from dataclasses import dataclass
import ctypes
import mmap
import platform
from StaticLink import require, LinkError
import PackedSSE2 as packed
import VectorFold as fold
import PrivateGather as gather

TYPES = ('v4i64','v4f64')
HALF = {'v4i64':'v2i64','v4f64':'v2f64'}
SPLIT, AVX, AVX2 = 'sse2-split','avx','avx2'
ZERO_UPPER = bytes.fromhex('c5 f8 77')


@dataclass(frozen=True)
class VectorState:
    max_leaf: int
    leaf1_ecx: int
    leaf7_ebx: int
    xcr0: int

    def __post_init__(self):
        require(all(type(n) is int and 0<=n<1<<32 for n in
                    (self.max_leaf,self.leaf1_ecx,self.leaf7_ebx)), 'CPUID field range')
        require(type(self.xcr0) is int and 0<=self.xcr0<1<<64,'XCR0 field range')

    @property
    def xgetbv_legal(self):
        return self.max_leaf>=1 and (self.leaf1_ecx&0x0c000000)==0x0c000000

    @property
    def popcnt(self):
        return self.max_leaf>=1 and bool(self.leaf1_ecx&(1<<23))

    @property
    def bmi1(self):
        return self.max_leaf>=7 and bool(self.leaf7_ebx&(1<<3))

    @property
    def bmi2(self):
        return self.max_leaf>=7 and bool(self.leaf7_ebx&(1<<8))

    @property
    def avx(self):
        return self.xgetbv_legal and bool(self.leaf1_ecx&(1<<28)) and self.xcr0&6==6

    @property
    def fma(self):
        return self.avx and bool(self.leaf1_ecx & (1<<12))

    @property
    def avx2(self):
        return self.avx and self.max_leaf>=7 and bool(self.leaf7_ebx&32)

    @property
    def mode(self):
        return AVX2 if self.avx2 else AVX if self.avx else SPLIT


def target_mode(observation):
    require(observation is None or isinstance(observation,VectorState),'target vector observation required')
    return SPLIT if observation is None else observation.mode


def _probe(code, restype, argtypes, invoke):
    # Fixed local CPUID/XGETBV leaf probes only. Allocate RW, write,
    # transition the mapping to RX, execute and dispose. No input bytes.
    with mmap.mmap(-1,mmap.PAGESIZE,prot=mmap.PROT_READ|mmap.PROT_WRITE) as image:
        image.write(code)
        handle=ctypes.c_char.from_buffer(image)
        address=ctypes.addressof(handle)
        del handle
        libc=ctypes.CDLL(None,use_errno=True)
        libc.mprotect.argtypes=(ctypes.c_void_p,ctypes.c_size_t,ctypes.c_int)
        libc.mprotect.restype=ctypes.c_int
        require(libc.mprotect(address,mmap.PAGESIZE,mmap.PROT_READ|mmap.PROT_EXEC)==0,
                'cannot execute local feature probe')
        fn=ctypes.CFUNCTYPE(restype,*argtypes)(address)
        return invoke(fn)


def host_state():
    require(platform.system()=='Linux' and platform.machine().lower() in ('x86_64','amd64'),
            'native AVX detection requires Linux AMD64')
    cpuid_code=bytes.fromhex('53 49 89 d0 89 f8 89 f1 0f a2 41 89 00 41 89 58 04 41 89 48 08 41 89 50 0c 5b c3')
    def cpuid(leaf,subleaf=0):
        out=(ctypes.c_uint32*4)()
        def execute(fn):
            fn(leaf,subleaf,out)
            return tuple(out)
        return _probe(cpuid_code,None,(ctypes.c_uint32,ctypes.c_uint32,ctypes.POINTER(ctypes.c_uint32)),execute)
    maximum=cpuid(0)[0]
    ecx=cpuid(1)[2] if maximum>=1 else 0
    ebx=cpuid(7)[1] if maximum>=7 else 0
    pre=VectorState(maximum,ecx,ebx,0)
    # Never execute XGETBV on an unconfirmed OSXSAVE/XSAVE target.
    xcr0=(_probe(bytes.fromhex('31 c9 0f 01 d0 48 c1 e2 20 48 09 d0 c3'),
                 ctypes.c_uint64,(),lambda f:f()) if pre.xgetbv_legal else 0)
    return VectorState(maximum,ecx,ebx,xcr0)


def cli_observation(feature):
    if feature not in ('avx','avx2','auto-vector'):
        return None
    state=host_state()
    if feature=='avx':
        require(state.avx,'AVX unavailable: CPUID/OSXSAVE/XCR0 gate')
        return VectorState(state.max_leaf,state.leaf1_ecx,state.leaf7_ebx&~32,state.xcr0)
    if feature=='avx2':
        require(state.avx2,'AVX2 unavailable: CPUID/OSXSAVE/XCR0 gate')
    return state


def vex_prefix(map_,pp,wide,w,source,r,x,b):
    require(map_ in (1,2,3) and pp in range(4) and wide in (0,1) and w in (0,1),'VEX fields')
    require(all(v in (0,1) for v in (r,x,b)),'VEX extensions')
    require(source is None or type(source) is int and 0<=source<16,'VEX source')
    low=((15 if source is None else 15-source)<<3)|(wide<<2)|pp
    if map_==1 and not (w or x or b):
        return bytes([0xc5,((1-r)<<7)|low])
    return bytes([0xc4,((1-r)<<7)|((1-x)<<6)|((1-b)<<5)|map_,(w<<7)|low])


def rr(map_,pp,opcode,dst,src,rm,imm=None,wide=1,w=0):
    import ScalarFP as fp
    fp.reg(dst);fp.reg(rm);require(type(opcode) is int and 0<=opcode<256,'VEX opcode')
    result=vex_prefix(map_,pp,wide,w,src,dst>>3,0,rm>>3)+bytes([opcode])+fp.modrm(3,dst,rm)
    return result if imm is None else result+packed.immediate(imm)


def mem(map_,pp,opcode,reg,src,base,offset,index=None,scale=1,rip=False,wide=1,w=0):
    import ScalarFP as fp
    x,b,fields=fp.fields(reg,base,offset,index,scale,rip)
    require(type(opcode) is int and 0<=opcode<256,'VEX opcode')
    result=vex_prefix(map_,pp,wide,w,src,reg>>3,x>>3,b>>3)+bytes([opcode])+fields
    require(len(result)<=15,'VEX instruction length')
    return result


def vmov(load,r,offset):
    return mem(1,2,0x6f if load else 0x7f,r,None,5,offset)


def extract(dst,src,half):
    require(half in (0,1),'VEX extract lane')
    return rr(3,1,0x19,src,None,dst,half)


def insert(dst,left,right,half):
    require(half in (0,1),'VEX insert lane')
    return rr(3,1,0x18,dst,left,right,half)


def vpd(opcode,dst=0,left=0,right=15):
    return rr(1,1,opcode,dst,left,right)


def vpi(op,dst=0,left=0,right=15):
    return vpd(packed.OPS[op],dst,left,right)


def qshift(kind,dst,src,count):
    require(kind in ('left','logical'),'AVX2 qword shift')
    return rr(1,1,0x73,6 if kind=='left' else 2,dst,src,count)


def finish(destination=None):
    return (extract(10,0,1) if destination is None else vmov(False,0,home_address(destination)))+ZERO_UPPER


def home_address(offset):
    require(type(offset) is int and -(1<<31)<=offset<=-32,'wide private home address')
    return offset


def read(offset,mode=SPLIT):
    import ScalarFP as fp
    home_address(offset)
    if mode!=SPLIT:
        return vmov(True,0,offset)+finish()
    return fp.packed_memory(True,0,5,offset)+fp.packed_memory(True,10,5,offset+16)


def write(offset,mode=SPLIT):
    import ScalarFP as fp
    home_address(offset)
    if mode!=SPLIT:
        return insert(0,0,10,1)+vmov(False,0,offset)+ZERO_UPPER
    return fp.packed_memory(False,0,5,offset)+fp.packed_memory(False,10,5,offset+16)


def copy_home(source,destination,mode=SPLIT):
    home_address(source);home_address(destination)
    if mode!=SPLIT:
        return vmov(True,0,source)+finish(destination)
    return read(source,mode)+write(destination,mode)


def bits(value):
    import ScalarFP as fp
    def half(value):
        return (fp.word_bits(value&((1<<64)-1))+fp.bits_in('f64',0,0)+
                fp.word_bits(value>>64)+fp.bits_in('f64',15,0)+packed.integer('punpcklqdq',0,15))
    return half(value&((1<<128)-1))+packed.move(8,0)+half(value>>128)+packed.move(10,0)+packed.move(0,8)


def check_expr(expr,params,locals_):
    import ScalarFP as fp
    op,t=expr['op'],expr.get('type')
    require(t in TYPES,'wide representation')
    def typed(key,expected=t):
        require(fp.lookup(expr[key],params,locals_)==expected,'wide operand type')
    def imm(key,limit):
        require(type(expr[key]) is int and 0<=expr[key]<=limit,'wide immediate range')
    if op in packed.BINARY or op in ('vicmp','vfcmp'):
        fp.record(expr,('op','type','left','right','pred') if op.endswith('cmp') else
                  ('op','type','left','right'),op)
        typed('left');typed('right')
        require(op!='vdiv' or t=='v4f64','wide integer division unavailable')
        if op=='vicmp': require(t=='v4i64' and expr['pred'] in packed.INT_PRED,'wide integer predicate')
        if op=='vfcmp': require(t=='v4f64' and expr['pred'] in fp.PREDICATES,'wide floating predicate')
    elif op=='vselect':
        fp.record(expr,('op','type','mask','yes','no'),op)
        for key in ('mask','yes','no'): typed(key)
    elif op=='vsplat64':
        fp.record(expr,('op','type','arg'),op);typed('arg','i64')
    elif op=='vreinterpret':
        fp.record(expr,('op','type','from','arg'),op)
        require(expr['from'] in TYPES,'wide reinterpret source');typed('arg',expr['from'])
    elif op in ('vextract64','vinsert64'):
        fp.record(expr,('op','type','arg','lane','word') if op=='vinsert64' else ('op','type','arg','lane'),op)
        typed('arg');imm('lane',3)
        if op=='vextract64': return 'i64'
        typed('word','i64')
    elif op=='vshift':
        fp.record(expr,('op','type','arg','kind','count'),op)
        typed('arg');imm('count',255)
        require(t=='v4i64' and expr['kind'] in packed.SHIFT,'wide shift unavailable')
    elif op in ('vshuffle32','vpermute64'):
        fp.record(expr,('op','type','arg','control'),op);typed('arg');imm('control',255)
    elif op=='vroot':
        fp.record(expr,('op','type','arg'),op);typed('arg');require(t=='v4f64','wide root unavailable')
    elif op=='vgatherprivate':
        fp.record(expr,('op','type','table','offsets'),op);typed('table');typed('offsets');require(t=='v4i64','private gather representation')
    elif op in fold.OPS:
        fp.record(expr,('op','type','arg'),op);typed('arg');require(t=='v4i64','wide qword fold representation')
    elif op=='vreduceadd':
        fp.record(expr,('op','type','arg'),op);typed('arg')
        return 'f64' if t=='v4f64' else 'i64'
    elif op=='vjoin':
        fp.record(expr,('op','type','low','high'),op)
        typed('low',HALF[t]);typed('high',HALF[t])
    elif op=='vsplit':
        fp.record(expr,('op','type','arg','half'),op);typed('arg');imm('half',1)
        return HALF[t]
    else:
        raise LinkError('unknown wide operation')
    return t


def split(expr,address):
    import ScalarFP as fp
    op,t=expr['op'],expr['type']
    # Share the entire checked 128-bit selector for each lane-local half.
    half_expr=dict(expr,type=HALF[t])
    def half_address(arg,delta):
        return address(arg)+delta
    low=fp.compile_packed(half_expr,lambda arg:half_address(arg,0))
    high=fp.compile_packed(half_expr,lambda arg:half_address(arg,16))
    return low+packed.move(8,0)+high+packed.move(10,0)+packed.move(0,8)


def split_permute(offset,control):
    import ScalarFP as fp
    def pick(lane):
        return packed.move(0,6+lane//2)+(packed.byte_shift(0,8) if lane&1 else b'')
    code=fp.packed_memory(True,6,5,home_address(offset))+fp.packed_memory(True,7,5,offset+16)
    for half in range(2):
        dest=8+half
        code+=pick((control>>(4*half))&3)+packed.move(dest,0)+pick((control>>(4*half+2))&3)+packed.integer('punpcklqdq',dest,0)
    return code+packed.move(0,8)+packed.move(10,9)


def avx2_sar(count):
    if count==0:return b''
    sign=vpi('pxor',15,15,15)
    if count>=64:return sign+rr(2,1,0x37,0,15,0)
    return (sign+rr(2,1,0x37,15,15,0)+qshift('logical',0,0,count)+
            qshift('left',15,15,64-count)+vpi('por'))


def avx2_mul():
    return (qshift('logical',14,0,32)+qshift('logical',13,15,32)+
            vpi('pmuludq',14,14,15)+vpi('pmuludq',13,13,0)+vpi('paddq',14,14,13)+
            qshift('left',14,14,32)+vpi('pmuludq')+vpi('paddq',0,0,14))


def ones(r):
    return rr(2,1,0x29,r,r,r)


def avx2_compare(pred):
    if pred in ('eq','ne'):
        code=rr(2,1,0x29,0,0,15)
    else:
        code=(ones(14)+qshift('left',14,14,63)+vpi('pxor',0,0,14)+vpi('pxor',15,15,14)
              if pred[0]=='u' else b'')
        code+=rr(2,1,0x37,0,0,15)
    return code+(ones(14)+vpi('pxor',0,0,14) if pred in ('ne','sle','sge','ule','uge') else b'')


def native(expr,address,mode,destination=None):
    op,t=expr['op'],expr['type']
    def load(key,reg=0):
        return vmov(True,reg,home_address(address(expr[key])))
    if op in packed.BINARY:
        bits_op={'vand':0x54,'vor':0x56,'vxor':0x57,'vandnot':0x55}
        if op in bits_op: code=vpd(bits_op[op])
        elif t=='v4f64': code=vpd(packed.FP_OP[op[1:]])
        elif mode==AVX2:
            code=avx2_mul() if op=='vmul' else vpi('p'+op[1:]+'q')
        else: return None
        return load('left')+load('right',15)+code+finish(destination)
    if op=='vicmp' and mode==AVX2 or op=='vfcmp':
        pred=expr['pred']; reverse=packed.reversed_pred(pred)
        code=(avx2_compare(pred) if op=='vicmp' else rr(1,1,0xc2,0,0,15,
              {'eq':0,'lt':1,'le':2,'unordered':3,'ne':4,'gt':1,'ge':2,'ordered':7}[pred]))
        return load('right' if reverse else 'left')+load('left' if reverse else 'right',15)+code+finish(destination)
    if op=='vselect':
        return load('mask')+load('yes',15)+load('no',14)+vpd(0x54,15,15,0)+vpd(0x55,0,0,14)+vpd(0x56)+finish(destination)
    if op=='vroot':
        return load('arg')+rr(1,1,0x51,0,None,0)+finish(destination)
    if op=='vshift' and mode==AVX2:
        code=avx2_sar(expr['count']) if expr['kind']=='arithmetic' else qshift(expr['kind'],0,0,expr['count'])
        return load('arg')+code+finish(destination)
    if op=='vshuffle32' and mode==AVX2:
        return load('arg')+rr(1,1,0x70,0,None,0,expr['control'])+finish(destination)
    if op in fold.OPS and mode==AVX2:
        return fold.native_prefix(op)+load('arg')+fold.native_body(op)+finish(destination)
    if op=='vpermute64' and mode==AVX2:
        return load('arg')+rr(3,1,0,0,None,0,expr['control'],w=1)+finish(destination)
    return None


def compile_expr(expr,address,mode=SPLIT):
    import ScalarFP as fp
    op,t=expr['op'],expr['type']
    i,m,b=packed.integer,packed.move,packed.byte_shift
    if op=='vgatherprivate':return gather.encode(address(expr['table']),address(expr['offsets']))
    if op=='vjoin':
        return fp.read_home(HALF[t],0,address(expr['low']))+fp.read_home(HALF[t],10,address(expr['high']))
    if op=='vsplat64':
        return fp.read_home('i64',0,address(expr['arg']))+fp.bits_in('f64',0,0)+i('punpcklqdq',0,0)+m(10,0)
    if op in ('vreinterpret','vextract64','vinsert64','vreduceadd','vsplit'):
        code=fp.read_home(t,0,address(expr['arg']),mode)
        if op=='vreinterpret': return code
        if op=='vsplit': return code+(m(0,10) if expr['half'] else b'')
        if op=='vreduceadd':
            if t=='v4i64': return code+i('paddq',0,10)+m(15,0)+b(15,8)+i('paddq',0,15)+fp.bits_out('f64',0,0)
            return code+m(15,0)+b(15,8)+fp.scalar_rr('f64','add',0,15)+fp.scalar_rr('f64','add',0,10)+b(10,8)+fp.scalar_rr('f64','add',0,10)
        lane=expr['lane']
        if op=='vextract64':
            return code+(m(0,10) if lane>=2 else b'')+(b(0,8) if lane&1 else b'')+fp.bits_out('f64',0,0)
        code+=fp.read_home('i64',0,address(expr['word']))+fp.bits_in('f64',15,0)
        if lane>=2: code+=m(8,0)+m(0,10)
        code+=i('punpcklqdq',0,15) if lane&1 else b(0,8)+i('punpcklqdq',15,0)+m(0,15)
        return code+(m(10,0)+m(0,8) if lane>=2 else b'')
    if mode!=SPLIT:
        code=native(expr,address,mode)
        if code is not None: return code
    if op=='vpermute64':return split_permute(address(expr['arg']),expr['control'])
    return split(expr,address)


def publish(expr,address,mode,destination):
    """Only for a source binding whose whole result is immediately saved.
    Publication has no scratch-register result, so no high-half liveness is
    lost when extracting/reinserting is avoided. Other expressions retain
    the boundary XMM pair contract.
    """
    home_address(destination)
    if mode==SPLIT:
        return None
    if expr['op'] in ('copy','vreinterpret'):
        return copy_home(address(expr['arg']),destination,mode)
    if expr.get('type') in TYPES:
        return native(expr,address,mode,destination)
    return None

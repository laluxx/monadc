"""Portable executable specification of the legacy packed SSE2 lowering.
No assembler, native extension, or AVX instructions are used by the compiler.
"""
from StaticLink import require

SHAPES = {'v16i8':8, 'v8i16':16, 'v4i32':32, 'v2i64':64, 'v4f32':32, 'v2f64':64}
FLOATS = {'v4f32':'f32', 'v2f64':'f64'}
BINARY = ('vadd','vsub','vmul','vdiv','vand','vor','vxor','vandnot')
INT_PRED = ('eq','ne','slt','sle','sgt','sge','ult','ule','ugt','uge')
SHIFT = ('left','logical','arithmetic')
OPS = dict(zip(('paddb','paddw','paddd','paddq','psubb','psubw','psubd','psubq',
    'pmullw','pmuludq','pand','por','pxor','pandn','pcmpeqb','pcmpeqw','pcmpeqd',
    'pcmpgtb','pcmpgtw','pcmpgtd','punpckldq','punpcklqdq'),
    (0xfc,0xfd,0xfe,0xd4,0xf8,0xf9,0xfa,0xfb,0xd5,0xf4,0xdb,0xeb,0xef,0xdf,
     0x74,0x75,0x76,0x64,0x65,0x66,0x62,0x6c)))
OPS['psadbw'] = 0xf6
LANE = {8:'b',16:'w',32:'d',64:'q'}
FP_OP = {'add':0x58,'sub':0x5c,'mul':0x59,'div':0x5e,'sqrt':0x51}


def form(prefix, opcode, dst, src):
    require(type(dst) is int and 0 <= dst < 16 and type(src) is int and 0 <= src < 16, 'packed register')
    rex = 0x40 | (dst>>3)*4 | (src>>3)
    return prefix + (bytes([rex]) if rex != 0x40 else b'') + bytes([15,opcode,0xc0|(dst&7)*8|(src&7)])


def integer(op,dst,src):
    return form(b'\x66', OPS[op], dst, src)


def move(dst,src):
    return form(b'\xf3',0x6f,dst,src)


def immediate(value):
    require(type(value) is int and 0 <= value <= 255,'packed immediate')
    return bytes([value])


def shift(width,kind,dst,count):
    require(width in (16,32,64) and kind in SHIFT and not(width==64 and kind=='arithmetic'), 'packed shift form')
    return form(b'\x66',{16:0x71,32:0x72,64:0x73}[width],
                {'left':6,'logical':2,'arithmetic':4}[kind],dst)+immediate(count)


def byte_shift(dst,count):
    return form(b'\x66',0x73,3,dst)+immediate(count)


def shuffle(dst,src,control):
    return form(b'\x66',0x70,dst,src)+immediate(control)


def floating(shape,op,dst,src):
    return form(b'\x66' if shape=='v2f64' else b'', FP_OP[op],dst,src)


def float_compare(shape,pred,dst,src):
    code = {'eq':0,'lt':1,'le':2,'unordered':3,'ne':4,'gt':1,'ge':2,'ordered':7}[pred]
    return form(b'\x66' if shape=='v2f64' else b'',0xc2,dst,src)+bytes([code])


def expand_binary(shape,op):
    i,m,s,h = integer,move,shift,shuffle
    if op in ('vand','vor','vxor','vandnot'):
        return i({'vand':'pand','vor':'por','vxor':'pxor','vandnot':'pandn'}[op],0,15)
    if shape in FLOATS:
        return floating(shape,op[1:],0,15)
    width = SHAPES[shape]
    if op in ('vadd','vsub'):
        return i('p'+op[1:]+LANE[width],0,15)
    require(op=='vmul','unsupported packed integer arithmetic')
    if width==16:
        return i('pmullw',0,15)
    if width==8:
        return (m(14,0)+m(13,15)+s(16,'logical',14,8)+s(16,'logical',13,8)+
                i('pmullw',14,13)+s(16,'left',14,8)+i('pmullw',0,15)+
                s(16,'left',0,8)+s(16,'logical',0,8)+i('por',0,14))
    if width==32:
        return (m(14,0)+m(13,15)+i('pmuludq',0,15)+s(64,'logical',14,32)+
                s(64,'logical',13,32)+i('pmuludq',14,13)+h(0,0,136)+
                h(14,14,136)+i('punpckldq',0,14))
    return (m(14,0)+m(13,15)+s(64,'logical',14,32)+s(64,'logical',13,32)+
            i('pmuludq',14,15)+i('pmuludq',13,0)+i('paddq',14,13)+
            s(64,'left',14,32)+i('pmuludq',0,15)+i('paddq',0,14))


def bias(width):
    i,m,s=integer,move,shift
    seq = i('pcmpeqd',12,12)
    if width==8:
        seq += s(16,'left',12,15)+m(11,12)+s(16,'logical',11,8)+i('por',12,11)
    else:
        seq += s(width,'left',12,width-1)
    return seq+i('pxor',0,12)+i('pxor',15,12)


def reversed_pred(pred):
    return pred in ('slt','sge','ult','uge','gt','ge')


def expand_int_compare(shape,pred):
    i,m,h=integer,move,shuffle
    width=SHAPES[shape]
    if pred in ('eq','ne'):
        code=i('pcmpeq'+LANE[min(width,32)],0,15)
        if width==64:
            code+=h(14,0,177)+i('pand',0,14)
    elif width!=64:
        code=(bias(width) if pred[0]=='u' else b'')+i('pcmpgt'+LANE[width],0,15)
    else:
        high=m(14,0)+i('pcmpgtd',14,15)+h(14,14,245)
        code=m(13,0)+i('pcmpeqd',13,15)+h(13,13,245)
        code+=(high+bias(32) if pred[0]=='s' else bias(32)+high)
        code+=i('pcmpgtd',0,15)+h(0,0,160)+i('pand',0,13)+i('por',0,14)
    if pred in ('ne','sle','sge','ule','uge'):
        code+=i('pcmpeqd',14,14)+i('pxor',0,14)
    return code


def expand_shift(shape,kind,count):
    width=SHAPES[shape]
    if width!=64 or kind!='arithmetic':
        return shift(width,kind,0,count)
    immediate(count)
    if count==0:
        return b''
    sign=integer('pxor',15,15)+integer('pcmpgtd',15,0)+shuffle(15,15,245)
    if count>=64:
        return sign+move(0,15)
    return sign+shift(64,'logical',0,count)+shift(64,'left',15,64-count)+integer('por',0,15)


def select():
    return integer('pand',15,0)+integer('pandn',0,14)+integer('por',0,15)

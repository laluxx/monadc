"""Raw external pointer lowering reference. Valid addresses are a caller
obligation, not a way to bypass the audited ordinary-frame memory path."""
import struct
from StaticLink import require
import WideVector as wide
import PackedSSE2 as packed

OPS=('pfromword','ptoword','poffset','pload','pstore','ploadsmall','pstoresmall','pgather')
WORD_TYPES=('i64','ptr')
SMALL=(1,2,4)
MASK=(1<<64)-1

def address_model(base,index,scale,displacement):
    require(type(base) is int and type(index) is int and type(scale) is int and scale in (1,2,4,8)
            and type(displacement) is int and -(1<<31)<=displacement<1<<31,'pointer address')
    return (base+index*scale+displacement)&MASK

def small_model(value,width,signed):
    require(type(width) is int and width in SMALL and type(signed) is bool,'narrow representation')
    modulus=1<<(8*width)
    value%=modulus
    return (value-modulus if signed and value>=modulus//2 else value)&MASK

def check(expr,params,locals_):
    import ScalarFP as fp
    op=expr['op']
    def typed(key,t):
        require(fp.lookup(expr[key],params,locals_)==t,'pointer operand representation')
    if op in ('pfromword','ptoword'):
        fp.record(expr,('op','arg'),op)
        typed('arg','i64' if op=='pfromword' else 'ptr')
        return 'ptr' if op=='pfromword' else 'i64'
    if op=='poffset':
        fp.record(expr,('op','base','index','scale','disp'),op)
        typed('base','ptr');typed('index','i64')
        require(type(expr['scale']) is int and expr['scale'] in (1,2,4,8)
                and type(expr['disp']) is int and -(1<<31)<=expr['disp']<1<<31,'pointer displacement/scale')
        return 'ptr'
    if op=='pgather':
        fp.record(expr,('op','base','offsets','policy'),op)
        typed('base','ptr');typed('offsets','v4i64')
        require(expr['policy'] in ('scalar','auto'),'gather policy')
        return 'v4i64'
    if op in ('pload','pstore'):
        fp.record(expr,('op','type','base','value') if op=='pstore' else ('op','type','base'),op)
        t=expr['type'];require(t in fp.TYPES,'external memory representation')
        typed('base','ptr')
        if op=='pstore':
            typed('value',t);return 'ptr'
        return t
    require(op in ('ploadsmall','pstoresmall'),'unknown pointer operation')
    fp.record(expr,('op','width','signed','base') if op=='ploadsmall' else ('op','width','base','value'),op)
    require(type(expr['width']) is int and expr['width'] in SMALL,'small memory width')
    typed('base','ptr')
    if op=='ploadsmall':
        require(type(expr['signed']) is bool,'small extension')
        return 'i64'
    typed('value','i64');return 'ptr'

def small_load(width,signed,r,base,disp,index=None,scale=1):
    import ScalarFP as fp
    require(type(width) is int and width in SMALL and type(signed) is bool,'small load fields')
    opcode = ({1:b'\x0f\xbe',2:b'\x0f\xbf',4:b'\x63'} if signed else
              {1:b'\x0f\xb6',2:b'\x0f\xb7',4:b'\x8b'})[width]
    return fp.mem(b'',int(width!=4 or signed),opcode,r,base,disp,index,scale)

def small_store(width,r,base,disp,index=None,scale=1):
    import ScalarFP as fp
    require(type(width) is int and width in SMALL,'small store fields')
    x,b,fields=fp.fields(r,base,disp,index,scale)
    rex=fp.rex(0,r,x,b)
    if width==1 and r>=4 and not rex:rex=b'\x40'
    code=(b'\x66' if width==2 else b'')+rex+(b'\x88' if width==1 else b'\x89')+fields
    require(len(code)<=15,'small store instruction length')
    return code

def vsib(dest,base,index,scale,disp,mask):
    import ScalarFP as fp
    for r in (dest,base,index,mask):fp.reg(r)
    require(len({dest,index,mask})==3,'gather register overlap')
    require(type(scale) is int and scale in (1,2,4,8)
            and type(disp) is int and -(1<<31)<=disp<1<<31,'VSIB displacement/scale')
    if disp==0 and base&7!=5:mode,data=0,b''
    elif -128<=disp<128:mode,data=1,struct.pack('<b',disp)
    else:mode,data=2,struct.pack('<i',disp)
    sib=((scale.bit_length()-1)<<6)|((index&7)<<3)|(base&7)
    return wide.vex_prefix(2,1,1,1,mask,dest>>3,index>>3,base>>3)+b'\x91'+fp.modrm(mode,dest,4)+bytes([sib])+data

def read(t,mode):
    import ScalarFP as fp
    if t in WORD_TYPES:return fp.word_mem(True,0,0,0)
    if t in packed.SHAPES:return fp.packed_memory(True,0,0,0)
    if t in wide.TYPES:
        if mode==wide.SPLIT:return fp.packed_memory(True,0,0,0)+fp.packed_memory(True,10,0,16)
        return fp.wide_memory(True,0,0,0)+wide.finish()
    return fp.scalar_mem(t,'load',0,0,0)

def write(t,value,mode):
    import ScalarFP as fp
    if t in WORD_TYPES:return fp.read_home(t,2,value)+fp.word_mem(False,2,0,0)
    if t in packed.SHAPES:return fp.read_home(t,0,value)+fp.packed_memory(False,0,0,0)
    if t in wide.TYPES:
        if mode==wide.SPLIT:
            return fp.read_home(t,0,value,mode)+fp.packed_memory(False,0,0,0)+fp.packed_memory(False,10,0,16)
        return wide.vmov(True,0,wide.home_address(value))+fp.wide_memory(False,0,0,0)+wide.ZERO_UPPER
    return fp.read_home(t,0,value)+fp.scalar_mem(t,'store',0,0,0)

def gather(offsets,mode,policy):
    import ScalarFP as fp
    wide.home_address(offsets)
    if mode==wide.AVX2 and policy=='auto':
        return wide.vmov(True,13,offsets)+wide.vpd(0x76,15,15,15)+vsib(0,0,13,1,0,15)+wide.finish()
    regs=(1,2,8,9)
    code=b''.join(fp.word_mem(True,r,5,offsets+8*i) for i,r in enumerate(regs))
    for i,r in enumerate(regs):
        code+=fp.mem(b'',1,b'\x8b',11,0,0,r)+fp.bits_in('f64',(0,15,10,15)[i],11)
        if i&1:code+=packed.integer('punpcklqdq',0 if i==1 else 10,15)
    return code

def encode(expr,address,mode):
    import ScalarFP as fp
    op=expr['op']
    if op in ('pfromword','ptoword'):
        return fp.read_home('i64' if op=='pfromword' else 'ptr',0,address(expr['arg']))
    code=fp.read_home('ptr',0,address(expr['base']))
    if op=='poffset':
        return code+fp.read_home('i64',1,address(expr['index']))+fp.mem(b'',1,b'\x8d',0,0,expr['disp'],1,expr['scale'])
    if op=='pload':return code+read(expr['type'],mode)
    if op=='pstore':return code+write(expr['type'],address(expr['value']),mode)
    if op=='ploadsmall':return code+small_load(expr['width'],expr['signed'],0,0,0)
    if op=='pstoresmall':return code+fp.read_home('i64',2,address(expr['value']))+small_store(expr['width'],2,0,0)
    require(op=='pgather','unknown pointer instruction')
    return code+gather(address(expr['offsets']),mode,expr['policy'])

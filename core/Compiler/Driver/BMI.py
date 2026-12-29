"""GPR-only VEX encoding, independent of OS AVX register state."""
from StaticLink import require
import WideVector as wide
SHIFT={'ishl':1,'iashr':2,'ilshr':3}
LOW={'ilowbit':3,'iclearlowbit':1,'imasklowbit':2}

def encode(op,dst,source,count=None):
    import ScalarFP as fp
    fp.reg(dst)
    if op in SHIFT:
        fp.reg(count);ext=dst;v=count;pp=SHIFT[op];opcode=0xf7
    else:
        require(op in LOW and count is None,'BMI operation')
        ext=LOW[op];v=dst;pp=0;opcode=0xf3
    if type(source) is int:
        fp.reg(source);x,b,fields=0,source,fp.modrm(3,ext,source)
    else:
        x,b,fields=fp.fields(ext,*source)
    return wide.vex_prefix(2,pp,0,1,v,ext>>3,x>>3,b>>3)+bytes([opcode])+fields


def specialize(expr,facts,origins):
    """Replace only the outer operation; the retained input is one of
    its original operands, so the existing frame and liveness stay valid."""
    if expr['op']=='isub':
        x,y=expr['left'],expr['right']
        origin=origins.get(y[1]) if y[0]=='v' else None
        if origin is not None and origin['op'] in ('ilowbit','iand'):
            selected=specialize(origin,facts,origins)
            if selected['op']=='ilowbit' and selected['arg']==x:return dict(op='iclearlowbit',type='i64',arg=x)
        return expr
    if expr['op'] not in ('iand','ixor'):return expr
    def fact(a):return facts.get(a[1]) if a[0]=='v' else None
    for x,y in ((expr['left'],expr['right']),(expr['right'],expr['left'])):
        origin=origins.get(y[1]) if y[0]=='v' else None
        if origin is None:continue
        op=None
        if origin['op']=='ineg' and origin['arg']==x and expr['op']=='iand':op='ilowbit'
        if origin['op']=='isub':
            if origin['left']==x and fact(origin['right'])==1:op='iclearlowbit' if expr['op']=='iand' else 'imasklowbit'
            if expr['op']=='iand' and origin['right']==x and fact(origin['left'])==0:op='ilowbit'
        if op:return dict(op=op,type='i64',arg=x)
    return expr

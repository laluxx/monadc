"""Exact FMA3 213 selector, with no silent non-fused fallback."""
from StaticLink import require
import WideVector as w

SCALAR=('fma','fmsub','fnmadd','fnmsub')
PACKED=tuple('v'+op for op in SCALAR)
OPS=SCALAR+PACKED
BASE=dict(zip(SCALAR,(0xa8,0xaa,0xac,0xae)))

def fields(op,t):
    require(op in OPS,'unknown fused operation')
    scalar=op in SCALAR
    require(t in (('f32','f64') if scalar else ('v4f32','v2f64','v4f64')),'fused shape')
    return BASE[op if scalar else op[1:]]+int(scalar),int(t=='v4f64'),int(t in ('f64','v2f64','v4f64'))

def register(op,t,dst,mul,add,enabled):
    require(enabled is True,'FMA/AVX state unavailable')
    opcode,length,word=fields(op,t)
    return w.rr(2,1,opcode,dst,mul,add,wide=length,w=word)

def memory(op,t,dst,mul,base,offset,enabled,index=None,scale=1,rip=False):
    require(enabled is True,'FMA/AVX state unavailable')
    opcode,length,word=fields(op,t)
    return w.mem(2,1,opcode,dst,mul,base,offset,index,scale,rip,wide=length,w=word)

def narrow(expr,address,enabled):
    import ScalarFP as fp
    t=expr['type']
    require(t!='v4f64','narrow fused shape')
    return (b''.join(fp.read_home(t,r,address(expr[key])) for r,key in zip((0,15,14),('left','right','addend')))+
            register(expr['op'],t,0,15,14,enabled)+w.ZERO_UPPER)

def wide(expr,address,enabled,destination=None):
    require(expr['type']=='v4f64','wide fused shape')
    return (b''.join(w.vmov(True,r,w.home_address(address(expr[key]))) for r,key in zip((0,15,14),('left','right','addend')))+
            register(expr['op'],'v4f64',0,15,14,enabled)+w.finish(destination))

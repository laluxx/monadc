"""Executable reference for the raw Monad scalar SysV variadic port.

Only i64, ptr, f32 and f64 are accepted at the variadic boundary. Unnamed
f32 values are converted to double; fixed f32 values retain their width.
va_arg consumes promoted types and operates on a caller-valid C va_list.
"""
from dataclasses import dataclass
import struct
from StaticLink import require

SCALARS = ('i64', 'ptr', 'f32', 'f64')
READ_TYPES = ('i64', 'ptr', 'f64')
CALLS = ('callvar', 'icallvar')
OPS = (*CALLS, 'vastart', 'vaarg', 'vacopy')
SAVE_BYTES, CURSOR_BYTES, EXTRA = 176, 24, 208

@dataclass(frozen=True)
class VariadicSpec:
    named: tuple
    result: str

def function_signature(spec):
    return isinstance(spec, (tuple, VariadicSpec))

def declaration(obj, params, result):
    if 'variadic' not in obj:
        return (tuple(params), result)
    require(obj['variadic'] is True, 'variadic flag must be true')
    require(all(t in SCALARS for t in (*params, result)), 'unsupported variadic prototype')
    return VariadicSpec(tuple(params), result)

def fields(record, base, label):
    require(isinstance(record, dict), f'{label} record')
    expected=set(base)
    if 'variadic' in record:
        expected.add('variadic')
        require(record['variadic'] is True, 'variadic flag must be true')
    require(set(record)==expected, f'{label} shape')

def source_scope(expr, variadic, params):
    if isinstance(expr,dict) and expr.get('op')=='vastart':
        require(variadic and isinstance(expr.get('named'),list) and tuple(expr['named'])==tuple(params),
                'va_start outside matching variadic definition')

def checked(expr, params, locals_, signatures, fp):
    op=expr['op']
    if op=='vastart':
        fp.record(expr, ('op','named'), op)
        require(isinstance(expr['named'],list) and all(t in SCALARS for t in expr['named']), 'invalid named types')
        return 'ptr'
    if op=='vaarg':
        fp.record(expr, ('op','type','arg'), op)
        require(expr['type'] in READ_TYPES, 'va_arg requires promoted scalar representation')
        require(fp.lookup(expr['arg'],params,locals_)=='ptr', 'va_arg cursor must be ptr')
        return expr['type']
    if op=='vacopy':
        fp.record(expr, ('op','dest','src'), op)
        require(fp.lookup(expr['dest'],params,locals_)=='ptr' and fp.lookup(expr['src'],params,locals_)=='ptr','va_copy needs two pointers')
        return 'ptr'
    fp.record(expr, ('op','target','named','tail','args') if op=='callvar' else
              ('op','prototype','target','named','tail','args'), op)
    if op=='icallvar':
        require(fp.lookup(expr['target'],params,locals_)=='ptr','indirect variadic target must be ptr')
    name=expr['target'] if op=='callvar' else expr['prototype']
    require(fp.symbol_name(name) and isinstance(signatures.get(name),VariadicSpec),'missing variadic contract')
    spec=signatures[name]
    named,tail,args=expr['named'],expr['tail'],expr['args']
    require(isinstance(named,list) and tuple(named)==spec.named and isinstance(tail,list) and
            all(t in SCALARS for t in tail),'variadic call representation')
    types=named+tail
    require(isinstance(args,list) and len(args)==len(types)<=fp.MAX_PARAMS,'variadic arity mismatch')
    require([fp.lookup(arg,params,locals_) for arg in args]==types,'variadic operand type mismatch')
    return spec.result

def layout(named,fp):
    locations,_=fp.classify(named)
    gp=sum(kind=='gp' for kind,_ in locations)*8
    xmm=sum(kind=='fp' for kind,_ in locations)
    stack=sum(kind=='stack' for kind,_ in locations)
    return gp,48+16*xmm,stack

def call_plan(named,tail,fp):
    types=list(named)+['f64' if t=='f32' else t for t in tail]
    locations,reservation=fp.classify(types)
    return types,locations,reservation,sum(k=='fp' for k,_ in locations)

def reg_save(frame,fp):
    base=-frame-SAVE_BYTES
    code=bytearray()
    for i,reg in enumerate(fp.GPRS):
        code.extend(fp.word_mem(False,reg,5,base+8*i))
    for reg in fp.XMMS:
        code.extend(fp.packed_memory(False,reg,5,base+48+16*reg))
    return bytes(code)

def start(frame,named,fp):
    return start_offsets(frame,layout(named,fp),fp)

def start_offsets(frame,offsets,fp):
    gp,fp_offset,stack=offsets
    require(0<=gp<=48 and 48<=fp_offset<=176 and 0<=stack<=2032,"variadic layout range")
    cursor=-frame-EXTRA
    out=bytearray(fp.mem(b'',1,b'\x8d',0,5,cursor))
    out.extend(b'\xc7\x00'+struct.pack('<I',gp)+b'\xc7\x40\x04'+struct.pack('<I',fp_offset))
    out.extend(fp.mem(b'',1,b'\x8d',2,5,16+8*stack)+b'\x48\x89\x50\x08')
    out.extend(fp.mem(b'',1,b'\x8d',2,5,-frame-SAVE_BYTES)+b'\x48\x89\x50\x10')
    return bytes(out)

def read_arg(rep,home,fp):
    floating=rep=='f64'
    offset=4 if floating else 0
    limit=176 if floating else 48
    step=16 if floating else 8
    # ECX starts zero extended. RAX stays the descriptor until the
    # transition finishes. Both paths use RDX for the selected address.
    code=bytearray(fp.read_home('ptr',0,home))
    code.extend(fp.mem(b'',0,b'\x8b',1,0,offset))
    code.extend(b'\x81\xf9'+struct.pack('<I',limit))
    bank=(fp.word_mem(True,2,0,16)+b'\x48\x01\xca'+bytes([0x83,0xc1,step])+
          fp.mem(b'',0,b'\x89',1,0,offset))
    overflow=(fp.word_mem(True,2,0,8)+fp.mem(b'',1,b'\x8d',1,2,8)+fp.word_mem(False,1,0,8))
    code.extend(bytes([0x73,len(bank)+2])+bank+bytes([0xeb,len(overflow)])+overflow)
    code.extend(fp.read_stack(rep,0,2,0))
    return bytes(code)

def emit(expr,address,code,refs,calls,signatures,frame,fp):
    op=expr['op']
    if op=='vastart':
        require(frame is not None, 'missing variadic activation')
        code.extend(start(frame,expr['named'],fp))
        return
    if op=='vaarg':
        code.extend(read_arg(expr['type'],address(expr['arg']),fp))
        return
    if op=='vacopy':
        code.extend(fp.read_home('ptr',0,address(expr['dest'])))
        code.extend(fp.read_home('ptr',10,address(expr['src'])))
        for reg,off in ((1,0),(2,8),(11,16)):
            code.extend(fp.word_mem(True,reg,10,off))
        for reg,off in ((1,0),(2,8),(11,16)):
            code.extend(fp.word_mem(False,reg,0,off))
        return
    name=expr['target'] if op=='callvar' else expr['prototype']
    named,tail,args=expr['named'],expr['tail'],expr['args']
    types,locations,reservation,xmms=call_plan(named,tail,fp)
    code.extend(fp.stack_adjust(reservation,True))
    for src,dst,arg,(kind,loc) in zip(named+tail,types,args,locations):
        home=address(arg)
        require(type(home) is int,'variadic argument must use a canonical home')
        if src==dst:
            code.extend(fp.send_arguments([src],[arg],[(kind,loc)],address))
        elif kind=='fp':
            code.extend(fp.scalar_mem('f32','widen',loc,5,home))
        else:
            require(kind=='stack','invalid promoted location')
            code.extend(fp.scalar_mem('f32','widen',15,5,home)+fp.write_stack('f64',15,4,8*loc))
    if op=='icallvar':
        code.extend(fp.read_home('ptr',11,address(expr['target'])))
    code.extend(bytes([0xb0,xmms]))
    if op=='callvar':
        refs.append((len(code)+1,name))
        code.extend(b'\xe8\0\0\0\0')
        calls[name]=len(signatures[name].named)
    else:
        code.extend(b'\x41\xff\xd3')
    code.extend(fp.stack_adjust(reservation,False))

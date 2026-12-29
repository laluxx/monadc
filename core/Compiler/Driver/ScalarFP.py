"""Portable scalar-SSA reference compiler for the Cycle 45 ELF protocol.

This is executable host-side reference code, not a Monad evaluator. It takes
explicit machine-represented values, not mathematical/kernel floating terms.
No assembler is used to compile a module. The x86-64 CPU supplies SSE2
arithmetic in the caller's MXCSR environment.
"""
from __future__ import annotations

from dataclasses import dataclass
import struct
import sys

from StaticLink import (LinkError, require, symbol_name, align, link_objects,
                        read_contracts, parse_object, reference_parts, MAX_OBJECTS, MAX_TEXT)

import PackedSSE2 as packed
import WideVector as wide
import VectorAlloc as va
import VectorFold as fold
import MagicDivide as magic
import QwordVector as qword
import FloatConvert as convert
import BMI as bmi
import FusedFP as fused
import PointerMemory as ptr
import GlobalData as glob
import VariadicABI as variadic

import WordRegisters as wr

TYPES = ('i64', 'ptr', 'f32', 'f64', *packed.SHAPES, *wide.TYPES)
WIDTHS = {'f32': 4, 'f64': 8, 'i64': 8, 'ptr': 8, **dict.fromkeys(packed.SHAPES,16), **dict.fromkeys(wide.TYPES,32)}
ARITH = {'add': 0x58, 'sub': 0x5c, 'mul': 0x59, 'div': 0x5e}
PREDICATES = ('eq', 'ne', 'lt', 'le', 'gt', 'ge', 'ordered', 'unordered')
GPRS = (7, 6, 2, 1, 8, 9)
XMMS = tuple(range(8))
MAX_PARAMS, MAX_LOCALS = 256, 4096


def reg(r):
    require(type(r) is int and 0 <= r < 16, 'register out of range')
    return r


def rex(w, r=0, x=0, b=0):
    code = 0x40 | (w << 3) | ((reg(r) >> 3) << 2) | ((reg(x) >> 3) << 1) | (reg(b) >> 3)
    return bytes([code]) if code != 0x40 else b''


def modrm(mode, r, rm):
    return bytes([(mode << 6) | ((reg(r) & 7) << 3) | (reg(rm) & 7)])


def fields(r, base, disp, index=None, scale=1, rip=False):
    """Return REX X/B contributors and ModRM/SIB/displacement bytes."""
    reg(r)
    require(type(disp) is int and -(1 << 31) <= disp < 1 << 31, 'disp32 overflow')
    require(scale in (1, 2, 4, 8), 'invalid SIB scale')
    if rip:
        require(base is None and index is None and scale == 1, 'invalid RIP address')
        return 0, 0, modrm(0, r, 5) + struct.pack('<i', disp)
    if index is not None:
        reg(index)
        require(index != 4, 'RSP cannot index')
    if base is None:
        require(index is not None, 'address has no base or index')
        return index, 0, modrm(0, r, 4) + bytes([(scale.bit_length()-1)*64 + (index & 7)*8 + 5]) + struct.pack('<i', disp)
    reg(base)
    if disp == 0 and base & 7 != 5:
        mode, displacement = 0, b''
    elif -128 <= disp < 128:
        mode, displacement = 1, struct.pack('<b', disp)
    else:
        mode, displacement = 2, struct.pack('<i', disp)
    if index is None and base & 7 != 4:
        return 0, base, modrm(mode, r, base) + displacement
    sib = ((scale.bit_length()-1) << 6) | ((4 if index is None else index & 7) << 3) | (base & 7)
    return index or 0, base, modrm(mode, r, 4) + bytes([sib]) + displacement


def prefix(width, comparison=False):
    require(width in ('f32', 'f64'), 'scalar precision required')
    if comparison:
        return b'\x66' if width == 'f64' else b''
    return b'\xf3' if width == 'f32' else b'\xf2'


def rr(p, w, opcode, r, rm):
    return p + rex(w, r, b=rm) + bytes([0x0f, opcode]) + modrm(3, r, rm)


def mem(p, w, opcodes, r, base, disp, index=None, scale=1, rip=False):
    x, b, address = fields(r, base, disp, index, scale, rip)
    result = p + rex(w, r, x, b) + opcodes + address
    require(len(result) <= 15, 'instruction exceeds 15 bytes')
    return result


def scalar_mem(width, op, regnum, base, disp, index=None, scale=1, rip=False):
    opcode = {'load': 0x10, 'store': 0x11, 'sqrt': 0x51, 'compare': 0x2e,
              'widen': 0x5a, 'narrow': 0x5a, **ARITH}[op]
    return mem(prefix(width, op == 'compare'), 0, bytes([15, opcode]), regnum,
               base, disp, index, scale, rip)


def scalar_rr(width, op, dst, src):
    opcode = {'load': 0x10, 'sqrt': 0x51, 'compare': 0x2e,
              'widen': 0x5a, 'narrow': 0x5a, **ARITH}[op]
    return rr(prefix(width, op == 'compare'), 0, opcode, dst, src)


def bits_in(width, xmm, gpr):
    require(width in ('f32', 'f64'), 'scalar precision required')
    return rr(b'\x66', int(width == 'f64'), 0x6e, xmm, gpr)


def bits_out(width, gpr, xmm):
    require(width in ('f32', 'f64'), 'scalar precision required')
    return rr(b'\x66', int(width == 'f64'), 0x7e, xmm, gpr)


def from_signed(width, xmm, gpr):
    return rr(prefix(width), 1, 0x2a, xmm, gpr)


def to_signed(width, gpr, xmm):
    return rr(prefix(width), 1, 0x2c, gpr, xmm)


def predicate_bytes(pred):
    se = lambda code, dest=0xc0: bytes([15, code, dest])
    flags = {
        'eq': se(0x94) + se(0x9b, 0xc2) + b'\x20\xd0',
        'ne': se(0x95) + se(0x9a, 0xc2) + b'\x08\xd0',
        'lt': se(0x92) + se(0x9b, 0xc2) + b'\x20\xd0',
        'le': se(0x96) + se(0x9b, 0xc2) + b'\x20\xd0',
        'gt': se(0x97), 'ge': se(0x93), 'ordered': se(0x9b), 'unordered': se(0x9a),
    }
    return flags[pred] + b'\x0f\xb6\xc0'


def word_mem(load, r, base, disp):
    return mem(b'', 1, b'\x8b' if load else b'\x89', r, base, disp)


def word_bits(value):
    require(type(value) is int and 0 <= value < 1 << 64, 'word payload out of range')
    if value < 1 << 32:
        return b'\xb8' + struct.pack('<I', value)
    return b'\x48\xb8' + struct.pack('<Q', value)


def stack_adjust(size, reserve):
    require(type(size) is int and 0 <= size <= 1048576 and size % 16 == 0,
            'invalid aligned stack size')
    if not size:
        return b''
    operand = 0xec if reserve else 0xc4
    if size < 128:
        return bytes([0x48, 0x83, operand, size])
    return bytes([0x48, 0x81, operand]) + struct.pack('<I', size)


def classify(types, wide_abi=False):
    """Named SysV arguments; XMM and YMM alias the same eight indices."""
    wide_stack = False
    gp = fp = stack = 0
    locations = []
    for t in types:
        require(t in TYPES, 'invalid scalar representation')
        require(wide_abi or t not in wide.TYPES,'wide SysV function ABI requires AVX')
        if t in ptr.WORD_TYPES and gp < len(GPRS):
            locations.append(('gp', GPRS[gp]))
            gp += 1
        elif t not in ptr.WORD_TYPES and fp < len(XMMS):
            locations.append(('ymm' if t in wide.TYPES else 'fp', XMMS[fp]))
            fp += 1
        else:
            slots = 4 if t in wide.TYPES else 2 if t in packed.SHAPES else 1
            stack = align(stack, slots)
            locations.append(('stack', stack))
            stack += slots
            wide_stack |= slots == 4
    return locations, align(stack * 8, 32 if wide_stack else 16)


@dataclass(frozen=True)
class CheckedFunction:
    name: str
    params: tuple[str, ...]
    result: str
    body: tuple[dict, ...]
    locals: tuple[str, ...]
    returned: tuple[str, int]
    variadic: bool = False


def record(obj, fields, label):
    require(isinstance(obj, dict) and obj.keys() == set(fields), f'{label}: unexpected fields')


def lookup(arg, params, locals_):
    require(isinstance(arg, (list, tuple)) and len(arg) == 2 and
            arg[0] in ('p', 'v') and type(arg[1]) is int and arg[1] >= 0,
            'malformed SSA operand')
    types = params if arg[0] == 'p' else locals_
    require(arg[1] < len(types), 'missing/forward SSA operand')
    return types[arg[1]]


def check_packed(expr,params,locals_):
    op, t = expr['op'], expr.get('type')
    require(t in packed.SHAPES, 'packed representation')
    def typed(key, expected=t):
        require(lookup(expr[key],params,locals_)==expected, 'packed operand type')
    def imm(key,limit):
        require(type(expr[key]) is int and 0<=expr[key]<=limit, 'packed immediate range')
    if op in packed.BINARY or op in ('vicmp','vfcmp'):
        compare = op in ('vicmp','vfcmp')
        record(expr, ('op','type','left','right','pred') if compare else ('op','type','left','right'),op)
        typed('left');typed('right')
        if op=='vdiv':
            require(t in packed.FLOATS,'integer packed division unavailable')
        if op=='vicmp':
            require(t not in packed.FLOATS and expr['pred'] in packed.INT_PRED,'packed integer predicate')
        if op=='vfcmp':
            require(t in packed.FLOATS and expr['pred'] in PREDICATES,'packed floating predicate')
    elif op=='vselect':
        record(expr,('op','type','mask','yes','no'),op)
        for key in ('mask','yes','no'): typed(key)
    elif op=='vsplat64':
        record(expr,('op','type','arg'),op);typed('arg','i64')
    elif op=='vreinterpret':
        record(expr,('op','type','from','arg'),op)
        require(expr['from'] in packed.SHAPES,'packed reinterpret source');typed('arg',expr['from'])
    elif op in ('vextract64','vinsert64'):
        record(expr,('op','type','arg','lane','word') if op=='vinsert64' else ('op','type','arg','lane'),op)
        typed('arg');imm('lane',1)
        if op=='vextract64': return 'i64'
        typed('word','i64')
    elif op=='vshift':
        record(expr,('op','type','arg','kind','count'),op)
        typed('arg');imm('count',255)
        require(t not in packed.FLOATS and packed.SHAPES[t]!=8 and expr['kind'] in packed.SHIFT,'packed shift unavailable')
    elif op=='vshuffle32':
        record(expr,('op','type','arg','control'),op);typed('arg');imm('control',255)
    elif op=='vroot':
        record(expr,('op','type','arg'),op);typed('arg');require(t in packed.FLOATS,'packed root unavailable')
    elif op in fold.OPS:
        record(expr,('op','type','arg'),op);typed('arg');require(t=='v2i64','qword fold representation')
    elif op=='vreduceadd':
        record(expr,('op','type','arg'),op);typed('arg')
        require(t=='v2i64' or t in packed.FLOATS,'packed reduction unavailable')
        return packed.FLOATS.get(t,'i64')
    else:
        raise LinkError('unknown packed operation')
    return t


WORD_BINARY = {
    'iadd':b'\x48\x01\xc8','isub':b'\x48\x29\xc8','imul':b'\x48\x0f\xaf\xc1',
    'iand':b'\x48\x21\xc8','ior':b'\x48\x09\xc8','ixor':b'\x48\x31\xc8',
    'isdiv':b'\x48\x99\x48\xf7\xf9','isrem':b'\x48\x99\x48\xf7\xf9\x48\x89\xd0',
    'iudiv':b'\x31\xd2\x48\xf7\xf1','iurem':b'\x31\xd2\x48\xf7\xf1\x48\x89\xd0',
    'ishl':b'\x48\xd3\xe0','ilshr':b'\x48\xd3\xe8','iashr':b'\x48\xd3\xf8',
    'irotl':b'\x48\xd3\xc0','irotr':b'\x48\xd3\xc8','iror32':b'\xd3\xc8',
}
POP_COUNT = (b'\x48\x89\xc2\x48\xd1\xea\x48\xb9'+bytes([0x55])*8+
             b'\x48\x21\xca\x48\x29\xd0\x48\xb9'+bytes([0x33])*8+
             b'\x48\x89\xc2\x48\x21\xc8\x48\xc1\xea\x02\x48\x21\xca\x48\x01\xd0'
             b'\x48\x89\xc2\x48\xc1\xea\x04\x48\x01\xd0\x48\xb9'+bytes([15])*8+
             b'\x48\x21\xc8\x48\xb9'+bytes([1])*8+b'\x48\x0f\xaf\xc1\x48\xc1\xe8\x38')
WORD_UNARY = {'ipopcount':POP_COUNT,'ipopcount32':b'\x89\xc0'+POP_COUNT,'ineg':b'\x48\xf7\xd8','inot':b'\x48\xf7\xd0',
               'ibswap64':b'\x48\x0f\xc8','ibswap32':b'\x0f\xc8',
              'ilowbit':bytes.fromhex('48 89 c1 48 f7 d8 48 21 c8'),
              'iclearlowbit':bytes.fromhex('48 8d 48 ff 48 21 c8'),
              'imasklowbit':bytes.fromhex('48 8d 48 ff 48 31 c8')}
WORD_PRED = {'eq':4,'ne':5,'slt':12,'sle':14,'sgt':15,'sge':13,
             'ult':2,'ule':6,'ugt':7,'uge':3}


def check_word(expr,params,locals_):
    op=expr['op']
    require(expr.get('type')=='i64','word type must be i64')
    if op in WORD_UNARY:
        record(expr,('op','type','arg'),op)
        require(lookup(expr['arg'],params,locals_)=='i64','word unary operand')
    elif op in WORD_BINARY or op=='icmp':
        record(expr,('op','type','left','right','pred') if op=='icmp' else ('op','type','left','right'),op)
        require(lookup(expr['left'],params,locals_)==lookup(expr['right'],params,locals_)=='i64','word binary operands')
        if op=='icmp':
            require(expr['pred'] in WORD_PRED,'word predicate')
    else:
        raise LinkError('unknown word operation')
    return 'i64'


def compile_word(expr,address,popcnt=False,bmi1=False,bmi2=False):
    op=expr['op']
    if op in WORD_UNARY:
        if bmi1 and op in bmi.LOW:
            return read_home('i64',0,address(expr['arg']))+bmi.encode(op,0,0)
        if popcnt and op in ('ipopcount','ipopcount32'):
            source=address(expr['arg'])
            if isinstance(source,wr.RegisterHome):
                return b'\xf3'+rex(int(op=='ipopcount'),0,b=source.register)+b'\x0f\xb8'+modrm(3,0,source.register)
            if isinstance(source,wr.CachedHome):
                return read_home('i64',0,source)+b'\xf3'+rex(int(op=='ipopcount'))+b'\x0f\xb8\xc0'
            return mem(b'\xf3',int(op=='ipopcount'),b'\x0f\xb8',0,5,source)
        return read_home('i64',0,address(expr['arg']))+WORD_UNARY[op]
    code=read_home('i64',0,address(expr['left']))+read_home('i64',1,address(expr['right']))
    if op=='icmp':
        return code+bytes([0x48,0x39,0xc8,0x0f,0x90|WORD_PRED[expr['pred']],0xc0,0x0f,0xb6,0xc0])
    return code+(bmi.encode(op,0,0,1) if bmi2 and op in bmi.SHIFT else WORD_BINARY[op])


def check_expr(expr, params, locals_, signatures, fma_enabled=False):
    require(isinstance(expr, dict) and isinstance(expr.get('op'), str), 'invalid expression')
    op = expr['op']
    if op in variadic.OPS:
        return variadic.checked(expr,params,locals_,signatures,sys.modules[__name__])
    if op in ptr.OPS:
        return ptr.check(expr,params,locals_)
    if op in glob.OPS:
        return glob.check_expr(expr,params,locals_,signatures)
    if op in qword.OPS:return qword.check(expr,params,locals_)
    if op in convert.OPS:return convert.check(expr,params,locals_)
    if op=='idivconst':
        record(expr,('op','type','kind','arg','divisor'),op)
        require(expr['type']=='i64' and expr['kind'] in magic.OPS and type(expr['divisor']) is int and 0<=expr['divisor']<=magic.MAX,'constant division shape')
        require(lookup(expr['arg'],params,locals_)=='i64','constant dividend type')
        return 'i64'
    if op in fused.OPS:
        require(fma_enabled is True,'FMA/AVX state unavailable')
        record(expr,('op','type','left','right','addend'),op)
        t=expr['type'];fused.fields(op,t)
        require(all(lookup(expr[key],params,locals_)==t for key in ('left','right','addend')),'fused operand type')
        return t
    if op in WORD_BINARY or op in WORD_UNARY or op=='icmp':
        return check_word(expr,params,locals_)
    if op.startswith('v'):
        if expr.get('type') in wide.TYPES: return wide.check_expr(expr,params,locals_)
        return check_packed(expr,params,locals_)
    if op == 'bits':
        record(expr, ('op', 'type', 'bits'), 'literal')
        t, value = expr['type'], expr['bits']
        require(t in TYPES and type(value) is int and 0 <= value < 1 << (8*WIDTHS[t]), 'literal width')
        require(t!='ptr' or value==0,'non-null pointer literal requires explicit pfromword')
        return t
    if op == 'copy':
        record(expr, ('op', 'arg'), op)
        return lookup(expr['arg'], params, locals_)
    if op in ('fnaddr','gotfnaddr'):
        record(expr,('op','target'),op)
        require(symbol_name(expr['target']) and variadic.function_signature(signatures.get(expr['target'])),'missing code symbol')
        return 'ptr'
    if op in ('call','icall'):
        record(expr, ('op','target','args') if op=='call' else ('op','prototype','target','args'), op)
        if op=='icall':
            require(lookup(expr['target'],params,locals_)=='ptr','indirect target must be ptr')
        name = expr['target'] if op=='call' else expr['prototype']
        require(symbol_name(name) and isinstance(signatures.get(name),tuple), 'missing callee')
        expected, result = signatures[name]
        args = expr['args']
        require(isinstance(args, list) and len(args) == len(expected), 'call arity mismatch')
        require(tuple(lookup(arg, params, locals_) for arg in args) == expected, 'call type mismatch')
        return result
    if op in ('widen', 'narrow'):
        record(expr, ('op', 'arg'), op)
        src, dst = ('f32', 'f64') if op == 'widen' else ('f64', 'f32')
        require(lookup(expr['arg'], params, locals_) == src, 'precision conversion type')
        return dst
    if op in ARITH or op == 'cmp':
        keys = ('op', 'type', 'left', 'right', 'pred') if op == 'cmp' else ('op', 'type', 'left', 'right')
        record(expr, keys, op)
        width = expr['type']
        require(width in ('f32', 'f64'), 'invalid floating precision')
        require(lookup(expr['left'], params, locals_) == lookup(expr['right'], params, locals_) == width,
                'binary operand type mismatch')
        if op == 'cmp':
            require(expr['pred'] in PREDICATES, 'unknown predicate')
            return 'i64'
        return width
    require(op in ('sqrt', 'sitofp', 'fptosi', 'bitin', 'bitout'), 'unknown scalar operation')
    record(expr, ('op', 'type', 'arg'), op)
    width = expr['type']
    require(width in ('f32', 'f64'), 'invalid floating precision')
    src = 'i64' if op in ('sitofp', 'bitin') else width
    dst = 'i64' if op in ('fptosi', 'bitout') else width
    require(lookup(expr['arg'], params, locals_) == src, 'unary operand type mismatch')
    return dst


def module_declarations(document,wide_abi,packed_enabled):
    """Strict fixed or scalar variadic external function declarations, object-only.
    A contract can be used solely to type an indirect call. Only actual
    symbol references become ELF imports; the declaration isn't a provider.
    """
    require(isinstance(document,dict) and 'functions' in document and set(document)<={'functions','externals','globals'},'module shape')
    externals=document.get('externals',[])
    require(isinstance(externals,list) and len(externals)<=MAX_OBJECTS,'external declaration limit')
    signatures={}
    for decl in externals:
        if isinstance(decl,dict) and (set(decl)-{'tls'}) in ({'name','type','writable'},{'name','size','alignment','writable'}):
            name=decl['name']
            require(symbol_name(name) and name not in signatures,'duplicate/invalid external data declaration')
            signatures[name]=glob.spec(decl,packed_enabled)
            continue
        variadic.fields(decl,('name','params','result'),'external declaration')
        name,params,result=decl['name'],decl['params'],decl['result']
        require(symbol_name(name) and name not in signatures,'duplicate/invalid external declaration')
        require(isinstance(params,list) and len(params)<=MAX_PARAMS and
                all(isinstance(t,str) and t in TYPES for t in params),'external parameter representation')
        require(isinstance(result,str) and result in TYPES,'external result representation')
        require(wide_abi or not any(t in wide.TYPES for t in (*params,result)),'external wide ABI requires AVX')
        require(packed_enabled or not any(t in (*packed.SHAPES,*wide.TYPES) for t in (*params,result)),
                'external packed feature disabled')
        signatures[name]=variadic.declaration(decl,params,result)
    return glob.add_globals(document,signatures,packed_enabled)


def check_module(document, enabled=True, packed_enabled=False, wide_abi=False, fma_enabled=False):
    require(enabled is True, 'SSE2 scalar feature disabled')
    signatures=module_declarations(document,wide_abi,packed_enabled)
    functions = document['functions']
    require(isinstance(functions, list) and 0 < len(functions) <= MAX_OBJECTS, 'function count')
    require(len(functions)+len(signatures)<=MAX_OBJECTS,'combined function limit')
    for f in functions:
        variadic.fields(f, ('name', 'params', 'result', 'body', 'return'), 'function')
        name, params, result, body = f['name'], f['params'], f['result'], f['body']
        require(symbol_name(name) and name not in signatures, 'invalid or duplicate function')
        require(isinstance(params, list) and len(params) <= MAX_PARAMS and all(t in TYPES for t in params),
                'parameter representation or limit')
        require(result in TYPES, 'invalid result type')
        require(wide_abi or not any(t in wide.TYPES for t in (*params,result)), 'wide SysV function ABI requires AVX')
        require(isinstance(body, list) and len(body) <= MAX_LOCALS, 'expression limit')
        signatures[name] = variadic.declaration(f,params,result)
    glob.validate_initializers(document,signatures)
    checked = []
    for f in functions:
        name, params, result, body = f['name'], tuple(f['params']), f['result'], f['body']
        types = []
        for i, expr in enumerate(body):
            try:
                variadic.source_scope(expr,f.get("variadic",False),params)
                types.append(check_expr(expr, params, types, signatures,fma_enabled))
            except (TypeError, KeyError, LinkError) as err:
                raise LinkError(f'{name} local {i}: {err}') from err
        require(lookup(f['return'], params, types) == result, f'{name}: return type mismatch')
        require(packed_enabled is True or not any(t in (*packed.SHAPES,*wide.TYPES) for t in (*params,*types)), 'packed SSE2 feature disabled')
        checked.append(CheckedFunction(name, params, result, tuple(body), tuple(types), tuple(f['return']),f.get("variadic",False)))
    return checked, signatures


def home(params, arg, stride=8):
    return -stride * (1 + arg[1] + (params if arg[0] == 'v' else 0))


def packed_memory(load,register,base,offset,index=None,scale=1,rip=False):
    return mem(b'\xf3',0,bytes([15,0x6f if load else 0x7f]),register,base,offset,index,scale,rip)


def compile_packed(expr,address):
    op,t=expr['op'],expr['type']
    i,m,h,b=packed.integer,packed.move,packed.shuffle,packed.byte_shift
    def load(key,reg=0,kind=t):
        return read_home(kind,reg,address(expr[key]))
    if op in packed.BINARY or op in ('vicmp','vfcmp'):
        reverse=op in ('vicmp','vfcmp') and packed.reversed_pred(expr['pred'])
        code=load('right' if reverse else 'left')+load('left' if reverse else 'right',15)
        if op=='vicmp': return code+packed.expand_int_compare(t,expr['pred'])
        if op=='vfcmp': return code+packed.float_compare(t,expr['pred'],0,15)
        return code+packed.expand_binary(t,op)
    if op=='vselect':
        return load('mask')+load('yes',15)+load('no',14)+packed.select()
    if op=='vsplat64':
        return load('arg',0,'i64')+bits_in('f64',0,0)+i('punpcklqdq',0,0)
    if op=='vreinterpret':
        return load('arg',0,expr['from'])
    code=load('arg')
    if op in fold.OPS:return code+fold.split(op)
    if op=='vshift':
        return code+packed.expand_shift(t,expr['kind'],expr['count'])
    if op=='vshuffle32':
        return code+h(0,0,expr['control'])
    if op=='vroot':
        return code+packed.floating(t,'sqrt',0,0)
    if op=='vextract64':
        return code+(b(0,8) if expr['lane'] else b'')+bits_out('f64',0,0)
    if op=='vinsert64':
        code+=load('word',0,'i64')+bits_in('f64',15,0)
        return code+(i('punpcklqdq',0,15) if expr['lane'] else b(0,8)+i('punpcklqdq',15,0)+m(0,15))
    if op=='vreduceadd':
        code+=m(15,0)
        if t=='v2i64': return code+b(15,8)+i('paddq',0,15)+bits_out('f64',0,0)
        if t=='v2f64': return code+b(15,8)+scalar_rr('f64','add',0,15)
        return code+b''.join(h(14,15,k)+scalar_rr('f32','add',0,14) for k in (85,170,255))
    raise LinkError('unknown packed operation')


def read_home(t, register, offset, mode=wide.SPLIT):
    if isinstance(offset, wr.RegisterHome):
        require(t in ptr.WORD_TYPES,'nonword register home');return wr.move(register,offset.register)
    if isinstance(offset, wr.CachedHome):
        require(t in ptr.WORD_TYPES,'nonword cache home');return offset.cache.read(offset.offset,register)
    if isinstance(offset, va.Resident):
        regs=offset.registers
        if t in wide.TYPES:
            require(register==0,'wide resident pair')
            return packed.move(0,regs[0])+packed.move(10,regs[1])
        return packed.move(register,regs[0])
    if t in wide.TYPES:
        require(register==0,'wide home register pair')
        return wide.read(offset,mode)
    if t in packed.SHAPES:
        return packed_memory(True,register,5,offset)
    if t in ptr.WORD_TYPES:
        return word_mem(True, register, 5, offset)
    return scalar_mem(t, 'load', register, 5, offset)


def write_home(t, register, offset, mode=wide.SPLIT):
    if isinstance(offset, wr.RegisterHome):
        require(t in ptr.WORD_TYPES,'nonword register home');return wr.move(offset.register,register)
    if isinstance(offset, wr.CachedHome):
        require(t in ptr.WORD_TYPES,'nonword cache home');return offset.cache.write(offset.offset,register)
    if isinstance(offset, va.Resident):
        regs=offset.registers
        if t in wide.TYPES:
            require(register==0,'wide resident pair')
            return packed.move(regs[0],0)+packed.move(regs[1],10)
        return packed.move(regs[0],register)
    if t in wide.TYPES:
        require(register==0,'wide home register pair')
        return wide.write(offset,mode)
    if t in packed.SHAPES:
        return packed_memory(False,register,5,offset)
    if t in ptr.WORD_TYPES:
        return word_mem(False, register, 5, offset)
    return scalar_mem(t, 'store', register, 5, offset)


def read_stack(t, register, base, offset):
    if t in packed.SHAPES:
        return packed_memory(True,register,base,offset)
    if t in ptr.WORD_TYPES:
        return word_mem(True, register, base, offset)
    return scalar_mem(t, 'load', register, base, offset)


def write_stack(t, register, base, offset):
    if t in packed.SHAPES:
        return packed_memory(False,register,base,offset)
    if t in ptr.WORD_TYPES:
        return word_mem(False, register, base, offset)
    return scalar_mem(t, 'store', register, base, offset)


def wide_memory(load, reg, base, offset):
    return wide.mem(1,2,0x6f if load else 0x7f,reg,None,base,offset)


def wide_stack_needed(types, locations):
    return any(t in wide.TYPES and kind=='stack'
               for t,(kind,_) in zip(types,locations))


def reserve_call(size, aligned32):
    if not aligned32:
        return stack_adjust(size,True)
    # Save the exact pre-reservation RSP above all argument bytes.
    # R11 is caller-saved, outside both argument banks; the saved
    # pointer survives arbitrary clobbering and nested calls.
    require(size % 32 == 0 and size >= 32,'invalid wide outgoing extent')
    return (bytes.fromhex('49 89 e3') + stack_adjust(size+16,True) +
            bytes.fromhex('48 83 e4 e0') + word_mem(False,11,4,size))


def release_call(size, aligned32):
    return word_mem(True,4,4,size) if aligned32 else stack_adjust(size,False)


def snapshot_parameters(types, dest, mode):
    locations,_ = classify(types,mode!=wide.SPLIT)
    code=bytearray()
    has_wide=False
    for i,(t,(kind,r)) in enumerate(zip(types,locations)):
        target=dest(i)
        if t in wide.TYPES:
            has_wide=True
            if kind=='stack':
                code.extend(wide_memory(True,15,5,16+8*r))
                r=15
            code.extend(wide_memory(False,r,5,target))
        else:
            if kind=='stack':
                scratch=0 if t in ptr.WORD_TYPES else 15
                code.extend(read_stack(t,scratch,5,16+8*r))
                r=scratch
            code.extend(write_home(t,r,target))
    # Never clear incoming upper halves until *all* YMM args are saved.
    if has_wide:
        code.extend(wide.ZERO_UPPER)
    return bytes(code)


def send_arguments(types, args, locations, address):
    code=bytearray()
    for arg,t,(kind,r) in zip(args,types,locations):
        source=address(arg)
        if t in wide.TYPES:
            if kind=='stack':
                code.extend(wide_memory(True,15,5,source)+wide_memory(False,15,4,8*r))
            else:
                code.extend(wide_memory(True,r,5,source))
        elif kind=='stack':
            scratch=0 if t in ptr.WORD_TYPES else 15
            code.extend(read_home(t,scratch,source)+write_stack(t,scratch,4,8*r))
        else:
            code.extend(read_home(t,r,source))
    return bytes(code)


def scalar_operand(t,op,dst,source):
    if isinstance(source,va.Resident):
        return scalar_rr(t,op,dst,source.registers[0])
    return scalar_mem(t,op,dst,5,source)


def return_home(t, offset, mode):
    if t in wide.TYPES:
        require(mode!=wide.SPLIT,'wide return requires AVX')
        # YMM0 is the architectural result, so no vzeroupper here.
        if isinstance(offset,va.Resident):
            return read_home(t,0,offset,mode)+wide.insert(0,0,10,1)
        return wide_memory(True,0,5,offset)
    return read_home(t,0,offset)


def emit_expression(expr,t,address,code,refs,calls,signatures,mode=wide.SPLIT,wide_result_home=None,popcnt=False,fma_enabled=False,va_frame=None,bmi1=False,bmi2=False):
    """The one mixed word / scalar / packed expression selector.
    The caller owns SSA admission, frame addressing and result storage.
    References are recorded relative to the complete function byte stream.
    """
    op = expr['op']
    if op in variadic.OPS:
        variadic.emit(expr,address,code,refs,calls,signatures,va_frame,sys.modules[__name__])
    elif op in ptr.OPS:
        code.extend(ptr.encode(expr,address,mode))
    elif op in glob.OPS:
        glob.emit(expr,address,code,refs,mode)
    elif op in qword.OPS:
        code.extend(qword.encode(expr,address,mode))
    elif op in convert.OPS:
        code.extend(convert.encode(expr,address,mode))
    elif op=='idivconst':
        code.extend(read_home('i64',0,address(expr['arg']))+magic.encode(expr['kind'],expr['divisor']))
    elif op in fused.OPS:
        require(mode!=wide.SPLIT and fma_enabled is True,'FMA/AVX state unavailable')
        code.extend(fused.wide(expr,address,fma_enabled) if t in wide.TYPES else fused.narrow(expr,address,fma_enabled))
    elif op in WORD_BINARY or op in WORD_UNARY or op=='icmp':
        code.extend(compile_word(expr,address,popcnt,bmi1,bmi2))
    elif op.startswith('v'):
        code.extend(wide.compile_expr(expr,address,mode) if expr.get('type') in wide.TYPES else compile_packed(expr,address))
    elif op == 'bits':
        value=expr['bits']
        if t in wide.TYPES:
            code.extend(wide.bits(value))
        elif t in packed.SHAPES:
            code.extend(word_bits(value&((1<<64)-1))+bits_in('f64',0,0)+
                        word_bits(value>>64)+bits_in('f64',15,0)+packed.integer('punpcklqdq',0,15))
        else:
            code.extend(word_bits(value))
            if t not in ptr.WORD_TYPES:
                code.extend(bits_in(t, 0, 0))
    elif op == 'copy':
        code.extend(read_home(t, 0, address(expr['arg']), mode))
    elif op in ARITH or op == 'cmp':
        w = expr['type']
        code.extend(read_home(w, 0, address(expr['left'])))
        code.extend(scalar_operand(w, 'compare' if op == 'cmp' else op, 0, address(expr['right'])))
        if op == 'cmp':
            code.extend(predicate_bytes(expr['pred']))
    elif op in ('sqrt', 'widen', 'narrow'):
        w = 'f32' if op == 'widen' else 'f64' if op == 'narrow' else expr['type']
        code.extend(scalar_operand(w, op, 0, address(expr['arg'])))
    elif op in ('sitofp', 'fptosi', 'bitin', 'bitout'):
        w = expr['type']
        code.extend(read_home('i64' if op in ('sitofp', 'bitin') else w, 0, address(expr['arg'])))
        code.extend({'sitofp': from_signed, 'fptosi': to_signed,
                     'bitin': bits_in, 'bitout': bits_out}[op](w, 0, 0))
    elif op in ('fnaddr','gotfnaddr'):
        from StaticLink import reference_prefix
        kind=9 if op=='gotfnaddr' else 2
        refs.append((len(code)+3,expr['target'],kind))
        code.extend(reference_prefix(kind)+bytes(4))
    elif op in ('call','icall'):
        target = expr['target'] if op=='call' else expr['prototype']
        types, result = signatures[target]
        require(result not in wide.TYPES or mode!=wide.SPLIT,'wide call result requires AVX')
        locations, reserve = classify(types,mode!=wide.SPLIT)
        aligned32=wide_stack_needed(types,locations)
        code.extend(reserve_call(reserve,aligned32))
        code.extend(send_arguments(types,expr['args'],locations,address))
        if op=='call':
            refs.append((len(code)+1,target))
            code.extend(b'\xe8\0\0\0\0')
            calls[target]=len(types)
        else:
            # Load the fixed home after all ABI argument staging.
            code.extend(read_home('ptr',11,address(expr['target']))+b'\x41\xff\xd3')
        code.extend(release_call(reserve,aligned32))
        if result in wide.TYPES:
            # At a binding the physical destination is already known.
            # Store the whole return directly, eliminating split/rejoin.
            if wide_result_home is not None:
                code.extend(wide_memory(False,0,5,wide_result_home)+wide.ZERO_UPPER)
            else:
                code.extend(wide.extract(10,0,1)+wide.ZERO_UPPER)
    else:
        raise LinkError('checked expression has unknown operation')


def copy_home(t,source,target,mode=wide.SPLIT):
    if t in wide.TYPES and not isinstance(source,va.Resident) and not isinstance(target,va.Resident):
        return wide.copy_home(source,target,mode)
    return read_home(t,0,source,mode)+write_home(t,0,target,mode)


def emit_binding(expr,t,address,target,code,refs,calls,signatures,mode=wide.SPLIT,popcnt=False,fma_enabled=False,va_frame=None,bmi1=False,bmi2=False):
    if t in wide.TYPES and not isinstance(target,va.Resident) and expr['op'] not in (*ptr.OPS,*glob.OPS,*qword.OPS,*convert.OPS):
        if expr['op'] in fused.OPS:
            require(mode!=wide.SPLIT and fma_enabled is True,'FMA/AVX state unavailable')
            code.extend(fused.wide(expr,address,fma_enabled,target))
            return
        if expr['op'] in ('call','icall'):
            emit_expression(expr,t,address,code,refs,calls,signatures,mode,wide_result_home=target)
            return
        # Direct whole-YMM publication needs a physical source address.
        # A resident copy/reinterpret must reconstruct from its XMM pair.
        pair_source = expr['op'] in ('copy','vreinterpret') and isinstance(address(expr['arg']),va.Resident)
        published=None if pair_source else wide.publish(expr,address,mode,target)
        if published is not None:
            code.extend(published)
            return
    emit_expression(expr,t,address,code,refs,calls,signatures,mode,popcnt=popcnt,fma_enabled=fma_enabled,va_frame=va_frame,bmi1=bmi1,bmi2=bmi2)
    code.extend(write_home(t,0,target,mode))


def home_stride(types):
    return 32 if any(t in wide.TYPES for t in types) else 16 if any(t in packed.SHAPES for t in types) else 8


def compile_function(f, signatures, mode=wide.SPLIT, allocate_vectors=True,popcnt=False,fma_enabled=False,bmi1=False,bmi2=False):
    """Only call with a checked function from check_module."""
    count = len(f.params)
    stride=home_stride((*f.params,*f.locals))
    plan=va.allocate(tuple(zip(f.body,f.locals)),f.locals,f.returned) if allocate_vectors else {}
    def address(arg):
        offset=home(count,arg,stride)
        return va.Resident(plan[arg[1]],offset) if arg[0]=='v' and arg[1] in plan else offset
    frame=align(stride*(count+len(f.body)), 16)
    code = bytearray(b'\x55\x48\x89\xe5' + stack_adjust(frame+(variadic.EXTRA if f.variadic else 0), True))
    refs, calls = [], {}
    if f.variadic: code.extend(variadic.reg_save(frame,sys.modules[__name__]))
    code.extend(snapshot_parameters(f.params,lambda i:-stride*(i+1),mode))
    facts={};origins={}
    for i, (expr, t) in enumerate(zip(f.body, f.locals)):
        emit_binding(bmi.specialize(magic.specialize(expr,facts),facts,origins),t,address,address(('v',i)),code,refs,calls,signatures,mode,popcnt,fma_enabled,frame if f.variadic else None,bmi1,bmi2)
        magic.observe(expr,t,facts,i);origins[i]=expr
        require(len(code) <= MAX_TEXT, 'function text limit exceeded')
    code.extend(return_home(f.result,address(f.returned),mode))
    code.extend(b'\xc9\xc3')
    return bytes(code), refs, calls


def canonical_object(name, text, refs):
    """Canonical six-section ET_REL; checked again by StaticLink.parse_object."""
    fields=list(map(reference_parts,refs))
    from StaticLink import tls_roles,reference_addend
    tls=tls_roles(name,refs)
    symbols = [name, *dict.fromkeys(target for _, target, _ in fields if target != name)]
    strings = bytearray(b'\0')
    symtab = bytearray(24) + struct.pack('<IBBHQQ', 0, 3, 0, 1, 0, 0)
    for idx, symbol in enumerate(symbols):
        at = len(strings)
        strings.extend(symbol.encode('ascii') + b'\0')
        symtab.extend(struct.pack('<IBBHQQ', at, 18 if idx == 0 else 22 if symbol in tls else 16, 0,
                                  int(idx == 0), 0, len(text) if idx == 0 else 0))
    rela = b''.join(struct.pack('<QQq', at, ((symbols.index(target)+2) << 32) | kind, reference_addend(kind)) for at, target, kind in fields)
    shstr = b'\0.text\0.rela.text\0.symtab\0.strtab\0.shstrtab\0'
    contents = (text, rela, symtab, strings, shstr)
    specs = ((1,6,0,0,16,0), (4,0,3,1,8,24), (2,0,4,2,8,24), (3,0,0,0,1,0), (3,0,0,0,1,0))
    result = bytearray(64)
    headers = bytearray(64)
    for name_offset, data, (kind, flags, link, info, alignment, entsize) in zip((1,7,18,26,34), contents, specs):
        result.extend(bytes(align(len(result), alignment) - len(result)))
        at = len(result)
        result.extend(data)
        headers.extend(struct.pack('<IIQQQQIIQQ', name_offset, kind, flags, 0, at, len(data), link, info, alignment, entsize))
    result.extend(bytes(align(len(result), 8) - len(result)))
    shoff = len(result)
    result.extend(headers)
    result[:64] = struct.pack('<16sHHIQQQIHHHHHH', b'\x7fELF\x02\x01\x01'+bytes(9), 1, 62, 1,
                             0, 0, shoff, 0, 64, 0, 0, 64, 6, 5)
    raw = bytes(result)
    obj = parse_object(raw)
    require(obj.name == name and obj.text == text and obj.references == tuple(refs), 'object replay mismatch')
    return raw


def object_contract(arity,calls,refs):
    manifest=dict(arity=arity,calls=calls)
    addresses=list(dict.fromkeys(name for _,name,kind in map(reference_parts,refs) if kind==2))
    if addresses:manifest['addresses']=addresses
    tls=list(dict.fromkeys(name for _,name,kind in map(reference_parts,refs) if kind==23))
    if tls:manifest['tls']=tls
    for key,kind in (('got',9),('tls_ie',22),('tls_gd',19)):
        targets=list(dict.fromkeys(name for _,name,k in map(reference_parts,refs) if k==kind))
        if targets:manifest[key]=targets
    return manifest


def compile_objects_baseline(document, enabled=True, packed_enabled=False, observation=None, allocate_vectors=True):
    """Previous straight-line emitter, for ordinary scalar differential tests."""
    require(not (isinstance(document,dict) and ('aggregate_prototypes' in document or 'aggregate_bridges' in document)),
            'baseline comparison requires ordinary scalar functions')
    mode=wide.target_mode(observation)
    checked, signatures = check_module(document, enabled, packed_enabled, mode!=wide.SPLIT,observation.fma if observation else False)
    objects, manifest = [], {}
    total = 0
    for f in checked:
        code, refs, calls = compile_function(f, signatures,mode,allocate_vectors,observation.popcnt if observation else False,observation.fma if observation else False,bmi1=observation.bmi1 if observation else False,bmi2=observation.bmi2 if observation else False)
        total += len(code)
        require(total <= MAX_TEXT, 'scalar text size limit')
        objects.append(canonical_object(f.name, code, refs))
        manifest[f.name] = object_contract(len(f.params),calls,refs)
    objects.extend(glob.compile_data_objects(document,signatures))
    return objects, read_contracts(manifest), signatures


def compile_objects(document, enabled=True, packed_enabled=False, observation=None, allocate_vectors=True):
    """Retain scalar admission, then use the canonical typed CFG backend."""
    if isinstance(document,dict) and ('aggregate_prototypes' in document or 'aggregate_bridges' in document):
        import Aggregates
        return Aggregates.compile_objects(document,sys.modules[__name__],enabled,packed_enabled,observation,allocate_vectors)
    mode=wide.target_mode(observation)
    check_module(document, enabled, packed_enabled, mode!=wide.SPLIT,observation.fma if observation else False)
    import TypedCFG
    return TypedCFG.compile_objects(document,enabled,packed_enabled,observation,allocate_vectors)


def compile_executable(document, entry='main', enabled=True, packed_enabled=False, observation=None, allocate_vectors=True):
    if isinstance(document,dict) and ('aggregate_prototypes' in document or 'aggregate_bridges' in document):
        require(isinstance(document.get('functions'),list) and any(isinstance(f,dict) and f.get('name')==entry for f in document['functions']),
                'aggregate entry must be an ordinary defined function')
    objects, contracts, signatures = compile_objects(document, enabled, packed_enabled, observation, allocate_vectors)
    require(entry in signatures and signatures[entry] == ((), 'i64'), 'entry must have () -> i64 contract')
    if document.get('globals') or any(c.got or c.tls_gd for c in contracts.values()):
        from GlobalLink import link_global_objects
        return link_global_objects(objects,entry,contracts)
    return link_objects(objects, entry, contracts)

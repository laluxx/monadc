#!/usr/bin/env python3
"""SSE2 byte, IEEE, independently interoperating mixed SysV ABI campaign.
Actual CPU execution of portable reference compiler output, NOT native
Monad type checking. GNU as checks raw bytes; independently compiled C
operations and libffi/GNU-generated functions check numerical and ABI results.
"""
from __future__ import annotations

import argparse
import ctypes as C
import itertools
import json
import mmap
import os
from pathlib import Path
import platform
import random
import struct
import subprocess
import sys
import tempfile

DRIVER = Path(__file__).resolve().parents[2] / 'Driver'
sys.path.insert(0, str(DRIVER))
import ScalarFP as fp
from StaticLink import link_objects, read_image, LinkError
from encoding_reference import R64, run
from optimize_cycle44 import execute

MASK = (1 << 64) - 1
R32 = ['eax','ecx','edx','ebx','esp','ebp','esi','edi'] + [f'r{i}d' for i in range(8,16)]
XMM = [f'xmm{i}' for i in range(16)]


def encoding_campaign(root):
    asm, expected, count = ['.intel_syntax noprefix', '.text'], bytearray(), 0

    def add(text, binary):
        nonlocal count
        asm.append(text)
        expected.extend(binary)
        count += 1

    for w in ('f32','f64'):
        suffix, size = ('ss','DWORD') if w == 'f32' else ('sd','QWORD')
        ops = {'load':'mov'+suffix,'sqrt':'sqrt'+suffix,'compare':'ucomi'+suffix,
               **{x:x+suffix for x in fp.ARITH},
               ('widen' if w == 'f32' else 'narrow'): 'cvtss2sd' if w == 'f32' else 'cvtsd2ss'}
        for dest, src in itertools.product(range(16), repeat=2):
            for op, mnemonic in ops.items():
                add(f'{mnemonic} {XMM[dest]}, {XMM[src]}', fp.scalar_rr(w,op,dest,src))
            gpr = R32 if w == 'f32' else R64
            mov = 'movd' if w == 'f32' else 'movq'
            add(f'{mov} {XMM[dest]}, {gpr[src]}', fp.bits_in(w,dest,src))
            add(f'{mov} {gpr[dest]}, {XMM[src]}', fp.bits_out(w,dest,src))
            add(f'cvtsi2{suffix} {XMM[dest]}, {R64[src]}', fp.from_signed(w,dest,src))
            add(f'cvtt{suffix}2si {R64[dest]}, {XMM[src]}', fp.to_signed(w,dest,src))
        # Base/REX/SIB special cases, positive/negative disp8/disp32 boundary.
        for r, b, d in itertools.product(range(16), range(16), (-2147483648,-129,-128,-1,0,1,127,128,2147483647)):
            operand = f'{size} PTR [{R64[b]}{d:+}]'
            add(f'mov{suffix} {XMM[r]}, {operand}', fp.scalar_mem(w,'load',r,b,d))
            add(f'mov{suffix} {operand}, {XMM[r]}', fp.scalar_mem(w,'store',r,b,d))
        for r, b, idx, scale, d in itertools.product((0,7,8,15),(4,5,12,13,15),(1,12,15),(1,2,4,8),(-129,0,127)):
            operand = f'{size} PTR [{R64[b]}+{R64[idx]}*{scale}{d:+}]'
            add(f'add{suffix} {XMM[r]}, {operand}', fp.scalar_mem(w,'add',r,b,d,idx,scale))
        for r, idx, scale in itertools.product((0,8,15),(1,12,15),(2,4,8)):
            operand = f'{size} PTR [{R64[idx]}*{scale}+123]'
            add(f'sqrt{suffix} {XMM[r]}, {operand}', fp.scalar_mem(w,'sqrt',r,None,123,idx,scale))
        for r in range(16):
            add(f'ucomi{suffix} {XMM[r]}, {size} PTR [rip+4096]',
                fp.scalar_mem(w,'compare',r,None,4096,rip=True))
    (root/'fields.s').write_text('\n'.join(asm)+'\n')
    run(['as','--64','-o','fields.o','fields.s'],root)
    run(['objcopy','-O','binary','-j','.text','fields.o','fields.bin'],root)
    actual = (root/'fields.bin').read_bytes()
    if actual != expected:
        first = next((i for i,(a,b) in enumerate(zip(actual,expected)) if a!=b), min(len(actual),len(expected)))
        raise AssertionError(f'encoding mismatch at byte {first}: {actual[first:first+16].hex()} != {expected[first:first+16].hex()}')
    for invalid in [lambda: fp.scalar_rr('f32','add',16,0),
                    lambda: fp.scalar_mem('f64','load',0,5,0,4),
                    lambda: fp.scalar_mem('f64','load',0,5,1<<31),
                    lambda: fp.scalar_mem('f64','load',0,5,0,None,1,True)]:
        reject(invalid)
    return count, len(expected)


# Independent C numerical oracle. No undefined out-of-range C casts.
# Volatile source operands and -fno-fast-math preserve IEEE exceptions,
# signed zero and NaN comparisons; NaN payload choices are not promised
# by the admitted arithmetic semantics (bitcasts remain bit-exact).
ORACLE = r'''
#include <stdint.h>
#include <string.h>
#include <math.h>
#include <xmmintrin.h>
static float f32(uint64_t a) { uint32_t v=a; float f; memcpy(&f,&v,4); return f; }
static double f64(uint64_t a) { double f; memcpy(&f,&a,8); return f; }
static uint64_t bits32(float f) { uint32_t v; memcpy(&v,&f,4); return v; }
static uint64_t bits64(double f) { uint64_t v; memcpy(&v,&f,8); return v; }
static int64_t signedword(uint64_t a) { int64_t v; memcpy(&v,&a,8); return v; }
#define REF(NAME,T,UNPACK,PACK,ROOT) \
uint64_t NAME(unsigned op, uint64_t a, uint64_t b) { \
 volatile T x=UNPACK(a), y=UNPACK(b); \
 switch(op) { \
 case 0: return PACK(x+y); case 1:return PACK(x-y); \
 case 2:return PACK(x*y); case 3:return PACK(x/y); case 4:return PACK(ROOT(x)); \
 case 5:return x==y; case 6:return x!=y; case 7:return x<y; case 8:return x<=y; \
 case 9:return x>y; case 10:return x>=y; case 11:return !isnan(x)&&!isnan(y); \
 case 12:return isnan(x)||isnan(y); case 13:return PACK((T)signedword(a)); \
 case 14: if(!isfinite(x)||x>=0x1p63||x< -0x1p63) return UINT64_C(0x8000000000000000); \
          return (uint64_t)(int64_t)x; \
 default:return 0; } }
REF(ref32,float,f32,bits32,sqrtf)
REF(ref64,double,f64,bits64,sqrt)
uint64_t widen(uint64_t a){return bits64((double)f32(a));}
uint64_t narrow(uint64_t a){return bits32((float)f64(a));}
unsigned get_mxcsr(void){ return _mm_getcsr(); }
void set_mxcsr(unsigned v){ _mm_setcsr(v); }
'''


def oracle_library(root):
    (root/'oracle.c').write_text(ORACLE)
    run(['cc','-O2','-fPIC','-shared','-fno-fast-math','-ffp-contract=off','-msse2',
         '-mfpmath=sse','oracle.c','-lm','-o','oracle.so'],root)
    lib = C.CDLL(str(root/'oracle.so'))
    for name in ('ref32','ref64'):
        fn = getattr(lib,name); fn.argtypes = [C.c_uint, C.c_uint64, C.c_uint64]; fn.restype = C.c_uint64
    for name in ('widen','narrow'):
        fn=getattr(lib,name); fn.argtypes = [C.c_uint64]; fn.restype=C.c_uint64
    lib.get_mxcsr.argtypes=[]; lib.get_mxcsr.restype=C.c_uint
    lib.set_mxcsr.argtypes=[C.c_uint];lib.set_mxcsr.restype=None
    return lib


def p(i): return ['p',i]
def v(i): return ['v',i]
def bits(t,n): return {'op':'bits','type':t,'bits':n}
def unary(op,t,arg): return {'op':op,'type':t,'arg':arg}
def binary(op,t,a,b): return {'op':op,'type':t,'left':a,'right':b}
def cmp(t,pred,a,b): return dict(binary('cmp',t,a,b),pred=pred)
def call(name,args): return {'op':'call','target':name,'args':args}
def fun(name,params,result,body,ret): return dict(name=name,params=params,result=result,body=body,**{'return':ret})
def document(*functions): return {'functions':list(functions)}


class MappedCode:
    """Map RW then mprotect RX, never RWX; keep mapping for callable lifetime."""
    def __init__(self,image,layout):
        text = read_image(image)
        self.map = mmap.mmap(-1,len(text),prot=mmap.PROT_READ | mmap.PROT_WRITE)
        self.map.write(text)
        self.base = C.addressof(C.c_char.from_buffer(self.map))
        self.placements = dict(layout.placements)
        libc = C.CDLL(None,use_errno=True)
        libc.mprotect.argtypes = [C.c_void_p,C.c_size_t,C.c_int]
        libc.mprotect.restype = C.c_int
        if libc.mprotect(self.base,len(text),mmap.PROT_READ|mmap.PROT_EXEC):
            raise OSError(C.get_errno(),'mprotect RX')
    def fn(self,name,result=C.c_uint64,params=()):
        return C.CFUNCTYPE(result,*params)(self.base+self.placements[name])
    def close(self): self.map.close()


def numerical_module():
    functions = [fun('main',[],'i64',[bits('i64',0)],v(0))]
    for w in ('f32','f64'):
        for op in fp.ARITH:
            functions.append(fun(f'{w}_{op}',['i64','i64'],'i64',
                [unary('bitin',w,p(0)),unary('bitin',w,p(1)),binary(op,w,v(0),v(1)),unary('bitout',w,v(2))],v(3)))
        for pred in fp.PREDICATES:
            functions.append(fun(f'{w}_{pred}',['i64','i64'],'i64',
                [unary('bitin',w,p(0)),unary('bitin',w,p(1)),cmp(w,pred,v(0),v(1))],v(2)))
        for op in ('sqrt','sitofp','fptosi','bitround'):
            body = [] if op == 'sitofp' else [unary('bitin',w,p(0))]
            if op != 'bitround':
                body.append(unary(op,w,p(0) if op=='sitofp' else v(0)))
            if op != 'fptosi':
                body.append(unary('bitout',w,v(len(body)-1)))
            functions.append(fun(f'{w}_{op}',['i64'],'i64',body,v(len(body)-1)))
    for op,src,dst in [('widen','f32','f64'),('narrow','f64','f32')]:
        functions.append(fun(op,['i64'],'i64',[unary('bitin',src,p(0)),{'op':op,'arg':v(0)},unary('bitout',dst,v(1))],v(2)))
    return document(*functions)


def nanbits(w,b):
    exp, mant = (0x7f800000,0x7fffff) if w=='f32' else (0x7ff0000000000000,0xfffffffffffff)
    return b & exp == exp and bool(b & mant)


def same(w,a,b):
    return a==b or (nanbits(w,a) and nanbits(w,b))


def edge_values(w):
    sign, inf, one, mant = ((1<<31,0x7f800000,0x3f800000,0x7fffff)
                           if w=='f32' else (1<<63,0x7ff0000000000000,0x3ff0000000000000,0xfffffffffffff))
    values=[0,1,mant,mant+1,one-1,one,one+1,inf-1,inf,inf+1,inf+(mant+1)//2,inf+mant]
    return values + [sign|x for x in values]


def arithmetic_campaign(root, oracle, seed, generated):
    mapped=MappedCode(*fp.compile_executable(numerical_module()))
    executions=0
    try:
        for w in ('f32','f64'):
            reference=getattr(oracle,'ref32' if w=='f32' else 'ref64')
            two={op:mapped.fn(f'{w}_{op}',params=(C.c_uint64,C.c_uint64)) for op in (*fp.ARITH,*fp.PREDICATES)}
            one={op:mapped.fn(f'{w}_{op}',params=(C.c_uint64,)) for op in ('sqrt','sitofp','fptosi','bitround')}
            rng=random.Random(seed+(32 if w=='f32' else 64))
            width=32 if w=='f32' else 64
            edges=edge_values(w)
            pairs=list(itertools.product(edges, repeat=2))
            pairs.extend((rng.getrandbits(width),rng.getrandbits(width)) for _ in range(generated))
            for a,b in pairs:
                for idx,op in enumerate(fp.ARITH):
                    expected=reference(idx,a,b); actual=two[op](a,b)
                    assert same(w,actual,expected),(w,op,hex(a),hex(b),hex(actual),hex(expected))
                    executions+=1
                for idx,op in enumerate(fp.PREDICATES,5):
                    assert two[op](a,b)==reference(idx,a,b),(w,op,hex(a),hex(b))
                    executions+=1
            single=edges+[rng.getrandbits(width) for _ in range(generated)]
            for a in single:
                assert same(w,one['sqrt'](a),reference(4,a,0))
                assert one['fptosi'](a)==reference(14,a,0)
                assert one['bitround'](a)==a
                executions+=3
            signed=[0,1,MASK,1<<63,(1<<63)-1,1<<24,(1<<24)+1,1<<53,(1<<53)+1]
            signed.extend(rng.getrandbits(64) for _ in range(generated))
            for a in signed:
                assert same(w,one['sitofp'](a),reference(13,a,0))
                executions+=1
            conversion='widen' if w=='f32' else 'narrow'
            dst='f64' if w=='f32' else 'f32'
            convert=mapped.fn(conversion,params=(C.c_uint64,))
            for a in single:
                assert same(dst,convert(a),getattr(oracle,conversion)(a))
                executions+=1
        # The hardware conversion contract must hold for all rounding modes.
        # CVTT is truncation regardless of MXCSR.RC; integer->FP respects RC.
        for rounding in range(4):
            oracle.set_mxcsr(0x1f80 | (rounding<<13))
            for w in ('f32','f64'):
                reference=getattr(oracle,'ref32' if w=='f32' else 'ref64')
                convert=mapped.fn(f'{w}_sitofp',params=(C.c_uint64,))
                trunc=mapped.fn(f'{w}_fptosi',params=(C.c_uint64,))
                add=mapped.fn(f'{w}_add',params=(C.c_uint64,C.c_uint64))
                for a in ((1<<63)-1, (1<<53)+1, (1<<24)+1, MASK-(1<<53),MASK-(1<<24)):
                    assert convert(a)==reference(13,a,0)
                    executions+=1
                for a in edge_values(w):
                    assert trunc(a)==reference(14,a,0)
                    assert same(w,add(a,edge_values(w)[2]),reference(0,a,edge_values(w)[2]))
                    executions+=2
            # Rounding mode remains unchanged; accrued exception flags may change.
            assert oracle.get_mxcsr() & 0x6000 == rounding<<13
        oracle.set_mxcsr(0x1f80)
    finally:
        mapped.close()
    return executions


def valuebits(t,number):
    if t=='i64': return number & MASK
    return int.from_bytes(struct.pack('<f' if t=='f32' else '<d',number),'little')


def values_for(types,seed):
    rng=random.Random(seed)
    numbers=[rng.randrange(1,100000)/8 if t!='i64' else rng.getrandbits(64) for t in types]
    return numbers,[valuebits(t,n) for t,n in zip(types,numbers)]


def mixed_case(seed):
    rng=random.Random(seed)
    # Force both banks to overflow in most cases; scramble source order.
    types=['i64']*rng.randrange(7,15)+['f32']*rng.randrange(4,13)+['f64']*rng.randrange(5,14)
    rng.shuffle(types)
    index=rng.randrange(len(types))
    return types,index


def mixed_module(types,index,numbers):
    t=types[index]
    # First call returns selected operand, second call can clobber both banks.
    # Return first result afterwards, verifying its home survived.
    first=fun('pick',types,t,[{'op':'copy','arg':p(index)}],v(0))
    other=(index+1)%len(types)
    clobber=fun('other',types,types[other],[{'op':'copy','arg':p(other)}],v(0))
    body=[bits(t,valuebits(t,n)) for t,n in zip(types,numbers)]
    body.append(call('pick',[v(i) for i in range(len(types))]))
    chosen=len(body)-1
    body.append(call('other',[v(i) for i in range(len(types))]))
    if t!='i64':
        body.append(unary('bitout',t,v(chosen))); chosen=len(body)-1
    main=fun('main',[],'i64',body,v(chosen))
    return document(first,main,clobber)


CTYPES={'i64':C.c_uint64,'f32':C.c_float,'f64':C.c_double}
CTYPES_C={'i64':'uint64_t','f32':'float','f64':'double'}


def mixed_campaign(root, seed, check_external=True):
    types,index=mixed_case(seed)
    numbers,values=values_for(types,seed+987654)
    doc=mixed_module(types,index,numbers)
    rng=random.Random(seed^0x45)
    rng.shuffle(doc['functions'])
    image,layout=fp.compile_executable(doc)
    assert fp.compile_executable(doc)[0]==image
    execute(root/'run',image,values[index]&255)
    mapped=MappedCode(image,layout)
    try:
        assert mapped.fn('main')()==values[index]
        # libffi is a completely separate implementation of the incoming ABI.
        callee=mapped.fn('pick',CTYPES[types[index]],tuple(CTYPES[t] for t in types))
        assert valuebits(types[index],callee(*numbers))==values[index]
    finally: mapped.close()
    if check_external:
        # The generated caller must interoperate with a separately compiled
        # C provider, not merely with another copy of our own classification.
        params=', '.join(f'{CTYPES_C[t]} p{i}' for i,t in enumerate(types))
        source=f'#include <stdint.h>\n{CTYPES_C[types[index]]} pick({params}) {{ return p{index}; }}\n'
        (root/'provider.c').write_text(source)
        run(['cc','-O2','-fno-stack-protector','-fno-asynchronous-unwind-tables','-c','provider.c','-o','provider.o'],root)
        run(['objcopy','-O','binary','-j','.text','provider.o','provider.bin'],root)
        objects,contracts,_=fp.compile_objects(doc)
        for i,rawobj in enumerate(objects):
            if fp.parse_object(rawobj).name=='pick':
                objects[i]=fp.canonical_object('pick',(root/'provider.bin').read_bytes(),[])
        linked=MappedCode(*link_objects(objects,'main',contracts))
        try: assert linked.fn('main')()==values[index]
        finally: linked.close()
    return len(types)


def reject(action):
    try: action()
    except (LinkError,TypeError,ValueError): return
    raise AssertionError('malformed scalar input accepted')


def negative_campaign():
    good=fun('main',[],'i64',[bits('i64',4)],v(0))
    f32=fun('leaf',['f32'],'f32',[],p(0))
    docs=[
        document(),document(good,good),
        document(fun('main',[],'i64',[bits('i64',-1)],v(0))),
        document(fun('main',[],'i64',[bits('i64',1<<64)],v(0))),
        document(fun('main',[],'f32',[bits('f32',1<<32)],v(0))),
        document(fun('main',[],'i64',[{'op':'copy','arg':v(0)}],v(0))),
        document(fun('main',[],'i64',[{'op':'copy','arg':p(0)}],v(0))),
        document(fun('main',[],'i64',[bits('f64',0)],v(0))),
        document(fun('main',[],'i64',[call('missing',[])],v(0))),
        document(fun('main',[],'i64',[call('leaf',[])],v(0)),f32),
        document(fun('main',[],'i64',[bits('i64',0),call('leaf',[v(0)])],v(0)),f32),
        document(fun('main',[],'i64',[bits('f32',0),unary('sqrt','f64',v(0))],v(1))),
        document(fun('main',[],'i64',[bits('f32',0),bits('f64',0),cmp('f32','eq',v(0),v(1))],v(2))),
        document(fun('main',[],'i64',[bits('i64',0),{'op':'widen','arg':v(0)}],v(0))),
        document(fun('main',[],'f64',[bits('f64',0)],v(0))),
        document(fun('main',['i64'],'i64',[],p(0))),
        document(fun('main',[],'i64',[bits('i64',True)],v(0))),
        document(fun('main',[],'i64',[dict(bits('i64',0),ignored=True)],v(0))),
        document(fun('bad name',[],'i64',[bits('i64',0)],v(0))),
        document(fun('main',['i64']*257,'i64',[],p(0))),
        document(fun('main',[],'i64',[bits('i64',0)]*4097,v(0))),
    ]
    for d in docs: reject(lambda:fp.compile_executable(d))
    reject(lambda:fp.compile_executable(document(good), enabled=False))
    return len(docs)+1


def cli_campaign(root):
    good=document(fun('main',[],'i64',[bits('f64',0x4010000000000000),bits('f64',0x4020000000000000),
                    binary('add','f64',v(0),v(1)),unary('fptosi','f64',v(2))],v(3)))
    source=root/'example.json'; output=root/'cli'
    source.write_text(json.dumps(good))
    cmd=[sys.executable,'-B',str(DRIVER/'scalar.py'),str(source),'-o',str(output),'--map','--ui','plain']
    result=subprocess.run(cmd,capture_output=True,text=True,check=True)
    assert 'PASS' in result.stderr and 'main' in result.stdout
    assert subprocess.run([str(output)],timeout=5).returncode==12
    before=output.read_bytes()
    result=subprocess.run(cmd+['--feature','off'],capture_output=True,text=True)
    assert result.returncode==1 and output.read_bytes()==before
    dis=subprocess.check_output(['objdump','-D','-b','binary','-m','i386:x86-64',str(output)],text=True)
    assert 'addsd' in dis and 'cvttsd2si' in dis
    return 2


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed',type=int,default=450045)
    parser.add_argument('--generated',type=int,default=128)
    parser.add_argument('--grow',action='store_true')
    parser.add_argument('--corpus',type=Path,default=Path('.compiler-state/cycle45'))
    args=parser.parse_args()
    require=fp.require
    require(args.generated>=0,'generated must be nonnegative')
    if platform.system()!='Linux' or platform.machine() not in ('x86_64','AMD64'):
        raise SystemExit('real Linux AMD64 hardware gate not available')
    seed=args.seed
    state=args.corpus/'seed.json'
    pending=args.corpus/'pending.json'
    if args.grow and state.exists(): seed=json.loads(state.read_text())['next_seed']
    with tempfile.TemporaryDirectory() as work:
        root=Path(work)
        encoding_cases,encoded_bytes=encoding_campaign(root)
        lib=oracle_library(root)
        prior=lib.get_mxcsr()
        try:
            lib.set_mxcsr(0x1f80)
            numerical=arithmetic_campaign(root,lib,seed,args.generated)
            negative=negative_campaign()+4+cli_campaign(root)
            # Growth replays any saved failing or interrupted ABI cases.
            replayed=0
            if args.corpus.exists():
                paths=sorted(args.corpus.glob('failure-*.json'))
                if pending.exists(): paths.append(pending)
                for path in paths:
                    case=json.loads(path.read_text())
                    mixed_campaign(root,case['seed'])
                    replayed+=1
            mixed=slots=external=0
            for i in range(args.generated):
                case={'seed':seed+i}
                if args.grow:
                    args.corpus.mkdir(parents=True,exist_ok=True)
                    pending.write_text(json.dumps(case))
                try:
                    slots+=mixed_campaign(root,seed+i,check_external=i<16)
                    mixed+=1;external+=i<16
                except Exception:
                    args.corpus.mkdir(parents=True,exist_ok=True)
                    (args.corpus/f'failure-{seed+i}.json').write_text(json.dumps(case))
                    raise
                if args.grow: pending.unlink(missing_ok=True)
            if args.grow:
                args.corpus.mkdir(parents=True,exist_ok=True)
                temp=state.with_suffix('.tmp')
                temp.write_text(json.dumps({'next_seed':seed+args.generated}))
                os.replace(temp,state)
        finally: lib.set_mxcsr(prior)
    print(f'cycle45: {encoding_cases} GNU-matched encodings ({encoded_bytes} bytes); '
          f'{numerical} hardware numerical comparisons; {mixed} mixed ABI executable graphs '
          f'({slots} parameters; {external} separate GNU C providers; libffi incoming); '
          f'{negative} negative/CLI checks; {replayed} replayed; seed={seed}')


if __name__=='__main__': main()

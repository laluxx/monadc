#!/usr/bin/env python3
"""Independent GNU as, C ABI and lane-oracle coverage of packed SSE2."""
import argparse
import ctypes as C
import itertools
import json
from pathlib import Path
import random
import tempfile
import platform

from optimize_cycle45 import (fp, oracle_library, p, v, bits, binary, unary, call, fun, document,
    MappedCode, XMM, R64, run, execute, reject, MASK)
from StaticLink import link_objects
import PackedSSE2 as pk

U128 = (1<<128)-1


def encodings(root):
    asm=['.intel_syntax noprefix','.text']; data=bytearray()
    def emit(line,b):
        asm.append(line);data.extend(b)
    for d,s in itertools.product(range(16),repeat=2):
        for op in pk.OPS: emit(f'{op} {XMM[d]}, {XMM[s]}',pk.integer(op,d,s))
        emit(f'movdqu {XMM[d]}, {XMM[s]}',pk.move(d,s))
        for t,suffix in [('v4f32','ps'),('v2f64','pd')]:
            for op in pk.FP_OP: emit(f'{op}{suffix} {XMM[d]}, {XMM[s]}',pk.floating(t,op,d,s))
            for pred in fp.PREDICATES:
                b=pk.float_compare(t,pred,d,s)
                emit(f'cmp{suffix} {XMM[d]}, {XMM[s]}, {b[-1]}',b)
        for imm in (0,1,27,85,136,177,245,255):
            emit(f'pshufd {XMM[d]}, {XMM[s]}, {imm}',pk.shuffle(d,s,imm))
    for d,count in itertools.product(range(16),(0,1,7,8,15,16,31,32,63,64,127,255)):
        emit(f'psrldq {XMM[d]}, {count}',pk.byte_shift(d,count))
        for width,kind in itertools.product((16,32,64),pk.SHIFT):
            if width==64 and kind=='arithmetic': continue
            emit(f"ps{dict(left='ll',logical='rl',arithmetic='ra')[kind]}{pk.LANE[width]} {XMM[d]}, {count}",
                 pk.shift(width,kind,d,count))
    for r,b,d in itertools.product(range(16),range(16),(-2147483648,-129,-128,-1,0,1,127,128,2147483647)):
        addr=f'XMMWORD PTR [{R64[b]}{d:+}]'
        emit(f'movdqu {XMM[r]}, {addr}',fp.packed_memory(True,r,b,d))
        emit(f'movdqu {addr}, {XMM[r]}',fp.packed_memory(False,r,b,d))
    for r,b,idx,scale,d in itertools.product((0,8,15),(4,5,12,13),(1,12,15),(1,2,4,8),(-129,0,127)):
        addr=f'XMMWORD PTR [{R64[b]}+{R64[idx]}*{scale}{d:+}]'
        emit(f'movdqu {XMM[r]}, {addr}',fp.packed_memory(True,r,b,d,idx,scale))
    (root/'packed.s').write_text('\n'.join(asm)+'\n')
    run(['as','--64','-o','packed.o','packed.s'],root)
    run(['objcopy','-O','binary','-j','.text','packed.o','packed.bin'],root)
    actual=(root/'packed.bin').read_bytes()
    if actual!=data:
        at=next((i for i,(a,b) in enumerate(zip(actual,data)) if a!=b),min(len(actual),len(data)))
        raise AssertionError(f'encoding mismatch @{at}: {actual[at:at+16].hex()} != {data[at:at+16].hex()}')
    return len(asm)-2,len(data)


def lanes(value,w):
    return [(value>>i)&((1<<w)-1) for i in range(0,128,w)]


def join(values,w):
    return sum((x&((1<<w)-1))<<(i*w) for i,x in enumerate(values))


def signed(n,w): return n-(1<<w) if n>>(w-1) else n


def reference(t,op,a,b,extra,lib):
    w=pk.SHAPES[t]; mask=(1<<w)-1
    if op=='vand': return a&b
    if op=='vor': return a|b
    if op=='vxor': return a^b
    if op=='vandnot': return (~a&b)&U128
    if op=='vshuffle32': return join([lanes(a,32)[(extra>>(2*i))&3] for i in range(4)],32)
    if op=='vinsert64': return join([b&MASK, a>>64] if extra==0 else [a&MASK,b&MASK],64)
    if op=='vselect': return (a&b)|((~a)&extra)
    if op=='vreinterpret': return a
    if op=='vsplat64': return (a&MASK)*((1<<64)+1)
    if op=='vshift':
        kind,count=extra
        def lane(x):
            if kind=='left': return x<<count
            if kind=='logical': return x>>count
            return signed(x,w)>>count
        return join([lane(x) for x in lanes(a,w)],w)
    if t in pk.FLOATS:
        ref=lib.ref32 if w==32 else lib.ref64
        if op=='vreduceadd':
            vals=lanes(a,w); result=vals[0]
            for x in vals[1:]: result=ref(0,result,x)
            return result
        if op=='vfcmp':
            result=[mask if ref(5+fp.PREDICATES.index(extra),x,y) else 0 for x,y in zip(lanes(a,w),lanes(b,w))]
        else:
            index=('vadd','vsub','vmul','vdiv','vroot').index(op)
            result=[ref(index,x,y) for x,y in zip(lanes(a,w),lanes(b,w))]
        return join(result,w)
    if op=='vreduceadd': return ((a&MASK)+(a>>64))&MASK
    def lane(x,y):
        if op=='vicmp':
            pred=extra
            if pred.startswith('s'): x,y=signed(x,w),signed(y,w)
            pred=pred[-2:]
            return mask if {'eq':x==y,'ne':x!=y,'lt':x<y,'le':x<=y,'gt':x>y,'ge':x>=y}[pred] else 0
        return {'vadd':x+y,'vsub':x-y,'vmul':x*y}[op]
    return join([lane(x,y) for x,y in zip(lanes(a,w),lanes(b,w))],w)


def operation_specs(t):
    for op in pk.BINARY:
        if op!='vdiv' or t in pk.FLOATS: yield op,None
    if t in pk.FLOATS:
        yield 'vroot',None
        for pred in fp.PREDICATES: yield 'vfcmp',pred
    else:
        for pred in pk.INT_PRED: yield 'vicmp',pred
        if pk.SHAPES[t]!=8:
            for kind,n in itertools.product(pk.SHIFT,(0,1,7,15,16,31,32,63,64,127,255)):
                yield 'vshift',(kind,n)
    for n in (0,27,85,136,177,245,255): yield 'vshuffle32',n
    for n in (0,1): yield 'vinsert64',n
    for op in ('vselect','vsplat64','vreinterpret'): yield op,None
    if t=='v2i64' or t in pk.FLOATS: yield 'vreduceadd',None


def build_function(name,t,op,extra,half):
    # Explicit qword construction, then operate on full vectors. Six GP
    # arguments carry all bit patterns, including non-canonical masks.
    params=['i64']*6; body=[]
    for j in range(3):
        body += [unary('vsplat64',t,p(j*2)),dict(unary('vinsert64',t,v(j*2)),word=p(j*2+1),lane=1)]
    a,b,c=v(1),v(3),v(5)
    if op in pk.BINARY: expr=binary(op,t,a,b)
    elif op in ('vfcmp','vicmp'): expr=dict(binary(op,t,a,b),pred=extra)
    elif op=='vshift': expr=dict(unary(op,t,a),kind=extra[0],count=extra[1])
    elif op=='vshuffle32': expr=dict(unary(op,t,a),control=extra)
    elif op=='vinsert64': expr=dict(unary(op,t,a),word=p(2),lane=extra)
    elif op=='vselect': expr=dict(op=op,type=t,mask=a,yes=b,no=c)
    elif op=='vsplat64': expr=unary(op,t,p(0))
    elif op=='vreinterpret':
        other='v2i64' if t!='v2i64' else 'v4f32'
        body.append(dict(unary(op,other,a),**{'from':t}))
        expr=dict(unary(op,t,v(6)),**{'from':other})
    else: expr=unary(op,t,a)
    body.append(expr); result=v(len(body)-1)
    if op=='vreduceadd':
        if t in pk.FLOATS:
            body.append(unary('bitout',pk.FLOATS[t],result))
    else:
        body.append(dict(unary('vextract64',t,result),lane=half))
    return fun(name,params,'i64',body,v(len(body)-1))


def numerics(root,seed,rounds):
    rng=random.Random(seed); oracle=oracle_library(root); checks=0
    mxcsr=oracle.get_mxcsr()
    oracle.set_mxcsr(0x1f80)
    try:
        # Group by shape to keep within the closed image function limit.
        for t,w in pk.SHAPES.items():
            specs=list(operation_specs(t))
            for chunk in range(0,len(specs),64):
                group=specs[chunk:chunk+64]
                fs=[fun('main',[],'i64',[bits('i64',0)],v(0))]
                for j,(op,extra) in enumerate(group):
                    for half in range(1 if op=='vreduceadd' else 2):
                        fs.append(build_function(f'case{j}_{half}',t,op,extra,half))
                image,layout=fp.compile_executable(document(*fs),packed_enabled=True)
                mapped=MappedCode(image,layout)
                mask=(1<<w)-1; sign=1<<(w-1)
                edge=[0,U128,join([sign]* (128//w),w),join([sign-1]*(128//w),w),
                      join([mask if j%2 else 1 for j in range(128//w)],w),0x80000000000000017fffffff80000000]
                if t in pk.FLOATS:
                    edge+=([join([x]*4,32) for x in (0x80000000,0x7f800000,0xff800000,0x7fc01234,0x7f800001,1,0x3f800000,0xbf800000)]
                           if w==32 else [join([x]*2,64) for x in (0x8000000000000000,0x7ff0000000000000,0xfff0000000000000,0x7ff8000000001234,0x7ff0000000000001,1,0x3ff0000000000000,0xbff0000000000000)])
                cases=[(a,b,rng.getrandbits(128)) for a,b in itertools.product(edge,repeat=2)]
                cases += [tuple(rng.getrandbits(128) for _ in range(3)) for _ in range(rounds)]
                try:
                    for j,(op,extra) in enumerate(group):
                        low=mapped.fn(f'case{j}_0',params=(C.c_uint64,)*6)
                        high=None if op=='vreduceadd' else mapped.fn(f'case{j}_1',params=(C.c_uint64,)*6)
                        for a,b,c in cases:
                            args=tuple(q for x in (a,b,c) for q in (x&MASK,x>>64))
                            got=low(*args) | ((high(*args)<<64) if high else 0)
                            expected=reference(t,op,a,b,c if op=='vselect' else extra,oracle)
                            if op in ('vadd','vsub','vmul','vdiv','vroot','vreduceadd') and t in pk.FLOATS:
                                exponent=0x7f800000 if w==32 else 0x7ff0000000000000
                                fraction=(1<<(23 if w==32 else 52))-1
                                def nan(x): return x&exponent==exponent and bool(x&fraction)
                                ok=all(x==y or nan(x) and nan(y) for x,y in zip(lanes(got,w),lanes(expected,w)))
                            else: ok=got==expected
                            assert ok,(t,op,extra,hex(a),hex(b),hex(got),hex(expected))
                            checks+=1
                finally: mapped.close()
    finally: oracle.set_mxcsr(mxcsr)
    return checks


def abi(root,compiler=fp):
    # Force both register banks to overflow. One spilled i64 creates a
    # padding eightbyte before a spilled vector; following scalars also
    # test stack offsets. Independent C provider and caller.
    types=['i64']*7+['v2i64','f64','v4f32','f32']*2+['v2i64','i64','f64','v4f32']
    values=[(0xdead000000000000+i if t=='i64' else
             0x3fc00000+i if t=='f32' else 0x3ff0000000000000+i if t=='f64' else
             ((0x234567890abcdef0+i)<<64)|(0x1234567890abcdef+i)) for i,t in enumerate(types)]
    c_types={'i64':'uint64_t','f32':'float','f64':'double','v2i64':'V','v4f32':'F'}
    args=', '.join(f'{c_types[t]} a{i}' for i,t in enumerate(types))
    typedef='#include <stdint.h>\n#include <string.h>\ntypedef uint64_t V __attribute__((vector_size(16)));\ntypedef float F __attribute__((vector_size(16)));\n'
    decls=[]
    for j,(t,val) in enumerate(zip(types,values)):
        raw=val.to_bytes(fp.WIDTHS[t],'little')
        decls.append(f'unsigned char b{j}[]={{'+','.join(map(str,raw))+'};'+f'{c_types[t]} a{j}; memcpy(&a{j},b{j},sizeof(a{j}));')
    actual_args=','.join(f'a{j}' for j in range(len(types)))
    checks=0
    for pick in range(len(types)):
        t=types[pick]
        if t not in pk.SHAPES: continue
        provider=fun('provider',types,t,[],p(pick))
        fs=[provider,fun('main',[],'i64',[bits('i64',0)],v(0))]
        for lane in (0,1):
            body=[bits(t,b) for t,b in zip(types,values)]+[call('provider',[v(j) for j in range(len(types))])]
            body += [dict(unary('vextract64',t,v(len(body)-1)),lane=lane)]
            fs.append(fun(f'caller{lane}',[],'i64',body,v(len(body)-1)))
        doc=document(*fs)
        objs,contracts,_=compiler.compile_objects(doc,packed_enabled=True)
        (root/'provider.c').write_text(typedef+f'{c_types[t]} provider({args}){{return a{pick};}}\n')
        run(['cc','-O2','-fno-stack-protector','-fno-asynchronous-unwind-tables','-c','provider.c','-o','provider.o'],root)
        run(['objcopy','-O','binary','-j','.text','provider.o','provider.bin'],root)
        cobj=fp.canonical_object('provider',(root/'provider.bin').read_bytes(),[])
        image,layout=link_objects([cobj,*objs[1:]],'main',contracts)
        mapped=MappedCode(image,layout)
        try:
            got=mapped.fn('caller0')() | mapped.fn('caller1')()<<64
            assert got==values[pick],('C provider',pick,hex(got),hex(values[pick]))
            checks+=1
        finally: mapped.close()
        (root/'caller.c').write_text(typedef+f'uint64_t caller(void *f,int lane){{'+''.join(decls)+
            f'{c_types[t]} r=(({c_types[t]} (*)({args}))f)({actual_args});uint64_t b[2];memcpy(b,&r,16);return b[lane];}}\n')
        run(['cc','-O2','-shared','-fPIC','caller.c','-o','caller.so'],root)
        # Unique path avoids dlopen keeping the previous shared object.
        libpath=root/f'caller{pick}.so'; (root/'caller.so').rename(libpath)
        lib=C.CDLL(str(libpath));lib.caller.argtypes=[C.c_void_p,C.c_int];lib.caller.restype=C.c_uint64
        image,layout=link_objects(objs,'main',contracts)
        mapped=MappedCode(image,layout)
        try:
            addr=mapped.base+mapped.placements['provider']
            got=lib.caller(addr,0)|lib.caller(addr,1)<<64
            assert got==values[pick],('C caller',pick,hex(got),hex(values[pick]))
            checks+=1
        finally: mapped.close()
    return checks


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--seed',type=int,default=None)
    parser.add_argument('--rounds',type=int,default=128)
    parser.add_argument('--corpus',type=Path)
    parser.add_argument('--grow',action='store_true',help='advance seed after a clean run')
    parser.add_argument('--replay',action='store_true',help='re-run every saved failure before new generation')
    args=parser.parse_args()
    if args.rounds<1 or args.rounds>100000:
        parser.error('rounds must be between 1 and 100000')
    if (args.grow or args.replay) and not args.corpus:
        parser.error('--grow/--replay requires --corpus')
    if args.corpus:
        args.corpus.mkdir(parents=True,exist_ok=True)
        seedfile=args.corpus/'next-seed'
    if args.seed is None:
        args.seed=int(seedfile.read_text()) if args.corpus and seedfile.exists() else 460046
    if args.replay:
        for fail in sorted(args.corpus.glob('*.failure.json')):
            case=json.loads(fail.read_text())
            print(f"REPLAY seed={case['seed']} rounds={case['rounds']}",flush=True)
            import subprocess,sys
            subprocess.run([sys.executable,'-B',__file__,'--seed',str(case['seed']),
                '--rounds',str(case['rounds'])],check=True)
            fail.rename(fail.with_suffix('.replayed.json'))
    if platform.machine() not in ('x86_64','AMD64'):
        raise SystemExit('BLOCKED: x86-64 CPU required')
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        try:
            n,bytes_=encodings(root); print(f'PASS GNU as: {n} packed encodings, {bytes_} bytes',flush=True)
            checks=numerics(root,args.seed,args.rounds);print(f'PASS packed CPU / independent lanes: {checks}',flush=True)
            calls=abi(root);print(f'PASS independent C vector ABI directions: {calls}',flush=True)
            expr=fun('main',[],'i64',[bits('v2i64',1),dict(unary('vextract64','v2i64',v(0)),lane=0)],v(1))
            reject(lambda:fp.compile_executable(document(expr)))
            reject(lambda:fp.compile_executable(document(fun('main',[],'i64',[bits('v2i64',1<<128)],v(0))),packed_enabled=True))
            for invalid in (dict(unary('vextract64','v2i64',v(0)),lane=2),
                            dict(unary('vshift','v2i64',v(0)),kind='left',count=256),
                            binary('vdiv','v2i64',v(0),v(0)),
                            dict(binary('vicmp','v2i64',v(0),v(0)),pred='bad')):
                reject(lambda:fp.compile_executable(document(fun('main',[],'i64',[bits('v2i64',0),invalid],v(1))),packed_enabled=True))
            print('PASS 6 malformed/feature-off admissions',flush=True)
            source=Path(__file__).resolve().parents[2]/'Examples'/'Vector46.json'
            example,layout=fp.compile_executable(json.loads(source.read_text()),packed_enabled=True)
            execute(root/'vector-example',example,43)
            print(f'PASS directly linked packed ELF: {len(example)} bytes, exit 43',flush=True)
        except Exception as exc:
            if args.corpus:
                args.corpus.mkdir(parents=True,exist_ok=True)
                (args.corpus/f'{args.seed}.failure.json').write_text(json.dumps({'seed':args.seed,'rounds':args.rounds,'error':str(exc)},indent=2))
            raise
        if args.corpus:
            args.corpus.mkdir(parents=True,exist_ok=True)
            (args.corpus/f'{args.seed}.pass.json').write_text(json.dumps({'seed':args.seed,'rounds':args.rounds,'encoding':n,'cpu':checks,'abi':calls},indent=2))
            if args.grow:
                pending=seedfile.with_suffix('.tmp');pending.write_text(str(args.seed+args.rounds));pending.replace(seedfile)
    return 0


if __name__=='__main__': raise SystemExit(main())

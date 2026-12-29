#!/usr/bin/env python3
"""Cycle 48: independent GNU VEX bytes, CPU lane/C oracle and CFG replay.

No wide instruction is executed without probing CPUID and XCR0 first.
Baseline/AVX/AVX2 use the same source, including cyclic wide phi transfers.
"""
import argparse
import ctypes as C
import itertools
import json
from pathlib import Path
import platform
import random
import subprocess
import sys
import tempfile
import copy
from optimize_cycle45 import (fp, p, v, bits, binary, unary, call, fun, document,
    MappedCode, R64, run, execute, reject, MASK, oracle_library, same, edge_values)
from optimize_cycle47 import edge, jump, br, ret, block, function, load, store
from StaticLink import require, LinkError
import TypedCFG as cfg
import PackedSSE2 as pk
import WideVector as w

WORD='i64'; WI='v4i64'; WF='v4f64'; MASK256=(1<<256)-1


def encodings(root):
    asm=['.intel_syntax noprefix','.text']; data=bytearray(); lengths=[]
    def emit(line,b):
        asm.append(line);data.extend(b);lengths.append(len(b))
    # Noncommutative operations prevent assembler operand swapping.
    for d,a,b in itertools.product(range(16),repeat=3):
        emit(f'vsubpd ymm{d},ymm{a},ymm{b}',w.rr(1,1,0x5c,d,a,b))
        emit(f'vpcmpgtq ymm{d},ymm{a},ymm{b}',w.rr(2,1,0x37,d,a,b))
    for d,s in itertools.product(range(16),repeat=2):
        for lane in (0,1):
            emit(f'vextractf128 xmm{d},ymm{s},{lane}',w.extract(d,s,lane))
            emit(f'vinsertf128 ymm{d},ymm{d},xmm{s},{lane}',w.insert(d,d,s,lane))
        for count in (0,1,31,32,63,64,127,255):
            emit(f'vpsllq ymm{d},ymm{s},{count}',w.qshift('left',d,s,count))
            emit(f'vpsrlq ymm{d},ymm{s},{count}',w.qshift('logical',d,s,count))
        emit(f'vsqrtpd ymm{d},ymm{s}',w.rr(1,1,0x51,d,None,s))
        emit(f'vpshufd ymm{d},ymm{s},177',w.rr(1,1,0x70,d,None,s,177))
        emit(f'vpermq ymm{d},ymm{s},177',w.rr(3,1,0,d,None,s,177,w=1))
    for r,b,d in itertools.product(range(16),range(16),(-2147483648,-129,-128,-1,0,1,127,128,2147483647)):
        addr=f'YMMWORD PTR [{R64[b]}{d:+}]'
        emit(f'vmovdqu ymm{r},{addr}',w.mem(1,2,0x6f,r,None,b,d))
        emit(f'vmovdqu {addr},ymm{r}',w.mem(1,2,0x7f,r,None,b,d))
    for r,b,idx,scale,d in itertools.product((0,8,15),(4,5,12,13),(1,12,15),(1,2,4,8),(-129,0,127)):
        addr=f'YMMWORD PTR [{R64[b]}+{R64[idx]}*{scale}{d:+}]'
        emit(f'vmovdqu ymm{r},{addr}',w.mem(1,2,0x6f,r,None,b,d,idx,scale))
    for r,d in itertools.product((0,8,15),(-129,0,127)):
        emit(f'vmovdqu ymm{r},YMMWORD PTR [rip{d:+}]',w.mem(1,2,0x6f,r,None,None,d,rip=True))
    emit('vzeroupper',w.ZERO_UPPER)
    (root/'vex.s').write_text('\n'.join(asm)+'\n')
    run(['as','--64','-o','vex.o','vex.s'],root)
    run(['objcopy','-O','binary','-j','.text','vex.o','vex.bin'],root)
    actual=(root/'vex.bin').read_bytes()
    if data!=actual:
        at=next((i for i,(a,b) in enumerate(zip(data,actual)) if a!=b),min(len(data),len(actual)))
        offset=0
        for line,length in zip(asm[2:],lengths):
            if offset+length>at:break
            offset+=length
        raise AssertionError(f'VEX mismatch {line} @ {at}: {bytes(data[offset:offset+length]).hex()} != {actual[offset:offset+length].hex()}')
    return len(lengths),len(data)


def feature_matrix():
    count=0
    for leaf,xsave,osxsave,avx,avx2,xmm,ymm in itertools.product((0,1,6,7,28),*[range(2)]*6):
        ecx=(xsave<<26)|(osxsave<<27)|(avx<<28)
        state=w.VectorState(leaf,ecx,avx2<<5,(xmm<<1)|(ymm<<2))
        expected=w.SPLIT
        if leaf>=1 and xsave and osxsave and avx and xmm and ymm:
            expected=w.AVX2 if leaf>=7 and avx2 else w.AVX
        assert state.mode==expected and state.xgetbv_legal==(leaf>=1 and bool(xsave and osxsave))
        count+=1
    return count


def lanes(n,width=64): return [(n>>i)&((1<<width)-1) for i in range(0,256,width)]
def join(values,width=64): return sum((x&((1<<width)-1))<<(width*i) for i,x in enumerate(values))
def signed(x): return x-(1<<64) if x>>63 else x


def oracle(t,op,a,b,c,extra,lib):
    if op=='vand': return a&b
    if op=='vor': return a|b
    if op=='vxor': return a^b
    if op=='vandnot': return (~a&b)&MASK256
    if op=='vselect': return (a&b)|((~a)&c)
    if op=='vshuffle32':
        q=lanes(a,32);return join([q[base+((extra>>(2*i))&3)] for base in (0,4) for i in range(4)],32)
    if op=='vpermute64':
        q=lanes(a);return join([q[(extra>>(2*i))&3] for i in range(4)])
    if op=='vinsert64':
        q=lanes(a);q[extra]=b&MASK;return join(q)
    if op=='vsplat64': return join([a&MASK]*4)
    if op in ('vreinterpret','vjoin','vsplit'): return a
    if op=='vshift':
        kind,n=extra
        return join([x<<n if kind=='left' else x>>n if kind=='logical' else signed(x)>>n for x in lanes(a)])
    if op=='vreduceadd':
        vals=lanes(a)
        if t==WI:return sum(vals)&MASK
        res=vals[0]
        for x in vals[1:]:res=lib.ref64(0,res,x)
        return res
    if t==WF:
        if op=='vfcmp':
            return join([MASK if lib.ref64(5+fp.PREDICATES.index(extra),x,y) else 0 for x,y in zip(lanes(a),lanes(b))])
        index=('vadd','vsub','vmul','vdiv','vroot').index(op)
        return join([lib.ref64(index,x,y) for x,y in zip(lanes(a),lanes(b))])
    def lane(x,y):
        if op=='vicmp':
            if extra.startswith('s'): x,y=signed(x),signed(y)
            p=extra[-2:]
            return MASK if {'eq':x==y,'ne':x!=y,'lt':x<y,'le':x<=y,'gt':x>y,'ge':x>=y}[p] else 0
        return {'vadd':x+y,'vsub':x-y,'vmul':x*y}[op]
    return join([lane(x,y) for x,y in zip(lanes(a),lanes(b))])


def specs(t):
    for op in pk.BINARY:
        if op!='vdiv' or t==WF:yield op,None
    if t==WF:
        yield 'vroot',None
        for pred in fp.PREDICATES:yield 'vfcmp',pred
    else:
        for pred in pk.INT_PRED:yield 'vicmp',pred
        for kind,n in itertools.product(pk.SHIFT,(0,1,31,32,63,64,65,255)):yield 'vshift',(kind,n)
    for count in (0,27,85,136,177,245,255):yield 'vshuffle32',count
    for count in (0,1,27,57,78,85,108,136,147,177,198,228,245,255):yield 'vpermute64',count
    for lane in range(4):yield 'vinsert64',lane
    for op in ('vselect','vsplat64','vreinterpret','vjoin','vsplit','vreduceadd'):yield op,None


def build(name,t,op,extra,lane):
    # Three separately generated vectors use twelve actual ABI words,
    # including six incoming stack arguments. Each lane is observed.
    body=[]
    def add(expr):
        body.append(expr);return v(len(body)-1)
    def vector(start):
        x=add(unary('vsplat64',t,p(start)))
        for j in (1,2,3):x=add(dict(unary('vinsert64',t,x),word=p(start+j),lane=j))
        return x
    a,b,c=vector(0),vector(4),vector(8)
    if op in pk.BINARY: x=add(binary(op,t,a,b))
    elif op in ('vfcmp','vicmp'):x=add(dict(binary(op,t,a,b),pred=extra))
    elif op=='vshift':x=add(dict(unary(op,t,a),kind=extra[0],count=extra[1]))
    elif op in ('vshuffle32','vpermute64'):x=add(dict(unary(op,t,a),control=extra))
    elif op=='vinsert64':x=add(dict(unary(op,t,a),word=p(4),lane=extra))
    elif op=='vselect':x=add(dict(op=op,type=t,mask=a,yes=b,no=c))
    elif op=='vreinterpret':
        other=WF if t==WI else WI
        x=add(dict(unary(op,other,a),**{'from':t}))
        x=add(dict(unary(op,t,x),**{'from':other}))
    elif op=='vsplat64':x=add(unary(op,t,p(0)))
    elif op=='vjoin':
        lo=add(dict(unary('vsplit',t,a),half=0));hi=add(dict(unary('vsplit',t,a),half=1))
        x=add(dict(op=op,type=t,low=lo,high=hi))
    elif op=='vsplit':
        x=add(dict(unary(op,t,a),half=lane//2))
        x=add(dict(unary('vextract64',w.HALF[t],x),lane=lane%2))
        return fun(name,[WORD]*12,WORD,body,x)
    else:x=add(unary(op,t,a))
    if op=='vreduceadd':
        if t==WF:x=add(unary('bitout','f64',x))
    else:x=add(dict(unary('vextract64',t,x),lane=lane))
    return fun(name,[WORD]*12,WORD,body,x)


def modes(state):
    yield None
    if state.avx:yield w.VectorState(state.max_leaf,state.leaf1_ecx,state.leaf7_ebx&~32,state.xcr0)
    if state.avx2:yield state


def numerical(root,rng,rounds,target):
    lib=oracle_library(root); fs=[fun('main',[],WORD,[bits(WORD,0)],v(0))]
    tests=[]
    for t in (WI,WF):
        for op,extra in specs(t):
            for lane in range(1 if op=='vreduceadd' else 4):
                name=f'wide{len(tests)}'
                fs.append(build(name,t,op,extra,lane));tests.append((name,t,op,extra,lane))
    for mask in range(256):
        lane=mask%4;name=f'wide{len(tests)}'
        fs.append(build(name,WI,'vpermute64',mask,lane));tests.append((name,WI,'vpermute64',mask,lane))
    # C oracle handles real IEEE special values; integer oracles are
    # independent unbounded Python arithmetic with explicit lane masking.
    edge=edge_values('f64')
    special=[0,1,MASK,1<<63,(1<<63)-1,32,63,64]+edge
    cases=[(join([special[(j+i)%len(special)] for i in range(4)]),
            join([special[(2*j+i+3)%len(special)] for i in range(4)]),
            rng.getrandbits(256)) for j in range(len(special))]
    cases += [(rng.getrandbits(256),rng.getrandbits(256),rng.getrandbits(256)) for _ in range(rounds)]
    code=MappedCode(*fp.compile_executable(document(*fs),packed_enabled=True,observation=target))
    checked=0; start=lib.get_mxcsr()
    try:
        # The same operation agrees under every architectural rounding mode.
        for rounding in range(4):
            lib.set_mxcsr(0x1f80|(rounding<<13))
            for name,t,op,extra,lane in tests:
                if rounding and not(t==WF and op in ('vadd','vsub','vmul','vdiv','vroot','vreduceadd')):continue
                f=code.fn(name,params=(C.c_uint64,)*12)
                for a,b,c in cases:
                    res=f(*lanes(a),*lanes(b),*lanes(c))
                    expected=oracle(t,op,a,b,c,extra,lib)
                    if op!='vreduceadd':expected=(expected>>(lane*64))&MASK
                    fp_numeric=t==WF and op in ('vadd','vsub','vmul','vdiv','vroot','vreduceadd')
                    assert (same('f64',res,expected) if fp_numeric else res==expected),(
                        w.target_mode(target),rounding,t,op,extra,lane,hex(a),hex(b),hex(res),hex(expected))
                    checked+=1
    finally:
        lib.set_mxcsr(start);code.close()
    return checked,len(tests)


def wide_loop(name='wide_loop'):
    # Function parameters: iteration count and two low-lane seeds.
    # Both vectors are live through calls and self-edge swaps; cells also
    # exercise initial zero and explicit whole-width stores.
    # On a loop with n>0: (A,B) <- (B+1,A), n <- n-1.
    entry=[unary('vsplat64',WI,p(1)),unary('vsplat64',WI,p(2)),
           load(0),store(0,v(0))]
    loop=[bits(WORD,1),binary('isub',WORD,p(3),v(0)),
          call('plus_one',[v(0)]),unary('vsplat64',WI,v(2)),
          binary('vadd',WI,p(5),v(3)),store(0,p(4))]
    tail=[load(0),binary('vxor',WI,p(3),v(0)),unary('vreduceadd',WI,v(1))]
    return function(name,[WORD]*3,WORD,[block([],entry,jump(1,p(0),v(0),v(1))),
        block([WORD,WI,WI],loop,br(p(3),edge(1,v(1),v(4),p(4)),edge(2,p(5)))),
        block([WI],tail,ret(v(2)))],[WI])


def cfg_campaign(rng,rounds,target):
    leaf=fun('plus_one',[WORD],WORD,[bits(WORD,0),binary('iadd',WORD,p(0),v(0))],v(1))
    main=fun('main',[],WORD,[bits(WORD,0)],v(0))
    code=MappedCode(*cfg.compile_executable(document(main,leaf,wide_loop()),packed_enabled=True,observation=target))
    count=0
    try:
        f=code.fn('wide_loop',params=(C.c_uint64,)*3)
        for n in range(20):
            for _ in range(rounds):
                a,b=rng.getrandbits(64),rng.getrandbits(64)
                x,y=a,b
                for counter in range(n):x,y=(y+1)&MASK,x
                expected=4*(x^y)&MASK
                assert f(n,a,b)==expected,(n,a,b,hex(f(n,a,b)),hex(expected))
                count+=1
    finally:code.close()
    return count


def c_bridge(root,rng,rounds,target):
    # Independent compiler exercises V128 register/stack parameters and
    # i64 register/stack parameters in a function with 32-byte homes.
    # This is intentionally NOT an assertion of V256 SysV ABI support.
    args=['v2i64']*9+[WORD]*7
    fs=[fun('main',[],WORD,[bits(WORD,0)],v(0))]
    for half in (0,1):
        body=[dict(op='vjoin',type=WI,low=p(0),high=p(8)),
              unary('vsplat64',WI,p(15)),binary('vadd',WI,v(0),v(1)),
              dict(unary('vpermute64',WI,v(2)),control=27),
              dict(unary('vsplit',WI,v(3)),half=half)]
        fs.append(fun(f'bridge{half}',args,'v2i64',body,v(4)))
    decl=', '.join(['V']*9+['uint64_t']*7)
    actual=', '.join([f'a[{i}]' for i in range(9)]+[f'words[{i}]' for i in range(7)])
    code='#include <stdint.h>\n#include <string.h>\ntypedef uint64_t V __attribute__((vector_size(16)));\n'
    code+=f'void bridge(void *f,const uint64_t *bits,const uint64_t *words,uint64_t *out){{V a[9];memcpy(a,bits,144);V r=((V (*)({decl}))f)({actual});memcpy(out,&r,16);}}\n'
    (root/'bridge.c').write_text(code)
    path=root/'bridge.so'
    run(['cc','-O2','-msse2','-shared','-fPIC','bridge.c','-o','bridge.so'],root)
    lib=C.CDLL(str(path));lib.bridge.argtypes=[C.c_void_p,C.POINTER(C.c_uint64),C.POINTER(C.c_uint64),C.POINTER(C.c_uint64)];lib.bridge.restype=None
    mapped=MappedCode(*fp.compile_executable(document(*fs),packed_enabled=True,observation=target))
    count=0
    try:
        for _ in range(rounds):
            vbits=[rng.getrandbits(64) for _ in range(18)]
            words=[rng.getrandbits(64) for _ in range(7)]
            expected=[(x+words[-1])&MASK for x in (*vbits[:2],*vbits[-2:])][::-1]
            for half in (0,1):
                out=(C.c_uint64*2)()
                lib.bridge(mapped.base+mapped.placements[f'bridge{half}'],
                           (C.c_uint64*18)(*vbits),(C.c_uint64*7)(*words),out)
                assert list(out)==expected[half*2:half*2+2],(half,list(out),expected)
                count+=1
    finally:mapped.close()
    return count


def example():
    return document(function('main',[],WORD,[
        block([], [bits(WI,join([3,5,7,11])),bits(WI,join([1,2,6,7])),
                   binary('vadd',WI,v(0),v(1)),store(0,v(2))],jump(1,v(2))),
        block([WI],[load(0),dict(unary('vextract64',WI,p(0)),lane=0),
                   dict(unary('vextract64',WI,v(0)),lane=1),
                   unary('vreduceadd',WI,v(0))],ret(v(3)))],[WI]))


def negatives():
    good=example();count=0
    def bad(mutate):
        nonlocal count
        doc=copy.deepcopy(good);mutate(doc['functions'][0])
        try:cfg.compile_executable(doc,packed_enabled=True)
        except (ValueError,TypeError,KeyError):count+=1
        else:raise AssertionError(('accepted bad wide source',doc))
    bad(lambda f:f['params'].append(WI))
    bad(lambda f:f.update(result=WI))
    bad(lambda f:f['blocks'][0]['body'][0].update(bits=1<<256))
    bad(lambda f:f['blocks'][0]['body'][0].update(type=WF))
    bad(lambda f:f['blocks'][0]['body'][2].update(op='vdiv'))
    bad(lambda f:f['blocks'][0]['body'][2].update(op='vfcmp',pred='eq'))
    bad(lambda f:f['blocks'][1]['body'][1].update(lane=4))
    bad(lambda f:f['blocks'][1]['body'][1].update(lane=-1))
    bad(lambda f:f['blocks'][1]['params'].__setitem__(0,WF))
    bad(lambda f:f['cells'].__setitem__(0,'v2i64'))
    bad(lambda f:f['blocks'][0]['body'][2].update(op='vjoin',low=v(0),high=v(1)))
    bad(lambda f:f['blocks'][1]['body'][1].update(op='vshift',kind='left',count=256))
    for probe in (lambda:cfg.compile_executable(good),
                  lambda:w.vex_prefix(0,1,1,0,0,0,0,0),
                  lambda:w.vex_prefix(1,1,1,0,16,0,0,0),
                  lambda:w.vex_prefix(1,1,1,0,0,2,0,0),
                  lambda:w.extract(1,2,2),lambda:w.insert(1,2,3,2),
                  lambda:w.qshift('arithmetic',1,2,0),
                  lambda:w.read(-16),lambda:w.write(0),lambda:w.target_mode('avx2'),
                  lambda:w.mem(1,2,0x6f,1,None,5,1<<31),
                  lambda:w.mem(1,2,0x6f,1,None,5,0,4),
                  lambda:w.VectorState(7,-1,32,6),lambda:fp.classify([WI])):
        try:probe()
        except (ValueError,TypeError,KeyError):count+=1
        else:raise AssertionError('malformed wide encoding accepted')
    return count


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--seed',type=int)
    parser.add_argument('--rounds',type=int,default=128)
    parser.add_argument('--corpus',type=Path)
    parser.add_argument('--grow',action='store_true')
    parser.add_argument('--replay',action='store_true')
    args=parser.parse_args()
    require(1<=args.rounds<=4096,'invalid rounds')
    require(not(args.grow or args.replay) or args.corpus is not None,'corpus required')
    if platform.machine().lower() not in ('x86_64','amd64'):raise SystemExit('BLOCKED: AMD64 required')
    if args.corpus:
        args.corpus.mkdir(parents=True,exist_ok=True)
        next_seed=args.corpus/'next-seed'
        if args.replay:
            for path in sorted(args.corpus.glob('*.failure.json')):
                old=json.loads(path.read_text())
                print(f"REPLAY {old['seed']}",flush=True)
                subprocess.run([sys.executable,'-B',__file__,'--seed',str(old['seed']),'--rounds',str(old['rounds'])],check=True)
                path.rename(path.with_suffix('.replayed.json'))
    seed=args.seed if args.seed is not None else int(next_seed.read_text()) if args.corpus and next_seed.exists() else 480048
    rng=random.Random(seed);report={'seed':seed,'rounds':args.rounds,'modes':{}}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);count,nbytes=encodings(root);report.update(encodings=count,encoding_bytes=nbytes)
            print(f'PASS GNU as {count} VEX instruction encodings ({nbytes} bytes)',flush=True)
            report['feature_matrix']=feature_matrix();print(f"PASS {report['feature_matrix']} synthetic CPUID/XCR0 combinations",flush=True)
            host=w.host_state();print(f'CPUID/XCR0 observed: {host.mode} xcr0={host.xcr0:#x}',flush=True)
            for target in modes(host):
                mode=w.target_mode(target)
                # Reuse identical seed for exact cross-mode input parity.
                n,f=numerical(root,random.Random(seed),args.rounds,target)
                g=cfg_campaign(random.Random(seed),args.rounds,target)
                abi=c_bridge(root,random.Random(seed),args.rounds,target)
                image,_=cfg.compile_executable(example(),packed_enabled=True,observation=target)
                execute(root/('example-'+mode),image,42)
                report['modes'][mode]={'numerical':n,'functions':f,'cfg':g,'abi':abi,'elf_bytes':len(image)}
                print(f'PASS {mode}: {n} lane/rounding checks, {g} CFG cell/phi checks, {abi} independent C ABI checks, ELF {len(image)} bytes exit 42',flush=True)
            for mode in (w.AVX,w.AVX2):
                if mode not in report['modes']:print(f'BLOCKED {mode}: host feature gate',flush=True)
            report['reject']=negatives();print(f"PASS {report['reject']} malformed source/encoding rejections",flush=True)
    except Exception as exc:
        if args.corpus:(args.corpus/f'{seed}.failure.json').write_text(json.dumps({**report,'error':str(exc)},indent=2))
        raise
    if args.corpus:
        (args.corpus/f'{seed}.pass.json').write_text(json.dumps(report,indent=2))
        if args.grow:
            pending=next_seed.with_suffix('.tmp');pending.write_text(str(seed+args.rounds));pending.replace(next_seed)
    return 0


if __name__=='__main__':raise SystemExit(main())

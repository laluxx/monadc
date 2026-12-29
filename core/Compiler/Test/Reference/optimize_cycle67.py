#!/usr/bin/env python3
"""Cycle 67: stack / global GPR / split-cache actual AMD64 comparison."""
import ctypes as C
import json
import random
import platform
import signal
import struct
import subprocess
import tempfile
from pathlib import Path
from optimize_cycle64 import (cfg,fp,p,v,bits,word,call,block,function,edge,jump,br,ret,
    load,store,document,entry_stub,MappedCode,WORD,MASK,checked,chain,diamond,loop,swaps)
from optimize_cycle65 import serial_arithmetic
from StaticLink import link_objects,read_contracts
import WordRegisters as wr


def movabs(reg,value):
    return fp.rex(1,b=reg)+bytes([0xb8+(reg&7)])+struct.pack('<Q',value)


def push(reg):return (b'\x41' if reg>=8 else b'')+bytes([0x50+(reg&7)])
def pop(reg):return (b'\x41' if reg>=8 else b'')+bytes([0x58+(reg&7)])


def clobber():
    # Deliberately hostile but SysV-conforming direct callee.
    return b'\x48\x89\xe0\x83\xe0\x0f\x83\xf8\x08\x74\x06\xb8\xef\xbe\xad\xde\xc3'+movabs(10,0xdeadbeefdeadbeef)+movabs(11,0xfedcba9876543210)+b'\x48\x8d\x47\x07\xc3'


def preservation_wrapper(target,arity):
    """Call with sentinel values in EVERY SysV nonvolatile GPR."""
    regs=wr.BANK;values=[0x9a8b7c6d5e4f3210+i for i in range(len(regs))]
    code=bytearray(b''.join(push(r) for r in regs))
    for r,value in zip(regs,values):code.extend(movabs(r,value))
    tail=max(0,arity-6);reserve=(tail*8+15)&~15
    code.extend(fp.stack_adjust(reserve,True))
    for i in range(tail):
        code.extend(fp.word_mem(True,0,4,8+8*len(regs)+reserve+8*i)+fp.word_mem(False,0,4,8*i))
    field=len(code)+1;code.extend(b'\xe8\0\0\0\0')
    code.extend(fp.stack_adjust(reserve,False))
    branches=[]
    for r,value in zip(regs,values):
        code.extend(movabs(2,value)+fp.rex(1,2,b=r)+b'\x39'+fp.modrm(3,2,r))
        code.extend(b'\x75\0');branches.append(len(code)-1)
    code.extend(b'\xeb\0');good=len(code)-1;bad=len(code)
    code.extend(movabs(0,0x1234fedcdeadbeef))
    epilogue=len(code)
    for position in branches:code[position]=bad-position-1
    code[good]=epilogue-good-1
    code.extend(b''.join(pop(r) for r in reversed(regs))+b'\xc3')
    return bytes(code),[(field,target)]


def pressure():
    # Keep 12 persistent inputs and 18 temporaries live together.
    # The hot global homes exhaust all five callee-preserved colors;
    # remaining homes must actually evict dirty cache entries.
    body=[]
    for i in range(18):body.append(word('iadd',p(i%12),p((i+1)%12)))
    # Revisit the pressure homes in a non-stack order, then cross CALL.
    order=[3,8,2,13,5,11,0,17,7,9,15,4,1,16,6,12,10,14]
    acc=v(order[0])
    for i in order[1:]:
        result=v(len(body));body.append(word('ixor',acc,v(i)));acc=result
    result=v(len(body));body.append(call('clobber',[p(11)]))
    tail=v(len(body));body.append(word('iadd',acc,result));acc=tail
    for _ in range(3):
        for i in range(12):
            result=v(len(body));body.append(word('iadd',acc,p(i)));acc=result
    return function('pressure',[WORD]*12,WORD,[block([],body,ret(acc))])


def pressure_oracle(args):
    vs=[(args[i%12]+args[(i+1)%12])&MASK for i in range(18)]
    a=0
    for x in vs:a^=x
    return (a+args[11]+7+3*sum(args))&MASK


def recursive():
    return function('recursive',[WORD,WORD],WORD,[
        block([],[],br(p(0),edge(1,p(0),p(1)),edge(2,p(1)))),
        block([WORD,WORD],[bits(WORD,1),word('isub',p(2),v(0)),
              word('iadd',p(3),p(0)),call('recursive',[v(1),v(2)]),
              word('ixor',v(3),p(3)),word('iadd',v(4),p(3))],ret(v(5))),
        block([WORD],[],ret(p(2))) ])


def recursive_oracle(n,a):
    if n==0:return a
    return ((recursive_oracle(n-1,(a+n)&MASK)^a)+a)&MASK


def random_graphs():
    rng=random.Random(6700);out=[]
    for i in range(90):
        n=rng.randrange(4,12);blocks=[];spec=[]
        for j in range(n):
            params=[] if j==0 else [WORD]*3
            a=p(1) if j==0 else p(4)
            b=p(2) if j==0 else p(5)
            c=p(3) if j==0 else p(6)
            ops=[]
            for k in range(9):ops.append(word(rng.choice(('iadd','isub','ixor','imul','iand','ior')),a,b));a,b=b,v(k)
            ops.append(word('iadd',a,c));a=v(9)
            # A call uses arbitrary volatile registers. Global homes must survive.
            ops.append(call('clobber',[b]));ops.append(word('iadd',a,v(10)))
            targets=(j+1,min(n-1,j+2))
            term=ret(v(11)) if j==n-1 else br(p(0),edge(targets[0],v(11),a,b),edge(targets[1],b,v(11),a))
            blocks.append(block(params,ops,term))
        out.append(function('random'+str(i),[WORD]*4,WORD,blocks))
    return out


def executable(functions,mode):
    external=dict(name='clobber',params=[WORD],result=WORD)
    docs=dict(functions=functions,externals=[external])
    fs,signatures=cfg.check_module(docs)
    objects=[];contracts={};sizes={};stats={};memops={}
    for f in fs:
        st={}
        code,refs,calls=cfg.compile_function(f,signatures,allocate_words=mode!='stack',
            cache_words=mode=='cache',word_stats=st)
        objects.append(fp.canonical_object(f.name,code,refs))
        contracts[f.name]=fp.object_contract(len(f.params),calls,refs)
        sizes[f.name]=len(code);stats[f.name]=st
        if f.name in ('pressure','serial'):
            import shutil
            if shutil.which('objdump'):
                with tempfile.NamedTemporaryFile() as binary:
                    binary.write(code);binary.flush()
                    out=subprocess.check_output(['objdump','-D','-b','binary','-m','i386:x86-64','--no-show-raw-insn',binary.name],text=True)
                    memops[f.name]=sum('(%rbp)' in line or '(%rsp)' in line for line in out.splitlines())
    objects.append(fp.canonical_object('clobber',clobber(),[]));contracts['clobber']=dict(arity=1,calls={})
    # Fixed generated wrapper is itself a real linked SYSV caller.
    for target,arity in [('pressure',12),('recursive',2),('swaps',3)]:
        code,refs=preservation_wrapper(target,arity);name='preserve_'+target
        objects.append(fp.canonical_object(name,code,refs));contracts[name]=dict(arity=arity,calls={target:arity})
    # The wrapper copies stack arguments from its original incoming area.
    image,layout=link_objects(objects,'main',read_contracts(contracts))
    return MappedCode(image,layout),sizes,stats,memops


def differential():
    fs=[entry_stub(),serial_arithmetic(),chain(128),diamond(),loop(),swaps(),pressure(),recursive()]+random_graphs()
    maps=[];sizes={};stats={};memops={}
    for mode in ('stack','global','cache'):
        mapped,sizes[mode],stats[mode],memops[mode]=executable(fs,mode);maps.append(mapped)
    rng=random.Random(67);cases=0;saves=0
    try:
        for i in range(100):
            args=[rng.getrandbits(64) for _ in range(12)]
            expected=pressure_oracle(args)
            for m in maps:
                assert m.fn('pressure',params=(C.c_uint64,)*12)(*args)==expected;cases+=1
                assert m.fn('preserve_pressure',params=(C.c_uint64,)*12)(*args)==expected;saves+=1
            n=i%12;a=args[0]
            expected=recursive_oracle(n,a)
            for m in maps:
                assert m.fn('recursive',params=(C.c_uint64,)*2)(n,a)==expected;cases+=1
                assert m.fn('preserve_recursive',params=(C.c_uint64,)*2)(n,a)==expected;saves+=1
                assert m.fn('preserve_swaps',params=(C.c_uint64,)*3)(n,17,39)==(39 if n%2 else 17);saves+=1
                assert m.fn('loop',params=(C.c_uint64,)*2)(n,a)==(a+n)&MASK;cases+=1
        for f in fs[8:]:
            funs=[m.fn(f['name'],params=(C.c_uint64,)*4) for m in maps]
            for i in range(32):
                args=[i%2]+[rng.getrandbits(64) for _ in range(3)]
                expected=funs[0](*args)
                for fn in funs[1:]:assert fn(*args)==expected;cases+=1
        for m in maps:
            assert m.fn('serial')()==500500;cases+=1
            assert m.fn('chain')()==128*129//2;cases+=1
    finally:
        for m in maps:m.close()
    assert stats['global']['pressure']['residents']==5
    assert stats['cache']['pressure']['evictions']>0 and stats['cache']['pressure']['writebacks']>0
    assert sizes['global']['serial']<sizes['stack']['serial']
    assert all(x['residents']==0 for x in stats['stack'].values())
    aggregate={mode:sum(sizes[mode].values()) for mode in sizes}
    return dict(cpu_comparisons=cases,callee_save_checks=saves,
        serial_text={m:sizes[m]['serial'] for m in sizes},module_text=aggregate,frame_memory_instructions=memops,
        pressure={m:stats[m]['pressure'] for m in stats},
        cache_totals={key:sum(s[key] for s in stats['cache'].values()) for key in ('hits','evictions','writebacks','fills')})


def random_cache():
    """Execute cache movements directly with independent memory semantics."""
    rng=random.Random(771);runs=0;evictions=0;spills=0
    class TinyFrame:
        types=(WORD,)*8
        def offset(self,i):return -8*(i+1)
    frame=TinyFrame()
    for trial in range(160):
        cache=wr.SpillCache(frame,{})
        homes=[frame.offset(i) for i in range(8)]
        values={off:rng.getrandbits(64) for off in homes}
        code=bytearray(b'\x55\x48\x89\xe5'+fp.stack_adjust(64,True))
        for off,x in values.items():code.extend(movabs(0,x)+fp.word_mem(False,0,5,off))
        for i in range(100):
            off=rng.choice(homes)
            cache.future=set(rng.sample(homes,rng.randrange(1,9)))
            if i%13==0:
                code.extend(cache.flush())
                code.extend(movabs(10,123)+movabs(11,456))
            if rng.randrange(3)==0:
                x=rng.getrandbits(64);values[off]=x
                code.extend(movabs(0,x)+cache.write(off,0))
            else:
                code.extend(cache.read(off,0))
                code.extend(movabs(2,values[off])+b'\x48\x39\xd0')
                # Immediate failure with diagnostic return value, no unsafe trap.
                code.extend(b'\x74\x07\xb8\x01\x00\x00\x00\xc9\xc3')
            runs+=1
        code.extend(cache.flush())
        for off,x in values.items():
            code.extend(fp.word_mem(True,0,5,off)+movabs(2,x)+b'\x48\x39\xd0\x74\x07\xb8\x01\x00\x00\x00\xc9\xc3')
        code.extend(b'\x31\xc0\xc9\xc3')
        obj=fp.canonical_object('main',bytes(code),[])
        image,layout=link_objects([obj],'main',read_contracts({'main':dict(arity=0,calls={})}))
        mapped=MappedCode(image,layout)
        try:assert mapped.fn('main')()==0,trial
        finally:mapped.close()
        evictions+=cache.evictions;spills+=cache.writebacks
    return dict(random_cache_operations=runs,random_cache_evictions=evictions,random_cache_writebacks=spills)


def traps():
    # Call/quotient traps must not be deleted or moved by cache residency.
    f=function('main',[],WORD,[block([], [bits(WORD,1),bits(WORD,0),word('isdiv',v(0),v(1))],ret(v(2)))])
    fs,sigs=checked(f);count=0
    with tempfile.TemporaryDirectory() as d:
        for mode in (False,True):
            code,refs,calls=cfg.compile_function(fs[0],sigs,allocate_words=mode)
            obj=fp.canonical_object('main',code,refs)
            image,_=link_objects([obj],'main',read_contracts({'main':fp.object_contract(0,calls,refs)}))
            path=Path(d)/'program';path.write_bytes(image);path.chmod(0o700)
            assert subprocess.run([path],cwd=d).returncode==-signal.SIGFPE;count+=1
    return count


def rejection():
    f=checked(pressure(),function('clobber',[WORD],WORD,[block([],[],ret(p(0)))]))[0][0]
    frame=cfg.frame_plan(f);home=frame.offset(0)
    invalid=[{home:0},{home:10},{home:3,frame.offset(1):3},{-frame.size-8:12}]
    assert all(not wr.valid_plan(frame,x) for x in invalid)
    mixed=function('mixed',[WORD,'f64'],WORD,[block([],[],ret(p(0)))])
    funcs,_=checked(mixed);mf=cfg.frame_plan(funcs[0])
    assert wr.plan(funcs[0],mf,None) is None
    return len(invalid)+1

if __name__=='__main__':
    assert platform.machine() in ('x86_64','AMD64')
    print(json.dumps({**differential(),**random_cache(),'traps':traps(),'rejections':rejection()},sort_keys=True))

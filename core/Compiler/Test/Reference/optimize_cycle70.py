#!/usr/bin/env python3
"""Cycle 70: packed qword arithmetic, BMI feature admission and real CPU."""
import ctypes as C
import itertools
import json
import mmap
import os
import random
import resource
import signal
import subprocess
import tempfile
from pathlib import Path
from optimize_cycle64 import (cfg,fp,p,v,bits,word,block,function,ret,entry_stub,MappedCode,WORD,MASK)
from StaticLink import link_objects,read_contracts,LinkError
import BMI as bmi
import QwordVector as q
import MagicDivide as magic

def fixture(t,op,constant=None,explicit=False):
    name=t+'_'+op+(''+str(constant) if constant is not None else '')+('_explicit' if explicit else '')
    body=[dict(op='pload',type=t,base=p(0))]
    if constant is None:
        body.append(dict(op='pload',type=t,base=p(1)))
        body.append(dict(op=op,type=t,left=v(0),right=v(1)))
    elif explicit:
        body.append(dict(op='vqdivconst',type=t,kind=q.DIV[op],arg=v(0),divisor=constant))
    else:
        body.append(bits(t,constant))
        body.append(dict(op='copy',arg=v(1)))
        body.append(dict(op=op,type=t,left=v(0),right=v(2)))
    value=v(len(body)-1)
    body.extend([dict(op='pstore',type=t,base=p(2),value=value),bits(WORD,0)])
    return function(name,['ptr','ptr','ptr'],WORD,[block([],body,ret(v(len(body)-1)))])

def bmi_fixture(op):
    expr=word(op,p(0),p(1)) if op in bmi.SHIFT else dict(op=op,type=WORD,arg=p(0))
    return function(op,[WORD,WORD],WORD,[block([],[expr],ret(v(0)))])

def idiom_fixture(op):
    body=[bits(WORD,0 if op=='ilowbit' else 1)]
    body.append(word('isub',v(0),p(0)) if op=='ilowbit' else word('isub',p(0),v(0)))
    body.append(word('ixor' if op=='imasklowbit' else 'iand',v(1),p(0)))
    return function('idiom_'+op,[WORD,WORD],WORD,[block([],body,ret(v(2)))])

def clear_isolated():
    return function('clear_isolated',[WORD,WORD],WORD,[block([],[
        bits(WORD,0),word('isub',v(0),p(0)),word('iand',p(0),v(1)),word('isub',p(0),v(2))],ret(v(3)))])

def cases():
    cases=[]
    for t,n in q.LANES.items():
        divisors=[q.pack([3,7,5,17][:n]),q.pack([MASK-2,1<<63,2,15][:n]),
                  q.pack([8]*n),q.pack([MASK-7]*n),q.pack([1]*n),q.pack([1<<63]*n)]
        for op in (*q.DIV,*q.SHIFT):
            cases.append((t,op,None,False))
            if op in q.DIV:
                for d in divisors:
                    cases.extend([(t,op,d,False),(t,op,d,True)])
        for op in q.DIV:
            for d in (q.pack([1]*(n-1)+[0]),q.pack([1]*(n-1)+[MASK])):
                cases.append((t,op,d,True))
    return cases

def name(case):return fixture(*case)['name']

def compile_program(cases,mode,allocation,b1,b2):
    docs=[entry_stub(),*(fixture(*c) for c in cases),*(bmi_fixture(op) for op in (*bmi.SHIFT,*bmi.LOW)),*(idiom_fixture(op) for op in bmi.LOW),clear_isolated()]
    checked,sigs=cfg.check_module(dict(functions=docs),packed_enabled=True,wide_abi=mode!=fp.wide.SPLIT)
    objs=[];contracts={};codes={}
    for f in checked:
        code,refs,calls=cfg.compile_function(f,sigs,mode,allocate_vectors=allocation!='stack',
                     allocate_words=allocation!='stack',cache_words=allocation=='cache',bmi1=b1,bmi2=b2)
        objs.append(fp.canonical_object(f.name,code,refs));codes[f.name]=code
        contracts[f.name]=fp.object_contract(len(f.params),calls,refs)
    image,layout=link_objects(objs,'main',read_contracts(contracts))
    return MappedCode(image,layout),codes

def independent(op,a,b):
    if op in q.SHIFT:
        if op=='vqshl':return (a<<b)&MASK if b<64 else 0
        if op=='vqlshr':return a>>b if b<64 else 0
        return ((a if a<1<<63 else a-(1<<64))>>min(b,64))&MASK
    signed=op in ('vqsdiv','vqsrem')
    x=a-(1<<64) if signed and a>=1<<63 else a
    y=b-(1<<64) if signed and b>=1<<63 else b
    if y==0 or signed and x==-(1<<63) and y==-1:return None
    d=abs(x)//abs(y)
    if (x<0)!=(y<0):d=-d
    return (x-y*d if op.endswith('rem') else d)&MASK

def run_trap(fn,a,b,n):
    # Shared output mapping proves no earlier lane is published when the
    # last lane faults. The child disables core dumps before execution.
    with mmap.mmap(-1,n*8) as output:
        out=(C.c_uint64*n).from_buffer(output)
        for i in range(n):out[i]=0x123456789abcdef0
        pid=os.fork()
        if pid==0:
            resource.setrlimit(resource.RLIMIT_CORE,(0,0))
            fn(a,b,out)
            os._exit(88)
        _,status=os.waitpid(pid,0)
        assert os.WIFSIGNALED(status) and os.WTERMSIG(status)==signal.SIGFPE,status
        assert list(out)==[0x123456789abcdef0]*n
        del out

def assemble(instruction):
    with tempfile.TemporaryDirectory() as d:
        path=Path(d);(path/'test.s').write_text('.text\n'+instruction+'\n')
        subprocess.run(['as','--64',str(path/'test.s'),'-o',str(path/'test.o')],check=True)
        subprocess.run(['objcopy','-O','binary','-j','.text',str(path/'test.o'),str(path/'test.bin')],check=True)
        return (path/'test.bin').read_bytes()

def encodings():
    names=['rax','rcx','rdx','rbx','rsp','rbp','rsi','rdi',*[f'r{i}' for i in range(8,16)]]
    count=0
    mnem={'ishl':'shlx','iashr':'sarx','ilshr':'shrx','ilowbit':'blsi','iclearlowbit':'blsr','imasklowbit':'blsmsk'}
    for op in mnem:
        for dst,src in itertools.product((0,5,8,15),(0,4,9,13)):
            for cnt in ((1,10) if op in bmi.SHIFT else (None,)):
                args=f'%{names[src]},%{names[dst]}'
                if cnt is not None:args=f'%{names[cnt]},'+args
                assert bmi.encode(op,dst,src,cnt)==assemble(mnem[op]+' '+args),(op,dst,src,cnt)
                count+=1
        for dst in (1,12):
            cnt=14 if op in bmi.SHIFT else None
            args='-129(%r13,%r12,8),%'+names[dst]
            if cnt is not None:args='%r14,'+args
            assert bmi.encode(op,dst,(13,-129,12,8),cnt)==assemble(mnem[op]+' '+args)
            count+=1
    for l in (0,1):
        r='ymm' if l else 'xmm'
        for opcode,m in ((71,'vpsllvq'),(69,'vpsrlvq')):
            assert fp.wide.rr(2,1,opcode,0,0,15,wide=l,w=1)==assemble(f'{m} %{r}15,%{r}0,%{r}0')
            count+=1
    return count

def negative():
    n=0
    for expr,types in [
        (dict(op='vqudiv',type='v2f64',left=p(0),right=p(1)),['v2f64']*2),
        (dict(op='vqashr',type='v2i64',left=p(0),right=p(1)),['v2i64','v4i64']),
        (dict(op='vqdivconst',type='v2i64',kind='isdiv',arg=p(0),divisor=1<<128),['v2i64']),
        (dict(op='vqdivconst',type='v2i64',kind='bad',arg=p(0),divisor=1),['v2i64'])]:
        try:fp.check_expr(expr,types,[],{});assert False
        except LinkError:n+=1
    for off in (0,16,-8,-24,-1048592,True,fp.va.Resident((1,),-16)):
        try:q.home(off,'v2i64');assert False
        except LinkError:n+=1
    return n

def hot_qword(mode):
    t='v4i64';body=[]
    def add(expr):
        result=v(len(body));body.append(expr);return result
    a=add(dict(op='pload',type=t,base=p(0)))
    b=add(dict(op='pload',type=t,base=p(1)))
    total=add(bits(WORD,0))
    for i in range(28):
        x=add(dict(op='vextract64',type=t,arg=a,lane=i%4));total=add(word('ixor',total,x))
    result=add(dict(op='vqashr',type=t,left=a,right=b))
    for i in range(28):
        x=add(dict(op='vextract64',type=t,arg=a,lane=i%4));total=add(word('iadd',total,x))
    add(dict(op='pstore',type=t,base=p(2),value=result))
    source=function('hot_qword',['ptr']*3,WORD,[block([],body,ret(total))])
    fs,sigs=cfg.check_module(dict(functions=[entry_stub(),source]),packed_enabled=True,wide_abi=mode!=fp.wide.SPLIT)
    objs=[];contracts={}
    for f in fs:
        stats={};code,refs,calls=cfg.compile_function(f,sigs,mode,word_stats=stats)
        if f.name=='hot_qword':assert stats['pairs']>=1 and stats['sync']>=1,stats
        objs.append(fp.canonical_object(f.name,code,refs));contracts[f.name]=fp.object_contract(len(f.params),calls,refs)
    image,layout=link_objects(objs,'main',read_contracts(contracts))
    mapped=MappedCode(image,layout)
    try:
        rng=random.Random(700071);arr=C.c_uint64*4
        fn=mapped.fn('hot_qword',params=(C.POINTER(C.c_uint64),)*3)
        for _ in range(128):
            a=[rng.getrandbits(64) for i in range(4)];b=[rng.randrange(128) for i in range(4)]
            expected=(a[0]^a[1]^a[2]^a[3])+7*sum(a)
            out=arr();assert fn(arr(*a),arr(*b),out)==expected&MASK
            assert list(out)==[independent('vqashr',x,y) for x,y in zip(a,b)]
        return 128*5
    finally:mapped.close()

def executable_case(mode):
    observation={fp.wide.SPLIT:None,fp.wide.AVX:fp.wide.VectorState(7,0x1c000000,0,6),
                 fp.wide.AVX2:fp.wide.VectorState(7,0x1c000000,32,6)}[mode]
    t='v4i64';body=[bits(t,q.pack([100,124,80,336])),bits(t,q.pack([8]*4)),
                    dict(op='vqudiv',type=t,left=v(0),right=v(1)),
                    dict(op='vextract64',type=t,arg=v(2),lane=3)]
    source=function('main',[],WORD,[block([],body,ret(v(3)))])
    image,_=cfg.compile_executable(dict(functions=[source]),packed_enabled=True,observation=observation)
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/'cycle70';path.write_bytes(image);path.chmod(0o700)
        assert subprocess.run([str(path)]).returncode==42
    return 1

def baseline_compare(mode,case):
    f=fixture(*case);f=dict(name=f['name'],params=f['params'],result=f['result'],
                                body=f['blocks'][0]['body'],return_=f['blocks'][0]['term']['arg'])
    f['return']=f.pop('return_')
    main=dict(name='main',params=[],result=WORD,body=[bits(WORD,0)],**{'return':v(0)})
    observation={fp.wide.SPLIT:None,fp.wide.AVX:fp.wide.VectorState(7,0x1c000000,0,6),
                 fp.wide.AVX2:fp.wide.VectorState(7,0x1c000000,32,6)}[mode]
    objs,contracts,_=fp.compile_objects_baseline(dict(functions=[main,f]),packed_enabled=True,observation=observation)
    image,layout=link_objects(objs,'main',contracts)
    mapped=MappedCode(image,layout)
    try:
        n=q.LANES[case[0]];arr=C.c_uint64*n;op=case[1];d=case[2]
        a=[42,1024,1<<63,MASK][:n];b=q.unpack(d,n) if d is not None else [3,7,9,65][:n]
        expected=[independent(op,x,y) for x,y in zip(a,b)]
        assert None not in expected
        out=arr();fn=mapped.fn(f['name'],params=(C.POINTER(C.c_uint64),)*3)
        assert fn(arr(*a),arr(*b),out)==0 and list(out)==expected
        return n
    finally:mapped.close()

def main():
    state=fp.wide.host_state()
    assert fp.wide.VectorState(7,0,264,0).bmi1 and fp.wide.VectorState(7,0,264,0).bmi2
    assert not fp.wide.VectorState(6,0,264,0).bmi1 and not fp.wide.VectorState(6,0,264,0).bmi2
    modes=[fp.wide.SPLIT]+([fp.wide.AVX] if state.avx else [])+([fp.wide.AVX2] if state.avx2 else [])
    all_cases=cases();rng=random.Random(700070);checked=traps=0
    edges=[0,1,2,3,7,8,31,32,63,64,65,127,128,1<<63,MASK-1,MASK]
    for mode in modes:
        for allocation in ('stack','global','cache'):
            for b1,b2 in [(False,False)]+([(state.bmi1,state.bmi2)] if state.bmi1 or state.bmi2 else []):
                mapped,codes=compile_program(all_cases,mode,allocation,b1,b2)
                try:
                    for case in all_cases:
                        t,op,d,_=case;n=q.LANES[t];arr=C.c_uint64*n
                        fn=mapped.fn(name(case),params=(C.POINTER(C.c_uint64),)*3)
                        for i in range(56):
                            a=[rng.choice(edges) if i<28 else rng.getrandbits(64) for j in range(n)]
                            b=q.unpack(d,n) if d is not None else [rng.choice(edges) if op in q.SHIFT or i<28 else rng.getrandbits(64) for j in range(n)]
                            expected=[independent(op,x,y) for x,y in zip(a,b)]
                            assert expected==[q.model(op,x,y) for x,y in zip(a,b)]
                            if None in expected:continue
                            out=arr();assert fn(arr(*a),arr(*b),out)==0
                            assert list(out)==expected,(mode,allocation,case,a,b,list(out),expected)
                            checked+=n
                        if op in q.DIV and (d is None or any(x==0 for x in q.unpack(d,n))):
                            b=[1]*(n-1)+[0] if d is None else q.unpack(d,n)
                            run_trap(fn,arr(*([42]*n)),arr(*b),n);traps+=1
                        if op in ('vqsdiv','vqsrem') and (d is None or q.unpack(d,n)[-1]==MASK):
                            b=[1]*(n-1)+[MASK] if d is None else q.unpack(d,n)
                            run_trap(fn,arr(*([42]*(n-1)+[1<<63])),arr(*b),n);traps+=1
                    clear=mapped.fn('clear_isolated',params=(C.c_uint64,C.c_uint64))
                    if b1:assert bmi.encode('iclearlowbit',0,0) in codes['clear_isolated']
                    for a in edges:
                        assert clear(a,0)==a&(a-1);checked+=1
                    for op in (*bmi.SHIFT,*bmi.LOW):
                        f=mapped.fn(op,params=(C.c_uint64,C.c_uint64))
                        for a,b in itertools.product(edges,edges):
                            k=b&63
                            result={'ishl':lambda:(a<<k)&MASK,'ilshr':lambda:a>>k,'iashr':lambda:((a if a<1<<63 else a-(1<<64))>>k)&MASK,
                                    'ilowbit':lambda:a&-a,'iclearlowbit':lambda:a&(a-1),'imasklowbit':lambda:(a^(a-1))&MASK}[op]()
                            assert f(a,b)==result,(op,a,b,result)
                            checked+=1
                        if op in bmi.SHIFT and b2:assert bmi.encode(op,0,0,1) in codes[op]
                        if op in bmi.LOW:
                            if b1:
                                assert bmi.encode(op,0,0) in codes[op]
                                assert bmi.encode(op,0,0) in codes['idiom_'+op]
                            idiom=mapped.fn('idiom_'+op,params=(C.c_uint64,C.c_uint64))
                            for a in edges:
                                assert idiom(a,0)==f(a,0)
                                checked+=1
                finally:mapped.close()
    for mode in modes:
        checked+=hot_qword(mode)+executable_case(mode)
        for case in all_cases:
            if case[2] is not None and (0 in q.unpack(case[2],q.LANES[case[0]]) or MASK in q.unpack(case[2],q.LANES[case[0]])):continue
            checked+=baseline_compare(mode,case)
    print(json.dumps(dict(cycle=70,cpu_comparisons=checked,faults=traps,gnu_encodings=encodings(),negative=negative(),
                          modes=modes,host_bmi1=state.bmi1,host_bmi2=state.bmi2),indent=2))
if __name__=='__main__':main()

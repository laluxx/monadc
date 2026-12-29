#!/usr/bin/env python3
"""Actual AMD64 reference tests for global V256 pairs. Not native Monad."""
import ctypes as C
from dataclasses import replace
import json
import random
import subprocess
import tempfile
from optimize_cycle64 import (cfg,fp,p,v,bits,word,call,block,function,edge,jump,br,ret,
    load,store,entry_stub,MappedCode,WORD,MASK)
from optimize_cycle67 import clobber
from StaticLink import link_objects,read_contracts
import WordRegisters as wr

W='v4i64';F='v4f64'
def pload(t,a):return dict(op='pload',type=t,base=a)
def pstore(t,a,b):return dict(op='pstore',type=t,base=a,value=b)
def extract(t,a,lane):return dict(op='vextract64',type=t,arg=a,lane=lane)
def permute(t,a):return dict(op='vpermute64',type=t,arg=a,control=27)

def hot_pair(t,name):
    body=[]
    def add(expr):
        result=v(len(body));body.append(expr);return result
    a=add(pload(t,p(0)));total=p(2)
    for i in range(24):
        x=add(extract(t,a,i%4));total=add(word('iadd',total,x))
    total=add(call('clobber',[total]))
    b=add(permute(t,a))
    for i in range(24):
        x=add(extract(t,a,i%4));total=add(word('ixor',total,x))
    for i in range(4):
        x=add(extract(t,b,i));total=add(word('iadd',total,x))
    add(pstore(t,p(1),b))
    return function(name,['ptr','ptr',WORD],WORD,[block([],body,ret(total))])

def pair_loop():
    # Two distinct wide phi owners swap on a backedge, including the
    # cycle-breaking temporary. A clobber on each iteration destroys both
    # resident SIMD registers; the final memory output checks full lanes.
    entry=[pload(W,p(0)),pload(W,p(1))]
    body=[]
    def add(expr):
        result=v(len(body));body.append(expr);return result
    total=p(7)
    for i in range(20):
        x=add(extract(W,p(5),i%4));total=add(word('ixor',total,x))
    add(call('clobber',[total]))
    one=add(bits(WORD,1));remaining=add(word('isub',p(7),one))
    out=[pstore(W,p(2),p(5)),pstore(W,p(3),p(6))]
    return function('pair_loop',['ptr','ptr','ptr','ptr',WORD],WORD,[
        block([],entry,jump(1,v(0),v(1),p(4))),
        block([W,W,WORD],body,br(remaining,edge(1,p(6),p(5),remaining),edge(2,p(6),p(5),remaining))),
        block([W,W,WORD],out,ret(p(7)))])

def abi_fixtures():
    fs=[]
    for count in (1,9):
        name=f'pair_abi_{count}'
        body=[extract(W,p(count-1),i%4) for i in range(24)]
        fs.append(function(name,[W]*count,W,[block([],body,ret(p(count-1)))]))
        body=[pload(W,p(0)),pload(W,p(1)),call(name,[v(0)]*(count-1)+[v(1)]),
              pstore(W,p(2),v(2)),bits(WORD,0)]
        fs.append(function(name+'_wrapper',['ptr','ptr','ptr'],WORD,[block([],body,ret(v(4))) ]))
    return fs

def executable(mode,allocation):
    functions=[entry_stub(),hot_pair(W,'pair_i64'),hot_pair(F,'pair_f64'),pair_loop()]
    if mode!=fp.wide.SPLIT:functions+=abi_fixtures()
    fs,sigs=cfg.check_module(dict(functions=functions,externals=[dict(name='clobber',params=[WORD],result=WORD)]),
        packed_enabled=True,wide_abi=mode!=fp.wide.SPLIT)
    objs=[];contracts={};stats={};text={};memory={}
    for f in fs:
        st={};code,refs,calls=cfg.compile_function(f,sigs,mode,allocate_words=allocation!='stack',
            cache_words=allocation=='cache',word_stats=st)
        stats[f.name]=st;text[f.name]=len(code)
        objs.append(fp.canonical_object(f.name,code,refs))
        contracts[f.name]=fp.object_contract(len(f.params),calls,refs)
        with tempfile.NamedTemporaryFile() as binary:
            binary.write(code);binary.flush()
            dis=subprocess.check_output(['objdump','-D','-b','binary','-m','i386:x86-64','--no-show-raw-insn',binary.name],text=True)
            memory[f.name]=sum('(%rbp)' in line or '(%rsp)' in line for line in dis.splitlines())
    destroy=fp.packed.integer('pxor',8,8)+fp.packed.integer('pxor',9,9)
    objs.append(fp.canonical_object('clobber',destroy+clobber(),[]))
    contracts['clobber']=dict(arity=1,calls={})
    image,layout=link_objects(objs,'main',read_contracts(contracts))
    return MappedCode(image,layout),stats,text,memory,fs

def c_abi(mode):
    """GNU C independently stages all incoming YMMs, including overflow.
    Unlike the pointer wrapper lane, this does not share the Python ABI sender."""
    if mode==fp.wide.SPLIT:return 0
    fs,sigs=cfg.check_module(dict(functions=abi_fixtures()[::2]),packed_enabled=True,wide_abi=True)
    source=r"""
#include <stdint.h>
#include <string.h>
typedef uint64_t V __attribute__((vector_size(32)));
extern V pair_abi_1(V);
extern V pair_abi_9(V,V,V,V,V,V,V,V,V);
static uint64_t next(uint64_t *x) { *x ^= *x<<13; *x ^= *x>>7; *x ^= *x<<17; return *x; }
int main(void) {
    uint64_t seed=690069; V a[9];
    for(int t=0;t<512;t++) {
        for(int i=0;i<9;i++) for(int j=0;j<4;j++) a[i][j]=next(&seed);
        V r=pair_abi_1(a[0]);
        if(memcmp(&r,&a[0],32)) return 1;
        r=pair_abi_9(a[0],a[1],a[2],a[3],a[4],a[5],a[6],a[7],a[8]);
        if(memcmp(&r,&a[8],32)) return 2;
    }
    return 0;
}
"""
    from pathlib import Path
    with tempfile.TemporaryDirectory(prefix='monad-cycle69-abi-') as name:
        root=Path(name);objects=[]
        for f in fs:
            stats={}
            code,refs,_=cfg.compile_function(f,sigs,mode,word_stats=stats)
            assert stats['pairs']==1
            obj=root/(f.name+'.o');obj.write_bytes(fp.canonical_object(f.name,code,refs));objects.append(str(obj))
        (root/'caller.c').write_text(source)
        subprocess.run(['cc','-O2','-mavx2' if mode==fp.wide.AVX2 else '-mavx',
                        '-Wl,-z,noexecstack',str(root/'caller.c'),*objects,'-o',str(root/'caller')],check=True)
        subprocess.run([str(root/'caller')],check=True)
    return 1024

def main():
    state=fp.wide.host_state()
    modes=[fp.wide.SPLIT]+([fp.wide.AVX] if state.avx else [])+([fp.wide.AVX2] if state.avx2 else [])
    metrics={};comparisons=0;negative=0;abi_comparisons=0
    rng=random.Random(690069)
    for mode in modes:
        maps=[];metrics[mode]={};abi_comparisons+=c_abi(mode)
        try:
            for allocation in ('stack','global','cache'):
                mapped,stats,text,memory,fs=executable(mode,allocation);maps.append(mapped)
                metrics[mode][allocation]=dict(stats=stats,text=text,memory=memory)
                if allocation!='stack':
                    for name in ('pair_i64','pair_f64','pair_loop'):
                        assert stats[name]['pairs']==1,(mode,allocation,name,stats[name])
                    if mode!=fp.wide.SPLIT:
                        for count in (1,9):assert stats[f'pair_abi_{count}']['pairs']==1
            for _ in range(320):
                a=[rng.getrandbits(64) for _ in range(4)]
                b=[rng.getrandbits(64) for _ in range(4)]
                n=rng.getrandbits(64);iters=rng.randrange(1,12)
                aa=(C.c_uint64*4)(*a);bb=(C.c_uint64*4)(*b)
                expected=(n+6*sum(a)+7)&MASK
                for i in range(24):expected^=a[i%4]
                expected=(expected+sum(a))&MASK
                for mapped in maps:
                    for name in ('pair_i64','pair_f64'):
                        out=(C.c_uint64*6)(123,0,0,0,0,456)
                        r=mapped.fn(name,C.c_uint64,(C.c_void_p,C.c_void_p,C.c_uint64))(
                            aa,C.byref(out,8),n)
                        assert r==expected and list(out)==[123,*a[::-1],456],(mode,name,r,expected,list(out))
                        comparisons+=1
                    x=(C.c_uint64*4)();y=(C.c_uint64*4)()
                    r=mapped.fn('pair_loop',C.c_uint64,(C.c_void_p,)*4+(C.c_uint64,))(aa,bb,x,y,iters)
                    assert r==0 and (list(x),list(y))==((b,a) if iters%2 else (a,b)),(mode,iters,list(x),list(y))
                    comparisons+=1
                    if mode!=fp.wide.SPLIT:
                        for count in (1,9):
                            out=(C.c_uint64*4)()
                            r=mapped.fn(f'pair_abi_{count}_wrapper',C.c_uint64,(C.c_void_p,)*3)(aa,bb,out)
                            assert r==0 and list(out)==b,(mode,count,list(out))
                            comparisons+=1
            f=fs[1];frame=cfg.frame_plan(f);plan=wr.mixed_plan(f,frame,None)
            assert wr.valid_mixed(frame,plan) and len(plan.pairs)==1
            off=next(iter(plan.pairs));wordoff=frame.offset(0)
            forged=[wr.MixedPlan({}, {}, {off:(8,8)}),wr.MixedPlan({}, {}, {off:(8,)}),
                    wr.MixedPlan({}, {}, {off:(8,10)}),wr.MixedPlan({}, {}, {wordoff:(8,9)}),
                    wr.MixedPlan({}, {off:8}, {off:(8,9)}),wr.MixedPlan({}, {}, {off+16:(8,9)})]
            assert all(not wr.valid_mixed(frame,x) for x in forged)
            assert wr.mixed_plan(replace(f,variadic=True),frame,None) is None
            negative+=len(forged)+1
        finally:
            for mapped in maps:mapped.close()
    print(json.dumps(dict(cpu_comparisons=comparisons,c_abi_comparisons=abi_comparisons,negative_plans=negative,modes=modes,metrics=metrics),sort_keys=True))

if __name__=='__main__':main()

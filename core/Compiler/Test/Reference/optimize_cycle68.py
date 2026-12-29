#!/usr/bin/env python3
"""Cycle 68 actual AMD64 mixed-class residency and barrier campaign."""
import ctypes as C
from dataclasses import replace
import json
import random
import subprocess
import tempfile
from optimize_cycle64 import (cfg,fp,p,v,bits,word,call,block,function,edge,jump,br,ret,
    entry_stub,MappedCode,WORD,MASK)
from optimize_cycle67 import clobber
from StaticLink import link_objects,read_contracts
import WordRegisters as wr

F='f64'; V='v2i64'
def binary(op,t,a,b):return dict(op=op,type=t,left=a,right=b)
def pload(t,a):return dict(op='pload',type=t,base=a)
def pstore(t,a,b):return dict(op='pstore',type=t,base=a,value=b)
def extract(a,lane):return dict(op='vextract64',type=V,arg=a,lane=lane)

def mixed_float():
    body=[]
    def add(expr):
        result=v(len(body));body.append(expr);return result
    x=p(1); w=p(0)
    for i in range(20):
        x=add(binary('add',F,x,p(2)))
        w=add(word('iadd',w,p(0)))
    w=add(call('clobber',[w]))
    for i in range(15):
        x=add(binary('add',F,x,p(2)))
        w=add(word('iadd',w,p(0)))
    return function('mixed_float',[WORD,F,F],F,[
        block([],body,br(w,edge(1,x),edge(2,x))),
        block([F],[binary('add',F,p(3),p(1))],ret(v(0))),
        block([F],[binary('sub',F,p(3),p(1))],ret(v(0)))])

def mixed_pointer():
    body=[]
    def add(expr):
        result=v(len(body));body.append(expr);return result
    x=add(pload(F,p(0)))
    for i in range(16):
        x=add(binary('add',F,x,p(2)))
    for i in range(7):
        y=add(pload(F,p(0)));x=add(binary('add',F,x,y))
    add(pstore(F,p(1),x))
    w=add(dict(op='ptoword',arg=p(0)));add(call('clobber',[w]))
    for i in range(20):x=add(binary('add',F,x,p(2)))
    return function('mixed_pointer',['ptr','ptr',F],F,[block([],body,ret(x))])

def mixed_vector():
    body=[]
    def add(expr):
        result=v(len(body));body.append(expr);return result
    a=add(pload(V,p(0)));b=add(pload(V,p(1)))
    x=a; w=p(3)
    for i in range(18):
        x=add(binary('vadd',V,x,b));w=add(word('iadd',w,p(3)))
    w=add(call('clobber',[w]))
    for i in range(20):
        x=add(binary('vadd',V,x,b));w=add(word('iadd',w,p(3)))
    add(pstore(V,p(2),x))
    lo=add(extract(x,0));hi=add(extract(x,1))
    out=add(word('ixor',lo,hi));out=add(word('ixor',out,w))
    return function('mixed_vector',['ptr','ptr','ptr',WORD],WORD,[block([],body,ret(out))])

def mixed_wide():
    body=[]; W='v4i64'
    def add(expr):
        result=v(len(body));body.append(expr);return result
    x=p(1);w=p(2)
    a=add(pload(W,p(0)))
    for i in range(22):
        x=add(binary('add',F,x,p(1)));w=add(word('iadd',w,p(2)))
    z=add(dict(op='vextract64',type=W,arg=a,lane=3))
    w=add(word('ixor',w,z))
    for i in range(22):
        x=add(binary('add',F,x,p(1)));w=add(word('iadd',w,p(2)))
    return function('mixed_wide',['ptr',F,WORD],WORD,[block([],body,ret(w))])

def executable(mode):
    fs,signatures=cfg.check_module(dict(functions=[entry_stub(),mixed_float(),mixed_pointer(),mixed_vector(),mixed_wide()],
        externals=[dict(name='clobber',params=[WORD],result=WORD)]),packed_enabled=True)
    objs=[];contracts={};stats={};sizes={};mem={}
    for f in fs:
        st={};code,refs,calls=cfg.compile_function(f,signatures,allocate_words=mode!='stack',
            cache_words=mode=='cache',word_stats=st)
        stats[f.name]=st;sizes[f.name]=len(code)
        objs.append(fp.canonical_object(f.name,code,refs))
        contracts[f.name]=fp.object_contract(len(f.params),calls,refs)
        with tempfile.NamedTemporaryFile() as binary:
            binary.write(code);binary.flush()
            dis=subprocess.check_output(['objdump','-D','-b','binary','-m','i386:x86-64','--no-show-raw-insn',binary.name],text=True)
            mem[f.name]=sum('(%rbp)' in line or '(%rsp)' in line for line in dis.splitlines())
    # Actual caller-clobbered XMM8/9 are destroyed, including their high qwords.
    destroy=fp.packed.integer('pxor',8,8)+fp.packed.integer('pxor',9,9)
    objs.append(fp.canonical_object('clobber',destroy+clobber(),[]))
    contracts['clobber']=dict(arity=1,calls={})
    image,layout=link_objects(objs,'main',read_contracts(contracts))
    return MappedCode(image,layout),stats,sizes,mem,fs

def main():
    rng=random.Random(680068);maps=[];stats={};sizes={};mem={};comparisons=0
    for mode in ('stack','global','cache'):
        mapped,stats[mode],sizes[mode],mem[mode],fs=executable(mode);maps.append(mapped)
    for name in ('mixed_float','mixed_pointer','mixed_vector','mixed_wide'):
        assert stats['cache'][name]['residents']>0,(name,stats['cache'][name])
        assert stats['cache'][name]['vectors']>0,(name,stats['cache'][name])
        assert stats['cache'][name]['sync']>0,(name,stats['cache'][name])
    try:
        for i in range(500):
            n=rng.getrandbits(64);a=rng.randrange(-1000,1000)/8;b=rng.randrange(-100,100)/8
            fexpected=(2*a+35*b) if (36*n+7)&MASK else 35*b
            for mapped in maps:
                assert mapped.fn('mixed_float',C.c_double,(C.c_uint64,C.c_double,C.c_double))(n,a,b)==fexpected
                src=C.c_double(a);dst=C.c_double(-9999)
                result=mapped.fn('mixed_pointer',C.c_double,(C.c_void_p,C.c_void_p,C.c_double))(C.byref(src),C.byref(dst),b)
                assert dst.value==8*a+16*b and result==8*a+36*b,(dst.value,result,a,b)
                aa=[rng.getrandbits(64) for _ in range(2)];bb=[rng.getrandbits(64) for _ in range(2)]
                sa=(C.c_uint64*2)(*aa);sb=(C.c_uint64*2)(*bb);out=(C.c_uint64*2)()
                expect=[(aa[j]+38*bb[j])&MASK for j in range(2)]
                result=mapped.fn('mixed_vector',C.c_uint64,(C.c_void_p,C.c_void_p,C.c_void_p,C.c_uint64))(
                    sa,sb,out,n)
                assert list(out)==expect and result==(expect[0]^expect[1]^((39*n+7)&MASK))
                wide=(C.c_uint64*4)(1,2,3,n^123)
                w=((23*n)&MASK)^(n^123);w=(w+22*n)&MASK
                assert mapped.fn('mixed_wide',C.c_uint64,(C.c_void_p,C.c_double,C.c_uint64))(wide,b,n)==w
                comparisons+=4
    finally:
        for mapped in maps:mapped.close()
    # Independently reject forged class, register and duplicate identities.
    f=fs[1];frame=cfg.frame_plan(f);plan=wr.mixed_plan(f,frame,None)
    assert wr.valid_mixed(frame,plan)
    reject=[wr.MixedPlan({frame.offset(1):3},{}),wr.MixedPlan({}, {frame.offset(0):8}),
            wr.MixedPlan({}, {frame.offset(1):1}),wr.MixedPlan({}, {frame.offset(1):8,frame.offset(2):8}),
            wr.MixedPlan({frame.offset(0):10},{}),wr.MixedPlan({-99999:3},{})]
    assert all(not wr.valid_mixed(frame,x) for x in reject)
    assert wr.mixed_plan(replace(f,variadic=True),frame,None) is None
    print(json.dumps(dict(cpu_comparisons=comparisons,negative_plans=len(reject)+1,stats=stats,text=sizes,memory=mem),sort_keys=True))

if __name__=='__main__':main()

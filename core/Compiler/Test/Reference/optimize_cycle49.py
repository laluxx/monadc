#!/usr/bin/env python3
"""Cycle 49: SysV YMM boundary, real GCC callers/providers, alignment and replay.

The Python reference compiler emits ELF machine code directly. GCC supplies
independent named-argument callers and providers, not our expected slot plan.
Native Monad canaries are a separate obligation in Integration/check.py.
"""
from __future__ import annotations
import argparse
import copy
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Driver'))
import ScalarFP as fp
import TypedCFG as cfg
import WideVector as w
from StaticLink import LinkError

WI,WF,VI,VD,F,S,I='v4i64','v4f64','v2i64','v2f64','f64','f32','i64'
CTYPE={WI:'V4I',WF:'V4F',VI:'V2I',VD:'V2F',F:'double',S:'float',I:'uint64_t'}

def p(i):return ['p',i]
def v(i):return ['v',i]
def function(name,params,result,body,ret):
    return dict(name=name,params=list(params),result=result,body=body,**{'return':ret})
def call(name,args):return dict(op='call',target=name,args=args)
def bits(t,n):return dict(op='bits',type=t,bits=n)
def proto(name,types,result,definition=False):
    a=', '.join(f'{CTYPE[t]} a{i}' if definition else CTYPE[t] for i,t in enumerate(types))
    return f'{CTYPE[result]} {name}({a or "void"})'
def checked_run(args,cwd):
    r=subprocess.run(args,cwd=cwd,check=True,capture_output=True,text=True)
    return r.stdout
def result_check(name,types,result,index):
    decl=' '.join(f'{CTYPE[t]} a{i}; memcpy(&a{i}, data[{i}], sizeof a{i});' for i,t in enumerate(types))
    args=', '.join(f'a{i}' for i in range(len(types)))
    return (f'{{ {decl} {CTYPE[result]} r={name}({args}); '
            f'if(memcmp(&r,&a{index}, sizeof r)) fail("{name}",trial); }}')

def shapes(rng,cases):
    # Every mixed-bank register position; overflow holes before V128/V256;
    # all vectors on stack after the eighth SSE-class register.
    fixed=[
        [WI,WF,VD,F,VI,S,WI,WF,WI,WF],
        [I]*7+[F]*8+[S,WI,VI,WF,I],
        [WF]*9+[WI]*3+[I]*8,
        [I,WI,F,WF,S,VI,I,VD,WF,WI,I,WI,I,I,I,I,WF,VI,WF],
        [WI,F,WF,S,VI,VD,WI,F,S,WI,WF,VI,I,I,I,I,I,I,I],
        [WI,WI], [WF], [I,WI,I,WF], [WI]*24]
    for types in fixed:
        for index in range(len(types)):
            yield types,index
    for _ in range(cases):
        types=[rng.choice(tuple(CTYPE)) for _ in range(rng.randrange(1,31))]
        if not any(t in w.TYPES for t in types):types.append(WI)
        yield types,rng.randrange(len(types))

def build(seed,cases):
    rng=random.Random(seed)
    functions=[]; providers=[]; harness=[]; externs=[]; removed=set()
    for k,(types,index) in enumerate(shapes(rng,cases)):
        result=types[index]
        # Permute same-type slots so argument order cannot accidentally
        # pass by relying on unchanged incoming registers.
        perm=list(range(len(types)))
        for t in CTYPE:
            where=[i for i,x in enumerate(types) if x==t]
            for a,b in zip(where,where[::-1]):perm[a]=b
        source_index=perm[index]
        name=f'm49_f{k}'; wrap=f'm49_w{k}'; external=f'c49_f{k}'
        extwrap=f'm49_x{k}'
        functions.append(function(name,types,result,[],p(index)))
        # Save call result across a second call; the first result must
        # not survive only in volatile YMM/XMM/RAX.
        fs=[call(name,[p(i) for i in perm]),call(name,[p(i) for i in range(len(types))])]
        functions.append(function(wrap,types,result,fs,v(0)))
        functions.append(function(external,types,result,[],p(index)))
        removed.add(external)
        functions.append(function(extwrap,types,result,[call(external,[p(i) for i in perm])],v(0)))
        providers.append('__attribute__((noinline)) '+proto(external,types,result,True)+f' {{return a{index};}}')
        for n,i in ((name,index),(wrap,source_index),(extwrap,source_index)):
            externs.append('extern '+proto(n,types,result)+';')
            harness.append(result_check(n,types,result,i))
    # A provider written in assembly independently observes RSP, including
    # dynamic caller alignment from arbitrary 16-aligned entry residues.
    params=[WI]*9+[I]*7+[WF]
    external='c49_align';removed.add(external)
    functions.append(function(external,params,I,[bits(I,0)],v(0)))
    functions.append(function('m49_align',[],I,[bits(t,0) for t in params]+
                         [call(external,[v(i) for i in range(len(params))])],v(len(params))))
    # Empty wide return signature and no-wide caller arguments.
    functions.extend([function('m49_zero',[],WI,[bits(WI,123|(456<<192))],v(0)),
                      function('m49_zero_wrap',[],WI,[call('m49_zero',[])],v(0))])
    src='''#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint64_t V4I __attribute__((vector_size(32)));
typedef double V4F __attribute__((vector_size(32)));
typedef uint64_t V2I __attribute__((vector_size(16)));
typedef double V2F __attribute__((vector_size(16)));
static uint64_t next(uint64_t *x) { *x ^= *x<<13; *x ^= *x>>7; *x ^= *x<<17; return *x; }
static void fail(const char *n,int i) {fprintf(stderr,"%s trial %d\\n",n,i);exit(1);}
extern uint64_t m49_align(void), probe_both(void);
extern V4I m49_zero_wrap(void);
'''
    src+='\n'.join(externs+providers)
    src+='\nint main(int argc,char **argv){int rounds=atoi(argv[1]); uint64_t state=strtoull(argv[2],0,10)|1;\n'
    src+='for(int trial=0;trial<rounds;trial++){uint64_t data[32][4];for(int i=0;i<32;i++)for(int j=0;j<4;j++)data[i][j]=next(&state);\n'
    src+='\n'.join(harness)
    src+='\nif(m49_align()||probe_both()) fail("stack alignment",trial); V4I z=m49_zero_wrap(); if(z[0]!=123||z[1]||z[2]||z[3]!=456) fail("zero args wide return",trial);}\nreturn 0;}\n'
    asm=''' .text
.globl c49_align
.type c49_align,@function
c49_align:
 lea 8(%rsp),%rax
 and $31,%rax
 ret
.globl probe_both
.type probe_both,@function
probe_both:
 push %rbp
 mov %rsp,%rbp
 and $-32,%rsp
 call m49_align
 test %rax,%rax
 jne 1f
 sub $16,%rsp
 call m49_align
1: leave
 ret
.section .note.GNU-stack,"",@progbits
'''
    return dict(functions=functions),src,asm,removed,len(harness)+4

def cfg_campaign(doc):
    # Exercise actual CFG storage and call liveness, not just linear lift.
    doc=copy.deepcopy(doc)
    for i,f in enumerate(doc['functions']):
        if not f['name'].startswith('m49_w'):continue
        t=f['result'];params=f['params']
        before,after=f['body']
        second=dict(op='return',arg=p(len(params)) if i%2 else v(1))
        doc['functions'][i]=dict(name=f['name'],params=params,result=t,cells=[t],
            blocks=[dict(params=[],body=[before,dict(op='store',cell=0,arg=v(0))],
                         term=dict(op='jump',edge=dict(target=1,args=[v(0)]))),
                    dict(params=[t],body=[after,dict(op='load',cell=0)],term=second)])
    return doc

def compile_campaign(root,doc,source,asm,removed,route,mode,rounds,seed):
    if route is cfg:doc=cfg_campaign(doc)
    objects,_,sigs=route.compile_objects(doc,packed_enabled=True,observation=mode)
    paths=[]
    for f,raw in zip(doc['functions'],objects):
        if f['name'] not in removed:
            path=root/f"{f['name']}.o";path.write_bytes(raw);paths.append(path.name)
    (root/'harness.c').write_text(source);(root/'align.s').write_text(asm)
    checked_run(['gcc','-O2','-mavx','-fno-pie','-no-pie','harness.c','align.s',*paths,'-o','test49'],root)
    checked_run([str(root/'test49'),str(rounds),str(seed)],root)
    return len(paths),sum(len(o) for o in objects)

def closed_example():
    params=[WI]*9
    return dict(functions=[
        function('sum9',params,WI,[dict(op='vadd',type=WI,left=p(0),right=p(8))],v(0)),
        function('main',[],I,[bits(WI,(20 if i==0 else 22 if i==8 else i)<<192) for i in range(9)]
                 +[call('sum9',[v(i) for i in range(9)]),
                   dict(op='vextract64',type=WI,arg=v(9),lane=3)],v(10))])

def stack_encodings(root):
    # Compare exact reserve/release bytes with independent GNU as, including
    # disp8→disp32 and imm8→imm32 transitions, and high legal size.
    sizes=(32,64,96,128,160,256,4096,1048544)
    lines=['.intel_syntax noprefix','.text']
    expected=bytearray()
    for size in sizes:
        lines.extend(['mov r11,rsp',f'sub rsp,{size+16}','and rsp,-32',
                      f'mov QWORD PTR [rsp+{size}],r11',f'mov rsp,QWORD PTR [rsp+{size}]'])
        expected.extend(fp.reserve_call(size,True)+fp.release_call(size,True))
    (root/'stack.s').write_text('\n'.join(lines)+'\n')
    checked_run(['as','--64','stack.s','-o','stack.o'],root)
    checked_run(['objcopy','-O','binary','-j','.text','stack.o','stack.bin'],root)
    assert (root/'stack.bin').read_bytes()==expected
    return dict(instructions=5*len(sizes),bytes=len(expected))

def classifier_checks(seed):
    rng=random.Random(seed);total=0
    for _ in range(4096):
        params=[rng.choice(tuple(CTYPE)) for _ in range(rng.randrange(1,129))]
        loc,size=fp.classify(params,True)
        gp=vec=0;occupied=set();end=0;wide_spill=False
        for t,(kind,idx) in zip(params,loc):
            if t==I and gp<6:
                assert (kind,idx)==('gp',fp.GPRS[gp]);gp+=1
            elif t!=I and vec<8:
                assert (kind,idx)==('ymm' if t in w.TYPES else 'fp',vec);vec+=1
            else:
                slots=max(1,fp.WIDTHS[t]//8)
                assert kind=='stack' and idx%slots==0 and idx>=end
                assert not (set(range(idx,idx+slots))&occupied)
                occupied.update(range(idx,idx+slots));end=idx+slots
                wide_spill|=slots==4
            total+=1
        alignment=32 if wide_spill else 16
        assert size%alignment==0 and size>=8*end and size<8*end+alignment
    return total

def negatives(doc,state):
    count=0
    def reject(f):
        nonlocal count
        try:f()
        except (LinkError,ValueError,TypeError):count+=1
        else:raise AssertionError('malformed/feature-off wide ABI accepted')
    for route in (fp,cfg):
        reject(lambda:route.compile_objects(doc,packed_enabled=True))
        reject(lambda:route.compile_objects(doc,packed_enabled=True,observation=w.VectorState(7,state.leaf1_ecx,state.leaf7_ebx,2)))
        wrong=copy.deepcopy(doc);wrong['functions'][1]['body'][9]['args'][0]=['p',0]
        reject(lambda:route.compile_objects(wrong,packed_enabled=True,observation=state))
        wrong=copy.deepcopy(doc);wrong['functions'][0]['result']=WF
        reject(lambda:route.compile_objects(wrong,packed_enabled=True,observation=state))
        reject(lambda:route.compile_objects(doc,packed_enabled=False,observation=state))
    reject(lambda:fp.classify([WI]))
    reject(lambda:fp.reserve_call(48,True))
    return count

def campaign(args):
    state=w.host_state()
    if not state.avx:raise SystemExit('BLOCKED: CPU/OS AVX unavailable')
    doc,c,asm,removed,checks=build(args.seed,args.cases)
    ex=closed_example();metrics={'seed':args.seed,'rounds':args.rounds,'cases':args.cases,'classifier_slots':classifier_checks(args.seed),
        'negative_checks':negatives(ex,state),'runs':[]}
    modes=[w.VectorState(state.max_leaf,state.leaf1_ecx,state.leaf7_ebx&~32,state.xcr0)]
    if state.avx2:modes.append(state)
    with tempfile.TemporaryDirectory(prefix='cycle49-') as tmp:
        root=Path(tmp)
        metrics['stack_encodings']=stack_encodings(root)
        for mode in modes:
            for route in (fp,cfg):
                n,b=compile_campaign(root,doc,c,asm,removed,route,mode,args.rounds,args.seed)
                image,_=route.compile_executable(ex,packed_enabled=True,observation=mode)
                exe=root/'standalone';exe.write_bytes(image);exe.chmod(0o755)
                assert subprocess.run([str(exe)]).returncode==42
                metrics['runs'].append(dict(mode=mode.mode,route=route.__name__,objects=n,object_bytes=b,checks=checks*args.rounds,elf_bytes=len(image)))
                print(metrics['runs'][-1],flush=True)
    print(json.dumps(metrics,indent=2))
    if args.json:args.json.write_text(json.dumps(metrics,indent=2)+'\n')
    return metrics

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed',type=int)
    parser.add_argument('--rounds',type=int,default=64)
    parser.add_argument('--cases',type=int,default=32)
    parser.add_argument('--json',type=Path)
    parser.add_argument('--corpus',type=Path)
    parser.add_argument('--grow',action='store_true')
    parser.add_argument('--replay',action='store_true')
    args=parser.parse_args()
    if args.rounds<=0 or not 0<=args.cases<=128:
        parser.error('rounds must be positive; cases must be 0..128')
    if (args.grow or args.replay) and args.corpus is None:
        parser.error('--grow/--replay requires --corpus')
    if args.corpus:
        args.corpus.mkdir(parents=True,exist_ok=True)
        if args.replay:
            for path in sorted(args.corpus.glob('*.failure.json')):
                old=json.loads(path.read_text())
                print('REPLAY',old['seed'],flush=True)
                subprocess.run([sys.executable,'-B',__file__,'--seed',str(old['seed']),
                                '--rounds',str(old['rounds']),'--cases',str(old['cases'])],check=True)
                path.rename(path.with_suffix('.replayed.json'))
    if args.seed is None:
        seedfile=args.corpus/'next-seed' if args.corpus else None
        args.seed=int(seedfile.read_text()) if seedfile and seedfile.exists() else 490049
    try:
        metrics=campaign(args)
    except Exception as exc:
        if args.corpus:
            (args.corpus/f'{args.seed}.failure.json').write_text(json.dumps(
                dict(seed=args.seed,rounds=args.rounds,cases=args.cases,error=str(exc)),indent=2)+'\n')
        raise
    if args.corpus:
        (args.corpus/f'{args.seed}.pass.json').write_text(json.dumps(metrics,indent=2)+'\n')
        if args.grow:
            pending=args.corpus/'next-seed.tmp'
            pending.write_text(str(args.seed+args.rounds)+'\n')
            pending.replace(args.corpus/'next-seed')

if __name__=='__main__':main()

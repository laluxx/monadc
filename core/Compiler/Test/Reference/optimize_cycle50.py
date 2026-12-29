#!/usr/bin/env python3
"""Mixed scalar/V128/V256 physical allocation: independent interval oracle,
actual ELF/CPU differential on stack-only vs allocation, and clobbering ABI.
No unavailable historical harness dependencies.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import random
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Driver'))
import ScalarFP as fp
import TypedCFG as cfg
import VectorAlloc as va
import WideVector as wide
from StaticLink import parse_object

MASK=(1<<64)-1
I,F,S,WI,WF,VI='i64','f64','f32','v4i64','v4f64','v2i64'
def p(i):return ['p',i]
def v(i):return ['v',i]
def bits(t,n):return dict(op='bits',type=t,bits=n)
def un(op,t,arg,**kw):return dict(op=op,type=t,arg=arg,**kw)
def bin(op,t,left,right,**kw):return dict(op=op,type=t,left=left,right=right,**kw)
def call(target,*args):return dict(op='call',target=target,args=list(args))
def fun(name,params,result,body,ret):return dict(name=name,params=params,result=result,body=body,**{'return':ret})
def lanes(xs): return sum((x&MASK)<<(64*i) for i,x in enumerate(xs))
def floatbits(t,n):return int.from_bytes(struct.pack('<f' if t==S else '<d',float(n)),'little')
def run(args,root):
    r=subprocess.run(args,cwd=root,check=True,capture_output=True,text=True)
    return r.stdout

def plan_checks(seed):
    rng=random.Random(seed)
    admitted=spilled=checks=0
    for _ in range(1200):
        n=rng.randrange(1,70)
        types=tuple(rng.choice(tuple(va.WIDTH)) for _ in range(n))
        steps=[(bits(t,0),t) for t in types]
        # Arbitrary last uses, all overlapping the initial definitions.
        # Call barriers are tested with a separate real checked fixture.
        for j in rng.sample(list(range(n)),rng.randrange(n+1)):
            steps.append((dict(op='store',cell=0,arg=v(j)),None))
        last={}
        for pos,(e,_) in enumerate(steps):
            if e['op']=='store':last[e['arg'][1]]=pos
        plan=va.allocate(steps,types,[])
        for j,rs in plan.items():
            assert j in last and len(rs)==va.WIDTH[types[j]]
            assert set(rs)<=set(range(1,6)) and len(set(rs))==len(rs)
            for k,ss in plan.items():
                if j!=k and max(j,k)<=min(last[j],last[k]):
                    assert set(rs).isdisjoint(ss)
                checks+=1
        admitted+=len(plan);spilled+=len(last)-len(plan)
    ranges=[va.Interval(0,0,9,2),va.Interval(1,1,7,2),va.Interval(2,2,8,1),
            va.Interval(3,3,6,1,'call-live')]
    good={0:(1,2),1:(3,4),2:(5,)}
    assert va.valid(ranges,good)
    for bad in ({0:(1,)},{0:(1,1)},{0:(1,6)},{0:(1,2),1:(2,3)},
                {3:(4,)},{100:(1,)},{2:(0,)}):
        assert not va.valid(ranges,bad);checks+=1
    t=(WI,F,F,I,I,I)
    steps=[(bits(WI,9),WI),(bits(F,0),F),(bits(F,1),F),(call('clobber',v(1)),I),
           (un('vextract64',WI,v(0),lane=0),I),(un('bitout',F,v(2)),I)]
    plan=va.allocate(steps,t,v(5));assert not plan
    # Pair use at a native memory-only operation must stay homed.
    steps=[(bits(WI,2),WI),(bits(WI,3),WI),(bin('vadd',WI,v(0),v(1)),WI),
           (un('vextract64',WI,v(2),lane=0),I)]
    assert va.allocate(steps,(WI,WI,WI,I),v(3))=={2:(1,2)}
    # At exact end points a pair and a one-colour range cannot alias.
    assert not va.valid([va.Interval(0,0,1,2),va.Interval(1,1,2,1)],{0:(1,2),1:(2,)})
    # Explicit CFG handoff prevents removal of the canonical store.
    assert not va.allocate([(bits(F,0),F)],(F,),[],[v(0)])
    return dict(oracle_checks=checks+4,admitted=admitted,spilled=spilled)

def make_case(rng,k):
    body=[];expected=0
    def add(expr):
        body.append(expr);return v(len(body)-1)
    def accumulate(acc,x):return add(bin('iadd',I,acc,x))
    acc=p(0)
    # Live ranges overlap in a single shared FPR/vector bank.
    holding=[]
    ts=[F,WI,S,VI,WF,'v16i8','v8i16','v4i32','v4f32','v2f64']
    rng.shuffle(ts)
    for t in ts:
        if t in (F,S):
            n=rng.randrange(1,100)
            holding.append((t,add(bits(t,floatbits(t,n*n))),n))
        else:
            arr=[rng.getrandbits(64) for _ in range(4 if t in wide.TYPES else 2)]
            holding.append((t,add(bits(t,lanes(arr))),arr))
    # Make the complete initial set live simultaneously. A single bank
    # must spill the excess; every spilled or resident value is observed.
    rng.shuffle(holding)
    for t,arg,val in holding:
        if t in (F,S):
            a=add(un('sqrt',t,arg))
            if t==S:
                a=add(dict(op='widen',arg=a));a=add(dict(op='narrow',arg=a))
            x=add(un('fptosi',t,a));expected+=val
        else:
            lane=rng.randrange(len(val))
            a=add(dict(op='copy',arg=arg))
            x=add(un('vextract64',t,a,lane=lane));expected+=val[lane]
        acc=accumulate(acc,x)
    # Pair result of a memory-only macro, then resident split/insert.
    a,b=[rng.getrandbits(64) for _ in range(4)],[rng.getrandbits(64) for _ in range(4)]
    u=add(bits(WI,lanes(a)));z=add(bits(WI,lanes(b)))
    c=add(bin('vadd',WI,u,z))
    c=add(un('vinsert64',WI,c,lane=3,word=p(1)))
    hi=add(un('vsplit',WI,c,half=1))
    x=add(un('vextract64',VI,hi,lane=0));acc=accumulate(acc,x)
    expected+=a[2]+b[2]
    x=add(un('vextract64',WI,c,lane=3));acc=accumulate(acc,x)
    # Reinterpret and pair load across vzeroupper-producing native macro.
    c=add(un('vreinterpret',WF,c,**{'from':WI}))
    x=add(un('vextract64',WF,c,lane=1));acc=accumulate(acc,x);expected+=a[1]+b[1]
    # Scalars and wide values crossing a real external call must spill.
    n=rng.randrange(1,1024);s=add(bits(F,floatbits(F,n)))
    x=add(un('vsplat64',WI,p(1)))
    y=add(call('clobber50',p(0)))
    z=add(un('vextract64',WI,x,lane=3));acc=accumulate(acc,z)
    q=add(un('fptosi',F,s));acc=accumulate(acc,q);expected+=n
    acc=accumulate(acc,y)
    # Both register-form arithmetic operands. Comparisons exercise flags.
    a=add(bits(F,floatbits(F,12)));b=add(bits(F,floatbits(F,3)))
    c=add(bin('div',F,a,b));z=add(un('fptosi',F,c));acc=accumulate(acc,z);expected+=4
    q=add(bin('cmp',F,c,b,pred='gt'));acc=accumulate(acc,q);expected+=1
    return fun(f'm50_{k}',[I,I],I,body,acc),expected&MASK

def cfg_case():
    a=un('vsplat64',WI,p(0));b=un('vinsert64',WI,v(0),lane=3,word=p(1))
    def edge(target,arg):return dict(target=target,args=[arg])
    return dict(name='cfg50_edges',params=[I,I],result=I,cells=[WI],blocks=[
        dict(params=[],body=[a,b,dict(op='store',cell=0,arg=v(1))],
             term=dict(op='branch',cond=p(0),yes=edge(1,v(1)),no=edge(1,v(0)))),
        dict(params=[WI],body=[dict(op='load',cell=0),call('clobber50',p(0)),
             un('vextract64',WI,v(0),lane=3),un('vextract64',WI,p(2),lane=3),bin('iadd',I,v(2),v(3))],
             term=dict(op='return',arg=v(4))) ])

def document(seed,cases,route):
    rng=random.Random(seed); functions=[]; expected=[]
    for k in range(cases):
        f,n=make_case(rng,k);functions.append(f);expected.append(n)
    # Stub only establishes checked signature. Replace it with external
    # assembly that really destroys every caller-saved XMM register.
    functions.append(fun('clobber50',[I],I,[],p(0)))
    if route is cfg:functions.append(cfg_case())
    return dict(functions=functions),expected

def harness(expected,route):
    decl=[f'extern uint64_t m50_{k}(uint64_t,uint64_t);' for k in range(len(expected))]
    checks=[f'if(m50_{k}(a,b)!=(a+a+b+b+UINT64_C({n}))) fail({k},i);' for k,n in enumerate(expected)]
    if route is cfg:
        decl.append('extern uint64_t cfg50_edges(uint64_t,uint64_t);')
        checks.append('if(cfg50_edges(a,b)!=(b+(a?b:a))) fail(-1,i);')
    return '''
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
'''+ '\n'.join(decl)+'''
static void fail(int k,int i){fprintf(stderr,"case %d trial %d failed\\n",k,i);exit(1);}
static uint64_t state=0x9e3779b97f4a7c15ULL;
static uint64_t next(void){state^=state<<13;state^=state>>7;state^=state<<17;return state;}
int main(int argc,char **argv){
  for(int i=0;i<atoi(argv[1]);i++){
    uint64_t a=i==0?0:next(),b=next();
'''+ '\n'.join(checks)+'''
  }
  return 0;
}
'''

def campaign(seed,cases,rounds):
    results=[];state=wide.host_state()
    modes=[None]
    if state.avx:modes.append(wide.VectorState(state.max_leaf,state.leaf1_ecx,state.leaf7_ebx&~32,state.xcr0))
    if state.avx2:modes.append(state)
    with tempfile.TemporaryDirectory(prefix='cycle50-') as tmp:
        root=Path(tmp)
        # PXOR of low halves is legal on baseline SSE2. These registers
        # include the complete allocator bank, so bad call liveness fails.
        (root/'clobber.s').write_text('.text\n.globl clobber50\nclobber50:\n'+
            ''.join(f'pxor %xmm{i},%xmm{i}\n' for i in range(16))+
            'mov %rdi,%rax\nret\n.section .note.GNU-stack,"",@progbits\n')
        for mode in modes:
            for route in (fp,cfg):
                doc,expected=document(seed,cases,route)
                (root/'harness.c').write_text(harness(expected,route))
                metrics=dict(mode=wide.target_mode(mode),route=route.__name__)
                for enabled in (False,True):
                    objects,_,_=route.compile_objects(doc,packed_enabled=True,observation=mode,allocate_vectors=enabled)
                    paths=[];size=0
                    for raw in objects:
                        obj=parse_object(raw)
                        if obj.name=='clobber50':continue
                        path=root/(obj.name+'.o');path.write_bytes(raw);paths.append(path.name)
                        size+=len(obj.text)
                    run(['gcc','-O2','-fno-pie','-no-pie','harness.c','clobber.s',*paths,'-o','test50'],root)
                    run([str(root/'test50'),str(rounds)],root)
                    metrics['resident_text' if enabled else 'stack_text']=size
                metrics['checks']=2*rounds*(cases+(route is cfg))
                assert metrics['resident_text']<metrics['stack_text'],metrics
                results.append(metrics);print(metrics,flush=True)
    return results

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed',type=int)
    parser.add_argument('--cases',type=int,default=32)
    parser.add_argument('--rounds',type=int,default=128)
    parser.add_argument('--json',type=Path)
    parser.add_argument('--corpus',type=Path)
    parser.add_argument('--grow',action='store_true')
    parser.add_argument('--replay',action='store_true')
    args=parser.parse_args()
    if not 1<=args.cases<=120 or args.rounds<1:parser.error('cases must be 1..120; rounds positive')
    if (args.grow or args.replay) and not args.corpus:parser.error('--grow/--replay requires --corpus')
    if args.corpus:
        args.corpus.mkdir(parents=True,exist_ok=True)
        if args.replay:
            for path in sorted(args.corpus.glob('*.failure.json')):
                previous=json.loads(path.read_text())
                print('REPLAY',previous['seed'],flush=True)
                subprocess.run([sys.executable,'-B',__file__,'--seed',str(previous['seed']),
                                '--cases',str(previous['cases']),'--rounds',str(previous['rounds'])],check=True)
                path.rename(path.with_suffix('.replayed.json'))
    if args.seed is None:
        next_seed=args.corpus/'next-seed' if args.corpus else None
        args.seed=int(next_seed.read_text()) if next_seed and next_seed.exists() else 500050
    try:
        metrics=dict(seed=args.seed,cases=args.cases,rounds=args.rounds,
                     intervals=plan_checks(args.seed),runs=campaign(args.seed,args.cases,args.rounds))
    except Exception as exc:
        if args.corpus:
            (args.corpus/f'{args.seed}.failure.json').write_text(json.dumps(
                dict(seed=args.seed,cases=args.cases,rounds=args.rounds,error=str(exc)),indent=2)+'\n')
        raise
    if args.corpus:
        (args.corpus/f'{args.seed}.pass.json').write_text(json.dumps(metrics,indent=2)+'\n')
        if args.grow:
            pending=args.corpus/'next-seed.tmp'
            pending.write_text(str(args.seed+1)+'\n')
            pending.replace(args.corpus/'next-seed')
    print(json.dumps(metrics,indent=2))
    if args.json:args.json.write_text(json.dumps(metrics,indent=2)+'\n')

if __name__=='__main__':main()

#!/usr/bin/env python3
"""Specialized Nytrix qword folds, feature-gated POPCNT and private gather.

Independent GNU assembler byte comparisons; independent C bit/byte oracle
against actual linked ELF machine code; invalid offsets exercise SIGILL in
separate processes. No earlier missing fixture dependencies.
"""
from __future__ import annotations
import argparse
import copy
import itertools
import json
from pathlib import Path
import random
import resource
import subprocess
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Driver'))
import ScalarFP as fp
import TypedCFG as cfg
import PackedSSE2 as pk
import WideVector as w
import VectorFold as fold
import PrivateGather as gather
from StaticLink import parse_object,LinkError

I,VI,WI='i64','v2i64','v4i64'
MASK=(1<<64)-1
R64=['rax','rcx','rdx','rbx','rsp','rbp','rsi','rdi']+[f'r{i}' for i in range(8,16)]
R32=['eax','ecx','edx','ebx','esp','ebp','esi','edi']+[f'r{i}d' for i in range(8,16)]
def p(i):return ['p',i]
def v(i):return ['v',i]
def bits(t,n):return dict(op='bits',type=t,bits=n)
def un(op,t,arg,**kw):return dict(op=op,type=t,arg=arg,**kw)
def bin(op,t,left,right):return dict(op=op,type=t,left=left,right=right)
def fun(name,params,result,body,ret):return dict(name=name,params=params,result=result,body=body,**{'return':ret})
def lanes(xs):return sum((x&MASK)<<(64*i) for i,x in enumerate(xs))
def run(args,root):
    r=subprocess.run(args,cwd=root,check=True,capture_output=True,text=True)
    return r.stdout

def byte_checks(root):
    asm=['.intel_syntax noprefix','.text'];expected=bytearray();checks=0
    def add(line,data):
        nonlocal checks
        asm.append(line);expected.extend(data);checks+=1
    for a,b in itertools.product(range(16),repeat=2):
        add(f'psadbw xmm{a},xmm{b}',pk.integer('psadbw',a,b))
        for width,regs in ((0,R32),(1,R64)):
            add(f'popcnt {regs[a]},{regs[b]}',
                b'\xf3'+fp.rex(width,a,b=b)+b'\x0f\xb8'+fp.modrm(3,a,b))
    for a,b,off,width in itertools.product(range(16),range(16),(-129,-128,0,127,128),range(2)):
        regs=R64 if width else R32
        size='QWORD' if width else 'DWORD'
        add(f'popcnt {regs[a]},{size} PTR [{R64[b]}{off:+}]',
            fp.mem(b'\xf3',width,b'\x0f\xb8',a,b,off))
    for a,b,c in itertools.product(range(16),repeat=3):
        add(f'vpsadbw ymm{a},ymm{b},ymm{c}',w.vpi('psadbw',a,b,c))
        add(f'vpshufb ymm{a},ymm{b},ymm{c}',w.rr(2,1,0,a,b,c))
    # Exact complete bounded gather; compare all displacement forms and
    # all four guards/loads, not only isolated address encodings.
    for k,(table,offsets) in enumerate(itertools.product((-32,-128,-129,-1024),repeat=2)):
        lines=[]
        for i,r in enumerate(gather.REGS):
            lines.append(f'mov {R64[r]},QWORD PTR [rbp{offsets+8*i:+}]')
        for i,r in enumerate(gather.REGS):
            label=f'.Lguard_{k}_{i}'
            lines += [f'cmp {R64[r]},24',f'jbe {label}','ud2',label+':']
        for i,r in enumerate(gather.REGS):
            dest=(0,15,10,15)[i]
            lines += [f'mov rax,QWORD PTR [rbp+{R64[r]}{table:+}]',f'movq xmm{dest},rax']
            if i&1:lines.append(f'punpcklqdq xmm{0 if i==1 else 10},xmm15')
        add('\n'.join(lines),gather.encode(table,offsets))
    (root/'forms.s').write_text('\n'.join(asm)+'\n')
    run(['as','--64','-o','forms.o','forms.s'],root)
    run(['objcopy','-O','binary','-j','.text','forms.o','forms.bin'],root)
    actual=(root/'forms.bin').read_bytes()
    if bytes(expected)!=actual:
        at=next((i for i,(a,b) in enumerate(zip(expected,actual)) if a!=b),min(len(expected),len(actual)))
        raise AssertionError(f'GNU encoding divergence at {at}: {expected[at:at+16].hex()} vs {actual[at:at+16].hex()}')
    return dict(forms=checks,bytes=len(expected))

def vec(body,t,values):
    def add(x):body.append(x);return v(len(body)-1)
    result=add(un('vsplat64',t,values[0]))
    for j,value in enumerate(values[1:],1):
        result=add(un('vinsert64',t,result,lane=j,word=value))
    return result

def make_document(route,wide_abi):
    funcs=[];decl=[];checks=[]
    for op,k in zip(fold.OPS,range(3)):
        for t,n in ((VI,2),(WI,4)):
            for lane in range(n):
                body=[]
                def add(x):body.append(x);return v(len(body)-1)
                # Independent scalar live across the fold checks scratch
                # separation from reserved XMM1..5 in allocated mode.
                live=add(bits('f64',0x401c000000000000)) # exact 7
                source=vec(body,t,[p(i) for i in range(n)])
                result=add(un(op,t,source))
                out=add(un('vextract64',t,result,lane=lane))
                word=add(un('fptosi','f64',live))
                out=add(bin('iadd',I,out,word))
                name=f'f51_{k}_{n}_{lane}'
                funcs.append(fun(name,[I]*n,I,body,out))
                args=','.join(f'a[{i}]' for i in range(n))
                decl.append(f'extern uint64_t {name}('+','.join(['uint64_t']*n)+');')
                checks.append(f'if({name}({args}) != oracle({k},a[{lane}])+7) fail("{name}",i);')
            # ABI vector input and output: narrow always, wide under AVX.
            if t==VI or wide_abi:
                name=f'abi51_{k}_{n}';ctype=f'V{n}'
                funcs.append(fun(name,[t],t,[un(op,t,p(0))],v(0)))
                decl.append(f'extern {ctype} {name}({ctype});')
                checks.append(f'{{ {ctype} in; memcpy(&in,a,sizeof in); {ctype} out={name}(in); '
                              f'uint64_t q[{n}]; memcpy(q,&out,sizeof out); '
                              f'for(int j=0;j<{n};j++) if(q[j]!=oracle({k},a[j])) fail("{name}",i); }}')
    for mask32,op in enumerate(('ipopcount','ipopcount32')):
        name=f'pc51_{mask32}';funcs.append(fun(name,[I],I,[un(op,I,p(0))],v(0)))
        decl.append(f'extern uint64_t {name}(uint64_t);')
        checks.append(f'if({name}(a[0])!=oracle({1 if mask32 else 2},a[0])) fail("{name}",i);')
    # Both source homes are independently initialized, with eight actual
    # integer ABI args (two overflow stack slots).
    for lane in range(4):
        body=[];t=vec(body,WI,[p(i) for i in range(4)])
        o=vec(body,WI,[p(i) for i in range(4,8)])
        body.append(dict(op='vgatherprivate',type=WI,table=t,offsets=o))
        body.append(un('vextract64',WI,v(len(body)-1),lane=lane))
        name=f'g51_{lane}';funcs.append(fun(name,[I]*8,I,body,v(len(body)-1)))
        decl.append(f'extern uint64_t {name}('+','.join(['uint64_t']*8)+');')
        checks.append(f'{{ uint64_t q; memcpy(&q,((unsigned char*)a)+o[{lane}],8); '
                      f'if({name}(a[0],a[1],a[2],a[3],o[0],o[1],o[2],o[3])!=q) fail("{name}",i); }}')
    if route is cfg:
        body=[];source=vec(body,WI,[p(i) for i in range(4)])
        body.append(un('vpopcount64',WI,source));result=v(len(body)-1)
        body.append(dict(op='store',cell=0,arg=result))
        second=[dict(op='load',cell=0),bits(WI,lanes([0,8,16,24])),
                dict(op='vgatherprivate',type=WI,table=p(4),offsets=v(1)),
                un('vextract64',WI,v(2),lane=3),un('vextract64',WI,v(0),lane=3),bin('iadd',I,v(3),v(4))]
        funcs.append(dict(name='cfg51',params=[I]*4,result=I,cells=[WI],blocks=[
            dict(params=[],body=body,term=dict(op='jump',edge=dict(target=1,args=[result]))),
            dict(params=[WI],body=second,term=dict(op='return',arg=v(5)))]))
        decl.append('extern uint64_t cfg51(uint64_t,uint64_t,uint64_t,uint64_t);')
        checks.append('if(cfg51(a[0],a[1],a[2],a[3])!=2*oracle(2,a[3])) fail("cfg51",i);')
    source='''
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint64_t V2 __attribute__((vector_size(16)));
'''+('typedef uint64_t V4 __attribute__((vector_size(32)));\n' if wide_abi else '')+'\n'.join(decl)+'''
static uint64_t state=0x9e3779b97f4a7c15ULL;
static uint64_t next(void){state^=state<<13;state^=state>>7;state^=state<<17;return state;}
static uint64_t oracle(int k,uint64_t a){
    uint64_t count=0;
    if(k==0){for(int i=0;i<8;i++){count+=a&255;a>>=8;}}
    else {for(int i=0;i<(k==1?32:64);i++){count+=a&1;a>>=1;}}
    return count;
}
static void fail(const char *s,int i){fprintf(stderr,"%s trial %d failed\\n",s,i);exit(1);}
int main(int argc,char **argv){
  state^=strtoull(argv[2],0,10);
  for(int i=0;i<atoi(argv[1]);i++){
    uint64_t a[4],o[4];
    for(int j=0;j<4;j++){
      a[j]=i<256?((uint64_t)((i+j*61)&255)*UINT64_C(0x0101010101010101)):next();
      o[j]=i<25?(i+j*7)%25:next()%25;
    }
    if(i==256){a[0]=0xffffffff00000000ULL;a[1]=0x00000000ffffffffULL;a[2]=0xffffffffffffffffULL;a[3]=0;}
'''+ '\n'.join(checks)+'''
  }
  return 0;
}
'''
    # Count actual lane observations: one per scalar function, all ABI lanes.
    count=3*6+3*(2+(4 if wide_abi else 0))+2+4+(route is cfg)
    return dict(functions=funcs),source,count

def closed_gather(offsets):
    return dict(functions=[fun('main',[],I,[
        bits(WI,int.from_bytes(bytes(range(32)),'little')),bits(WI,lanes(offsets)),
        dict(op='vgatherprivate',type=WI,table=v(0),offsets=v(1)),
        un('vextract64',WI,v(2),lane=3)],v(3))])

def execute_image(root,image):
    path=root/'standalone';path.write_bytes(image);path.chmod(0o755)
    return subprocess.run([str(path)],cwd=root,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode

def reject(f):
    try:f()
    except (LinkError,ValueError,TypeError):return
    raise AssertionError('malformed typed fold/gather admitted')

def campaign(seed,rounds):
    state=w.host_state()
    no_pop=w.VectorState(state.max_leaf,state.leaf1_ecx&~(1<<23),state.leaf7_ebx,state.xcr0)
    modes=[('sse2',None)]
    if state.popcnt:modes.append(('popcnt-only',w.VectorState(1,1<<23,0,0)))
    if state.avx:modes.append(('avx',w.VectorState(state.max_leaf,state.leaf1_ecx,state.leaf7_ebx&~32,state.xcr0)))
    if state.avx2:modes += [('avx2',state),('avx2-no-popcnt',no_pop)]
    runs=[];traps=0;negative=0
    with tempfile.TemporaryDirectory(prefix='cycle51-') as tmp:
        root=Path(tmp);encoding=byte_checks(root)
        for label,mode in modes:
            for route in (fp,cfg):
                doc,c,checks=make_document(route,mode is not None and mode.avx)
                (root/'harness.c').write_text(c)
                row=dict(mode=label,route=route.__name__,cpu_checks=0)
                for allocated in (False,True):
                    objects,_,_=route.compile_objects(doc,packed_enabled=True,observation=mode,allocate_vectors=allocated)
                    # Inspect actual compiled scalar POPCNT, not only a
                    # standalone encoder; an AVX-only feature cannot select it.
                    pc=parse_object(next(x for x in objects if parse_object(x).name=='pc51_0')).text
                    assert (b'\xf3\x48\x0f\xb8\x45' in pc)==bool(mode and mode.popcnt)
                    if not mode or not mode.popcnt:assert fp.POP_COUNT in pc
                    paths=[]
                    for raw in objects:
                        obj=parse_object(raw);path=root/(obj.name+'.o');path.write_bytes(raw);paths.append(path.name)
                    flags=['-mavx'] if mode and mode.avx else ['-msse2','-mno-avx']
                    run(['gcc','-O2',*flags,'-fno-pie','-no-pie','harness.c',*paths,'-o','test51'],root)
                    run([str(root/'test51'),str(rounds),str(seed)],root)
                    row['cpu_checks']+=checks*rounds
                    row['allocated_text' if allocated else 'stack_text']=sum(len(parse_object(x).text) for x in objects)
                    # Every invalid-lane position plus signed-negative and
                    # extreme positive values, with all other offsets legal.
                    for lane in range(4):
                        for invalid in (25,31,32,1<<63,MASK):
                            o=[0,8,16,24];o[lane]=invalid
                            image,_=route.compile_executable(closed_gather(o),packed_enabled=True,
                                              observation=mode,allocate_vectors=allocated)
                            assert execute_image(root,image)==-4,(label,route.__name__,lane,invalid)
                            traps+=1
                    image,_=route.compile_executable(closed_gather([24,7,0,23]),packed_enabled=True,
                                      observation=mode,allocate_vectors=allocated)
                    assert execute_image(root,image)==23
                # Wrong types or operand arity must reject, not reinterpret.
                for malformed in (dict(op='vpopcount32',type='v4f64',arg=v(0)),
                                  dict(op='vgatherprivate',type=WI,table=v(0),offsets=v(2)),
                                  dict(op='vgatherprivate',type=WI,table=v(0),offsets=v(1),scale=8)):
                    wrong=closed_gather([0]*4);wrong['functions'][0]['body'][2]=malformed
                    reject(lambda:route.compile_executable(wrong,packed_enabled=True,observation=mode));negative+=1
                runs.append(row);print(row,flush=True)
    return dict(seed=seed,rounds=rounds,encodings=encoding,runs=runs,trap_checks=traps,negative_checks=negative)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed',type=int)
    parser.add_argument('--rounds',type=int,default=1024)
    parser.add_argument('--json',type=Path)
    parser.add_argument('--corpus',type=Path)
    parser.add_argument('--grow',action='store_true')
    parser.add_argument('--replay',action='store_true')
    args=parser.parse_args()
    if args.rounds<1 or (args.grow or args.replay) and not args.corpus:parser.error('invalid campaign options')
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    if args.corpus:
        args.corpus.mkdir(parents=True,exist_ok=True)
        if args.replay:
            for path in sorted(args.corpus.glob('*.failure.json')):
                old=json.loads(path.read_text())
                subprocess.run([sys.executable,'-B',__file__,'--seed',str(old['seed']),'--rounds',str(old['rounds'])],check=True)
                path.rename(path.with_suffix('.replayed.json'))
    if args.seed is None:
        pending=args.corpus/'next-seed' if args.corpus else None
        args.seed=int(pending.read_text()) if pending and pending.exists() else 510051
    try:metrics=campaign(args.seed,args.rounds)
    except Exception as exc:
        if args.corpus:
            (args.corpus/f'{args.seed}.failure.json').write_text(json.dumps(dict(seed=args.seed,rounds=args.rounds,error=str(exc)))+'\n')
        raise
    print(json.dumps(metrics,indent=2))
    if args.json:args.json.write_text(json.dumps(metrics,indent=2)+'\n')
    if args.corpus:
        (args.corpus/f'{args.seed}.pass.json').write_text(json.dumps(metrics,indent=2)+'\n')
        if args.grow:
            pending=args.corpus/'next-seed.tmp';pending.write_text(str(args.seed+1)+'\n');pending.replace(args.corpus/'next-seed')
if __name__=='__main__':main()

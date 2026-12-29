#!/usr/bin/env python3
"""Native CPU campaign for reference typed CFG: cyclic phi, mixed loops,
word operations, private memory, relocations, traps and ABI. Source is
represented SSA, not a native Monad compiler invocation.
"""
import argparse
import ctypes as C
import itertools
import json
from pathlib import Path
import math
import platform
import random
import signal
import struct
import subprocess
import sys
import tempfile
import copy

from optimize_cycle45 import (fp, p, v, bits, binary, unary, call, fun, document,
    MappedCode, run, execute, reject, MASK)
from optimize_cycle46 import abi as previous_abi
import TypedCFG as cfg
from StaticLink import require

WORD='i64'; VEC='v2i64'
U128=(1<<128)-1


def edge(target,*args): return dict(target=target,args=list(args))
def jump(target,*args): return dict(op='jump',edge=edge(target,*args))
def br(cond,yes,no): return dict(op='branch',cond=cond,yes=yes,no=no)
def ret(arg): return dict(op='return',arg=arg)
def block(params,body,term): return dict(params=list(params),body=list(body),term=term)
def function(name,params,result,blocks,cells=()):
    return dict(name=name,params=list(params),result=result,cells=list(cells),blocks=list(blocks))
def word(op,a,b): return binary(op,WORD,a,b)
def icmp(pred,a,b): return dict(word('icmp',a,b),pred=pred)
def load(cell): return dict(op='load',cell=cell)
def store(cell,arg): return dict(op='store',cell=cell,arg=arg)
def extract(arg,lane): return dict(unary('vextract64',VEC,arg),lane=lane)
def insert(arg,value,lane): return dict(unary('vinsert64',VEC,arg),word=value,lane=lane)


class Body:
    def __init__(self): self.steps=[];self.next=0
    def add(self,expr):
        self.steps.append(expr)
        if expr['op']=='store':return None
        index=self.next;self.next+=1;return v(index)


def entry_stub():
    return function('main',[],WORD,[block([], [bits(WORD,0)],ret(v(0)))])


def mapped(functions):
    image,layout=cfg.compile_executable(document(entry_stub(),*functions),packed_enabled=True)
    return MappedCode(image,layout)


def signed(x): return x-(1<<64) if x>>63 else x


def word_reference(op,a,b=0,pred=None):
    if op=='ipopcount': return a.bit_count()
    if op=='ipopcount32': return (a&0xffffffff).bit_count()
    if op=='iror32':
        count=b&31;value=a&0xffffffff
        return ((value>>count)|(value<<(32-count)))&0xffffffff
    if op=='ineg': return -a&MASK
    if op=='inot': return ~a&MASK
    if op=='ilowbit': return a&-a
    if op=='iclearlowbit': return a&(a-1)
    if op=='imasklowbit': return (a^(a-1))&MASK
    if op in ('ibswap32','ibswap64'):
        n=4 if op=='ibswap32' else 8
        return int.from_bytes((a&((1<<(8*n))-1)).to_bytes(n,'little'),'big')
    if op=='icmp':
        x,y=(signed(a),signed(b)) if pred.startswith('s') else (a,b)
        return int({'eq':x==y,'ne':x!=y,'lt':x<y,'le':x<=y,'gt':x>y,'ge':x>=y}[pred[-2:]])
    if op in ('isdiv','isrem','iudiv','iurem'):
        if op[1]=='s':
            x,y=signed(a),signed(b)
            if y==0 or (x==-(1<<63) and y==-1): return None
            q=(abs(x)//abs(y))*(-1 if (x<0)!=(y<0) else 1)
            return (q if op=='isdiv' else x-q*y)&MASK
        if b==0:return None
        return a//b if op=='iudiv' else a%b
    count=b&63
    return {'iadd':a+b,'isub':a-b,'imul':a*b,'iand':a&b,'ior':a|b,'ixor':a^b,
            'ishl':a<<count,'ilshr':a>>count,'iashr':signed(a)>>count,
            'irotl':(a<<count)|(a>>(64-count)), 'irotr':(a>>count)|(a<<(64-count))}[op]&MASK


def word_campaign(root,rng,rounds):
    # All fixed scratch sequences independently assembled and checked.
    asm={'iadd':'add rax,rcx','isub':'sub rax,rcx','imul':'imul rax,rcx',
         'iand':'and rax,rcx','ior':'or rax,rcx','ixor':'xor rax,rcx',
         'isdiv':'cqo; idiv rcx','isrem':'cqo; idiv rcx; mov rax,rdx',
         'iudiv':'xor edx,edx; div rcx','iurem':'xor edx,edx; div rcx; mov rax,rdx',
         'ishl':'shl rax,cl','ilshr':'shr rax,cl','iashr':'sar rax,cl',
         'irotl':'rol rax,cl','irotr':'ror rax,cl','iror32':'ror eax,cl','ineg':'neg rax','inot':'not rax',
         'ibswap64':'bswap rax','ibswap32':'bswap eax',
         'ilowbit':'mov rcx,rax; neg rax; and rax,rcx',
         'iclearlowbit':'lea rcx,[rax-1]; and rax,rcx',
         'imasklowbit':'lea rcx,[rax-1]; xor rax,rcx',
         'ipopcount': 'mov rdx,rax; shr rdx,1; movabs rcx,0x5555555555555555; and rdx,rcx; sub rax,rdx; '
         'movabs rcx,0x3333333333333333; mov rdx,rax; and rax,rcx; shr rdx,2; and rdx,rcx; add rax,rdx; '
         'mov rdx,rax; shr rdx,4; add rax,rdx; movabs rcx,0x0f0f0f0f0f0f0f0f; and rax,rcx; '
         'movabs rcx,0x0101010101010101; imul rax,rcx; shr rax,56'}
    asm['ipopcount32']='mov eax,eax; '+asm['ipopcount']
    byte_stream=b''.join((fp.WORD_BINARY|fp.WORD_UNARY)[op] for op in asm)
    ccs=dict(eq='e',ne='ne',slt='l',sle='le',sgt='g',sge='ge',ult='b',ule='be',ugt='a',uge='ae')
    lines=list(asm.values())
    for pred,cc in ccs.items():
        lines.append(f'cmp rax,rcx; set{cc} al; movzx eax,al')
        byte_stream+=bytes([0x48,0x39,0xc8,0x0f,0x90|fp.WORD_PRED[pred],0xc0,0x0f,0xb6,0xc0])
    # GNU chooses cmp rax,rcx 48 39 c8; alternate 3b c1 is also legal.
    lines.extend(['test rax,rax','ud2']);byte_stream+=b'\x48\x85\xc0\x0f\x0b'
    (root/'word.s').write_text('.intel_syntax noprefix\n.text\n'+'\n'.join(lines)+'\n')
    run(['as','--64','-o','word.o','word.s'],root)
    run(['objcopy','-O','binary','-j','.text','word.o','word.bin'],root)
    assert (root/'word.bin').read_bytes()==byte_stream,'GNU word encoding differs'
    specs=[(op,None) for op in (*fp.WORD_BINARY,*fp.WORD_UNARY)]+[('icmp',pred) for pred in fp.WORD_PRED]
    fs=[]
    for i,(op,pred) in enumerate(specs):
        expr=unary(op,WORD,p(0)) if op in fp.WORD_UNARY else icmp(pred,p(0),p(1)) if pred else word(op,p(0),p(1))
        fs.append(function(f'w{i}',[WORD,WORD],WORD,[block([], [expr],jump(1,v(0))),block([WORD],[],ret(p(2)))]))
    code=mapped(fs); checks=0
    edges=(0,1,2,31,32,63,64,127,255,1<<31,1<<32,(1<<63)-1,1<<63,MASK-1,MASK)
    cases=list(itertools.product(edges,repeat=2))+[(rng.getrandbits(64),rng.getrandbits(64)) for _ in range(rounds)]
    try:
        for i,(op,pred) in enumerate(specs):
            f=code.fn(f'w{i}',params=(C.c_uint64,)*2)
            for x,y in cases:
                expected=word_reference(op,x,y,pred)
                if expected is not None:
                    result=f(x,y)
                    assert result==expected,(op,pred,x,y,result,expected)
                    checks+=1
    finally:code.close()
    return len(lines),checks


# The loop phi list has a two-vector swap, another vector updated by
# a direct call, two FP accumulators, and an i64 trip count. Three typed
# cells exercise zero initialization, store ordering and non-value stores.
LOOP_TYPES=[WORD,VEC,VEC,VEC,'f64','f32']
PARAM_TYPES=[WORD]*6
CELL_TYPES=[WORD,VEC,'f64','f32']
N=len(PARAM_TYPES)


def loop_leaf():
    # A legacy straight-line vector function participates in the same
    # closed CFG module and returns a vector across the ABI.
    return fun('vleaf',[VEC,VEC],VEC,[binary('vadd',VEC,p(0),p(1))],v(0))


def mixed_loop(name,which):
    b=Body()
    a=b.add(unary('vsplat64',VEC,p(1)));a=b.add(insert(a,p(2),1))
    other=b.add(unary('vsplat64',VEC,p(3)));other=b.add(insert(other,p(4),1))
    accum=b.add(load(1)) # initially zero vector
    f64=b.add(unary('sitofp','f64',p(5)));f32=b.add(unary('sitofp','f32',p(5)))
    entry=block([],b.steps,jump(1,p(0),a,other,accum,f64,f32))
    b=Body();n,a,other,accum,f64,f32=[p(N+i) for i in range(6)]
    one=b.add(bits(WORD,1));decrement=b.add(word('isub',n,one))
    newvec=b.add(call('vleaf',[accum,a]))
    step64=b.add(bits('f64',0x3ff4000000000000));new64=b.add(binary('add','f64',f64,step64))
    step32=b.add(bits('f32',0x3f000000));new32=b.add(binary('add','f32',f32,step32))
    cell=b.add(load(0));low=b.add(extract(a,0));total=b.add(word('iadd',cell,low))
    b.add(store(0,total));b.add(store(1,a));b.add(store(2,f64));b.add(store(3,f32))
    # True edge is a self-edge, swaps old A and B simultaneously.
    # False edge carries exactly the old values, no computed increment.
    loop=block(LOOP_TYPES,b.steps,br(n,edge(1,decrement,other,a,newvec,new64,new32),edge(2,a,other,accum,f64,f32)))
    b=Body()
    if which<6:
        result=b.add(extract(p(N+which//2),which%2))
    elif which==6:
        result=b.add(unary('bitout','f64',p(N+3)))
    elif which==7:
        result=b.add(unary('bitout','f32',p(N+4)))
    elif which==8:
        result=b.add(load(0))
    elif which in (9,10):
        value=b.add(load(1));result=b.add(extract(value,which-9))
    elif which==11:
        value=b.add(load(2));result=b.add(unary('bitout','f64',value))
    else:
        value=b.add(load(3));result=b.add(unary('bitout','f32',value))
    exit_=block(LOOP_TYPES[1:],b.steps,ret(result))
    return function(name,PARAM_TYPES,WORD,[entry,loop,exit_],CELL_TYPES)


def float_bits(x,fmt): return int.from_bytes(struct.pack('<'+fmt,x),'little')


def mixed_reference(n,a0,a1,b0,b1,start):
    a=(a0,a1);b=(b0,b1);acc=(0,0);total=0
    f64=float(signed(start));f32=f64
    for _ in range(n):
        total=(total+a[0])&MASK
        acc=tuple((x+y)&MASK for x,y in zip(acc,a));a,b=b,a
        f64+=1.25;f32+=0.5
    total=(total+a[0])&MASK
    return (*a,*b,*acc,float_bits(f64,'d'),float_bits(f32,'f'),total,*a,float_bits(f64,'d'),float_bits(f32,'f'))


def mixed_campaign(rng,rounds):
    functions=[mixed_loop(f'm{i}',i) for i in range(13)]+[loop_leaf()]
    code=mapped(functions);checks=0
    cases=[(n,0,MASK,1,1<<63,(-8)&MASK) for n in (0,1,2,3,7,32)]
    cases += [(rng.randrange(33),*(rng.getrandbits(64) for _ in range(4)),rng.randint(-1000,1000)&MASK)
              for _ in range(rounds)]
    try:
        fns=[code.fn(f'm{i}',params=(C.c_uint64,)*6) for i in range(13)]
        for args in cases:
            expected=mixed_reference(*args)
            got=tuple(f(*args) for f in fns)
            assert got==expected,(args,got,expected)
            checks+=len(got)
    finally:code.close()
    return checks,functions


def remap_blocks(f,permutation):
    # Shuffle physical layout (entry remains zero), then rewrite all edges.
    reverse={old:new for new,old in enumerate(permutation)}
    f=copy.deepcopy(f);f['blocks']=[f['blocks'][old] for old in permutation]
    for b in f['blocks']:
        t=b['term']
        for k in ('edge','yes','no'):
            if k in t:t[k]['target']=reverse[t[k]['target']]
    return f


def graph_function(name,addend,xormask,permutation):
    # entry, header, odd, even, merge, exit. All blocks are reachable.
    # Conditional edges in header test non-canonical truthiness of x&1;
    # merge has a backedge and an exit, both carry typed phi arguments.
    blocks=[
        block([],[],jump(1,p(0),p(1))),
        block([WORD,WORD],[bits(WORD,1),word('iand',p(3),v(0))],
              br(v(1),edge(2,p(2),p(3)),edge(3,p(2),p(3)))),
        block([WORD,WORD],[bits(WORD,addend),word('iadd',p(3),v(0))],jump(4,p(2),v(1))),
        block([WORD,WORD],[bits(WORD,xormask),word('ixor',p(3),v(0))],jump(4,p(2),v(1))),
        block([WORD,WORD],[bits(WORD,1),word('isub',p(2),v(0))],br(v(1),edge(1,v(1),p(3)),edge(5,p(3)))),
        block([WORD],[],ret(p(2))),
    ]
    return remap_blocks(function(name,[WORD,WORD],WORD,blocks),permutation)


def graph_campaign(rng,rounds):
    specs=[];fs=[]
    for i in range(64):
        addend=rng.getrandbits(64);xormask=rng.getrandbits(64)
        perm=list(range(1,6));rng.shuffle(perm)
        fs.append(graph_function(f'g{i}',addend,xormask,[0,*perm]))
        specs.append((addend,xormask))
    code=mapped(fs);checks=0
    try:
        for i,(addend,xormask) in enumerate(specs):
            fn=code.fn(f'g{i}',params=(C.c_uint64,)*2)
            for _ in range(rounds):
                n=rng.randrange(1,32);x=rng.getrandbits(64);expected=x
                for _ in range(n):
                    expected=((expected+addend)&MASK) if expected&1 else expected^xormask
                got=fn(n,x)
                assert got==expected,(i,n,x,got,expected)
                checks+=1
    finally:code.close()
    return checks,len(fs)


def recursive_function():
    # Branch to base or recursive block; self CALL relocates exactly once
    # per recursion level. Function parameters remain readable in all blocks.
    return function('factorial',[WORD],WORD,[
        block([],[],br(p(0),edge(1),edge(2))),
        block([],[bits(WORD,1),word('isub',p(0),v(0)),call('factorial',[v(1)]),word('imul',p(0),v(2))],ret(v(3))),
        block([],[bits(WORD,1)],ret(v(0)))])


def additional(root):
    # Both arms target the same block with different arguments; condition
    # is intentionally a noncanonical word, not required to be 0 or 1.
    same=function('same',[WORD,WORD,WORD],WORD,[
        block([],[],br(p(0),edge(1,p(1),p(2)),edge(1,p(2),p(1)))),
        block([WORD,WORD],[word('isub',p(3),p(4))],ret(v(0)))])
    code=mapped([same,recursive_function()]);checks=0
    try:
        fn=code.fn('same',params=(C.c_uint64,)*3)
        for cond in (0,1,2,1<<63,MASK):
            for x,y in ((1,9),(MASK,0),(0,MASK)):
                assert fn(cond,x,y)==((x-y if cond else y-x)&MASK);checks+=1
        factorial=code.fn('factorial',params=(C.c_uint64,))
        for i in range(24):
            assert factorial(i)==math.factorial(i)&MASK;checks+=1
    finally:code.close()
    # Actual hardware traps in isolated subprocesses, not ctypes process.
    trap_cases=[(block([],[],dict(op='trap')),-signal.SIGILL),
        (block([], [bits(WORD,1),bits(WORD,0),word('iudiv',v(0),v(1))],ret(v(2))),-signal.SIGFPE),
        (block([], [bits(WORD,1<<63),bits(WORD,MASK),word('isdiv',v(0),v(1))],ret(v(2))),-signal.SIGFPE)]
    for i,(b,expected) in enumerate(trap_cases):
        image,_=cfg.compile_executable(document(function('main',[],WORD,[b])))
        execute(root/f'trap{i}',image,expected)
    return checks,len(trap_cases)


class CFGABI:
    @staticmethod
    def compile_objects(doc,packed_enabled=False):
        # Force the old independent C ABI fixture through actual CFG edge
        # handoff (all function arguments, including spills, are accessible).
        functions=[]
        for f in doc['functions']:
            names=f['params'];body=f['body'];retarg=f['return']
            # body remains at entry; send result through a phi block.
            entry=block([],body,jump(1,retarg))
            finish=block([f['result']],[],ret(p(len(names))))
            functions.append(function(f['name'],names,f['result'],[entry,finish]))
        return cfg.compile_objects(document(*functions),packed_enabled=packed_enabled)


def parallel_campaign(rng,rounds):
    # Independent concrete value simulation, not the symbolic verifier's
    # dictionary algorithm. Distinct arbitrary bit patterns expose clobbers.
    graphs=actions_total=baseline=0
    shapes=[WORD,'f32','f64',VEC,'v4f32']
    for _ in range(rounds*4):
        n=rng.randrange(1,33)
        dest_types=[rng.choice(shapes) for _ in range(n)]
        types=tuple(dest_types*3)
        moves=[]
        for i,t in enumerate(dest_types):
            sources=[j for j in range(3*n) if not n<=j<2*n and types[j]==t]
            moves.append(cfg.Move(t,rng.choice(sources),n+i,i))
        actions=cfg.schedule_copies(moves)
        assert actions is not None and cfg.verify_copies(types,moves,actions)
        original=[rng.getrandbits(8*fp.WIDTHS[t]) for t in types]
        state=original[:]
        for c in actions: state[c.destination]=state[c.source]
        assert all(state[m.destination]==original[m.source] for m in moves)
        assert len(actions)<=2*len(moves)
        graphs+=1;actions_total+=len(actions);baseline+=2*len(moves)
    swap=(cfg.Move(WORD,1,2,0),cfg.Move(WORD,0,3,1))
    actions=cfg.schedule_copies(swap)
    assert len(actions)==3 and cfg.verify_copies((WORD,)*4,swap,actions)
    broken=(cfg.CopyAction(WORD,1,0),cfg.CopyAction(WORD,0,1))
    assert not cfg.verify_copies((WORD,)*4,swap,broken)
    assert cfg.schedule_copies([cfg.Move(WORD,0,1,0)])==()
    direct=(cfg.Move(WORD,2,3,0),cfg.Move(WORD,0,4,1))
    assert len(cfg.schedule_copies(direct))==2
    return graphs,actions_total,baseline


def negatives():
    good=function('main',[],WORD,[block([], [bits(WORD,7)],jump(1,v(0))),block([WORD],[],ret(p(0)))])
    cases=[]
    def mutate(fn):
        d=copy.deepcopy(good);fn(d);cases.append(document(d))
    mutate(lambda f:f['blocks'][0]['term']['edge'].update(target=8))
    mutate(lambda f:f['blocks'][0]['term']['edge'].update(args=[]))
    mutate(lambda f:f['blocks'][0]['body'][0].update(type='f64'))
    mutate(lambda f:f['blocks'][0]['term']['edge'].update(args=[v(1)]))
    mutate(lambda f:f['blocks'][1]['term'].update(arg=v(0))) # no cross-block local
    mutate(lambda f:f['blocks'][0].update(params=[WORD]))
    mutate(lambda f:f['blocks'].append(block([], [bits(WORD,0)],ret(v(0)))))
    mutate(lambda f:f['blocks'][0]['body'].insert(0,load(0)))
    mutate(lambda f:f['blocks'][0]['body'].append(store(0,v(0))))
    mutate(lambda f:(f.update(cells=['f32']),f['blocks'][0]['body'].append(store(0,v(0)))))
    mutate(lambda f:f['blocks'][0].update(term=br(v(9),edge(1,v(0)),edge(1,v(0)))))
    mutate(lambda f:f['blocks'][0].update(term={'op':'raw','bytes':[0xc3]}))
    mutate(lambda f:f['blocks'][0]['term']['edge'].update(target=True))
    mutate(lambda f:f['blocks'][0]['body'].append({'op':'iadd','type':'f64','left':v(0),'right':v(0)}))
    mutate(lambda f:f.update(blocks=[]))
    mutate(lambda f:f.update(cells=[WORD]*257))
    for doc in cases:reject(lambda:cfg.compile_executable(doc,packed_enabled=True))
    reject(lambda:cfg.compile_executable(document(good),enabled=False))
    packed=function('main',[],WORD,[block([], [bits(WORD,0)],ret(v(0)))],[VEC])
    reject(lambda:cfg.compile_executable(document(packed)))
    # An effect step cannot be named by a local ordinal.
    bad=function('main',[],WORD,[block([], [bits(WORD,0),store(0,v(0))],ret(v(1)))],[WORD])
    reject(lambda:cfg.compile_executable(document(bad)))
    # Invalid relocation targets/hole overlap are independently rejected.
    e=cfg.Emitter();e.branch(1);reject(e.resolve)
    e=cfg.Emitter();e.mark(0);e.branch(0);e.refs.append((1,'bad'));reject(e.resolve)
    return len(cases)+5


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
    if platform.machine() not in ('x86_64','AMD64'):
        raise SystemExit('BLOCKED: x86-64 CPU required')
    if args.corpus:
        args.corpus.mkdir(parents=True,exist_ok=True)
        seedfile=args.corpus/'next-seed'
        if args.replay:
            for path in sorted(args.corpus.glob('*.failure.json')):
                old=json.loads(path.read_text())
                print(f"REPLAY {old['seed']}",flush=True)
                subprocess.run([sys.executable,'-B',__file__,'--seed',str(old['seed']),'--rounds',str(old['rounds'])],check=True)
                path.rename(path.with_suffix('.replayed.json'))
    seed=args.seed if args.seed is not None else int(seedfile.read_text()) if args.corpus and seedfile.exists() else 470047
    rng=random.Random(seed)
    result={'seed':seed,'rounds':args.rounds}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            n,checks=word_campaign(root,rng,args.rounds)
            result.update(encodings=n,word=checks);print(f'PASS GNU as {n} sequences; {checks} word CPU cases',flush=True)
            mixed,_=mixed_campaign(rng,args.rounds)
            result['mixed']=mixed;print(f'PASS {mixed} mixed loop / cyclic phi / memory results',flush=True)
            checks,graphs=graph_campaign(rng,args.rounds)
            result.update(graphs=graphs,graph_checks=checks);print(f'PASS {graphs} permuted CFGs, {checks} CPU results',flush=True)
            calls,traps=additional(root);result.update(recursion_and_same_target=calls,traps=traps)
            print(f'PASS {calls} recursion/same-target checks, {traps} isolated hardware traps',flush=True)
            count=previous_abi(root,compiler=CFGABI);result['abi']=count
            print(f'PASS {count} independent C ABI cases through CFG phi edges',flush=True)
            graphs,actions,baseline=parallel_campaign(rng,args.rounds)
            result.update(parallel_graphs=graphs,parallel_actions=actions,parallel_baseline=baseline)
            print(f'PASS {graphs} parallel-copy graph replays: {actions} copies vs {baseline} conservative copies',flush=True)
            count=negatives();result['reject']=count;print(f'PASS {count} malformed source or fixup rejections',flush=True)
            source=Path(__file__).resolve().parents[2]/'Examples'/'TypedCFG47.json'
            image,_=cfg.compile_executable(json.loads(source.read_text()),packed_enabled=True)
            execute(root/'cfg-example',image,42);result['elf_bytes']=len(image)
            print(f'PASS direct ELF, {len(image)} bytes, exit 42',flush=True)
    except Exception as exc:
        if args.corpus:(args.corpus/f'{seed}.failure.json').write_text(json.dumps({**result,'error':str(exc)},indent=2))
        raise
    if args.corpus:
        (args.corpus/f'{seed}.pass.json').write_text(json.dumps(result,indent=2))
        if args.grow:
            pending=seedfile.with_suffix('.tmp');pending.write_text(str(seed+args.rounds));pending.replace(seedfile)
    return 0


if __name__=='__main__':raise SystemExit(main())

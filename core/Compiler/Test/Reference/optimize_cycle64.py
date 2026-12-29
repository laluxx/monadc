#!/usr/bin/env python3
"""Cycle 64: independent path oracle, physical frame audit, CPU differential.
No native Monad compiler is implied by these reference results.
"""
import ctypes as C
from dataclasses import replace
import json
import mmap
import platform
import random
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

# Standalone even when earlier delta-only regression helpers are absent.
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'Driver'))
import TypedCFG as cfg
import ScalarFP as fp
from StaticLink import link_objects, read_contracts, read_image

WORD='i64'
MASK=(1<<64)-1

def p(i): return ['p',i]
def v(i): return ['v',i]
def bits(t,n): return dict(op='bits',type=t,bits=n)
def word(op,a,b): return dict(op=op,type=WORD,left=a,right=b)
def call(name,args): return dict(op='call',target=name,args=args)
def block(params,body,term): return dict(params=list(params),body=list(body),term=term)
def function(name,params,result,blocks,cells=()):
    return dict(name=name,params=list(params),result=result,blocks=list(blocks),cells=list(cells))
def edge(target,*args): return dict(target=target,args=list(args))
def jump(target,*args): return dict(op='jump',edge=edge(target,*args))
def br(cond,yes,no): return dict(op='branch',cond=cond,yes=yes,no=no)
def ret(arg): return dict(op='return',arg=arg)
def load(cell): return dict(op='load',cell=cell)
def store(cell,arg): return dict(op='store',cell=cell,arg=arg)
def document(*functions): return dict(functions=list(functions))
def entry_stub(): return function('main',[],WORD,[block([], [bits(WORD,0)],ret(v(0)))])


class MappedCode:
    """Map validated text RW, then switch to RX before invoking it."""
    def __init__(self,image,layout):
        text=read_image(image)
        self.map=mmap.mmap(-1,len(text),prot=mmap.PROT_READ|mmap.PROT_WRITE)
        self.map.write(text)
        self.base=C.addressof(C.c_char.from_buffer(self.map))
        self.placements=dict(layout.placements)
        libc=C.CDLL(None,use_errno=True)
        libc.mprotect.argtypes=[C.c_void_p,C.c_size_t,C.c_int]
        libc.mprotect.restype=C.c_int
        if libc.mprotect(self.base,len(text),mmap.PROT_READ|mmap.PROT_EXEC):
            self.map.close()
            raise OSError(C.get_errno(),'mprotect RX')
    def fn(self,name,result=C.c_uint64,params=()):
        return C.CFUNCTYPE(result,*params)(self.base+self.placements[name])
    def close(self): self.map.close()


def checked(*functions, packed=True):
    return cfg.check_module(document(*functions),packed_enabled=packed)


def executable(functions, optimize, overlay):
    funcs,signatures=checked(*functions)
    objects=[];contracts={}; sizes={}
    for f in funcs:
        code,refs,calls=cfg.compile_function(f,signatures,overlay=overlay,optimize_cells=optimize,color=False)
        objects.append(fp.canonical_object(f.name,code,refs))
        contracts[f.name]=fp.object_contract(len(f.params),calls,refs)
        sizes[f.name]=len(code)
    image,layout=link_objects(objects,'main',read_contracts(contracts))
    return image,layout,sizes


def count_stores(f):
    return sum(s['op']=='store' for b in f.blocks for s,_ in b.steps)


def chain(n):
    return function('chain',[],WORD,[
        block([], [load(0),bits(WORD,i+1),word('iadd',v(0),v(1)),store(0,v(2)),
                   store(1,v(1)),store(1,v(2))],
              jump(i+1) if i+1<n else ret(v(2)))
        for i in range(n)], [WORD,WORD])


def diamond():
    return function('diamond',[WORD,WORD],WORD,[
        block([], [store(0,p(1)),store(1,p(1))],br(p(0),edge(1),edge(2))),
        block([], [bits(WORD,41),store(0,v(0))],jump(3)),
        block([], [],jump(3)),
        block([], [load(0)],ret(v(0)))], [WORD,WORD])


def loop():
    return function('loop',[WORD,WORD],WORD,[
        block([], [store(0,p(1))],jump(1,p(0))),
        block([WORD], [],br(p(2),edge(2,p(2)),edge(3))),
        block([WORD],[load(0),bits(WORD,1),word('iadd',v(0),v(1)),store(0,v(2)),
            store(1,v(2)),word('isub',p(2),v(1))],jump(1,v(3))),
        block([], [load(0)],ret(v(0)))], [WORD,WORD])


def swaps():
    return function('swaps',[WORD,WORD,WORD],WORD,[
        block([], [],jump(1,p(0),p(1),p(2))),
        block([WORD,WORD,WORD],[bits(WORD,1),word('isub',p(3),v(0))],
            br(p(3),edge(2,v(1),p(5),p(4)),edge(3,p(4)))),
        block([WORD,WORD,WORD],[bits(WORD,0),word('iadd',p(3),v(0))],
            jump(1,v(1),p(4),p(5))),
        block([WORD],[],ret(p(3))) ])


def cpu():
    funcs=[entry_stub(),chain(128),diamond(),loop(),swaps()]
    old,old_layout,old_size=executable(funcs,False,False)
    new,new_layout,new_size=executable(funcs,True,True)
    baseline=MappedCode(old,old_layout); optimized=MappedCode(new,new_layout)
    cases=0
    try:
        for mapped in (baseline,optimized):
            assert mapped.fn('chain')()==128*129//2;cases+=1
        args=(C.c_uint64,C.c_uint64)
        for flag in (0,1,7):
            for x in (0,1,33,MASK):
                expected=41 if flag else x
                for mapped in (baseline,optimized):
                    assert mapped.fn('diamond',params=args)(flag,x)==expected;cases+=1
        for n in range(65):
            for x in (0,41,MASK-5):
                for mapped in (baseline,optimized):
                    assert mapped.fn('loop',params=args)(n,x)==(x+n)&MASK;cases+=1
            for mapped in (baseline,optimized):
                assert mapped.fn('swaps',params=(C.c_uint64,)*3)(n,13,29)==(29 if n%2 else 13);cases+=1
    finally:
        baseline.close();optimized.close()
    f=checked(funcs[1])[0][0]
    before=cfg.frame_plan(f,False);after=cfg.frame_plan(f,color=False)
    pruned=cfg.prune_cells(f)
    assert before.size==3088 and after.size==48
    assert count_stores(f)-count_stores(pruned)==257 # last cell0 write is also dead
    assert new_size['chain']<old_size['chain']
    return dict(cpu_results=cases,chain_frame_before=before.size,chain_frame_after=after.size,
        chain_text_before=old_size['chain'],chain_text_after=new_size['chain'],
        chain_stores_removed=count_stores(f)-count_stores(pruned))


def path_read(f,starts,cell):
    """Independent existential path search, stopping at first access to cell.
    Unlike dataflow, does not compute transfer summaries or a fixed point.
    """
    seen=set();work=list(starts)
    while work:
        i=work.pop()
        if i in seen:continue
        seen.add(i);b=f.blocks[i]
        for s,_ in b.steps:
            if s['op'] in ('load','store') and s['cell']==cell:
                if s['op']=='load': return True
                break
        else:
            work.extend(cfg.cell_successors(b))
    return False


def random_graph(rng,n,cells):
    blocks=[]
    # reachability guaranteed by the forward edge; alternate edges create cycles.
    for i in range(n):
        steps=[bits(WORD,i)]
        for _ in range(rng.randrange(10)):
            c=rng.randrange(cells)
            steps.append(load(c) if rng.randrange(3)==0 else store(c,v(0)))
        term=ret(v(0)) if i==n-1 else br(v(0),edge(i+1),edge(rng.randrange(n)))
        blocks.append(block([],steps,term))
    return checked(function('random',[],WORD,blocks,[WORD]*cells))[0][0]


def oracle():
    rng=random.Random(640064);points=0;removed=0;graphs=0
    for _ in range(360):
        f=random_graph(rng,rng.randrange(2,38),rng.randrange(1,10))
        incoming,outgoing=cfg.cell_liveness(f)
        assert (incoming,outgoing)==cfg.replay_cell_liveness(f)
        pruned=cfg.prune_cells(f)
        for i,b in enumerate(f.blocks):
            expected_in={c for c in range(len(f.cells)) if path_read(f,[i],c)}
            expected_out={c for c in range(len(f.cells)) if path_read(f,cfg.cell_successors(b),c)}
            assert incoming[i]==expected_in and outgoing[i]==expected_out
            assert tuple((s,t) for s,t in b.steps if s['op']!='store')==tuple((s,t) for s,t in pruned.blocks[i].steps if s['op']!='store')
            # Independently test each individual write against the next
            # same-cell access or a reachable read before an overwrite.
            expected=[]
            for j,(s,t) in enumerate(b.steps):
                if s['op']!='store': expected.append((s,t));continue
                cell=s['cell']
                first=next((x for x,_ in b.steps[j+1:] if x['op'] in ('load','store') and x['cell']==cell),None)
                live=first['op']=='load' if first else cell in expected_out
                if live: expected.append((s,t))
                else: removed+=1
            assert tuple(expected)==pruned.blocks[i].steps
            points+=2*len(f.cells)+len(b.steps)
        graphs+=1
    return dict(oracle_graphs=graphs,oracle_checks=points,oracle_stores_removed=removed)


def layout():
    rng=random.Random(64);valid=0;rejects=0
    shapes=('i64','ptr','f32','f64','v2i64','v4i64')
    for _ in range(300):
        # Directly construct checked type inventory to isolate allocation.
        blocks=[]
        for i in range(rng.randrange(2,32)):
            params=tuple(rng.choices(shapes,k=rng.randrange(5))) if i else ()
            locals_=tuple(rng.choices(shapes,k=rng.randrange(6)))
            blocks.append(cfg.CheckedBlock(params,(),locals_,dict(op='trap')))
        f=cfg.CheckedCFG('layout',('i64',),('f64',),'i64',tuple(blocks))
        frame=cfg.frame_plan(f,color=False)
        assert cfg.audit_frame(f,frame) and frame.size<=cfg.frame_plan(f,False).size
        assert cfg.frame_plan(f,color=False)==frame
        for i,(b,place) in enumerate(zip(f.blocks,frame.placements)):
            for j,t in enumerate(b.params):
                assert frame.types[frame.ordinal(i,p(j+1))]==t
            for j,t in enumerate(b.locals):
                assert frame.types[frame.ordinal(i,v(j))]==t
        valid+=1
        i=next((i for i,b in enumerate(f.blocks) if b.params),None)
        if i is not None:
            places=list(frame.placements); places[i]=replace(places[i],stage=places[i].base)
            assert not cfg.audit_frame(f,replace(frame,placements=tuple(places)));rejects+=1
        places=list(frame.placements);places[0]=replace(places[0],base=0)
        assert not cfg.audit_frame(f,replace(frame,placements=tuple(places)));rejects+=1
    return dict(layout_cases=valid,layout_mutations_rejected=rejects)


def mixed_cells():
    """Each representation: entry zero is observed, a live write crosses
    an edge, an identically typed dead write is removed, and external
    stores are never pruned or widened."""
    types=tuple(fp.TYPES); funcs=[entry_stub()]
    for idx,t in enumerate(types):
        funcs.append(function('typed'+str(idx),['ptr']*3,WORD,[
            block([], [load(0),dict(op='pstore',type=t,base=p(0),value=v(0)),
                       dict(op='pload',type=t,base=p(2)),store(0,v(2)),store(1,v(2))],jump(1)),
            block([], [load(0),dict(op='pstore',type=t,base=p(1),value=v(0)),bits(WORD,123)],ret(v(2)))],
            [t,t]))
    rng=random.Random(6400);cases=0
    for optimize in (False,True):
        image,layout,_=executable(funcs,optimize,optimize)
        mapped=MappedCode(image,layout)
        try:
            for idx,t in enumerate(types):
                width=fp.WIDTHS[t]
                fn=mapped.fn('typed'+str(idx),params=(C.c_void_p,)*3)
                for _ in range(8):
                    pattern=rng.randbytes(width)
                    source=C.create_string_buffer(pattern,width)
                    if t=='ptr':
                        pattern=C.addressof(source).to_bytes(8,'little')
                        C.memmove(source,pattern,width)
                    zero=C.create_string_buffer(b'Z'*(width+16),width+16)
                    out=C.create_string_buffer(b'Z'*(width+16),width+16)
                    assert fn(C.addressof(zero)+8,C.addressof(out)+8,C.addressof(source))==123
                    assert bytes(zero)==b'Z'*8+bytes(width)+b'Z'*8
                    assert bytes(out)==b'Z'*8+pattern+b'Z'*8
                    cases+=1
        finally:
            mapped.close()
    return dict(mixed_representations=len(types),mixed_cell_cpu_results=cases)


def observable():
    # A store is dead, but its call operand must still execute.
    leaf=function('leaf',[WORD],WORD,[block([], [bits(WORD,1),word('iadd',p(0),v(0))],ret(v(1)))])
    main=function('main',[],WORD,[block([], [bits(WORD,9),call('leaf',[v(0)]),store(0,v(1)),bits(WORD,17)],ret(v(2)))],[WORD])
    f,signatures=checked(main,leaf)
    pruned=cfg.prune_cells(f[0])
    assert count_stores(pruned)==0
    assert cfg.compile_function(f[0],signatures)[2]==cfg.compile_function(f[0],signatures,optimize_cells=False)[2]
    trap=function('main',[],WORD,[block([], [bits(WORD,3),bits(WORD,0),word('iudiv',v(0),v(1)),store(0,v(2)),bits(WORD,0)],ret(v(3)))],[WORD])
    with tempfile.TemporaryDirectory(prefix='cycle64-') as name:
        for f,expected in ((main,17),(trap,-signal.SIGFPE)):
            for optimized in (False,True):
                image,_,_=executable([f,leaf] if f is main else [f],optimized,optimized)
                path=Path(name)/'program';path.write_bytes(image);path.chmod(0o700)
                assert subprocess.run([str(path)],cwd=name).returncode==expected
    return dict(observable_cases=4)


if __name__=='__main__':
    if platform.machine() not in ('x86_64','AMD64'):
        raise SystemExit('BLOCKED: x86-64 CPU required')
    result={}
    for test in (cpu,oracle,layout,mixed_cells,observable):
        result.update(test())
    print(json.dumps(result,sort_keys=True))

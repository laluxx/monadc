#!/usr/bin/env python3
"""Cycle 65: global nominal SSA liveness, independent path and ownership
oracles, typed spill coloring, real AMD64 old/new executable differential.
"""
from dataclasses import replace
import ctypes as C
import itertools
import json
import platform
import random
import signal
import subprocess
import tempfile
from pathlib import Path

from optimize_cycle64 import (cfg,fp,p,v,bits,word,call,block,function,edge,jump,br,ret,
    load,store,document,entry_stub,MappedCode,WORD,MASK,checked,chain,diamond,loop,swaps)
from StaticLink import link_objects, read_contracts


def executable(functions,color,overlay=True,optimize=True,vectors=True):
    funcs,signatures=checked(*functions)
    objects=[];contracts={};sizes={}
    for f in funcs:
        code,refs,calls=cfg.compile_function(f,signatures,allocate_vectors=vectors,
            overlay=overlay,optimize_cells=optimize,color=color)
        objects.append(fp.canonical_object(f.name,code,refs))
        contracts[f.name]=fp.object_contract(len(f.params),calls,refs)
        sizes[f.name]=len(code)
    image,layout=link_objects(objects,'main',read_contracts(contracts))
    return MappedCode(image,layout),sizes


def serial_arithmetic(n=1000):
    body=[bits(WORD,0)]
    previous=v(0)
    for i in range(1,n+1):
        operand=v(len(body));body.append(bits(WORD,i))
        result=v(len(body));body.append(word('iadd',previous,operand));previous=result
    return function('serial',[],WORD,[block([],body,ret(previous))])


def mixed_layout(n=32):
    # Reverse and rotate exact-type order; unlike prefix overlay, color
    # inventory is a maximum simultaneous count for each type.
    types=tuple(fp.TYPES)
    blocks=[]
    for i in range(n):
        order=types[i%len(types):]+types[:i%len(types)]
        if i%2:order=order[::-1]
        body=[bits(t,0) for t in order]+[bits(WORD,123)]
        blocks.append(block([],body,jump(i+1) if i+1<n else ret(v(len(body)-1))))
    return function('mixed',[],WORD,blocks)


def call_live():
    leaf=function('leaf',[WORD],WORD,[block([], [bits(WORD,3),word('imul',p(0),v(0))],ret(v(1)))])
    f=function('call_live',[WORD,WORD],WORD,[block([],[
        word('iadd',p(0),p(1)),call('leaf',[p(1)]),word('ixor',v(0),v(1)),
        bits(WORD,7),word('iadd',v(2),v(3))],ret(v(4)))])
    return leaf,f


def randomized_functions():
    rng=random.Random(6500);functions=[];specs=[]
    for k in range(100):
        n=rng.randrange(3,14);blocks=[];spec=[]
        for i in range(n):
            args=[] if i==0 else [WORD]
            incoming=p(1) if i==0 else p(2)
            offset=rng.randrange(1,1<<32);mask=rng.randrange(1<<32);op=rng.choice(('iadd','ixor','isub'))
            # Deliberately interleave different typed dead values and live
            # word arithmetic. They are still evaluated; only homes reuse.
            body=[bits(rng.choice(tuple(fp.TYPES)),0),bits(WORD,offset),word(op,incoming,v(1)),
                  bits(WORD,mask),word('ixor',v(2),v(3))]
            if i==n-1:
                term=ret(v(4));yes=no=None
            else:
                yes=i+1;no=min(n-1,i+2)
                body.extend([bits(WORD,1),word('iand',p(0),v(5))])
                term=br(v(6),edge(yes,v(4)),edge(no,v(4)))
            blocks.append(block(args,body,term));spec.append((op,offset,mask,yes,no))
        functions.append(function(f'random{k}',[WORD,WORD],WORD,blocks))
        specs.append(spec)
    return functions,specs


def cpu():
    functions,specs=randomized_functions()
    # Full twelve-type mixed layout, chain, branches, loop backedges,
    # parallel phi swaps and a live value crossing a real CALL.
    serial=serial_arithmetic();mixed=mixed_layout();leaf,caller=call_live()
    funcs=[entry_stub(),serial,mixed,chain(128),diamond(),loop(),swaps(),leaf,caller]+functions
    legacy,old_sizes=executable(funcs,False)
    colored,new_sizes=executable(funcs,True)
    cases=0
    try:
        for mapped in (legacy,colored):
            assert mapped.fn('serial')()==500500;cases+=1
            assert mapped.fn('mixed')()==123;cases+=1
            assert mapped.fn('chain')()==8256;cases+=1
            for n in range(65):
                assert mapped.fn('loop',params=(C.c_uint64,)*2)(n,MASK-10)==(MASK-10+n)&MASK
                assert mapped.fn('swaps',params=(C.c_uint64,)*3)(n,13,29)==(29 if n%2 else 13)
                assert mapped.fn('diamond',params=(C.c_uint64,)*2)(n,77)==(41 if n else 77)
                assert mapped.fn('call_live',params=(C.c_uint64,)*2)(n,12)==(((n+12)^36)+7)&MASK
                cases+=4
        rng=random.Random(6501)
        for k,spec in enumerate(specs):
            for flag in (0,1,7,128):
                for _ in range(5):
                    value=rng.getrandbits(64);expected=value;i=0
                    while i is not None:
                        op,offset,mask,yes,no=spec[i]
                        expected=({'iadd':expected+offset,'ixor':expected^offset,'isub':expected-offset}[op]&MASK)^mask
                        i=yes if flag&1 else no
                    for mapped in (legacy,colored):
                        assert mapped.fn(f'random{k}',params=(C.c_uint64,)*2)(flag,value)==expected
                        cases+=1
    finally:
        legacy.close();colored.close()
    f,g=checked(serial,mixed)[0]
    old=cfg.frame_plan(f,color=False);new=cfg.frame_plan(f)
    old_mixed=cfg.frame_plan(g,color=False);new_mixed=cfg.frame_plan(g)
    assert old.size==16016 and new.size==32
    assert len(new_mixed.types)==len(fp.TYPES)
    assert new_mixed.size<old_mixed.size
    return dict(cpu_results=cases,serial_frame_before=old.size,serial_frame_after=new.size,
                serial_text_before=old_sizes['serial'],serial_text_after=new_sizes['serial'],
                mixed_frame_before=old_mixed.size,mixed_frame_after=new_mixed.size,
                mixed_homes_before=len(old_mixed.types),mixed_homes_after=len(new_mixed.types))


def oracle_live(blocks,start,name):
    """May read before definition, independently traverse paths in graph.
    A phi writes at entry and a normal definition kills the incoming name.
    Edge arguments are observed after body/condition, before target entry.
    """
    seen=set();work=[start]
    while work:
        i=work.pop()
        if i in seen:continue
        seen.add(i);b=blocks[i]
        if b.base<=name<b.base+len(b.params):continue
        for reads,writes in b.steps:
            if name in reads:return True
            if name in writes:break
        else:
            if name in b.terminal:return True
            for target,uses in b.edges:
                if name in uses:return True
                work.append(target)
    return False


def random_graph(rng,n):
    blocks=[]
    for i in range(n):
        params=[] if i==0 else [WORD,WORD]
        args=[p(0),p(1)] if i==0 else [p(2),p(3),p(0),p(1)]
        body=[]
        for j in range(rng.randrange(2,10)):
            a=rng.choice(args);b=rng.choice(args)
            body.append(word(rng.choice(('iadd','isub','ixor')),a,b));args.append(v(j))
        def target_edge(target):
            return edge(target,*([rng.choice(args),rng.choice(args)] if target else []))
        if i==n-1:term=ret(rng.choice(args))
        else:
            # One forward target ensures reachability; the other may be a
            # back edge, self edge or duplicate target with different args.
            term=br(rng.choice(args),target_edge(i+1),target_edge(rng.randrange(n)))
        blocks.append(block(params,body,term))
    return checked(function('graph',[WORD,WORD],WORD,blocks))[0][0]


def oracle():
    rng=random.Random(650065);checks=0;aliases=0;mutants=0;calls=0;edge_checks=0;identity=0
    for _ in range(360):
        f=random_graph(rng,rng.randrange(3,30));blocks=cfg.value_inventory(f)
        rows=cfg.value_liveness(blocks);assert rows==cfg.replay_value_liveness(blocks)
        names=range(len(f.params)+sum(len(b.params+b.locals) for b in f.blocks))
        frame=cfg.frame_plan(f);assert cfg.audit_frame(f,frame)
        assert frame.size<=cfg.frame_plan(f,color=False).size
        for i,(b,source,place) in enumerate(zip(blocks,f.blocks,frame.placements)):
            incoming={name for name in names if oracle_live(blocks,i,name)}
            outgoing={name for name in names if any(name in uses or oracle_live(blocks,target,name) for target,uses in b.edges)}
            assert incoming==rows[0][i] and outgoing==rows[1][i]; checks+=2*len(names)
            ranges=cfg.value_ranges(b,rows[1][i]);homes=place.params(len(b.params))+place.values(len(b.locals))
            for j,(a,t,start,end) in enumerate(ranges):
                # Independent interval interference comparison, incl. same
                # instruction use/definition and all phi writes at entry.
                for k,(_,other,s,e) in enumerate(ranges[j+1:],j+1):
                    if homes[j]==homes[k]:
                        assert t==other and (end<s or e<start)
                        aliases+=1
                    checks+=1
            # Every edge map is scheduled and replayed for the actual
            # colored sources/destinations, including duplicate sources.
            for key in ('edge','yes','no'):
                if key not in source.term:continue
                moves=cfg.edge_plan(frame,f,i,source.term[key]);actions=cfg.checked_copies(frame,moves)
                assert cfg.verify_copies(frame.types,moves,actions)
                edge_checks+=1;identity+=sum(m.source==m.destination for m in moves)
            # Corrupt one defining home to overlap its input. Forward
            # owner replay must reject even if the types agree.
            for j,(step,t) in enumerate(source.steps):
                if t is None:continue
                local=sum(t0 is not None for _,t0 in source.steps[:j])
                refs=tuple(cfg._value_refs(step))
                operand=next((a for a in refs if a[0]=='v' or a[1]>=frame.count),None)
                if operand is not None:
                    bad=list(place.local_map);bad[local]=frame.ordinal(i,operand)
                    altered=list(frame.placements);altered[i]=replace(place,local_map=tuple(bad))
                    assert not cfg.audit_frame(f,replace(frame,placements=tuple(altered)));mutants+=1;break
        # Independently verify all point sets from source facts.
        for b,out in zip(blocks,rows[1]):
            points=cfg.value_points(b,out)
            for pos,(before,after) in enumerate(points):
                expected=set(out|b.terminal)
                for reads,writes in reversed(b.steps[pos+1:]):expected=(expected-writes)|reads
                assert after==expected and before==(expected-b.steps[pos][1])|b.steps[pos][0]
                calls+=1
    return dict(random_graphs=360,oracle_checks=checks,point_checks=calls,
                recycled_pairs=aliases,ownership_mutants_rejected=mutants,
                colored_edges=edge_checks,identity_phi_moves=identity)


def external():
    types=tuple(fp.TYPES);funcs=[entry_stub()]
    for idx,t in enumerate(types):
        # A dead typed value's slot may later hold another value; actual
        # external writes must still use the correct value and exact width.
        funcs.append(function('typed'+str(idx),['ptr']*3,WORD,[
            block([], [dict(op='pload',type=t,base=p(0)),dict(op='pstore',type=t,base=p(1),value=v(0)),
                       dict(op='pload',type=t,base=p(2)),store(0,v(2)),store(1,v(2))],jump(1)),
            block([], [load(0),dict(op='pstore',type=t,base=p(1),value=v(0)),bits(WORD,123)],ret(v(2)))],
            [t,t]))
    rng=random.Random(6502);cases=0
    for color,vectors in itertools.product((False,True),(False,True)):
        mapped,_=executable(funcs,color,vectors=vectors)
        try:
            for idx,t in enumerate(types):
                width=fp.WIDTHS[t];fn=mapped.fn('typed'+str(idx),params=(C.c_void_p,)*3)
                for _ in range(8):
                    pattern=rng.randbytes(width);a=C.create_string_buffer(bytes(width),width)
                    b=C.create_string_buffer(pattern,width)
                    if t=='ptr':
                        C.memmove(a,C.addressof(a).to_bytes(8,'little'),8)
                        pattern=C.addressof(b).to_bytes(8,'little');C.memmove(b,pattern,8)
                    out=C.create_string_buffer(b'Z'*(width+16),width+16)
                    assert fn(C.addressof(a),C.addressof(out)+8,C.addressof(b))==123
                    assert bytes(out)==b'Z'*8+pattern+b'Z'*8;cases+=1
        finally:mapped.close()
    return dict(mixed_cell_cpu_results=cases,typed_representations=len(types))


def traps():
    # A result with no future uses cannot erase an instruction that traps.
    f=function('main',[],WORD,[block([], [bits(WORD,3),bits(WORD,0),
        word('iudiv',v(0),v(1)),bits(WORD,0)],ret(v(3)))])
    cases=0
    with tempfile.TemporaryDirectory(prefix='cycle65-') as name:
        for color in (False,True):
            fs,sigs=checked(f);code,refs,calls=cfg.compile_function(fs[0],sigs,color=color)
            obj=fp.canonical_object('main',code,refs)
            image,_=link_objects([obj],'main',read_contracts({'main':fp.object_contract(0,calls,refs)}))
            path=Path(name)/'prog';path.write_bytes(image);path.chmod(0o700)
            assert subprocess.run([str(path)],cwd=name).returncode==-signal.SIGFPE;cases+=1
    return dict(hardware_traps=cases)


if __name__=='__main__':
    if platform.machine() not in ('x86_64','AMD64'):
        raise SystemExit('BLOCKED: x86-64 CPU required')
    result={}
    for test in (cpu,oracle,external,traps):
        result.update(test())
    print(json.dumps(result,sort_keys=True))

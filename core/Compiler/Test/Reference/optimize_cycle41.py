#!/usr/bin/env python3
"""Cycle 41 independent call-aware placement and System V AMD64 campaign.

Compare Cycle 40 and 41 location plans with actual GNU-assembled functions
and an SSA interpreter. A native wrapper seeds every nonvolatile GPR;
a callee clobbers all volatile registers and can reenter a generated
function. This is reference evidence, not execution of Monad modules.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import itertools
import json
import platform
import random
import shutil
import tempfile
from dataclasses import asdict
from pathlib import Path

from optimize_cycle40 import (
    run, MASK64, BANK, ABI, OPS, V, P, C, Inst, Block, Graph, vals, term_operands,
    declarations, allocate as allocate40, interpreter, random_graph,
    fixtures as fixtures40, decode_graph, save_case, PROBE, TRACE_C,
)

PRESERVED = ('r12','r13','r14','r15','rbx')


def new_facts(g):
    outside = set()
    for b in g.blocks:
        defs = {x.dest for x in b.body}
        outside.update(vals(o for _, ins in b.phis for _, o in ins))
        outside.update((vals(o for x in b.body for o in x.args)
                        | vals(term_operands(b))) - defs)
    facts = {}
    for b in g.blocks:
        for v,_ in b.phis:
            facts[v] = ('pin',)
        calls = [i for i,x in enumerate(b.body) if x.op == 'call']
        for pc,x in enumerate(b.body):
            if x.op == 'copy' and x.args[0][0] == 'c' and -(1<<31) <= x.args[0][1] < (1<<31):
                facts[x.dest] = ('lit', x.args[0][1])
            elif x.dest in outside or len(b.body)>512:
                facts[x.dest] = ('pin',)
            else:
                end = max([pc] + [n for n,y in enumerate(b.body) if x.dest in vals(y.args)]
                          + ([len(b.body)] if x.dest in vals(term_operands(b)) else []))
                kind = 'across' if any(pc<i<end for i in calls) else 'local'
                facts[x.dest] = (kind,b.id,pc,end)
    return facts


def disjoint(a,b):
    return (a[0] in ('local','across') and b[0] in ('local','across')
            and (a[1]!=b[1] or a[3]<b[2] or b[3]<a[2]))


def allocate41(g):
    f = new_facts(g)
    base=sum(v[0]=='pin' for v in f.values())
    pinned=0
    active=[]
    homes={}
    for v,s in f.items():
        if s[0]=='lit':
            homes[v]=s
        elif s[0]=='pin':
            homes[v]=('stack',pinned)
            pinned+=1
        else:
            active=[u for u in active if not disjoint(s,f[u])]
            used={homes[u] for u in active}
            bank=PRESERVED if s[0]=='across' else BANK
            homes[v]=next(loc for loc in itertools.chain(
                (('reg',r) for r in bank), (('stack',n) for n in itertools.count(base)))
                if loc not in used)
            active.append(v)
    return homes


def independent_verify(g, homes):
    """Derive actual uses and call-survivors independently of new_facts."""
    ids=declarations(g)
    if list(homes)!=ids or len(set(ids))!=len(ids):
        return False
    defs={}
    reads={v:[] for v in ids}
    for b in g.blocks:
        for v,incoming in b.phis:
            defs[v]=(b,None,None)
            for predecessor,o in incoming:
                if o[0]=='v': reads[o[1]].append((predecessor,None))
        for pc,x in enumerate(b.body):
            defs[x.dest]=(b,pc,x)
            for v in vals(x.args): reads[v].append((b.id,pc))
        for v in vals(term_operands(b)):
            reads[v].append((b.id,len(b.body)))
    spans={}
    for v,(kind,loc) in homes.items():
        b,start,x=defs[v]
        is_lit=(x is not None and x.op=='copy' and x.args[0][0]=='c'
                and -(1<<31)<=x.args[0][1]<(1<<31))
        local=(start is not None and not is_lit and len(b.body)<=512
               and all(owner==b.id and p is not None and p>=start for owner,p in reads[v]))
        if local:
            # Instead of computing a last-use interval to find interior
            # calls, check definition-before and ANY actual read-after.
            across=any(ins.op=='call' and start<pc
                       and any(readpc>pc for _,readpc in reads[v])
                       for pc,ins in enumerate(b.body))
            end=max([start]+[p for _,p in reads[v]])
            spans[v]=('across' if across else 'local',b.id,start,end)
        else:
            across=False
            spans[v]=('pin',)
        if kind=='lit':
            if not is_lit or loc!=x.args[0][1]: return False
        elif kind=='reg':
            if not local or loc not in (PRESERVED if across else BANK): return False
        elif kind=='stack':
            if not isinstance(loc,int) or loc<0: return False
        else: return False
    for a,b in itertools.combinations(ids,2):
        if homes[a]==homes[b] and homes[a][0]!='lit' and not disjoint(spans[a],spans[b]):
            return False
    return True


def check_corruptions(g,homes):
    f=new_facts(g)
    rejects=0
    for v,h in homes.items():
        bad=dict(homes);del bad[v]
        assert not independent_verify(g,bad);rejects+=1
        bad=dict(homes);bad[v]=('reg','rbp')
        assert not independent_verify(g,bad);rejects+=1
        bad=dict(homes);bad[v]=('reg','r8' if f[v][0]!='local' else 'r12')
        assert not independent_verify(g,bad);rejects+=1
        if h[0]=='lit':
            bad=dict(homes);bad[v]=('lit',h[1]+1)
            assert not independent_verify(g,bad);rejects+=1
    for a,b in itertools.islice(((a,b) for a,b in itertools.combinations(homes,2)
                                if not disjoint(f[a],f[b])),32):
        bad=dict(homes);bad[a]=bad[b]=('stack',0)
        assert not independent_verify(g,bad);rejects+=1
    return rejects


def callee_used(homes):
    return [r for r in PRESERVED if ('reg',r) in homes.values()]

def generate(g, homes, name, omit_restore=False):
    """Actual GNU Intel-syntax code mirroring admitted operand/location forms."""
    words = 1 + max((v for k, v in homes.values() if k == 'stack'), default=-1)
    phis = max(len(b.phis) for b in g.blocks)
    arity = max((len(x.args) for b in g.blocks for x in b.body if x.op == 'call'), default=0)
    saved = callee_used(homes)
    save_start = words + g.params
    phi, snap = save_start + len(saved), save_start + len(saved) + phis
    total = snap + arity + max(0, arity - 6)
    total += total % 2
    lines = ['.text', f'.globl {name}', f'.type {name},@function', f'{name}:',
             '  push rbp', '  mov rbp,rsp']
    if total:
        lines.append(f'  sub rsp,{8*total}')
    traffic = 0

    def emit(s):
        nonlocal traffic
        lines.append('  ' + s)
        if 'PTR [rbp' in s or 'PTR [rsp' in s:
            traffic += 1

    def mem(slot): return f'QWORD PTR [rbp-{8*(slot+1)}]'

    def loc(o):
        k, v = o
        return homes[v] if k == 'v' else ('stack', words+v) if k == 'p' else ('lit', v)

    def source(o, scratch='r10'):
        k, v = loc(o)
        if k == 'stack': return mem(v)
        if k == 'reg': return v
        if -(1 << 31) <= v < (1 << 31): return str(v)
        emit(f'movabs {scratch},{v}')
        return scratch

    def load(dst, o):
        k, v = loc(o)
        if k == 'lit':
            emit(f'{"mov" if -(1<<31)<=v<(1<<31) else "movabs"} {dst},{v}')
        else:
            src = source(o)
            if dst != src: emit(f'mov {dst},{src}')

    def store(v, reg):
        kind, location = homes[v]
        assert kind != 'lit'
        dst = mem(location) if kind == 'stack' else location
        if dst != reg: emit(f'mov {dst},{reg}')

    def label(b): return f'.L{name}_{b}'
    blocks = {b.id: b for b in g.blocks}
    def edge(a,b):
        return f'.L{name}_{a}_to_{b}' if blocks[b].phis else label(b)

    for i,r in enumerate(saved):
        emit(f'mov {mem(save_start+i)},{r}')
    for i in range(g.params):
        if i < 6: emit(f'mov {mem(words+i)},{ABI[i]}')
        else:
            emit(f'mov r11,QWORD PTR [rbp+{16+8*(i-6)}]')
            emit(f'mov {mem(words+i)},r11')
    emit(f'jmp {label(g.entry)}')
    for b in g.blocks:
        lines.append(label(b.id)+':')
        for x in b.body:
            kind, place = homes[x.dest]
            if kind == 'lit':
                assert x.op == 'copy'
                continue
            if x.op == 'call':
                for i,o in enumerate(x.args):
                    load('r11',o)
                    emit(f'mov {mem(snap+i)},r11')
                for i in range(6,len(x.args)):
                    emit(f'mov r11,{mem(snap+i)}')
                    emit(f'mov {mem(total-1-(i-6))},r11')
                for i in range(min(6,len(x.args))):
                    emit(f'mov {ABI[i]},{mem(snap+i)}')
                emit('call home_probe8')
                store(x.dest,'rax')
            elif x.op == 'copy' and kind == 'reg':
                load(place,x.args[0])
            else:
                load('rax',x.args[0])
                if x.op == 'neg':
                    emit('neg rax')
                elif x.op != 'copy':
                    rhs = source(x.args[1])
                    if x.op in ('eq','less'):
                        emit(f'cmp rax,{rhs}')
                        emit('sete al' if x.op == 'eq' else 'setl al')
                        emit('movzx eax,al')
                    else:
                        op = 'imul' if x.op == 'mul' else x.op
                        emit(f'{op} rax,{rhs}')
                store(x.dest,'rax')
        t = b.term
        if t[0] == 'ret':
            load('rax',t[1])
            for i,r in reversed(list(enumerate(saved))):
                if not omit_restore:
                    emit(f'mov {r},{mem(save_start+i)}')
            emit('leave')
            emit('ret')
        elif t[0] == 'jump':
            emit(f'jmp {edge(b.id,t[1])}')
        else:
            load('r10',t[1]);emit('test r10,r10')
            emit(f'jne {edge(b.id,t[2])}')
            emit(f'jmp {edge(b.id,t[3])}')
        for target in set(t[1:2] if t[0]=='jump' else t[2:] if t[0]=='branch' else []):
            if not blocks[target].phis: continue
            lines.append(edge(b.id,target)+':')
            for i,(_, incoming) in enumerate(blocks[target].phis):
                load('r11',dict(incoming)[b.id])
                emit(f'mov {mem(phi+i)},r11')
            for i,(v,_) in enumerate(blocks[target].phis):
                emit(f'mov r11,{mem(phi+i)}')
                store(v,'r11')
            emit(f'jmp {label(target)}')
    lines.append(f'.size {name},.-{name}')
    return '\n'.join(lines)+'\n', total*8, traffic


# The independent caller supplies all eight arguments and tests every
# preserved GPR (including RBP). It also preserves its own caller's
# registers. Return status is separate from the tested function's RAX.
WRAPPER = """
.text
.globl home_checked_invoke
.type home_checked_invoke,@function
home_checked_invoke:
    push rbp
    mov rbp,rsp
    push rbx
    push r12
    push r13
    push r14
    push r15
    sub rsp,40
    mov QWORD PTR [rsp+16],rdx
    mov r11,rdi
    mov r10,rsi
    mov rdi,QWORD PTR [r10]
    mov rsi,QWORD PTR [r10+8]
    mov rdx,QWORD PTR [r10+16]
    mov rcx,QWORD PTR [r10+24]
    mov r8,QWORD PTR [r10+32]
    mov r9,QWORD PTR [r10+40]
    mov rax,QWORD PTR [r10+48]
    mov QWORD PTR [rsp],rax
    mov rax,QWORD PTR [r10+56]
    mov QWORD PTR [rsp+8],rax
    mov rbx,0x13572468
    mov r12,0x24681357
    mov r13,0x12344321
    mov r14,0x76543210
    mov r15,0x23456712
    call r11
    mov r10,QWORD PTR [rsp+16]
    mov QWORD PTR [r10],rax
    xor eax,eax
    cmp rbx,0x13572468
    jne .Lwrapper_bad
    cmp r12,0x24681357
    jne .Lwrapper_bad
    cmp r13,0x12344321
    jne .Lwrapper_bad
    cmp r14,0x76543210
    jne .Lwrapper_bad
    cmp r15,0x23456712
    jne .Lwrapper_bad
    lea r10,[rsp+80]
    cmp r10,rbp
    jne .Lwrapper_bad
    jmp .Lwrapper_done
.Lwrapper_bad:
    mov eax,1
.Lwrapper_done:
    add rsp,40
    pop r15
    pop r14
    pop r13
    pop r12
    pop rbx
    pop rbp
    ret
.size home_checked_invoke,.-home_checked_invoke
"""

# The existing8-argument clobbering callee is extended with a reentry
# mode. It calls a generated function at depth 1 with eight fixed
# arguments; that function calls the same probe without further nesting.
# Save outer RAX and maintain alignment on both calls. The generated
# nested result is checked inside the probe, not just by the outer caller.
REENTER = """
    mov r10,QWORD PTR [home_reenter+rip]
    test r10,r10
    jz .Lno_reenter
    cmp QWORD PTR [home_depth+rip],0
    jne .Lno_reenter
    mov QWORD PTR [home_depth+rip],1
    push rax
    sub rsp,16
    mov rdi,1
    mov rsi,2
    mov rdx,3
    mov rcx,4
    mov r8,5
    mov r9,6
    mov QWORD PTR [rsp],7
    mov QWORD PTR [rsp+8],8
    call r10
    cmp rax,QWORD PTR [home_expected+rip]
    jne .Lbadalign
    add rsp,16
    pop rax
    mov QWORD PTR [home_depth+rip],0
.Lno_reenter:
"""
PROBE41=PROBE.replace('    mov rdi,0xdead',REENTER+'    mov rdi,0xdead')
assert PROBE41!=PROBE
TRACE41=TRACE_C+"""
__attribute__((visibility("hidden"))) void *home_reenter;
__attribute__((visibility("hidden"))) uint64_t home_depth, home_expected;
void set_home_reenter(void *fn,uint64_t expected){
    home_reenter=fn;home_expected=expected;home_depth=0;
}
"""


def pressure_fixture():
    body=[Inst(40+i,'copy',(P(i),)) for i in range(7)]
    body.append(Inst(70,'call',tuple(V(40+i) for i in range(7))+(P(7),)))
    body.extend([Inst(80,'add',(V(40),V(41))),Inst(81,'add',(V(42),V(43))),
                 Inst(82,'add',(V(44),V(45))),Inst(83,'add',(V(46),V(70))),
                 Inst(84,'add',(V(80),V(81))),Inst(85,'add',(V(82),V(83))),
                 Inst(86,'add',(V(84),V(85)))])
    return Graph(7,8,(Block(7,(),tuple(body),('ret',V(86))),))


def boundary_fixture():
    body=(Inst(10,'copy',(P(0),)),Inst(11,'copy',(P(1),)),
          Inst(12,'call',(V(10),V(11),*(C(i) for i in range(3,9)))),
          Inst(13,'add',(V(10),V(12))),
          Inst(14,'call',(V(13),*(C(i) for i in range(2,9)))),
          Inst(15,'xor',(V(13),V(14))))
    return Graph(60,8,(Block(60,(),body,('ret',V(15))),))


def multiple_returns():
    # An early exit and two paths after a block with three preserved
    # occupants. Callee preservation must hold even when that block
    # never executes. Serialized block order is intentionally shuffled.
    b=(Inst(1,'copy',(P(1),)),Inst(2,'copy',(P(2),)),Inst(3,'copy',(P(3),)),
       Inst(4,'call',(V(1),V(2),V(3),P(4),P(5),P(6),P(7),C(1))),
       Inst(5,'add',(V(1),V(2))),Inst(6,'xor',(V(3),V(4))),Inst(7,'eq',(V(5),V(6))))
    return Graph(10,8,(Block(91,(),(),('ret',C(91))),Block(83,(),b,('branch',V(7),19,71)),
                      Block(10,(),(),('branch',P(0),83,91)),
                      Block(19,(),(),('ret',C(19))),Block(71,(),(),('ret',C(71)))))


def recursive_loop_fixture():
    # Local values span a call on EVERY iteration. Phi input and loop
    # recurrence must remain pinned (using nominal rather than list order).
    start=Block(30,(),(Inst(1,'copy',(C(4),)),Inst(2,'copy',(P(0),))),('jump',10))
    loop=Block(10,((11,((30,V(1)),(20,V(14)))),(12,((30,V(2)),(20,V(17))))),
               (),('branch',V(11),20,40))
    step=Block(20,(),(Inst(13,'xor',(V(12),P(1))),
                      Inst(15,'call',(V(13),V(12),V(11),P(3),P(4),P(5),P(6),P(7))),
                      Inst(17,'add',(V(15),V(13))),Inst(14,'sub',(V(11),C(1)))),('jump',10))
    end=Block(40,(),(),('ret',V(12)))
    return Graph(30,8,(end,step,start,loop))


def random_calls(rng,index):
    # Arbitrary IDs, pressure across multiple calls, repeated arguments
    # and direct-return vs multiple-exit shapes.
    ids=iter(rng.sample(range(1,1000000),200))
    block_ids=rng.sample(range(11,9000),4)
    start,left,right,join=block_ids
    body=[]; live=[]
    for i in range(rng.randrange(1,12)):
        v=next(ids)
        body.append(Inst(v,'copy',(P(i%8),)))
        live.append(V(v))
    k=next(ids);body.append(Inst(k,'copy',(C(rng.choice([0,1,-1,7,-2**31,2**31-1,2**40])),)))
    operands=live+[V(k),P(5),C(-9)]
    result=next(ids);body.append(Inst(result,'call',tuple(rng.choice(operands) for _ in range(8))))
    acc=V(result)
    # Force each pre-call value to have a post-call use. Some survive
    # a second or third call, including an earlier call's result.
    cut=len(live)//2
    for x in live[:cut]:
        v=next(ids);body.append(Inst(v,rng.choice(OPS),(acc,x)));acc=V(v)
    next_result=next(ids)
    body.append(Inst(next_result,'call',tuple(rng.choice(operands+[acc,V(result)]) for _ in range(8))))
    for x in [V(next_result),V(result),*live[cut:]]:
        v=next(ids);body.append(Inst(v,rng.choice(OPS),(acc,x)));acc=V(v)
    if index%5==0:
        v=next(ids);body.append(Inst(v,'call',tuple(rng.choice(operands+[acc]) for _ in range(8))))
        w=next(ids);body.append(Inst(w,'xor',(acc,V(v))));acc=V(w)
    if index%2:
        return Graph(start,8,(Block(start,(),tuple(body),('ret',acc)),))
    a,b,p=(next(ids) for _ in range(3))
    blocks=[Block(start,(),tuple(body),('branch',P(0),left,right)),
            Block(left,(),(Inst(a,'add',(acc,C(19))),),('jump',join)),
            Block(right,(),(Inst(b,'sub',(acc,C(31))),),('jump',join)),
            Block(join,((p,((left,V(a)),(right,V(b)))),),(),('ret',V(p)))]
    rng.shuffle(blocks)
    return Graph(start,8,tuple(blocks))


def fixtures():
    yield pressure_fixture()
    yield boundary_fixture()
    yield multiple_returns()
    yield recursive_loop_fixture()
    yield from fixtures40()


def inputs_for(g):
    payload=json.dumps(asdict(g),sort_keys=True)
    rng=random.Random(int.from_bytes(hashlib.sha256(payload.encode()).digest()[:8],'little'))
    return [(0,)*8,(MASK64,)*8,tuple(range(8)),(1<<63,)*8,
            *(tuple(rng.getrandbits(64) for _ in range(8)) for _ in range(12))]


def campaign(root,graphs,corpus):
    counts=dict(graphs=0,rejections=0,executions=0,calls=0,
                abi_checks=0,recursive=0,recursive_trace=0,negative_abi=0,
                oldframe=0,newframe=0,oldtraffic=0,newtraffic=0,
                oldwords=0,newwords=0,oldresident=0,newresident=0,
                preserved=0,saved_registers=0)
    asm=['.intel_syntax noprefix']
    plans=[]
    for i,g in enumerate(graphs):
        try:
            old,new=allocate40(g,True),allocate41(g)
            assert independent_verify(g,old) and independent_verify(g,new)
            counts['rejections']+=check_corruptions(g,new)
            counts['preserved']+=sum(k=='reg' and v in PRESERVED for k,v in new.values())
            counts['saved_registers']+=len(callee_used(new))
            names=(f'old_{i}',f'new_{i}')
            for name,h,prefix in zip(names,(old,new),('old','new')):
                code,frame,traffic=generate(g,h,name)
                asm.append(code)
                counts[prefix+'frame']+=frame
                counts[prefix+'traffic']+=traffic
                counts[prefix+'words']+=1+max((v for k,v in h.values() if k=='stack'),default=-1)
                counts[prefix+'resident']+=sum(k=='reg' for k,v in h.values())
            plans.append((g,names))
            counts['graphs']+=1
        except Exception:
            save_case(corpus,g);raise
    # One deliberately wrong epilogue. Its actual body changes every
    # preserved register; the independent wrapper must observe failure.
    bad=pressure_fixture()
    code,_,_=generate(bad,allocate41(bad),'bad_restore',omit_restore=True)
    asm.append(code)
    (root/'calls.s').write_text('\n'.join(asm)+WRAPPER+PROBE41)
    (root/'trace.c').write_text(TRACE41)
    run(['as','--64','-o','calls.o','calls.s'],root)
    run(['cc','-shared','-fPIC','-o','calls.so','calls.o','trace.c'],root)
    nm=run(['nm','-S','--defined-only','calls.o'],root)
    sizes={line.split()[-1]:int(line.split()[1],16) for line in nm.splitlines()
           if len(line.split())==4}
    counts['oldsize']=sum(sizes[n[0]] for _,n in plans)
    counts['newsize']=sum(sizes[n[1]] for _,n in plans)
    lib=ctypes.CDLL(str(root/'calls.so'))
    lib.get_home_trace_len.restype=ctypes.c_uint64
    lib.get_home_trace.argtypes=[ctypes.c_uint64];lib.get_home_trace.restype=ctypes.c_uint64
    lib.set_home_reenter.argtypes=[ctypes.c_void_p,ctypes.c_uint64]
    lib.set_home_reenter.restype=None
    checked=lib.home_checked_invoke
    checked.argtypes=[ctypes.c_void_p,ctypes.POINTER(ctypes.c_uint64),ctypes.POINTER(ctypes.c_uint64)]
    checked.restype=ctypes.c_int

    def execute(name,params):
        args=(ctypes.c_uint64*8)(*params);out=ctypes.c_uint64()
        lib.reset_home_trace()
        status=checked(ctypes.cast(getattr(lib,name),ctypes.c_void_p),args,ctypes.byref(out))
        trace=[lib.get_home_trace(i) for i in range(lib.get_home_trace_len())]
        return status,out.value,trace

    for g,names in plans:
        payload=json.dumps(asdict(g),sort_keys=True)
        pending=corpus/'pending.json' if corpus else None
        if pending: pending.write_text(payload)
        try:
            for params in inputs_for(g):
                expected,trace=interpreter(g,params)
                for n in names:
                    status,actual,seen=execute(n,params)
                    assert (status,actual,seen)==(0,expected,trace),(n,params,status,actual,expected,seen,trace)
                    counts['executions']+=1;counts['abi_checks']+=1;counts['calls']+=len(seen)
        except Exception:
            save_case(corpus,g);raise
        if pending: pending.unlink()

    # Fixed nested fixture is always first among the anchor graphs, but
    # replay may precede it. Locate by structural graph equality.
    pressure=next((g,names) for g,names in plans if g==pressure_fixture())
    inner,inner_names=pressure
    expected_inner,inner_trace=interpreter(inner,tuple(range(1,9)))
    # Reentrant tests of pressure, two-call chain and four-iteration loop.
    for outer,names in (next((g,n) for g,n in plans if g==fixture)
                        for fixture in (pressure_fixture(),boundary_fixture(),recursive_loop_fixture())):
        pending=corpus/'pending.json' if corpus else None
        if pending: pending.write_text(json.dumps(asdict(outer),sort_keys=True))
        try:
            for inner_name in inner_names:
                lib.set_home_reenter(ctypes.cast(getattr(lib,inner_name),ctypes.c_void_p),expected_inner)
                for params in inputs_for(outer)[:8]:
                    expected,trace=interpreter(outer,params)
                    nested_trace=[value for x in trace for value in (x,*inner_trace)]
                    for n in names:
                        status,actual,seen=execute(n,params)
                        assert (status,actual,seen)==(0,expected,nested_trace),(n,inner_name,params,status,actual,seen,nested_trace)
                        counts['recursive']+=1;counts['recursive_trace']+=len(seen)
                        counts['abi_checks']+=1
        except Exception:
            save_case(corpus,outer)
            save_case(corpus,inner)
            raise
        if pending: pending.unlink()
    lib.set_home_reenter(None,0)
    status,_,_=execute('bad_restore',tuple(range(8)))
    assert status==1,'independent ABI wrapper failed to detect a missing restore'
    counts['negative_abi']+=1
    return counts


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--seed',type=int,default=410041)
    p.add_argument('--random-graphs',type=int,default=160)
    p.add_argument('--corpus',type=Path)
    p.add_argument('--grow',action='store_true')
    a=p.parse_args()
    if a.random_graphs<0 or (a.grow and not a.corpus):p.error('invalid growth arguments')
    if platform.machine() not in ('x86_64','AMD64'):raise RuntimeError('AMD64 required')
    for tool in ('as','cc','nm'):
        if not shutil.which(tool):raise RuntimeError(f'missing {tool}')
    seed=a.seed;replay=[]
    if a.corpus:
        a.corpus.mkdir(parents=True,exist_ok=True)
        seedfile=a.corpus/'next-seed'
        if a.grow and seedfile.exists():seed=int(seedfile.read_text())
        replay=[decode_graph(json.loads(f.read_text())) for f in sorted(a.corpus.glob('case-*.json'))]
        pending=a.corpus/'pending.json'
        if pending.exists():
            interrupted=decode_graph(json.loads(pending.read_text()))
            save_case(a.corpus,interrupted)
            if interrupted not in replay:replay.insert(0,interrupted)
    rng=random.Random(seed)
    graphs=list(itertools.chain(replay,fixtures(),
        (random_graph(rng,i) if i%5==0 else random_calls(rng,i) for i in range(a.random_graphs))))
    with tempfile.TemporaryDirectory(prefix='monad-cycle41-') as name:
        counts=campaign(Path(name),graphs,a.corpus)
    for k,v in counts.items():print(k,v)
    print(f"PASS {counts['graphs']} placement pairs and {counts['rejections']} hostile certificates")
    print(f"PASS {counts['executions']} actual executions, {counts['calls']} call traces, {counts['abi_checks']} register-preservation checks")
    print(f"PASS {counts['recursive']} reentrant executions, {counts['recursive_trace']} nested trace entries; {counts['negative_abi']} faulty epilogue detected")
    print(f"FRAME {counts['oldframe']} -> {counts['newframe']} bytes; static frame memory operands {counts['oldtraffic']} -> {counts['newtraffic']}")
    print(f"TEXT {counts['oldsize']} -> {counts['newsize']} bytes (GNU reference assembly)")
    if a.grow: seedfile.write_text(str(seed+1)+'\n')
    print(f'Campaign seed: {seed}; reference only, native Monad typechecking and law execution remain independent.')


if __name__=='__main__':main()

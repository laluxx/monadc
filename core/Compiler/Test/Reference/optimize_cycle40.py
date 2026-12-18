#!/usr/bin/env python3
"""Independent Cycle 40 placement/ABI campaign; NOT native Monad execution.

Generate realistic SSA graphs, independently certify locations, assemble both
all-stack and compact lowering, and compare actual AMD64 results and foreign
call traces against an SSA interpreter. Replay persisted failure fixtures.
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
from dataclasses import dataclass, replace, asdict
from pathlib import Path

from optimize_cycle39 import run, MASK64

BANK = ('r8', 'r9', 'rcx', 'rdx')
ABI = ('rdi', 'rsi', 'rdx', 'rcx', 'r8', 'r9')
OPS = ('add', 'sub', 'mul', 'and', 'or', 'xor', 'eq', 'less')
Operand = tuple[str, int]


def V(i): return ('v', i)
def P(i): return ('p', i)
def C(i): return ('c', i)


@dataclass(frozen=True)
class Inst:
    dest: int
    op: str
    args: tuple[Operand, ...]


@dataclass(frozen=True)
class Block:
    id: int
    phis: tuple[tuple[int, tuple[tuple[int, Operand], ...]], ...]
    body: tuple[Inst, ...]
    term: tuple


@dataclass(frozen=True)
class Graph:
    entry: int
    params: int
    blocks: tuple[Block, ...]


def vals(operands):
    return {i for k, i in operands if k == 'v'}


def term_operands(b):
    return (b.term[1],) if b.term[0] in ('ret', 'branch') else ()


def declarations(g):
    return [v for b in g.blocks for v in
            [*(p[0] for p in b.phis), *(x.dest for x in b.body)]]


def facts(g):
    escape = set()
    for b in g.blocks:
        escape.update(vals(o for _, incoming in b.phis for _, o in incoming))
        local = {x.dest for x in b.body}
        escape.update((vals(o for x in b.body for o in x.args)
                       | vals(term_operands(b))) - local)
    f = {}
    for b in g.blocks:
        for v, _ in b.phis:
            f[v] = ('pin',)
        no_call = all(x.op != 'call' for x in b.body) and len(b.body) <= 512
        for pc, x in enumerate(b.body):
            if x.op == 'copy' and x.args[0][0] == 'c' and -(1 << 31) <= x.args[0][1] < (1 << 31):
                f[x.dest] = ('lit', x.args[0][1])
            elif no_call and x.dest not in escape:
                end = max([pc] + [n for n, y in enumerate(b.body)
                                  if x.dest in vals(y.args)]
                          + ([len(b.body)] if x.dest in vals(term_operands(b)) else []))
                f[x.dest] = ('local', b.id, pc, end)
            else:
                f[x.dest] = ('pin',)
    return f


def disjoint(a, b):
    return (a[0] == b[0] == 'local' and
            (a[1] != b[1] or a[3] < b[2] or b[3] < a[2]))


def allocate(g, compact):
    f = facts(g)
    if not compact:
        return {v: ('stack', i) for i, v in enumerate(declarations(g))}
    base = sum(s[0] == 'pin' for s in f.values())
    pinned = 0
    active = []
    homes = {}
    for v, s in f.items():
        if s[0] == 'lit':
            homes[v] = s
        elif s[0] == 'pin':
            homes[v] = ('stack', pinned)
            pinned += 1
        else:
            active = [u for u in active if not disjoint(s, f[u])]
            used = {homes[u] for u in active}
            for location in itertools.chain((('reg', r) for r in BANK),
                                            (('stack', n) for n in itertools.count(base))):
                if location not in used:
                    homes[v] = location
                    break
            active.append(v)
    return homes


def independent_verify(g, homes):
    """No use of allocator facts or active list: derive uses at actual sites."""
    ids = declarations(g)
    if len(set(ids)) != len(ids) or list(homes) != ids:
        return False
    spans = {}
    definitions = {}
    uses = {v: [] for v in ids}
    for b in g.blocks:
        for v, incoming in b.phis:
            definitions[v] = (b, None, None)
            for predecessor, o in incoming:
                if o[0] == 'v':
                    uses[o[1]].append((predecessor, None))
        for p, x in enumerate(b.body):
            definitions[x.dest] = (b, p, x)
            for v in vals(x.args):
                uses[v].append((b.id, p))
        for v in vals(term_operands(b)):
            uses[v].append((b.id, len(b.body)))
    for v, (kind, loc) in homes.items():
        b, start, x = definitions[v]
        is_literal = (x is not None and x.op == 'copy' and x.args[0][0] == 'c'
                      and -(1 << 31) <= x.args[0][1] < (1 << 31))
        local = (start is not None and not is_literal
                 and not any(y.op == 'call' for y in b.body)
                 and len(b.body) <= 512
                 and all(owner == b.id and p is not None and p >= start
                         for owner, p in uses[v]))
        spans[v] = (('local', b.id, start, max([start] + [p for _, p in uses[v]]))
                    if local else ('pin',))
        if kind == 'lit':
            if not is_literal or loc != x.args[0][1]:
                return False
        elif kind == 'reg':
            if not local or loc not in BANK:
                return False
        elif kind == 'stack':
            if not isinstance(loc, int) or loc < 0:
                return False
        else:
            return False
    for a, b in itertools.combinations(ids, 2):
        if homes[a] == homes[b] and homes[a][0] != 'lit':
            if not disjoint(spans[a], spans[b]):
                return False
    return True


def corruptions(g, homes):
    rejects = 0
    f = facts(g)
    for v, home in homes.items():
        bad = dict(homes)
        del bad[v]
        assert not independent_verify(g, bad)
        rejects += 1
        bad = dict(homes)
        bad[v] = ('reg', 'rax')
        assert not independent_verify(g, bad)
        rejects += 1
        if home[0] == 'lit':
            bad[v] = ('lit', home[1] + 1)
            assert not independent_verify(g, bad)
            rejects += 1
        if f[v][0] != 'local':
            bad[v] = ('reg', 'r8')
            assert not independent_verify(g, bad)
            rejects += 1
    # Deliberately alias intersecting real lifetimes, including pinned pairs.
    pair_budget = 32
    for a, b in itertools.combinations(homes, 2):
        if pair_budget == 0:
            break
        if not disjoint(f[a], f[b]):
            bad = dict(homes)
            bad[a] = bad[b] = ('stack', 0)
            assert not independent_verify(g, bad)
            rejects += 1
            pair_budget -= 1
    return rejects


def signed(x):
    return x if x < 1 << 63 else x - (1 << 64)


def compute(op, args):
    if op == 'copy': return args[0]
    if op == 'neg': return -args[0] & MASK64
    a, b = args
    if op == 'add': return (a + b) & MASK64
    if op == 'sub': return (a - b) & MASK64
    if op == 'mul': return (a * b) & MASK64
    if op == 'and': return a & b
    if op == 'or': return a | b
    if op == 'xor': return a ^ b
    if op == 'eq': return int(a == b)
    if op == 'less': return int(signed(a) < signed(b))
    raise AssertionError(op)


def interpreter(g, params):
    env, trace = {}, []
    blocks = {b.id: b for b in g.blocks}
    here, prev = g.entry, None

    def read(o):
        k, v = o
        return (env[v] if k == 'v' else params[v] if k == 'p' else v) & MASK64

    for _ in range(500):
        b = blocks[here]
        env.update({v: read(dict(incoming)[prev]) for v, incoming in b.phis})
        for x in b.body:
            args = tuple(map(read, x.args))
            if x.op == 'call':
                assert len(args) == 8
                result = sum((i + 1) * a for i, a in enumerate(args)) & MASK64
                trace.append(result)
            else:
                result = compute(x.op, args)
            env[x.dest] = result
        if b.term[0] == 'ret':
            return read(b.term[1]), trace
        prev, here = here, (b.term[1] if b.term[0] == 'jump' else
                            b.term[2] if read(b.term[1]) else b.term[3])
    raise AssertionError('fixture loop failed to terminate')


def generate(g, homes, name):
    """Actual GNU Intel-syntax code mirroring admitted operand/location forms."""
    words = 1 + max((v for k, v in homes.values() if k == 'stack'), default=-1)
    phis = max(len(b.phis) for b in g.blocks)
    arity = max((len(x.args) for b in g.blocks for x in b.body if x.op == 'call'), default=0)
    phi, snap = words + g.params, words + g.params + phis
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


# External callee: observe all eight arguments in distinct weighted positions,
# require exact ABI alignment, record order, and clobber ALL volatile
# registers except its return value. Use hidden globals supplied by C.
PROBE = """
.text
.globl home_probe8
.hidden home_probe8
.type home_probe8,@function
home_probe8:
    mov rax,rsp
    and eax,15
    cmp eax,8
    jne .Lbadalign
    mov rax,rdi
    imul rsi,2
    add rax,rsi
    imul rdx,3
    add rax,rdx
    imul rcx,4
    add rax,rcx
    imul r8,5
    add rax,r8
    imul r9,6
    add rax,r9
    imul r10,QWORD PTR [rsp+8],7
    add rax,r10
    imul r10,QWORD PTR [rsp+16],8
    add rax,r10
    mov r10,QWORD PTR [home_trace_len+rip]
    lea r11,[home_trace+rip]
    mov QWORD PTR [r11+r10*8],rax
    inc r10
    mov QWORD PTR [home_trace_len+rip],r10
    mov rdi,0xdead
    mov rsi,0xbeef
    mov rdx,0xbad
    mov rcx,0x1234
    mov r8,0x5678
    mov r9,0x7654
    mov r10,0x4321
    mov r11,0x2222
    ret
.Lbadalign:
    ud2
.size home_probe8,.-home_probe8
.section .note.GNU-stack,"",@progbits
"""
TRACE_C = """
#include <stdint.h>
__attribute__((visibility("hidden"))) uint64_t home_trace[512], home_trace_len;
void reset_home_trace(void){home_trace_len=0;}
uint64_t get_home_trace_len(void){return home_trace_len;}
uint64_t get_home_trace(uint64_t i){return home_trace[i];}
"""


def random_graph(rng, index):
    # Pressure, reuse, sparse IDs, randomized serialized block order,
    # optional interop and phi join. All inputs are dominating SSA values.
    ids = iter(rng.sample(range(1,1000000),200))
    block_ids = rng.sample(range(11,9000),4)
    start, left, right, join = block_ids
    body = []
    chosen = []
    for _ in range(rng.randrange(5,16)):
        v = next(ids)
        o = rng.choice([P(rng.randrange(8)), C(rng.choice([0,1,-1,7,9,2**31-1,-2**31,2**40]))])
        body.append(Inst(v,'copy',(o,)))
        chosen.append(V(v))
    # Preserve pressure by consuming initial definitions after creating all.
    for i in range(0,len(chosen)-1,2):
        v=next(ids); body.append(Inst(v,rng.choice(OPS),(chosen[i],chosen[i+1])));chosen.append(V(v))
        if i >= 12: break
    for _ in range(rng.randrange(3,14)):
        v=next(ids); body.append(Inst(v,rng.choice(OPS),(rng.choice(chosen),rng.choice(chosen+[C(9),C(-17)])))); chosen.append(V(v))
    seed=chosen[-1]
    if index%3==0:
        v=next(ids); body.append(Inst(v,'call',tuple(rng.choice(chosen) for _ in range(8)))); chosen.append(V(v))
        v=next(ids);body.append(Inst(v,'xor',(seed,chosen[-1])));seed=V(v)
    a,b,p,q=(next(ids) for _ in range(4))
    blocks = [
        Block(start,(),tuple(body),('branch',P(0),left,right)),
        Block(left,(),(Inst(a,'add',(seed,C(19))),),('jump',join)),
        Block(right,(),(Inst(b,'sub',(seed,C(31))),),('jump',join)),
        Block(join,((p,((left,V(a)),(right,V(b)))),),
              (Inst(q,'xor',(V(p),seed)),),('ret',V(q)))]
    rng.shuffle(blocks)
    return Graph(start,8,tuple(blocks))


def fixtures():
    # A finite loop with simultaneous phi swaps and calls. Literal edge
    # sources can rematerialize, but nonliteral loop-carried values cannot.
    start=Block(30,(),(Inst(1,'copy',(C(3),)),Inst(2,'copy',(P(0),)),
                      Inst(3,'copy',(P(1),)),Inst(4,'copy',(C(7),))),('jump',10))
    loop=Block(10,((11,((30,V(1)),(20,V(14)))),(12,((30,V(2)),(20,V(13)))),
                   (13,((30,V(3)),(20,V(12))))),(),('branch',V(11),20,40))
    step=Block(20,(),(Inst(15,'call',(V(12),V(13),V(4),V(11),P(4),P(5),P(6),P(7))),
                      Inst(14,'sub',(V(11),C(1)))),('jump',10))
    end=Block(40,(),(Inst(16,'xor',(V(12),V(13))),),('ret',V(16)))
    yield Graph(30,8,(end,step,start,loop))
    # Oversized body exercises conservative 512-instruction cutoff.
    body=tuple(Inst(i,'add',(P(0),C(i))) for i in range(1,514))
    yield Graph(99,8,(Block(99,(),body,('ret',V(513))),))
    # Pressure fixture with two groups of six values, closed endpoints.
    body=[]
    for base in (100,200):
        body.extend(Inst(base+i,'copy',(P(i),)) for i in range(6))
        body.extend(Inst(base+6+i,'add',(V(base+2*i),V(base+2*i+1))) for i in range(3))
    yield Graph(91,8,(Block(91,(),tuple(body),('ret',V(208))),))


def decode_graph(obj):
    def tuples(x): return tuple(map(tuples,x)) if isinstance(x,list) else x
    return Graph(obj['entry'],obj['params'],tuple(Block(b['id'],tuples(b['phis']),
        tuple(Inst(x['dest'],x['op'],tuples(x['args'])) for x in b['body']),tuples(b['term']))
        for b in obj['blocks']))


def save_case(corpus, graph):
    if corpus is None: return
    payload=json.dumps(asdict(graph),sort_keys=True)
    (corpus/f'case-{hashlib.sha256(payload.encode()).hexdigest()[:20]}.json').write_text(payload)


def campaign(root, graphs, seed, corpus):
    asm=['.intel_syntax noprefix']
    plans=[]
    counts=dict(graphs=0,rejections=0,executions=0,calls=0,
                oldframe=0,newframe=0,oldtraffic=0,newtraffic=0,
                stack_before=0,stack_after=0,literal=0,resident=0)
    for i,g in enumerate(graphs):
        try:
            old,new=allocate(g,False),allocate(g,True)
            assert independent_verify(g,old) and independent_verify(g,new)
            counts['rejections']+=corruptions(g,new)
            names=(f'old_{i}',f'new_{i}')
            for name,h,prefix in zip(names,(old,new),('old','new')):
                code,frame,traffic=generate(g,h,name)
                asm.append(code)
                counts[prefix+'frame']+=frame
                counts[prefix+'traffic']+=traffic
            counts['stack_before']+=len(old)
            counts['stack_after']+=1+max((v for k,v in new.values() if k=='stack'),default=-1)
            counts['literal']+=sum(k=='lit' for k,v in new.values())
            counts['resident']+=sum(k=='reg' for k,v in new.values())
            counts['graphs']+=1
            plans.append((g,names))
        except Exception:
            save_case(corpus,g)
            raise
    (root/'homes.s').write_text('\n'.join(asm)+PROBE)
    (root/'trace.c').write_text(TRACE_C)
    run(['as','--64','-o','homes.o','homes.s'],root)
    run(['cc','-shared','-fPIC','-o','homes.so','homes.o','trace.c'],root)
    nm=run(['nm','-S','--defined-only','homes.o'],root)
    sizes={line.split()[-1]:int(line.split()[1],16) for line in nm.splitlines()
           if len(line.split())==4}
    counts['oldsize']=sum(sizes[n[0]] for _,n in plans)
    counts['newsize']=sum(sizes[n[1]] for _,n in plans)
    lib=ctypes.CDLL(str(root/'homes.so'))
    lib.get_home_trace_len.restype=ctypes.c_uint64
    lib.get_home_trace.argtypes=[ctypes.c_uint64]
    lib.get_home_trace.restype=ctypes.c_uint64
    for g,names in plans:
        payload=json.dumps(asdict(g),sort_keys=True)
        rng=random.Random(int.from_bytes(hashlib.sha256(payload.encode()).digest()[:8],'little'))
        pending=corpus/'pending.json' if corpus else None
        if pending:
            pending.write_text(payload)
        try:
            for n in names:
                fun=getattr(lib,n);fun.argtypes=[ctypes.c_uint64]*g.params;fun.restype=ctypes.c_uint64
            for params in [(0,)*g.params,(MASK64,)*g.params,
                           tuple(range(g.params)),tuple(1<<63 for _ in range(g.params)),
                           *(tuple(rng.getrandbits(64) for _ in range(g.params)) for _ in range(12))]:
                # The per-graph pending checkpoint survives a hardware
                # fault. Its deterministic parameter vectors also replay.
                expected,trace=interpreter(g,params)
                for n in names:
                    lib.reset_home_trace()
                    actual=getattr(lib,n)(*params)
                    seen=[lib.get_home_trace(i) for i in range(lib.get_home_trace_len())]
                    assert (actual,seen)==(expected,trace),(n,params,actual,expected,seen,trace)
                    counts['executions']+=1
                    counts['calls']+=len(seen)
        except Exception:
            save_case(corpus,g)
            raise
        if pending:
            pending.unlink()
    return counts


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--seed',type=int,default=400040)
    p.add_argument('--random-graphs',type=int,default=192)
    p.add_argument('--corpus',type=Path)
    p.add_argument('--grow',action='store_true')
    a=p.parse_args()
    if a.random_graphs<0 or (a.grow and not a.corpus): p.error('invalid growth arguments')
    if platform.machine() not in ('x86_64','AMD64'): raise RuntimeError('AMD64 required')
    for tool in ('as','cc','nm'):
        if not shutil.which(tool): raise RuntimeError(f'missing {tool}')
    seed=a.seed
    replay=[]
    if a.corpus:
        a.corpus.mkdir(parents=True,exist_ok=True)
        seedfile=a.corpus/'next-seed'
        if a.grow and seedfile.exists(): seed=int(seedfile.read_text())
        replay=[decode_graph(json.loads(f.read_text())) for f in sorted(a.corpus.glob('case-*.json'))]
        pending=a.corpus/'pending.json'
        if pending.exists():
            interrupted=decode_graph(json.loads(pending.read_text()))
            # Keep the crash fixture even if a different graph runs first.
            save_case(a.corpus,interrupted)
            if interrupted not in replay: replay.insert(0,interrupted)
    rng=random.Random(seed)
    graphs=list(itertools.chain(replay,fixtures(),(random_graph(rng,i) for i in range(a.random_graphs))))
    with tempfile.TemporaryDirectory(prefix='monad-cycle40-') as name:
        counts=campaign(Path(name),graphs,seed,a.corpus)
    for k,v in counts.items(): print(k,v)
    print(f"PASS {counts['graphs']} placement pairs and {counts['rejections']} hostile certificates")
    print(f"PASS {counts['executions']} actual AMD64 executions; {counts['calls']} actual foreign call trace entries")
    print(f"FRAME {counts['oldframe']} -> {counts['newframe']} bytes; static frame memory operands {counts['oldtraffic']} -> {counts['newtraffic']}")
    print(f"TEXT {counts['oldsize']} -> {counts['newsize']} bytes (GNU reference assembly)")
    if a.grow: seedfile.write_text(str(seed+1)+'\n')
    print(f'Campaign seed: {seed}; reference only, native Monad typechecking and law execution remain independent.')


if __name__=='__main__':
    main()

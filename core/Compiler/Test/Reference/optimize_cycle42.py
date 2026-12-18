#!/usr/bin/env python3
"""Independent GNU AMD64 dead-home and frame-free leaf differential campaign.

Cycle 41's allocation and assembly are the baseline. This reference analyzes
actual assembly memory operands, not Monad's typed instruction representation.
Every proposed removal is also checked with an independent forward path walk.
"""
from __future__ import annotations

import argparse
import ctypes
import itertools
import json
import platform
import random
import re
import shutil
import tempfile
from dataclasses import asdict
from pathlib import Path

from optimize_cycle41 import (
    allocate41, independent_verify, generate, fixtures, random_calls,
    random_graph, inputs_for, interpreter, save_case, decode_graph,
    WRAPPER, PROBE41, TRACE41, run, Graph, Block, Inst, V, P, C, ABI, PRESERVED,
)

MEM = re.compile(r'QWORD PTR \[rbp-(\d+)\]')
STORE = re.compile(r'mov QWORD PTR \[rbp-(\d+)\],[a-z0-9]+$')
BRANCH = re.compile(r'j(?:mp|ne) (\.L\w+)$')
REG = re.compile(r'\b(?:rbp|rsp|rbx|r12|r13|r14|r15)\b')
WRITES = {'mov', 'movabs', 'movzx', 'add', 'sub', 'imul', 'and', 'or',
          'xor', 'neg', 'sete', 'setl'}


def split_asm(code):
    pre, blocks, name, suffix = [], {}, None, []
    for line in code.splitlines():
        if line.startswith('.L') and line.endswith(':'):
            name = line[:-1]
            assert name not in blocks
            blocks[name] = []
        elif line.startswith('.size'):
            suffix.append(line)
        elif name is None:
            pre.append(line)
        else:
            blocks[name].append(line.strip())
    return pre, blocks, suffix


def join_asm(pre, blocks, suffix):
    return '\n'.join(pre + [x for label, body in blocks.items()
                           for x in [label + ':', *('  ' + s for s in body)]]
                     + suffix) + '\n'


def successors(blocks):
    return {label: [m[1] for s in body if (m := BRANCH.fullmatch(s))]
            for label, body in blocks.items()}


def accesses(s, words):
    universe = set(range(words))
    if s.startswith('call '):
        return universe, None
    match = STORE.fullmatch(s)
    if match:
        slot = int(match[1])//8-1
        return set(), slot if slot in universe else None
    return {int(x)//8-1 for x in MEM.findall(s)} & universe, None


def live_after(blocks, words):
    edges = successors(blocks)
    live = {label: set() for label in blocks}
    def block_out(label):
        return set().union(*(live[to] for to in edges[label]))
    def transfer(body, out):
        for s in reversed(body):
            reads, written = accesses(s, words)
            out = (out - {written}) | reads
        return out
    for _ in range(128):
        nxt = {label: transfer(body, block_out(label)) for label, body in blocks.items()}
        if nxt == live:
            return {label: block_out(label) for label in blocks}
        live = nxt
    return None


def removable(blocks, words, label, index):
    """Independent forward path traversal: can a read observe this write?"""
    s = blocks[label][index]
    match = STORE.fullmatch(s)
    if not match or (index > 0 and blocks[label][index-1].startswith('call ')):
        return False
    displacement = int(match[1])
    if not 8 <= displacement <= words*8:
        return False
    address = f'QWORD PTR [rbp-{displacement}]'
    edges = successors(blocks)
    todo, seen = [(label, index+1)], set()
    while todo:
        b, i = todo.pop()
        if (b, i) in seen:
            continue
        seen.add((b, i))
        if i == len(blocks[b]):
            todo.extend((x, 0) for x in edges[b])
            continue
        atom = blocks[b][i]
        if atom.startswith('call '):
            return False
        if atom.startswith('mov ' + address + ','):
            continue
        if address in atom:
            return False
        # Branches are explicit; following the remainder as well as both
        # outgoing edges is conservative (there is no mid-block branch body).
        todo.append((b, i+1))
    return True


def prune(blocks, words):
    if not words or words > 4096 or len(blocks) > 256 or sum(len(b) for b in blocks.values()) > 32768:
        return blocks, 0, 0
    out = live_after(blocks, words)
    if out is None:
        return blocks, 0, 0
    result, dropped, rejected = {}, 0, 0
    for label, body in blocks.items():
        live, kept = out[label], []
        for i in reversed(range(len(body))):
            s = body[i]
            reads, written = accesses(s, words)
            capture = i > 0 and body[i-1].startswith('call ')
            if written is not None and written not in live and not capture:
                assert removable(blocks, words, label, i), (label, i, s)
                dropped += 1
            else:
                kept.append(s)
                if written is not None and (written in live or capture):
                    assert not removable(blocks, words, label, i), (label, i, s)
                    rejected += 1
            live = (live - {written}) | reads
        result[label] = list(reversed(kept))
    return result, dropped, rejected


def leaf_forward(pre, blocks, g, words, homes):
    all_atoms = [s for body in blocks.values() for s in body]
    if any(s.startswith('call ') for s in all_atoms) or any(
            k == 'reg' and v in PRESERVED for k, v in homes.values()):
        return pre, blocks, False
    written = {s.split(None, 1)[1].split(',')[0] for s in all_atoms
               if s.split()[0] in WRITES}
    replacements = {f'QWORD PTR [rbp-{8*(words+i+1)}]': ABI[i]
                    for i in range(min(g.params, 6)) if ABI[i] not in written}
    revised = {}
    for label, body in blocks.items():
        out = []
        for s in body:
            if s == 'leave':
                continue
            for address, reg in replacements.items():
                # Destination writes to param homes are not legal.
                if s.startswith('mov '+address+','):
                    return pre, blocks, False
                s = s.replace(address, reg)
            if 'PTR' in s or REG.search(s):
                return pre, blocks, False
            out.append(s)
        revised[label] = out
    # Keep directives, symbol, and entry jump; remove all canonical
    # parameter captures, frame saves and adjustment.
    return [s for s in pre if not s.startswith('  ') or s.startswith('  jmp ')], revised, True


def optimize(code, g, homes, frame):
    words = 1+max((v for k,v in homes.values() if k=='stack'), default=-1)
    pre, blocks, suffix = split_asm(code)
    pruned, count, rejected = prune(blocks, words)
    pre, final, omitted = leaf_forward(pre, pruned, g, words, homes)
    new = join_asm(pre, final, suffix)
    return new, 0 if omitted else frame, count, rejected, omitted


def leaf_fixture(params=2, pressure=True):
    # Four resident values remain live across a dead fifth definition.
    # Its private stack store is removed; the arithmetic itself remains.
    body = [Inst(i+1, 'add', (P(i%params) if params else C(i), C(i+1)))
            for i in range(4 if pressure else 1)]
    if pressure:
        body.append(Inst(5, 'xor', (V(1), V(2))))
        body.extend([Inst(6, 'add', (V(1), V(2))),
                     Inst(7, 'add', (V(3), V(4)))])
    return Graph(19, params, (Block(19, (), tuple(body),
                                  ('ret', V(7 if pressure else 1))),))


def stack_parameter():
    return Graph(7, 8, (Block(7, (), (), ('ret', P(7))),))


def incoming_clobber():
    # rdx is a live resident destination; the later incoming parameter 2
    # must continue to be loaded from its captured home.
    g = leaf_fixture(3)
    b = g.blocks[0]
    return Graph(g.entry, g.params, (Block(b.id, b.phis,
        b.body + (Inst(9,'add',(V(7),P(2))),), ('ret',V(9))),))


def random_leaf(rng, index):
    params = rng.randrange(0, 9)
    n = rng.randrange(1, 21)
    operands = [C(rng.randrange(-100,101)) for _ in range(4)] + [P(i) for i in range(params)]
    body = []
    for dest in range(1, n+1):
        body.append(Inst(dest, rng.choice(('add','sub','mul','xor','and','or','eq','less')),
                         tuple(rng.choice(operands) for _ in range(2))))
        operands.append(V(dest))
    return Graph(100+index, params, (Block(100+index, (), tuple(body),
                                          ('ret',rng.choice(operands))),))


def negative_checks():
    # Cross-edge read, loop backedge read, ALU memory operand, overwritten
    # home, non-value region, call barrier and call-result capture.
    a='mov QWORD PTR [rbp-8],rax'
    b='mov QWORD PTR [rbp-16],rax'
    graph={'A':[a,b,'jmp .LB'],'.LB':['add rax,QWORD PTR [rbp-8]','jmp .LB']}
    assert not removable(graph,2,'A',0)
    assert removable(graph,2,'A',1)
    graph={'A':[a,a,'ret']}
    assert removable(graph,1,'A',0) and removable(graph,1,'A',1)
    assert not removable({'A':[b,'ret']},1,'A',0)
    assert not removable({'A':[a,'call home_probe8','ret']},1,'A',0)
    assert not removable({'A':['call home_probe8',a,'ret']},1,'A',1)
    return 7


def campaign(root, graphs, corpus):
    counts=dict(graphs=0,removed=0,protected=0,frameless=0,executions=0,
                abi_checks=0,calls=0,oldframe=0,newframe=0,oldtraffic=0,newtraffic=0)
    asm=['.intel_syntax noprefix']
    plans=[]
    for i,g in enumerate(graphs):
        try:
            homes=allocate41(g)
            assert independent_verify(g,homes)
            old,frame,traffic=generate(g,homes,f'old_{i}')
            candidate,_,_=generate(g,homes,f'new_{i}')
            new,newframe,dead,rejected,omitted=optimize(candidate,g,homes,frame)
            counts['removed']+=dead;counts['protected']+=rejected;counts['frameless']+=omitted
            counts['oldframe']+=frame;counts['newframe']+=newframe
            counts['oldtraffic']+=traffic
            counts['newtraffic']+=sum('PTR [rbp' in x or 'PTR [rsp' in x for x in new.splitlines())
            asm.extend((old,new))
            plans.append((g,(f'old_{i}',f'new_{i}')))
            counts['graphs']+=1
            if g in (stack_parameter(),incoming_clobber()):assert not omitted
            if g==leaf_fixture():assert omitted and dead>0
        except Exception:
            save_case(corpus,g);raise
    (root/'homes.s').write_text('\n'.join(asm)+WRAPPER+PROBE41+'\n.section .note.GNU-stack,"",@progbits\n')
    (root/'trace.c').write_text(TRACE41)
    run(['as','--64','-o','homes.o','homes.s'],root)
    run(['cc','-shared','-fPIC','-o','homes.so','homes.o','trace.c'],root)
    nm=run(['nm','-S','--defined-only','homes.o'],root)
    sizes={line.split()[-1]:int(line.split()[1],16) for line in nm.splitlines() if len(line.split())==4}
    counts['oldsize']=sum(sizes[n[0]] for _,n in plans)
    counts['newsize']=sum(sizes[n[1]] for _,n in plans)
    lib=ctypes.CDLL(str(root/'homes.so'))
    lib.get_home_trace_len.restype=ctypes.c_uint64
    lib.get_home_trace.argtypes=[ctypes.c_uint64];lib.get_home_trace.restype=ctypes.c_uint64
    checked=lib.home_checked_invoke
    checked.argtypes=[ctypes.c_void_p,ctypes.POINTER(ctypes.c_uint64),ctypes.POINTER(ctypes.c_uint64)]
    checked.restype=ctypes.c_int
    for g,names in plans:
        pending=corpus/'pending.json' if corpus else None
        if pending:pending.write_text(json.dumps(asdict(g),sort_keys=True))
        try:
            for params in inputs_for(g):
                expected,trace=interpreter(g,params)
                for n in names:
                    args=(ctypes.c_uint64*8)(*params);actual=ctypes.c_uint64()
                    lib.reset_home_trace()
                    status=checked(ctypes.cast(getattr(lib,n),ctypes.c_void_p),args,ctypes.byref(actual))
                    seen=[lib.get_home_trace(j) for j in range(lib.get_home_trace_len())]
                    assert (status,actual.value,seen)==(0,expected,trace),(n,params,status,actual.value,expected,seen,trace)
                    counts['executions']+=1;counts['abi_checks']+=1;counts['calls']+=len(seen)
        except Exception:
            save_case(corpus,g);raise
        if pending:pending.unlink()
    return counts


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--seed',type=int,default=420042)
    p.add_argument('--random-graphs',type=int,default=192)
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
    anchors=[leaf_fixture(),leaf_fixture(0),leaf_fixture(2,False),stack_parameter(),incoming_clobber(),*fixtures()]
    graphs=list(itertools.chain(replay,anchors,
        ((random_leaf if i%3==0 else random_graph if i%3==1 else random_calls)(rng,i)
         for i in range(a.random_graphs))))
    print('synthetic path-check assertions',negative_checks(),flush=True)
    with tempfile.TemporaryDirectory(prefix='monad-cycle42-') as name:
        counts=campaign(Path(name),graphs,a.corpus)
    for k,v in counts.items():print(k,v)
    print(f"PASS {counts['graphs']} graph pairs, {counts['executions']} actual executions, {counts['abi_checks']} ABI checks")
    print(f"Removed {counts['removed']} dead stores; {counts['protected']} live/barrier stores protected; {counts['frameless']} frame-free leaves")
    print(f"FRAME {counts['oldframe']} -> {counts['newframe']} bytes; static frame memory operands {counts['oldtraffic']} -> {counts['newtraffic']}")
    print(f"TEXT {counts['oldsize']} -> {counts['newsize']} bytes (GNU reference assembly)")
    if a.grow:seedfile.write_text(str(seed+1)+'\n')
    print(f'Campaign seed: {seed}; reference only, native Monad checks remain independent.')

if __name__=='__main__':main()

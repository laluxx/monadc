#!/usr/bin/env python3
"""Independent byte/AMD64 arithmetic campaign (not an executed Monad host).

Compare typed field mirrors to GNU as; execute raw shift/DIV/IDIV/CQO
bytes in mixed reference sequences. Each fixed-register pressure case checks
the old RCX/RDX values before result publication and uses the inherited
nonvolatile ABI wrapper. A Python mathematical oracle is independent of
the lowering/strength-reduction decisions. Fault cases run in child processes.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import itertools
import json
import os
import platform
import random
import resource
import signal
import subprocess
import tempfile
from pathlib import Path

from optimize_cycle39 import MASK64, run
from optimize_cycle41 import WRAPPER

R64 = ('rax', 'rcx', 'rdx', 'rbx', 'rsp', 'rbp', 'rsi', 'rdi',
       'r8', 'r9', 'r10', 'r11', 'r12', 'r13', 'r14', 'r15')


def rex(w=0, r=0, x=0, b=0):
    return 0x40 | (w << 3) | (((r >> 3) & 1) << 2) | \
        (((x >> 3) & 1) << 1) | ((b >> 3) & 1)


def modrm(mod, reg, rm):
    return ((mod & 3) << 6) | ((reg & 7) << 3) | (rm & 7)


SHIFT = {'rol': 0, 'ror': 1, 'shl': 4, 'shr': 5, 'sar': 7}
DIVISION = ('sq', 'sr', 'uq', 'ur')
OPS = (*SHIFT, *DIVISION)
MIN = 1 << 63
MOD = 1 << 64


def shift_bytes(kind, reg, count=None):
    if count is not None and not 0 <= count < 64:
        raise ValueError('raw immediate shift count not normalized')
    if count == 0:
        return b''
    op = 0xd3 if count is None else 0xd1 if count == 1 else 0xc1
    return bytes([rex(1, b=reg), op, modrm(3, SHIFT[kind], reg)]
                 + ([count] if op == 0xc1 else []))


def divide_bytes(signed, reg):
    return bytes([rex(1, b=reg), 0xf7, modrm(3, 7 if signed else 6, reg)])


CQO = bytes([0x48, 0x99])


def raw(data):
    return ['.byte ' + ','.join(str(b) for b in data)] if data else []


def encoding_campaign(root):
    asm, expected, count = ['.intel_syntax noprefix', '.text'], bytearray(), 0
    for kind, reg, amount in itertools.product(SHIFT, range(16), [None, *range(64)]):
        if amount != 0:
            asm.append(f'{kind} {R64[reg]},{ "cl" if amount is None else amount}')
        expected.extend(shift_bytes(kind, reg, amount)); count += 1
    for signed, reg in itertools.product([False, True], range(16)):
        asm.append(f'{"idiv" if signed else "div"} {R64[reg]}')
        expected.extend(divide_bytes(signed, reg)); count += 1
    asm.append('cqo'); expected.extend(CQO); count += 1
    (root/'fields.s').write_text('\n'.join(asm)+'\n')
    run(['as','--64','-o','fields.o','fields.s'],root)
    run(['objcopy','-O','binary','-j','.text','fields.o','fields.bin'],root)
    assert (root/'fields.bin').read_bytes() == expected
    for invalid in (-1, 64, 256):
        try: shift_bytes('shl',0,invalid)
        except ValueError: pass
        else: raise AssertionError('invalid raw count accepted')
    return count, len(expected)


def signed_word(x):
    return x - MOD if x & MIN else x


def oracle(op, x, y):
    x &= MASK64; y &= MASK64
    if op in SHIFT:
        n = y & 63
        if op == 'shl': return (x << n) & MASK64
        if op == 'shr': return x >> n
        if op == 'sar': return (signed_word(x) >> n) & MASK64
        if op == 'rol': return ((x << n) | (x >> ((64-n)&63))) & MASK64
        if op == 'ror': return ((x >> n) | (x << ((64-n)&63))) & MASK64
    if op.startswith('s'):
        a,b = signed_word(x),signed_word(y)
        if b == 0 or (a == -MIN and b == -1):
            return None
        q = abs(a)//abs(b)
        if (a<0)!=(b<0):q=-q
        r = a-q*b
    else:
        if y == 0:return None
        q,r=divmod(x,y)
    return (q if op.endswith('q') else r)&MASK64


def power_count(op, divisor):
    if divisor is None:return None
    d = divisor & MASK64
    if (op.startswith('s') and d >= MIN) or d == 0 or d & (d-1):
        return None
    return d.bit_length()-1


def low_bits(n):
    if n==0:return ['mov eax,0']
    if n<32:return [f'and rax,{(1<<n)-1}']
    return raw(shift_bytes('shl',0,64-n))+raw(shift_bytes('shr',0,64-n))


def power_code(op,n):
    if n==0:return [] if op.endswith('q') else ['mov eax,0']
    if op.startswith('u'):
        return raw(shift_bytes('shr',0,n)) if op.endswith('q') else low_bits(n)
    bias=['mov r10,rax']+raw(shift_bytes('sar',10,63))+raw(shift_bytes('shr',10,64-n))+['add rax,r10']
    return bias+(raw(shift_bytes('sar',0,n)) if op.endswith('q') else low_bits(n)+['sub rax,r10'])


def body(op, const, alias, optimized=True):
    # In pressure modes the original SSA operands can be sitting in the
    # very hardware registers that will be clobbered during the operation.
    left,right = [('rdi','rsi'),('rdx','rcx'),('rcx','rdx'),('rdx','rdx'),('rcx','rcx')][alias]
    code=[f'mov rax,{left}']
    if op in SHIFT:
        if const is not None and optimized:
            return code+raw(shift_bytes(op,0,const&63))
        return code+['mov r11,rcx',f'mov rcx,{right}' if const is None else f'movabs rcx,{const&MASK64}']+raw(shift_bytes(op,0))+['mov rcx,r11']
    n=power_count(op,const)
    if n is not None and optimized:return code+power_code(op,n)
    code += [f'mov r10,{right}' if const is None else f'movabs r10,{const&MASK64}',
             'mov r11,rdx']
    code += raw(CQO) if op.startswith('s') else ['xor rdx,rdx']
    code += raw(divide_bytes(op.startswith('s'),10))
    if op.endswith('r'):code+=['mov rax,rdx']
    return code+['mov rdx,r11']


def emit_function(name, code):
    # R8/R9 hold expected live-through RDX/RCX; argument seven points to
    # an independent status word. The result remains in RAX.
    return '\n'.join(['.text',f'.globl {name}',f'.type {name},@function',f'{name}:',
        *code,'cmp rdx,r8',f'jne .Lbad_{name}','cmp rcx,r9',f'jne .Lbad_{name}',
        'mov r10,QWORD PTR [rsp+8]','mov DWORD PTR [r10],1','ret',
        f'.Lbad_{name}:','mov r10,QWORD PTR [rsp+8]','mov DWORD PTR [r10],0','ret',
        f'.size {name},.-{name}'])


def parameters(x,y,alias):
    d,c = [(0x1234567887654321,0xfedcba9876543210),(x,y),(y,x),(x,x),(x,x)][alias]
    # Two equal-input alias fixtures exercise both destructive aliases.
    actual_y=x if alias in (3,4) else y
    return d&MASK64,c&MASK64,actual_y&MASK64


def invoke(lib,name,x,y,alias,wide_high=None):
    d,c,_=parameters(x,y,alias)
    if wide_high is not None:d=wide_high
    status=ctypes.c_int(-1);out=ctypes.c_uint64()
    args=(ctypes.c_uint64*8)(x&MASK64,y&MASK64,d,c,d,c,ctypes.addressof(status),0)
    abi=lib.home_checked_invoke(ctypes.cast(getattr(lib,name),ctypes.c_void_p),args,ctypes.byref(out))
    assert abi==0 and status.value==1, (name,abi,status.value,x,y)
    return out.value


def should_fault(lib,name,x,y,alias,wide_high=None):
    # Do not let SIGFPE crash the parent campaign or create core files.
    pid=os.fork()
    if pid==0:
        resource.setrlimit(resource.RLIMIT_CORE,(0,0))
        signal.signal(signal.SIGFPE,signal.SIG_DFL)
        try:
            invoke(lib,name,x,y,alias,wide_high)
        except BaseException:
            os._exit(3)
        os._exit(0)
    _,status=os.waitpid(pid,0)
    assert os.WIFSIGNALED(status) and os.WTERMSIG(status)==signal.SIGFPE, (name,x,y,status)


def wide_oracle(op,high,low,divisor):
    if divisor==0:return None
    dividend=(high<<64)|low
    if op.startswith('s'):
        if high&MIN:dividend-=1<<128
        divisor=signed_word(divisor)
        quotient=abs(dividend)//abs(divisor)
        if (dividend<0)!=(divisor<0):quotient=-quotient
        if not -MIN<=quotient<MIN:return None
    else:
        quotient=dividend//divisor
        if quotient>MASK64:return None
    remainder=dividend-quotient*divisor
    return (quotient if op.endswith('q') else remainder)&MASK64


def save_case(corpus,record):
    if corpus is None:return
    payload=json.dumps(record,sort_keys=True)
    name=hashlib.sha256(payload.encode()).hexdigest()[:16]
    (corpus/f'case-{name}.json').write_text(payload+'\n')


def fixtures():
    constants=[0,1,2,3,7,8,31,32,63,64,65,127,128,255,1<<31,1<<32,1<<62,MIN,MASK64,MOD-2]
    all_powers=[1<<n for n in range(64)]
    for op in OPS:
        for alias in range(5):yield op,None,alias
        for c in (constants if op in SHIFT else sorted(set(constants+all_powers))):
            yield op,c,0


def campaign(root,rng,count,corpus,replay):
    fields,byte_count=encoding_campaign(root)
    specs=list(dict.fromkeys([*fixtures(),*((r['op'],r['const'],r['alias']) for r in replay)]))
    asm=['.intel_syntax noprefix']; names={}
    for i,(op,const,alias) in enumerate(specs):
        names[(op,const,alias)]=(f'new_{i}',f'old_{i}')
        for name,opt in zip(names[(op,const,alias)],(True,False)):
            asm.append(emit_function(name,body(op,const,alias,opt)))
    # Intentional corruption: omit the RCX restore. The live-through
    # checker must fail even though the arithmetic result is unchanged.
    bad=body('shr',None,0)
    assert bad[-1]=='mov rcx,r11'
    asm.append(emit_function('broken_rcx',bad[:-1]))
    bad_div=body('sr',None,0)
    assert bad_div[-1]=='mov rdx,r11'
    asm.append(emit_function('broken_rdx',bad_div[:-1]))
    for op in DIVISION:
        code=['mov rax,rdi','mov r10,rsi','mov r11,rdx']
        code+=raw(divide_bytes(op.startswith('s'),10))
        if op.endswith('r'):code+=['mov rax,rdx']
        code+=['mov rdx,r11']
        asm.append(emit_function('wide_'+op,code))
    asm.extend([WRAPPER,'.section .note.GNU-stack,"",@progbits'])
    (root/'arithmetic.s').write_text('\n'.join(asm)+'\n')
    run(['as','--64','-o','arithmetic.o','arithmetic.s'],root)
    run(['cc','-shared','-fPIC','-o','arithmetic.so','arithmetic.o'],root)
    nm=run(['nm','-S','--defined-only','arithmetic.o'],root)
    sizes={line.split()[-1]:int(line.split()[1],16) for line in nm.splitlines() if len(line.split())==4}
    lib=ctypes.CDLL(str(root/'arithmetic.so'))
    lib.home_checked_invoke.argtypes=[ctypes.c_void_p,ctypes.POINTER(ctypes.c_uint64),ctypes.POINTER(ctypes.c_uint64)]
    lib.home_checked_invoke.restype=ctypes.c_int
    try:invoke(lib,'broken_rcx',0x1234,17,0)
    except AssertionError:pass
    else:raise AssertionError('wrong restore was not detected')
    edges=[0,1,2,3,7,31,32,63,64,65,MIN-1,MIN,MIN+1,MASK64-1,MASK64]
    try:invoke(lib,'broken_rdx',7,3,0)
    except AssertionError:pass
    else:raise AssertionError('wrong RDX restore was not detected')
    totals=dict(encoding_forms=fields,encoding_bytes=byte_count,functions=2*len(specs),
                input_pairs=0,executions=0,abi_checks=0,faults=0,negative_restore=2,wide_executions=0,wide_faults=0,
                strength_reduced=0,old_power_bytes=0,new_power_bytes=0,
                old_all_bytes=0,new_all_bytes=0)
    for spec,(new,old) in names.items():
        op,const,alias=spec
        totals['new_all_bytes']+=sizes[new];totals['old_all_bytes']+=sizes[old]
        if op in DIVISION and power_count(op,const) is not None:
            totals['strength_reduced']+=1
            totals['new_power_bytes']+=sizes[new];totals['old_power_bytes']+=sizes[old]
    def check(spec,x,y):
        op,const,alias=spec
        _,_,actual_y=parameters(x,y,alias)
        divisor=actual_y if const is None else const
        expected=oracle(op,x,divisor)
        record=dict(op=op,const=const,alias=alias,x=x,y=y)
        pending=corpus/'pending.json' if corpus else None
        if pending:pending.write_text(json.dumps(record)+'\n')
        try:
            for name in names[spec]:
                if expected is None:
                    should_fault(lib,name,x,y,alias);totals['faults']+=1
                else:
                    actual=invoke(lib,name,x,y,alias)
                    assert actual==expected,(record,name,actual,expected)
                    totals['executions']+=1;totals['abi_checks']+=1
        except BaseException:
            save_case(corpus,record);raise
        if pending:pending.unlink()
        totals['input_pairs']+=1
    for spec in specs:
        op,c,a=spec
        if c is None:
            pairs=itertools.product(edges,edges)
        else:
            pairs=((x,c) for x in edges)
        for x,y in pairs:check(spec,x,y)
    for r in replay:check((r['op'],r['const'],r['alias']),r['x'],r['y'])
    for _ in range(count):
        spec=rng.choice(specs);x=rng.getrandbits(64);y=rng.getrandbits(64)
        check(spec,x,y)
    # Raw divides are tested beyond the sign/zero-extended source subset.
    # Known cases include valid wide dividends, exact 128-bit negative
    # dividends, source overflow and division by zero.
    wide=[(0,7,3),(1,1,2),(1,0,1),(MASK64,MASK64,3),
          (MASK64,MIN,MASK64),(MASK64,MIN,2),(MIN,0,MIN),
          (0,0,0),(0,MASK64,MIN),(0,MIN,1),(MASK64,0,0)]
    for op,(high,low,divisor) in itertools.product(DIVISION,wide):
        expected=wide_oracle(op,high,low,divisor)
        if expected is None:
            should_fault(lib,'wide_'+op,low,divisor,0,high)
            totals['wide_faults']+=1
        else:
            assert invoke(lib,'wide_'+op,low,divisor,0,high)==expected
            totals['wide_executions']+=1
    return totals


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--seed',type=int,default=430043)
    p.add_argument('--random-cases',type=int,default=12000)
    p.add_argument('--corpus',type=Path)
    p.add_argument('--grow',action='store_true')
    a=p.parse_args()
    if a.random_cases<0 or (a.grow and not a.corpus):p.error('invalid growth arguments')
    if platform.machine() not in ('x86_64','AMD64'):raise RuntimeError('AMD64 required')
    corpus=a.corpus;seed=a.seed;replay=[]
    if corpus:
        corpus.mkdir(parents=True,exist_ok=True)
        seedfile=corpus/'next-seed'
        if a.grow and seedfile.exists():seed=int(seedfile.read_text())
        replay=[json.loads(path.read_text()) for path in sorted(corpus.glob('case-*.json'))]
        pending=corpus/'pending.json'
        if pending.exists():
            record=json.loads(pending.read_text())
            save_case(corpus,record)
            if record not in replay:replay.insert(0,record)
    with tempfile.TemporaryDirectory(prefix='monad-cycle43-') as name:
        totals=campaign(Path(name),random.Random(seed),a.random_cases,corpus,replay)
    for k,v in totals.items():print(k,v)
    print(f"PASS {totals['encoding_forms']} byte forms compared with GNU as, {totals['encoding_bytes']} bytes")
    print(f"PASS {totals['executions']} actual executions, {totals['abi_checks']} fixed/nonvolatile register checks")
    print(f"PASS {totals['faults']} precise SIGFPE outcomes, {totals['negative_restore']} broken restores detected")
    print(f"PASS {totals['wide_executions']} raw wide-dividend executions, {totals['wide_faults']} raw wide-dividend faults")
    print(f"POWER {totals['strength_reduced']} reduced functions; text {totals['old_power_bytes']} -> {totals['new_power_bytes']} bytes")
    if a.grow:seedfile.write_text(str(seed+1)+'\n')
    print(f'Campaign seed: {seed}; reference only, native Monad checks remain independent.')

if __name__=='__main__':main()

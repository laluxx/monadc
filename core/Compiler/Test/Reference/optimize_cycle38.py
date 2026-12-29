#!/usr/bin/env python3
"""Independent GNU assembler and AMD64 execution oracle for Cycle 38.

These encode the planned instructions independently in Python. Native Monad
laws live in Compiler.Test.X64.LiteralMultiply; running this suite cannot
substitute for compiling or running those laws with a Monad host.
"""
from __future__ import annotations

import ctypes
from collections import Counter
from itertools import product
from pathlib import Path
import platform
import random
import shutil
import tempfile

from encoding_reference import (
    R64, R32, MASK64, MIN64, MAX64, MIN32, MAX32, Case, rex, modrm,
    signed, imm8, imul, address, address_asm, materialize, materialize_asm,
    shift, check_assembler, emit_byte_function, run, movzx, setcc, R8,
)


def regmove(dst, src):
    return bytes([rex(1, dst, b=src), 0x8b, modrm(3, dst, src)])


def move_alt(dst, src):
    return bytes([rex(1, src, b=dst), 0x89, modrm(3, src, dst)])


def memory_imul(dst, base, disp, value):
    if not MIN32 <= value <= MAX32:
        raise ValueError('memory IMUL requires signed32')
    width = 1 if imm8(value) else 4
    code = address([0x6b if width == 1 else 0x69], dst, base,
                   displacement=disp) + signed(value, width)
    return Case(f'imulq ${value}, {address_asm(base, None, 1, disp)}, %{R64[dst]}', code)


def plan(dst, src, k):
    """Single-instruction policy; never truncate or invent a scratch."""
    if not MIN64 <= k <= MAX64:
        raise ValueError('signed64 literal required')
    d, s = R64[dst], R64[src]
    if k == 0:
        return 'zero', Case(materialize_asm(dst, 0), materialize(dst, 0))
    if k == 1:
        return 'copy', Case(f'movq %{s}, %{d}', regmove(dst, src), (move_alt(dst, src),))
    if k == -1 and dst == src:
        return 'negate', Case(f'negq %{d}', bytes([rex(1, b=dst), 0xf7, modrm(3, 3, dst)]))
    if k in (3, 5, 9) and src not in (4, 5, 13):
        scale = k - 1
        return 'lea', Case(f'leaq (%{s},%{s},{scale}), %{d}',
                           address([0x8d], dst, src, src, scale))
    # Signed -2^63 has exactly the same word bits as 2^63.
    bits = k & MASK64
    if dst == src and bits != 0 and bits & (bits - 1) == 0:
        count = bits.bit_length() - 1
        return 'shift', Case(f'shlq ${count}, %{d}', shift('shl', dst, count))
    if MIN32 <= k <= MAX32:
        return 'imul', Case(f'imulq ${k}, %{s}, %{d}', imul(dst, src, k))
    raise ValueError('wide factor needs a different sequence')


FACTORS = tuple(dict.fromkeys((
    MIN64, MIN32, -129, -128, -7, -1, 0, 1, 2, 3, 4, 5, 8, 9,
    127, 128, 129, MAX32, MAX64, *[1 << n for n in range(1, 63)],
    2147483651, 0x100000001,
)))
SIGNED32_FACTORS = tuple(k for k in FACTORS if MIN32 <= k <= MAX32)
DISPS = (MIN32, -129, -128, -8, 0, 16, 127, 128, MAX32)


def assembler_cases():
    cases, kinds = [], Counter()
    refused = 0
    for dst, src, k in product(range(16), range(16), FACTORS):
        try:
            kind, case = plan(dst, src, k)
        except ValueError:
            assert not MIN32 <= k <= MAX32
            assert dst != src or k not in (MIN64, *[1 << x for x in range(1, 63)])
            refused += 1
            continue
        kinds[kind] += 1
        cases.append(case)
    # Include frame, stack and REX.B base grammar, but the canonical
    # port itself only allows its checked RBP-owned frame addresses.
    for dst, base, disp, k in product(range(16), (4, 5, 12, 13), DISPS,
                                      (-129, -128, 0, 1, 127, 128, MIN32, MAX32)):
        cases.append(memory_imul(dst, base, disp, k))
        kinds['memory-imul'] += 1
    for dst, src in product(range(16), repeat=2):
        cases.append(Case(f'movzbl %{R8[src]}, %{R32[dst]}', movzx(dst, src, 8)))
        kinds['movzx'] += 1
    for k in (MIN64-1, MAX64+1, 1 << 64):
        for r in (0, 9):
            try:
                plan(r, r, k)
            except ValueError:
                refused += 1
            else:
                raise AssertionError('out-of-domain signed literal admitted')
    for k in (MIN64, 1 << 32, MAX64):
        try:
            memory_imul(0, 5, -8, k)
        except ValueError:
            refused += 1
        else:
            raise AssertionError('wide memory immediate admitted')
    return cases, kinds, refused


def actual_execution(root):
    # All registers except RSP/RBP are tested. RSP/RBP are covered by
    # assembler comparisons only because writing an arbitrary value to a
    # live stack/frame pointer would destroy the test harness.
    # Preserve the five SysV callee-saved GPRs whenever touched.
    regs = (0, 1, 2, 3, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15)
    callee_saved = {3, 12, 13, 14, 15}
    pairs = tuple(dict.fromkeys((*[(r, r) for r in regs],
                                 *[(r, 7) for r in regs],
                                 *[(0, r) for r in regs],
                                 *[(9, r) for r in regs],
                                 *[(r, 12) for r in regs])))
    rows, contracts = [], []
    def add_function(name, body, touched, result):
        save = sorted(set(touched) & callee_saved)
        prefix = b''.join((b'\x41' if r >= 8 else b'') + bytes([0x50 + (r & 7)]) for r in save)
        suffix = b''.join((b'\x41' if r >= 8 else b'') + bytes([0x58 + (r & 7)]) for r in reversed(save))
        rows.append(emit_byte_function(name, prefix + body + regmove(0, result) + suffix))

    for dst, src in pairs:
        for k in FACTORS:
            try:
                _, case = plan(dst, src, k)
            except ValueError:
                continue
            label = f'prod_{len(contracts)}'
            body = regmove(src, 7) + case.encoding
            add_function(label, body, (dst, src), dst)
            contracts.append((label, k))
            # The non-destructive path must not alter a separate source.
            if dst != src:
                label = f'preserve_{len(contracts)}'
                add_function(label, body, (dst, src), src)
                contracts.append((label, 1))

    for dst, k, disp in product(regs, SIGNED32_FACTORS, (-8, -128, -136)):
        saved = dst in callee_saved
        prefix = bytes.fromhex('554889e5') + (b'\x41' if saved and dst >= 8 else b'')
        if saved:
            prefix += bytes([0x50 + (dst & 7)])
        # Slots at -8 would overlap the callee-saved spill. Offset by 8
        # only for this fixture; keep -128/-136 intact for other registers.
        off = disp - 8 if saved else disp
        prefix += bytes.fromhex('4881ec00010000')
        body = address([0x89], 7, 5, displacement=off) + memory_imul(dst, 5, off, k).encoding
        suffix = bytes.fromhex('4881c400010000')
        if saved:
            suffix += (b'\x41' if dst >= 8 else b'') + bytes([0x58 + (dst & 7)])
        suffix += bytes([0xc9])
        label = f'home_{len(contracts)}'
        rows.append(emit_byte_function(label, prefix + body + regmove(0, dst) + suffix))
        contracts.append((label, k))

    path = root / 'products.s'
    path.write_text('.text\n' + '\n'.join(rows) + '\n.section .note.GNU-stack,"",@progbits\n')
    run(['cc', '-shared', '-o', 'products.so', path.name], root)
    lib = ctypes.CDLL(str(root / 'products.so'))
    rng = random.Random(380038)
    samples = (0, 1, 2, MASK64, 1 << 63, (1 << 63)-1,
               0x100000001, 0x8000000000000001, *[rng.getrandbits(64) for _ in range(24)])
    count = 0
    for label, k in contracts:
        fun = getattr(lib, label)
        fun.argtypes = [ctypes.c_uint64]
        fun.restype = ctypes.c_uint64
        for n in samples:
            assert fun(n) == (n * k) & MASK64, (label, k, n)
            count += 1
    return count, len(contracts)


def boolean_execution(root):
    # CMP rdi,rsi; deliberately dirty the destination with arbitrary high
    # bits without modifying flags; SETcc then MOVZX. Also re-read flags
    # after MOVZX to test their architectural preservation explicitly.
    rows, contracts = [], []
    regs = (0, 1, 2, 6, 7, 8, 9, 10, 11)
    dirty = 0x7f123456789abc01
    for dst, src, cc, reread in product(regs, regs, ('e', 'l'), (False, True)):
        prefix = bytes.fromhex('4839f7') + materialize(src, dirty)
        body = prefix + setcc(cc, src) + movzx(dst, src, 8)
        if reread:
            body += setcc(cc, dst)
        label = f'b_{len(contracts)}'
        rows.append(emit_byte_function(label, body + regmove(0, dst)))
        contracts.append((label, cc))
    path = root / 'booleans.s'
    path.write_text('.text\n' + '\n'.join(rows) + '\n.section .note.GNU-stack,"",@progbits\n')
    run(['cc', '-shared', '-o', 'booleans.so', path.name], root)
    lib = ctypes.CDLL(str(root / 'booleans.so'))
    vals = (0, 1, MASK64, 1 << 63, (1 << 63)-1, 0x100000001, dirty)
    def signed64(n):
        return n if n < 1 << 63 else n - (1 << 64)
    count = 0
    for label, cc in contracts:
        fun = getattr(lib, label)
        fun.argtypes = [ctypes.c_uint64, ctypes.c_uint64]
        fun.restype = ctypes.c_uint64
        for a, b in product(vals, repeat=2):
            expected = int(a == b if cc == 'e' else signed64(a) < signed64(b))
            assert fun(a, b) == expected, (label, a, b, cc)
            count += 1
    old = sum(len(materialize(r, 0)) + len(setcc('e', r)) for r in range(16))
    new = sum(len(setcc('e', r)) + len(movzx(r, r, 8)) for r in range(16))
    return count, old, new


def size_measurement():
    # Defined workload: all signed32 factors against each destination/source
    # pair in the allocated caller-saved bank; six wide powers as well.
    # Compare against Cycle 37's move-to-destination, then immediate IMUL
    # or scratch materialization and register IMUL.
    old, new, num = 0, 0, 0
    regs = (0, 1, 2, 6, 7, 8, 9, 10, 11)
    for dst, src, k in product(regs, regs,
                                (*SIGNED32_FACTORS, 1 << 31, 1 << 40, 1 << 62, MIN64)):
        move = 0 if dst == src else 3
        old += move + (len(imul(dst, dst, k)) if MIN32 <= k <= MAX32
                       else len(materialize(12, k)) + 4)
        try:
            _, case = plan(dst, src, k)
            new += len(case.encoding)
        except ValueError:
            _, case = plan(dst, dst, k)
            new += move + len(case.encoding)
        num += 1
    return old, new, num


def main():
    if platform.machine() not in ('x86_64', 'AMD64'):
        raise RuntimeError('AMD64 hardware required for this reference suite')
    for tool in ('as', 'objcopy', 'nm', 'cc'):
        if not shutil.which(tool):
            raise RuntimeError(f'missing required tool {tool}')
    cases, kinds, rejected = assembler_cases()
    with tempfile.TemporaryDirectory(prefix='monad-cycle38-') as name:
        root = Path(name)
        alternate = check_assembler(root, cases)
        observations, functions = actual_execution(root)
        boolean_checks, bool_old, bool_new = boolean_execution(root)
    old, new, instances = size_measurement()
    assert new < old
    print(f'PASS {len(cases)} GNU assembler comparisons ({alternate} equivalent MOV forms)')
    print('PASS plan coverage: ' + ', '.join(f'{k}={v}' for k, v in sorted(kinds.items())))
    print(f'PASS {rejected} unsupported combinations rejected')
    print(f'PASS {observations} raw machine-code observations across {functions} functions (including source preservation)')
    print(f'PASS {boolean_checks} raw full-register Boolean/flag observations')
    print(f'SIZE 16 Boolean materializations: {bool_old} -> {bool_new} bytes')
    print(f'SIZE {instances} literal products: {old} -> {new} bytes ({100*(old-new)/old:.1f}% reduction)')
    print('Reference only: the actual Monad host laws remain independent.')


if __name__ == '__main__':
    main()

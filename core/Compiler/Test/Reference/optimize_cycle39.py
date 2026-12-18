#!/usr/bin/env python3
"""Independent reference for the Cycle 39 branch/layout algorithm.
Actual Monad laws are separate. GNU assembly and native execution below
validate reference instructions/layouts, not compilation of Monad sources.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from itertools import product, chain
from pathlib import Path
import ctypes
import argparse
import json
import random
import platform
import shutil
import subprocess
import tempfile

MASK64 = (1 << 64) - 1

_NOP = (
    b'',
    b'\x90',
    b'\x66\x90',
    b'\x0f\x1f\x00',
    b'\x0f\x1f\x40\x00',
    b'\x0f\x1f\x44\x00\x00',
    b'\x66\x0f\x1f\x44\x00\x00',
    b'\x0f\x1f\x80\x00\x00\x00\x00',
    b'\x0f\x1f\x84\x00\x00\x00\x00\x00',
    b'\x66\x0f\x1f\x84\x00\x00\x00\x00\x00',
)


def nop_padding(count: int) -> bytes:
    if count < 0:
        raise ValueError('padding length must be nonnegative')
    return _NOP[9] * (count // 9) + _NOP[count % 9]


def byte_line(data: bytes) -> str:
    return '.byte ' + ','.join(f'0x{byte:02x}' for byte in data)


def run(argv: list[str], cwd: Path) -> str:
    result = subprocess.run(argv, cwd=cwd, check=True, capture_output=True, text=True)
    return result.stdout

NEAR, SHORT = 4, 1
JUMP, JNE = 'jump', 'jne'


@dataclass(frozen=True)
class Block:
    id: int
    body: bytes
    targets: tuple[int, ...] = ()
    trap: bool = False


@dataclass(frozen=True)
class Patch:
    opcode: str
    field: int
    width: int
    target: int

    @property
    def end(self):
        return self.field + self.width


@dataclass(frozen=True)
class Geometry:
    widths: tuple[int, ...]
    labels: tuple[tuple[int, int], ...]
    patches: tuple[Patch, ...]
    extents: tuple[tuple[int, int, int], ...]
    end: int
    gaps: tuple[tuple[int, int], ...]


def loop_targets(blocks):
    seen, targets = set(), set()
    for block in blocks:
        seen.add(block.id)
        targets.update(t for t in block.targets if t in seen)
    return targets


def gap_at(cursor, name, targets):
    gap = (-cursor) % 16
    return gap if name in targets and gap <= 7 else 0


def geometry(header, entry, blocks, widths, align=True):
    assert len(widths) == 1 + sum(len(b.targets) for b in blocks)
    assert len(set(b.id for b in blocks)) == len(blocks)
    targets = loop_targets(blocks) if align else set()
    it = iter(widths)
    cursor = len(header)
    labels, patches, extents, gaps = [], [], [], []

    def branch(kind, dest):
        nonlocal cursor
        width = next(it)
        assert width in (SHORT, NEAR)
        prefix = 2 if kind == JNE and width == NEAR else 1
        patch = Patch(kind, cursor + prefix, width, dest)
        patches.append(patch)
        cursor = patch.end

    branch(JUMP, entry)
    for block in blocks:
        gap = gap_at(cursor, block.id, targets)
        if gap:
            gaps.append((cursor, gap))
        cursor += gap
        begin = cursor
        labels.append((block.id, begin))
        cursor += len(block.body)
        if len(block.targets) == 2:
            branch(JNE, block.targets[0])
            branch(JUMP, block.targets[1])
        elif len(block.targets) == 1:
            branch(JUMP, block.targets[0])
        else:
            assert not block.targets
            cursor += 2 if block.trap else 1
        extents.append((block.id, begin, cursor))
    assert next(it, None) is None
    return Geometry(widths, tuple(labels), tuple(patches), tuple(extents), cursor, tuple(gaps))


def fits(geom):
    labels = dict(geom.labels)
    for p in geom.patches:
        if p.target not in labels or not 0 <= labels[p.target] < geom.end:
            return False
        d = labels[p.target] - p.end
        limit = 1 << (8 * p.width - 1)
        if not (-limit <= d < limit) or p.end > geom.end:
            return False
    return True


def relax(header, entry, blocks):
    n = 1 + sum(len(b.targets) for b in blocks)
    current = geometry(header, entry, blocks, (NEAR,) * n)
    if not fits(current):
        raise ValueError('baseline not valid')
    short = geometry(header, entry, blocks, (SHORT,) * n)
    if fits(short) and short.end <= current.end:
        return short
    for _ in range(8):
        changed = False
        for i in range(min(n, 1024)):
            if current.widths[i] == SHORT:
                continue
            trial = geometry(header, entry, blocks, current.widths[:i] + (SHORT,) + current.widths[i+1:])
            if fits(trial) and trial.end <= current.end:
                current, changed = trial, True
        if not changed:
            break
    return current


def opcode(kind, width):
    return { (JUMP, SHORT): b'\xeb', (JUMP, NEAR): b'\xe9',
             (JNE, SHORT): b'\x75', (JNE, NEAR): b'\x0f\x85' }[kind, width]


def materialize(header, blocks, g):
    labels = dict(g.labels)
    code = bytearray(header)
    it = iter(g.patches)

    def branch(p):
        code.extend(opcode(p.opcode, p.width))
        assert len(code) == p.field
        code.extend((labels[p.target] - p.end).to_bytes(p.width, 'little', signed=True))

    branch(next(it))
    for block in blocks:
        code.extend(nop_padding(labels[block.id] - len(code)))
        code.extend(block.body)
        for _ in block.targets:
            branch(next(it))
        if not block.targets:
            code.extend(b'\x0f\x0b' if block.trap else b'\xc3')
    assert len(code) == g.end
    assert next(it, None) is None
    return bytes(code)


def verify(header, entry, blocks, g, code):
    """Independent forward readback using bytes, nominal blocks and patch
    ownership. Does not call geometry(), fits(), relax() or materialize()."""
    if len(code) != g.end or code[:len(header)] != header:
        return False
    if len(g.labels) != len(blocks) or len(g.extents) != len(blocks):
        return False
    labels = dict(g.labels)
    if len(labels) != len(blocks):
        return False
    patch_by_field = {p.field: p for p in g.patches}
    if len(patch_by_field) != len(g.patches) or any(a.end>b.field for a,b in zip(g.patches,g.patches[1:])):
        return False
    verified = set()

    def read_branch(at, want, target):
        if code[at:at+1] == b'\xeb':
            kind, width, prefix = JUMP, 1, 1
        elif code[at:at+1] == b'\xe9':
            kind, width, prefix = JUMP, 4, 1
        elif code[at:at+1] == b'\x75':
            kind, width, prefix = JNE, 1, 1
        elif code[at:at+2] == b'\x0f\x85':
            kind, width, prefix = JNE, 4, 2
        else:
            raise ValueError('invalid opcode')
        field = at + prefix
        actual = patch_by_field.get(field)
        if (kind != want or actual != Patch(kind, field, width, target)
                or field + width > len(code) or target not in labels):
            raise ValueError('invalid patch')
        if any(i in verified for i in range(field, field + width)):
            raise ValueError('overlap')
        verified.update(range(field, field + width))
        displacement = int.from_bytes(code[field:field+width], 'little', signed=True)
        end = field + width
        if labels[target] != end + displacement or not 0 <= labels[target] < len(code):
            raise ValueError('wrong target')
        return end

    try:
        cursor = read_branch(len(header), JUMP, entry)
        targets = loop_targets(blocks)
        for block, label, extent in zip(blocks, g.labels, g.extents):
            id, begin, end = extent
            if id != block.id or label != (id, begin) or begin < cursor:
                return False
            ideal = (-cursor) % 16
            pad = ideal if id in targets and ideal <= 7 else 0
            if begin - cursor != pad or code[cursor:begin] != nop_padding(pad):
                return False
            cursor = begin + len(block.body)
            if code[begin:cursor] != block.body:
                return False
            if len(block.targets) == 2:
                cursor = read_branch(cursor, JNE, block.targets[0])
                cursor = read_branch(cursor, JUMP, block.targets[1])
            elif block.targets:
                cursor = read_branch(cursor, JUMP, block.targets[0])
            else:
                ending = b'\x0f\x0b' if block.trap else b'\xc3'
                if code[cursor:cursor+len(ending)] != ending:
                    return False
                cursor += len(ending)
            if cursor != end:
                return False
    except ValueError:
        return False
    return cursor == len(code) and len(verified) == sum(p.width for p in g.patches)


def asm_case(header, blocks, g, ns):
    """Use actual GAS label-expression fixups, forcing chosen field widths.
    These width choices may intentionally differ from GNU auto relaxation."""
    labels = dict(g.labels)
    lines = [byte_line(header)] if header else []
    it = iter(g.patches)

    def branch(p):
        lines.append(byte_line(opcode(p.opcode, p.width)))
        typ = '.byte' if p.width == 1 else '.long'
        lines.append(f'{typ} .L{ns}_b{p.target} - . - {p.width}')

    branch(next(it))
    cursor = g.patches[0].end
    for block in blocks:
        pad = labels[block.id] - cursor
        if pad:
            lines.append(byte_line(nop_padding(pad)))
        lines.append(f'.L{ns}_b{block.id}:')
        if block.body:
            lines.append(byte_line(block.body))
        for _ in block.targets:
            branch(next(it))
        if not block.targets:
            lines.append('ud2' if block.trap else 'ret')
        cursor = next(end for name, _, end in g.extents if name == block.id)
    return '\n'.join(lines)


def alignment_hazard():
    header = b'\x90' * 14
    blocks = (Block(0, b'\x90'*33, (2,0)), Block(1, b'\x90'*50, (0,)),
              Block(2, b'\x90'*65, (2,1)), Block(3, b'\x90'*14, (0,)))
    widths = (4,4,1,1,4,1,4)
    baseline = geometry(header, 3, blocks, widths)
    trial = geometry(header, 3, blocks, (4,1,1,1,4,1,4))
    assert fits(baseline) and not fits(trial)
    assert baseline.end == 208 and trial.end == 204
    assert dict(baseline.labels)[1] - baseline.patches[5].end == -125
    assert dict(trial.labels)[1] - trial.patches[5].end == -129
    return True


def fixture_graphs(seed, random_graphs):
    # Cover all four width combinations independent of the random seed.
    yield b'', 91, (Block(91,b'',(12,5)),Block(12,b'\x90'*130),Block(5,b''))
    yield b'', 91, (Block(91,b'',(5,12)),Block(12,b'\x90'*130),Block(5,b''))
    yield b'', 91, (Block(91,b'',(5,12)),Block(17,b'\x90'*200),Block(5,b''),Block(12,b''))
    yield b'', 91, (Block(91,b'',(5,12)),Block(5,b''),Block(12,b''))
    # Forward and backward distances on both sides of the rel8 limits;
    # arbitrary nonsequential labels and out-of-order entry are deliberate.
    for n in range(105, 145):
        for header in (b'', b'\x90' * 8, b'\x90' * 14):
            yield header, 91, (Block(91, b'', (5,)), Block(12, b'\x90' * n), Block(5, b''))
            yield header, 5, (Block(91, b'\x90' * n, (5,)), Block(5, b'', (91,)))
            yield header, 91, (Block(91, b'', (5, 12)), Block(12, b'\x90' * n), Block(5, b''))
    rng = random.Random(seed)
    for _ in range(random_graphs):
        count = rng.randint(2, 14)
        ids = rng.sample(range(1, 1000), count)
        blocks = tuple(Block(id, b'\x90' * rng.randrange(0, 100),
                             tuple(rng.choice(ids) for _ in range(rng.randrange(3))),
                             rng.choice((True, False)))
                       for id in ids)
        yield b'\x90' * rng.randrange(0, 17), rng.choice(ids), blocks


def assembler_graphs(root, fixtures, corpus=None):
    cases = []
    old, near, new = 0, 0, 0
    short, wide, pads, rejects = 0, 0, 0, 0
    conditional_mix = set()
    for header, entry, blocks in fixtures:
        try:
            g = relax(header, entry, blocks)
            code = materialize(header, blocks, g)
            assert verify(header, entry, blocks, g, code)
            cases.append((header, entry, blocks, g, code))
            n = len(g.widths)
            old += geometry(header, entry, blocks, (NEAR,) * n, align=False).end
            near += geometry(header, entry, blocks, (NEAR,) * n).end
            new += g.end
            short += g.widths.count(SHORT)
            wide += g.widths.count(NEAR)
            pads += len(g.gaps)
            for i, patch in enumerate(g.patches[:-1]):
                if patch.opcode == JNE:
                    conditional_mix.add((patch.width, g.patches[i+1].width))
            # Corrupt each displacement and insist the exact target check fails.
            for patch in g.patches:
                damaged = bytearray(code)
                damaged[patch.field] ^= 1
                assert not verify(header, entry, blocks, g, bytes(damaged))
                rejects += 1
            for at, _ in g.gaps:
                damaged = bytearray(code)
                damaged[at] ^= 1
                assert not verify(header, entry, blocks, g, bytes(damaged))
                rejects += 1
            # Hidden data after terminal, widened fake field, or duplicate label.
            assert not verify(header, entry, blocks, g, code + b'\x90')
            p = g.patches[0]
            fake = replace(g, patches=(replace(p, width=4 if p.width == 1 else 1), *g.patches[1:]))
            assert not verify(header, entry, blocks, fake, code)
            if len(g.labels) >= 2:
                fake = replace(g, labels=(g.labels[0], g.labels[0], *g.labels[2:]))
                assert not verify(header, entry, blocks, fake, code)
            if len(g.patches)>=2:
                fake=replace(g,patches=(g.patches[1],g.patches[0],*g.patches[2:]))
                assert not verify(header,entry,blocks,fake,code)
                rejects += 1
            rejects += 3
        except Exception:
            save_repro(corpus,header,entry,blocks)
            raise
    assert conditional_mix == {(1,1),(1,4),(4,1),(4,4)}, conditional_mix
    source = root / 'graphs.s'
    source.write_text('.text\n' + '\n'.join(
        f'g{i}:\n' + asm_case(h, b, g, i) for i, (h,e,b,g,c) in enumerate(cases)) + f'\ng{len(cases)}:\n')
    run(['as', '--64', '-o', 'graphs.o', source.name], root)
    run(['objcopy', '-O', 'binary', '--only-section=.text', 'graphs.o', 'graphs.bin'], root)
    addresses = {}
    for line in run(['nm','-n','graphs.o'], root).splitlines():
        at, _, sym = line.split()
        if sym.startswith('g') and sym[1:].isdigit():
            addresses[int(sym[1:])] = int(at,16)
    binary = (root/'graphs.bin').read_bytes()
    assert len(addresses) == len(cases)+1
    for i, (header,entry,blocks,_,code) in enumerate(cases):
        if binary[addresses[i]:addresses[i+1]] != code:
            save_repro(corpus,header,entry,blocks)
            raise AssertionError(f'GAS layout mismatch in graph {i}')
    return len(cases), short, wide, pads, rejects, old, near, new


def gas_boundary_choices(root):
    """GNU's own branch relaxation at the exact signed displacement boundary."""
    rows, expectations = [], []
    for kind, forward, n in product(('jmp','jne'), (True,False), range(123,132)):
        name=f'auto{len(rows)}'
        target=f'.L{name}_target'
        if forward:
            body=f'{kind} {target}\n.fill {n},1,0x90\n{target}: ret'
            short=n<=127
            expected=(opcode(JUMP if kind=='jmp' else JNE, 1 if short else 4)
                      + n.to_bytes(1 if short else 4,'little',signed=True))
            before=0
        else:
            body=f'{target}:\n.fill {n},1,0x90\n{kind} {target}'
            short=n+2<=128
            width=1 if short else 4
            pre=opcode(JUMP if kind=='jmp' else JNE,width)
            expected=pre+(-n-len(pre)-width).to_bytes(width,'little',signed=True)
            before=n
        rows.append(f'{name}:\n{body}\n')
        expectations.append((name,before,expected))
    path=root/'auto.s'
    path.write_text('.text\n'+'\n'.join(rows))
    run(['as','--64','-o','auto.o',path.name],root)
    run(['objcopy','-O','binary','--only-section=.text','auto.o','auto.bin'],root)
    data=(root/'auto.bin').read_bytes()
    addresses={sym:int(at,16) for at,_,sym in (line.split() for line in run(['nm','-n','auto.o'],root).splitlines()) if sym.startswith('auto')}
    for name,before,expected in expectations:
        start=addresses[name]+before
        assert data[start:start+len(expected)]==expected,(name, expected.hex())
    return len(expectations)


def hardware_graphs(root):
    rows, contracts = [], []
    def function(name, header, entry, blocks, oracle):
        g = relax(header, entry, blocks)
        code = materialize(header, blocks, g)
        assert verify(header, entry, blocks, g, code)
        rows.append(f'.globl {name}\n.type {name},@function\n{name}:\n' + byte_line(code))
        contracts.append((name, oracle))

    # Dirty/unreachable padding and near/far alternatives, with an explicit
    # jump to an out-of-order entry in every diamond.
    for pad in (0, 1, 7, 16, 110, 125, 128, 180, 400):
        blocks = (Block(33, b'\x90' * pad + bytes.fromhex('b82a000000')),
                  Block(91, bytes.fromhex('4885ff'), (33, 72)),
                  Block(17, b'\x90' * pad, (), True),
                  Block(72, bytes.fromhex('b807000000')))
        function(f'diamond_{pad}', b'', 91, blocks, lambda n: 42 if n else 7)
        # RAX counts iterations, RDI is the countdown; explicit exits.
        loop = (Block(7, bytes.fromhex('31c04885ff'), (9,2)),
                Block(9, b'\x90' * pad + bytes.fromhex('48ffc04883ef014885ff'), (9,2)),
                Block(2,b''))
        function(f'loop_{pad}', b'', 7, loop, lambda n: n)
    source = root/'exec.s'
    source.write_text('.text\n'+'\n'.join(rows)+'\n.section .note.GNU-stack,"",@progbits\n')
    run(['cc','-shared','-o','exec.so',source.name],root)
    lib=ctypes.CDLL(str(root/'exec.so'))
    checks=0
    for name, oracle in contracts:
        fun=getattr(lib,name)
        fun.argtypes=[ctypes.c_uint64]; fun.restype=ctypes.c_uint64
        for n in range(128):
            assert fun(n)==oracle(n),(name,n)
            checks+=1
    return checks, len(contracts)


def relocated_calls(root):
    # Raw code preserves a real SysV call boundary. The CALL field is zero
    # until GAS creates an explicit PLT32 relocation and the linker fills it.
    checks = count = 0
    for pad in (0, 7, 120, 128, 240):
        header = bytes.fromhex('554889e5')
        # Entry branch jumps past dead padded block into a foreign call.
        blocks = (Block(29, b'\x90'*pad, (), True),
                  Block(7, b'\xe8\x00\x00\x00\x00', (9,)),
                  Block(9, b'\xc9'))
        g=relax(header,7,blocks)
        code=materialize(header,blocks,g)
        assert verify(header,7,blocks,g,code)
        off=dict(g.labels)[7]+1
        assert code[off-1:off+4]==bytes.fromhex('e800000000')
        assert all(off+4<=p.field or p.end<=off for p in g.patches)
        name=f'call_{pad}'
        asm=root/f'{name}.s'
        asm.write_text(f'.text\n.globl {name}\n.type {name},@function\n{name}:\n'
                       +byte_line(code)+f'\n.reloc {name}+{off}, R_X86_64_PLT32, helper-4\n'
                       +'.section .note.GNU-stack,"",@progbits\n')
        run(['as','--64','-o',f'{name}.o',asm.name],root)
        relocation=run(['readelf','-rW',f'{name}.o'],root)
        assert 'R_X86_64_PLT32' in relocation and 'helper - 4' in relocation, relocation
        row=next(row for row in relocation.splitlines() if 'R_X86_64_PLT32' in row)
        assert int(row.split()[0],16)==off,row
        (root/'helper.c').write_text('#include <stdint.h>\nuint64_t helper(uint64_t x){return x ^ UINT64_C(0x8877665544332211);}\n')
        run(['cc','-shared','-fPIC','-o',f'{name}.so',f'{name}.o','helper.c'],root)
        lib=ctypes.CDLL(str(root/f'{name}.so'))
        fun=getattr(lib,name)
        fun.argtypes=[ctypes.c_uint64];fun.restype=ctypes.c_uint64
        for n in (0,1,MASK64,1<<63,0xdeadbeef,0x100000001):
            assert fun(n)==n^0x8877665544332211
            checks+=1
        count+=1
    return count,checks


def replay_cases(corpus):
    if not corpus:
        return
    for p in sorted(corpus.glob('case-*.json')):
        obj=json.loads(p.read_text())
        yield (bytes.fromhex(obj['header']), obj['entry'],
               tuple(Block(b['id'],bytes.fromhex(b['body']),tuple(b['targets']),b['trap']) for b in obj['blocks']))


def save_repro(corpus, header, entry, blocks):
    if not corpus:
        return
    import hashlib
    obj={'header':header.hex(),'entry':entry,
         'blocks':[{'id':b.id,'body':b.body.hex(),'targets':list(b.targets),'trap':b.trap} for b in blocks]}
    payload=json.dumps(obj,sort_keys=True)
    key=hashlib.sha256(payload.encode()).hexdigest()[:20]
    target=corpus/f'case-{key}.json'
    if not target.exists():
        target.write_text(payload)


def fixture_stream(seed, random_graphs, corpus):
    return chain(replay_cases(corpus), fixture_graphs(seed,random_graphs))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed',type=int,default=390039)
    parser.add_argument('--random-graphs',type=int,default=750)
    parser.add_argument('--corpus',type=Path)
    parser.add_argument('--grow',action='store_true')
    args=parser.parse_args()
    if args.random_graphs<0 or (args.grow and not args.corpus):
        parser.error('nonnegative random count; --grow requires --corpus')
    seed=args.seed
    if args.corpus:
        args.corpus.mkdir(parents=True,exist_ok=True)
        seedfile=args.corpus/'next-seed'
        if args.grow and seedfile.exists():
            seed=int(seedfile.read_text())
    if platform.machine() not in ('x86_64','AMD64'):
        raise RuntimeError('AMD64 hardware required')
    for tool in ('as','objcopy','nm','cc','readelf'):
        if not shutil.which(tool):
            raise RuntimeError(f'missing required tool {tool}')
    assert alignment_hazard()
    print('PASS alignment hazard: narrowing a fitting field would invalidate a different short branch')
    with tempfile.TemporaryDirectory(prefix='monad-cycle39-') as name:
        root=Path(name)
        graphs,short,wide,pads,rejects,old,near,new=assembler_graphs(
            root,fixture_stream(seed,args.random_graphs,args.corpus),args.corpus)
        gas_checks=gas_boundary_choices(root)
        observations,functions=hardware_graphs(root)
        relocs,interop=relocated_calls(root)
    print(f'PASS {gas_checks} autonomous GNU rel8/rel32 boundary choices')
    print(f'PASS {graphs} GNU-assembled CFG byte comparisons; {short} rel8 / {wide} rel32 branches; {pads} aligned gaps')
    print(f'PASS {rejects} forged layout/byte cases rejected')
    print(f'PASS {observations} hardware CFG observations across {functions} raw functions')
    print(f'PASS {relocs} ELF PLT32 relocation offsets and {interop} linked C call observations')
    print(f'SIZE {graphs} graphs: {old} old unaligned near bytes, {near} aligned near, {new} relaxed ({100*(old-new)/old:.2f}% savings vs old)')
    if args.corpus:
        if args.grow:
            (args.corpus/'next-seed').write_text(str(seed+1)+'\n')
    print(f'Campaign seed: {seed}')
    print('Reference only: native Monad typechecking and law execution remain independent.')


if __name__=='__main__':
    main()

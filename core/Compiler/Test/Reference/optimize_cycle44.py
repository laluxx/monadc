#!/usr/bin/env python3
"""Independent canonical ET_REL fixtures -> direct Linux ELF64 -> real CPU.

No GNU linker or native Monad evaluator used. GNU readelf/objdump independently
inspect the output. Random call graphs are evaluated separately in Python.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import random
import resource
import signal
import struct
import subprocess
import sys
import tempfile

DRIVER = Path(__file__).resolve().parents[2] / 'Driver'
sys.path.insert(0, str(DRIVER))
from StaticLink import (LinkError, parse_object, read_contracts, link_objects,
                        verify_executable, PAGE)


def fixture(name, text, refs):
    """Emit the documented canonical six-section ET_REL independently."""
    imported = list(dict.fromkeys(target for _, target in refs if target != name))
    names = [name, *imported]
    strings = bytearray(b'\0')
    syms = bytearray(24) + struct.pack('<IBBHQQ', 0, 3, 0, 1, 0, 0)
    for i, symbol in enumerate(names):
        at = len(strings)
        strings.extend(symbol.encode('ascii') + b'\0')
        syms.extend(struct.pack('<IBBHQQ', at, 18 if i == 0 else 16, 0,
                                int(i == 0), 0, len(text) if i == 0 else 0))
    rela = b''.join(struct.pack('<QQq', at, ((names.index(target)+2) << 32) + 4, -4)
                    for at, target in refs)
    shstr = b'\0.text\0.rela.text\0.symtab\0.strtab\0.shstrtab\0'
    body = bytearray(64)
    headers = bytearray(64)
    for sname, data, kind, flags, link, info, alignment, entsize in [
        (b'.text', text, 1, 6, 0, 0, 16, 0),
        (b'.rela.text', rela, 4, 0, 3, 1, 8, 24),
        (b'.symtab', syms, 2, 0, 4, 2, 8, 24),
        (b'.strtab', strings, 3, 0, 0, 0, 1, 0),
        (b'.shstrtab', shstr, 3, 0, 0, 0, 1, 0),
    ]:
        while len(body) % alignment:
            body.append(0)
        at = len(body)
        body.extend(data)
        headers.extend(struct.pack('<IIQQQQIIQQ', shstr.index(sname), kind, flags,
                                   0, at, len(data), link, info, alignment, entsize))
    while len(body) % 8:
        body.append(0)
    shoff = len(body)
    body.extend(headers)
    body[:64] = struct.pack('<16sHHIQQQIHHHHHH', b'\x7fELF\x02\x01\x01'+bytes(9),
                            1, 62, 1, 0, 0, shoff, 0, 64, 0, 0, 64, 6, 5)
    return bytes(body)


def raw(hexadecimal):
    return bytes.fromhex(hexadecimal)


def call(code, refs, target):
    refs.append((len(code) + 1, target))
    code.extend(raw('e800000000'))


def leaf(name, value):
    return fixture(name, b'\xb8' + struct.pack('<I', value) + b'\xc3', [])


def aggregate(name, value, targets):
    # Local stack cell is live across arbitrary calls; maintain 16-byte alignment.
    code = bytearray(raw('55 4889e5 4883ec10 48c745f8') + struct.pack('<I', value))
    refs = []
    for target in targets:
        call(code, refs, target)
        code.extend(raw('480145f8'))
    code.extend(raw('488b45f8 c9 c3'))
    return fixture(name, code, refs)


def countdown(name, target):
    code = bytearray(raw('55 4889e5 4885ff 7400 4883ef01'))
    refs = []
    call(code, refs, target)
    code.extend(raw('83c001 c9c3'))
    base = len(code)
    code[8] = base - 9
    code.extend(raw('31c0c9c3'))
    return fixture(name, code, refs)


def caller(name, target, amount):
    code = bytearray(raw('55 4889e5 bf') + struct.pack('<I', amount))
    refs = []
    call(code, refs, target)
    code.extend(raw('c9 c3'))
    return fixture(name, code, refs)


def wide_pair():
    # Callee verifies SysV entry alignment, sums six register and two stack words.
    code = raw('4889e0 83e00f 83f808 751b '
               '4889f8 4801f0 4801d0 4801c8 4c01c0 4c01c8 '
               '4803442408 4803442410 c3 0f0b')
    # JNZ must reach the final UD2, relative to the byte after the instruction.
    code = bytearray(code)
    code[10] = len(code) - 2 - 11
    callee = fixture('wide', code, [])
    code = bytearray(raw('55 4889e5 4883ec10 48c7042407000000 48c744240808000000 '
                         'bf01000000 be02000000 ba03000000 b904000000 '
                         '41b805000000 41b906000000'))
    refs = []
    call(code, refs, 'wide')
    code.extend(raw('c9c3'))
    return [fixture('main', code, refs), callee]


def contracts(specifications):
    return read_contracts({n: {'arity': a, 'calls': c} for n, a, c in specifications})


def execute(path, image, expected):
    path.write_bytes(image)
    path.chmod(0o755)
    actual = subprocess.run([str(path)], timeout=5, capture_output=True)
    assert actual.returncode == expected, (expected, actual.returncode, actual.stderr)
    assert not actual.stdout and not actual.stderr


def reject(action):
    try:
        action()
    except LinkError:
        return
    raise AssertionError('malformed artifact accepted')


def mutate(data, at, patch):
    return data[:at] + patch + data[at+len(patch):]


def sections(obj):
    at = struct.unpack_from('<Q', obj, 40)[0]
    return [struct.unpack_from('<IIQQQQIIQQ', obj, at + i * 64) for i in range(6)]


def check_graph(root, specs, order):
    values = {}
    objects = {}
    declarations = []
    for name, value, targets in specs:
        values[name] = (value + sum(values[t] for t in targets)) & 0xffffffffffffffff
        objects[name] = aggregate(name, value, targets)
        declarations.append((name, 0, dict.fromkeys(targets, 0)))
    c = contracts(declarations)
    files = [objects[name] for name in order]
    image, layout = link_objects(files, 'main', c)
    assert link_objects(files, 'main', c)[0] == image
    assert [name for name, _ in layout.placements] == order
    assert all(offset % 16 == 0 for _, offset in layout.placements)
    execute(root/'run', image, values['main'] & 255)
    return len(layout.patches)


def generate(seed):
    rng = random.Random(seed)
    names = [f'f{i}' for i in range(rng.randrange(4, 18))] + ['main']
    specs = []
    for i, name in enumerate(names):
        targets = rng.choices(names[:i], k=rng.randrange(1, min(i, 3)+1)) if i else []
        specs.append([name, rng.randrange(0, 100000), targets])
    order = names[:]
    rng.shuffle(order)
    return specs, order


def fixed_campaign(root):
    objects = [aggregate('main', 1, ['leaf','leaf']), leaf('leaf', 42)]
    c = contracts([('main',0,{'leaf':0}),('leaf',0,{})])
    image, layout = link_objects(objects, 'main', c)
    execute(root/'run', image, 85)
    execute(root/'run', link_objects(objects[::-1], 'main', c)[0], 85)
    for a, b in [(1, 'count'), (2, 'other')]:
        recursive = [caller('main', 'count', 17), countdown('count', b)]
        decl = [('main',0,{'count':1}), ('count',1,{b:1})]
        if a == 2:
            recursive.append(countdown('other', 'count'))
            decl.append(('other',1,{'count':1}))
        for order in [recursive, recursive[::-1]]:
            execute(root/'run', link_objects(order, 'main', contracts(decl))[0], 17)
    assert len(sections(countdown('count','count'))) == 6
    self_obj = countdown('count','count')
    rela_at = sections(self_obj)[2][4]
    assert struct.unpack_from('<Q', self_obj, rela_at+8)[0] >> 32 == 2
    wide = wide_pair()
    execute(root/'run', link_objects(wide, 'main', contracts([
        ('main',0,{'wide':8}), ('wide',8,{})]))[0], 36)
    # Ordinary child process signal means an actual trap, not fake exit code.
    trap = fixture('main', raw('31d2 31c9 b801000000 48f7f1 c3'), [])
    execute(root/'run', link_objects([trap], 'main', contracts([('main',0,{})]))[0], -signal.SIGFPE)

    raw_main = objects[0]; sh = sections(raw_main); at = sh[2][4]
    first = struct.unpack_from('<Q', raw_main, at)[0]
    text_at = sh[1][4]
    bad_objects = [
        mutate(raw_main, 16, b'\x02'),  # ET_EXEC instead of ET_REL
        mutate(raw_main, at+8, b'\x01'),  # unsupported relocation kind
        mutate(raw_main, at+12, struct.pack('<I', 1)),  # local section symbol
        mutate(raw_main, at+12, struct.pack('<I', 2)),  # changes imports
        mutate(raw_main, at+12, struct.pack('<I', 999)),  # out-of-bounds
        mutate(raw_main, at+16, struct.pack('<q', 0)),  # wrong addend
        mutate(raw_main, at+24, struct.pack('<Q', first)),  # overlap
        mutate(raw_main, text_at+first-1, b'\x90'),  # wrong opcode
        mutate(raw_main, text_at+first, b'\x01'),  # already patched
        raw_main[:-1], raw_main+b'\0',
        mutate(raw_main, sh[3][4]+48+4, b'\x10'),  # not defined function
        mutate(raw_main, sh[4][4]+1, b'!'),  # invalid owner
        mutate(raw_main, sh[5][4]+1, b'!'),  # bad section names
    ]
    for bad in bad_objects:
        reject(lambda: link_objects([bad, objects[1]], 'main', c))
    reject(lambda: link_objects([objects[0]], 'main', contracts([('main',0,{'leaf':0})])))
    reject(lambda: link_objects([*objects, objects[1]], 'main', c))
    reject(lambda: link_objects(objects, 'missing', c))
    reject(lambda: link_objects(objects, 'main', contracts([('main',1,{'leaf':0}),('leaf',0,{})])))
    reject(lambda: link_objects(objects, 'main', contracts([('main',0,{'leaf':1}),('leaf',0,{})])))
    reject(lambda: link_objects(objects, 'main', contracts([('main',0,{}),('leaf',0,{})])))
    reject(lambda: link_objects(objects, 'main', contracts([('main',0,{'leaf':0}),('leaf',0,{}),('extra',0,{})])))
    parsed = [parse_object(obj) for obj in objects]
    bad_images = [
        mutate(image,24,b'\x01'), mutate(image,68,b'\x07'),
        mutate(image,124,b'\x07'), mutate(image,176,b'\x01'),
        mutate(image,PAGE,b'\x90'), mutate(image,PAGE+1,b'\x00'),
        mutate(image,PAGE+5,b'\x90'), image+b'\0', image[:-1],
        mutate(image,PAGE+layout.patches[1][0],b'\xff'),
    ]
    for bad in bad_images:
        reject(lambda: verify_executable(parsed, 'main', c, bad))

    # Real external tools independently parse symbols, PLT32 and program headers.
    (root/'main.o').write_bytes(objects[0])
    (root/'leaf.o').write_bytes(objects[1])
    (root/'recursive.o').write_bytes(self_obj)
    (root/'abi.json').write_text(json.dumps({'main':{'arity':0,'calls':{'leaf':0}},
                                           'leaf':{'arity':0,'calls':{}}}))
    cmd = [sys.executable, '-B', str(DRIVER/'link.py'), str(root/'main.o'), str(root/'leaf.o'),
           '--abi-manifest', str(root/'abi.json'), '-o', str(root/'cli'), '--ui', 'plain', '--map']
    result = subprocess.run(cmd, check=True, capture_output=True, text=True)
    assert 'PASS' in result.stderr and 'main' in result.stdout
    assert (root/'cli').read_bytes() == image
    assert subprocess.run([str(root/'cli')], timeout=5).returncode == 85
    original = (root/'cli').read_bytes()
    (root/'abi.json').write_text('{"main":{"arity":0,"arity":1,"calls":{}}}')
    result = subprocess.run(cmd, capture_output=True, text=True)
    assert result.returncode == 1 and 'duplicate manifest key' in result.stderr
    assert (root/'cli').read_bytes() == original
    elf = subprocess.check_output(['readelf','-h','-l',str(root/'cli')], text=True)
    assert 'EXEC (Executable file)' in elf and 'GNU_STACK' in elf and '0x401000' in elf
    assert ' RWE ' not in elf
    reloc = subprocess.check_output(['readelf','-r','-s',str(root/'recursive.o')], text=True)
    assert 'R_X86_64_PLT32' in reloc and 'count - 4' in reloc
    dis = subprocess.check_output(['objdump','-dr',str(root/'main.o')],text=True)
    assert 'R_X86_64_PLT32' in dis and 'leaf' in dis
    return 9, len(bad_objects)+7+len(bad_images)+1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, default=440044)
    parser.add_argument('--generated', type=int, default=128)
    parser.add_argument('--grow', action='store_true')
    parser.add_argument('--corpus', type=Path, default=Path('.compiler-state/cycle44'))
    args = parser.parse_args()
    if args.generated < 0:
        parser.error('generated must be nonnegative')
    if platform.system() != 'Linux' or platform.machine() not in ('x86_64','AMD64'):
        raise SystemExit('real Linux AMD64 hardware gate not available')
    resource.setrlimit(resource.RLIMIT_CORE, (0,0))
    corpus = args.corpus
    state = corpus/'seed.json'
    seed = args.seed
    if args.grow and state.exists():
        seed = json.loads(state.read_text())['next_seed']
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        fixed, negative = fixed_campaign(root)
        calls = 0
        # Replay persisted failure or interrupted candidate before advancing.
        replayed = 0
        pending = corpus/'pending.json'
        if corpus.exists():
            previous = sorted(corpus.glob('failure-*.json'))
            if pending.exists():
                previous.append(pending)
            for path in previous:
                item = json.loads(path.read_text())
                calls += check_graph(root, item['specs'], item['order'])
                replayed += 1
        for index in range(args.generated):
            specs, order = generate(seed+index)
            item = {'seed':seed+index,'specs':specs,'order':order}
            if args.grow:
                corpus.mkdir(parents=True,exist_ok=True)
                pending.write_text(json.dumps(item))
            try:
                calls += check_graph(root, specs, order)
            except Exception:
                corpus.mkdir(parents=True,exist_ok=True)
                (corpus/f'failure-{seed+index}.json').write_text(json.dumps(item))
                raise
            if args.grow:
                pending.unlink(missing_ok=True)
        if args.grow:
            corpus.mkdir(parents=True, exist_ok=True)
            temp = state.with_suffix('.tmp')
            temp.write_text(json.dumps({'next_seed': seed+args.generated}))
            os.replace(temp,state)
        print(f'cycle44: {fixed} fixed hardware executions; {args.generated} generated/reordered executable graphs; '
              f'{calls} generated/replayed CALL relocations; {negative} rejection cases; {replayed} replayed; seed={seed}; '
              'GNU readelf/objdump + atomic CLI PASS')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

#!/usr/bin/env python3
"""Real executable acceptance for Compiler.Driver.Cli (Linux x86-64).

The supplied compiler is the only producer of the program under test.
Python generates test inputs and expected observations; cc links an
independent full-word observation entry point to the compiler's assembly.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import random
import shutil
import statistics
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'Driver'))
from Console import Console
from Host import process, is_elf

MASK = (1 << 64) - 1
LOW = -(1 << 63)
HIGH = (1 << 63) - 1
DOMAIN = (LOW, LOW + 1, -256, -1, 0, 1, 7, 42, 255, 256, 1 << 32, HIGH)
OPS = ('add', 'sub', 'mul', 'bitAnd', 'bitOr', 'bitXor')
HEADER = 'module NativeCheck where\n'
# The original ELF observes only the low byte. The independent entry point
# calls the SAME emitted main, writes its complete returned word, then exits.
# Appending .text is essential after the compiler's .note.GNU-stack directive.
PROBE = """
.text
.globl cycle36_probe_start
cycle36_probe_start:
  call monad_main
  pushq %rax
  movq $1, %rax
  movq $1, %rdi
  movq %rsp, %rsi
  movq $8, %rdx
  syscall
  cmpq $8, %rax
  jne .Lcycle36_write_failed
  xorq %rdi, %rdi
  jmp .Lcycle36_exit
.Lcycle36_write_failed:
  movq $111, %rdi
.Lcycle36_exit:
  movq $60, %rax
  syscall
.section .note.GNU-stack,"",@progbits
"""


@dataclass(frozen=True)
class Case:
    name: str
    source: str
    expected: int | None   # None means documented compile rejection (exit 2)

    @property
    def key(self):
        # Names can change without duplicating an identical regression.
        payload = json.dumps([self.source, self.expected], ensure_ascii=False)
        return hashlib.sha256(payload.encode()).hexdigest()


def program(expr, definitions=''):
    return HEADER + definitions + 'main : Signed64\nmain = ' + expr + '\n'


def positive(name, expr, expected, definitions=''):
    return Case(name, program(expr, definitions), expected & MASK)


def word(op, a, b):
    # Independent unsigned arithmetic in Z/(2^64); do not use host signed UB.
    return {'add': int.__add__, 'sub': int.__sub__, 'mul': int.__mul__,
            'bitAnd': int.__and__, 'bitOr': int.__or__, 'bitXor': int.__xor__}[op](a, b) & MASK


def expression(rng, depth):
    if depth == 0 or rng.randrange(4) == 0:
        value = rng.choice(DOMAIN) if rng.randrange(2) == 0 else rng.randint(LOW, HIGH)
        return str(value), value & MASK
    if rng.randrange(5) == 0:
        a, av = expression(rng, depth - 1)
        op = rng.choice(('copy', 'negate'))
        return f'{op}({a})', (av if op == 'copy' else -av) & MASK
    a, av = expression(rng, depth - 1)
    b, bv = expression(rng, depth - 1)
    operation = rng.choice(OPS)
    return f'{operation}({a}, {b})', word(operation, av, bv)


def fixtures(seed, count):
    cases = [positive('literal-42', '42', 42),
             positive('signed-min', str(LOW), LOW),
             positive('signed-max', str(HIGH), HIGH),
             positive('wrap-add', f'add({HIGH}, 1)', LOW),
             positive('wrap-sub', f'sub({LOW}, 1)', HIGH),
             positive('wrap-mul', f'mul({HIGH}, 2)', -2),
             positive('negate-min', f'negate({LOW})', LOW),
             positive('copy-high', 'copy(4294967338)', 4294967338),
             positive('nested-comment', 'add({- outer {- inner -} -} 19, 23)', 42),
             positive('call-order', 'sub(pair(99, 7), pair(7, 99))', 184,
                      'pair : Signed64 -> Signed64 -> Signed64\npair p q = sub(p, q)\n'),
             positive('forward-call', 'later(41)', 42,
                      'later : Signed64 -> Signed64\nlater x = next(x)\n'
                      'next : Signed64 -> Signed64\nnext x = add(x, 1)\n')]
    # Force a *parameter* multiply so the source lowerer cannot replace the
    # whole expression with a constant before exercising the backend.
    factors = (-1, 0, 1, 2, 3, 4, 5, 8, 9, 127, 128, -128, -129,
               -2147483648, 2147483647, 2147483648, 4294967296,
               1 << 40, 1 << 62, LOW, HIGH)
    for i, factor in enumerate(factors):
        for j, input_word in enumerate((LOW, HIGH, -4294967297, 4294967297)):
            definitions = f'f : Signed64 -> Signed64\nf x = mul(x, {factor})\n'
            cases.append(positive(f'literal-product-{i}-{j}', f'f({input_word})',
                                  word('mul', input_word, factor), definitions))
    # Different weights ensure that accidentally swapped registers are visible.
    for n in (*range(10), 16, 24, 32):
        params = [f'p{i}' for i in range(n)]
        expr, expected = '123', 123
        values = [HIGH - (i * 65537) for i in range(n)]
        for i, (p, value) in enumerate(zip(params, values)):
            expr = f'add({expr}, mul({p}, {i + 1}))'
            expected += value * (i + 1)
        definition = ('f : ' + ' -> '.join(['Signed64'] * (n + 1)) + '\nf'
                      + ''.join(' ' + p for p in params) + ' = ' + expr + '\n')
        cases.append(positive(f'abi-{n}-args', 'f(' + ', '.join(map(str, values)) + ')',
                              expected, definition))
    params = [f'p{i}' for i in range(9)]
    signature = ' : ' + ' -> '.join(['Signed64'] * 10) + '\n'
    binders = ' ' + ' '.join(params) + ' = '
    body, result = '0', 0
    values = [i * 4294967297 - 17 for i in range(9)]
    for i, p in enumerate(params):
        body = f'add({body}, mul({p}, {i + 1}))'
        result += values[8 - i] * (i + 1)
    definitions = ('inner' + signature + 'inner' + binders + body + '\n'
                   + 'outer' + signature + 'outer' + binders +
                   'inner(' + ', '.join(reversed(params)) + ')\n')
    cases.append(positive('nested-stack-arguments',
                          'outer(' + ', '.join(map(str, values)) + ')',
                          result, definitions))
    for op in OPS:
        for i, (a, b) in enumerate(zip(DOMAIN, reversed(DOMAIN))):
            cases.append(positive(f'{op}-edge-{i}', f'{op}({a}, {b})', word(op, a, b)))
    invalid = {
        'missing-main': HEADER + 'f : Signed64\nf = 1\n',
        'unsupported-type': HEADER + 'main : Nat\nmain = 1\n',
        'unknown-binder': program('missing'),
        'unknown-call': program('missing(1)'),
        'wrong-primitive-arity': program('add(1)'),
        'wrong-call-arity': program('f()', 'f : Signed64 -> Signed64\nf x = x\n'),
        'duplicate': program('1', 'main : Signed64\nmain = 0\n'),
        'duplicate-binder': program('1', 'f : Signed64 -> Signed64 -> Signed64\nf x x = x\n'),
        'too-large': program(str(HIGH + 1)),
        'too-small': program(str(LOW - 1)),
        'unterminated-comment': program('1 {- incomplete'),
        'malformed-expression': program('add(1,)'),
        'too-many-args': program('f(' + ','.join(['1'] * 33) + ')',
                                 'f : ' + ' -> '.join(['Signed64'] * 34) +
                                 '\nf ' + ' '.join(f'p{i}' for i in range(33)) + ' = p0\n'),
        'name-punctuation': program('1', 'foo.bar : Signed64\nfoo.bar = 0\n'),
    }
    cases.extend(Case(name, source, None) for name, source in invalid.items())
    # Independent per-case seeds allow exact replay and future count increases.
    for i in range(count):
        rng = random.Random((seed << 32) + i)
        a, av = expression(rng, 4)
        b, bv = expression(rng, 3)
        cases.append(positive(f'seed-{seed}-{i}', f'combine({a}, {b})',
                              word('bitXor', word('mul', av, 3), bv),
                              'combine : Signed64 -> Signed64 -> Signed64\n'
                              'combine x y = bitXor(mul(x, 3), y)\n'))
    return cases


def run_case(case, compiler, cc, timeout):
    result = {'name': case.name, 'key': case.key, 'expected': case.expected, 'steps': {}}
    started = time.monotonic()

    def finish(status, kind, detail=''):
        return dict(result, status=status, kind=kind, detail=detail,
                    seconds=time.monotonic() - started)

    with tempfile.TemporaryDirectory(prefix='monad-cycle36-') as tmp:
        cwd = Path(tmp)
        source = cwd / 'source file.mon'
        output = cwd / 'output file'
        source.write_text(case.source, encoding='utf-8')
        compile_result = process([compiler, source, '-o', output], cwd, timeout)
        result['steps']['compile'] = compile_result
        if 'error' in compile_result:
            return finish('FAIL', 'compile-process', compile_result['error'])
        rc = compile_result['returncode']
        sidecar = Path(str(output) + '.s')
        if case.expected is None:
            if rc == 2 and not any(p.exists() or p.is_symlink() for p in (output, sidecar)):
                return finish('PASS', 'rejected')
            return finish('FAIL', 'rejection-contract', f'expected exit 2 and no output or assembly; got {rc}')
        if rc != 0:
            return finish('FAIL', 'compile-rejected', f'compiler exit {rc}')
        if not is_elf(output):
            return finish('FAIL', 'invalid-artifact', 'missing executable Linux x86-64 ELF')
        result['elf_bytes'] = output.stat().st_size
        original = process([output], cwd, timeout)
        result['steps']['execute'] = original
        if 'error' in original:
            return finish('FAIL', 'runtime-process', original['error'])
        if original['returncode'] != case.expected & 255:
            return finish('FAIL', 'exit-mismatch',
                          f'expected {case.expected & 255}, got {original["returncode"]}')
        if original['stdout_hex'] or original['stderr']:
            return finish('FAIL', 'unexpected-output', 'exit-word program wrote to stdout/stderr')
        if not cc:
            return finish('BLOCKED', 'full-word-probe', 'cc not available')
        if sidecar.is_symlink() or not sidecar.is_file():
            return finish('FAIL', 'missing-assembly', 'bootstrap CLI must emit OUTPUT.s')
        result['assembly_bytes'] = sidecar.stat().st_size
        probe_source, probe_exe = cwd / 'probe.s', cwd / 'probe'
        try:
            probe_source.write_bytes(sidecar.read_bytes() + b'\n' + PROBE.encode('ascii'))
        except OSError as exc:
            return finish('FAIL', 'probe-io', str(exc))
        linked = process([cc, '-x', 'assembler', '-nostdlib', '-no-pie',
                          '-Wl,--build-id=none', '-Wl,-e,cycle36_probe_start',
                          probe_source, '-o', probe_exe], cwd, timeout)
        result['steps']['probe_link'] = linked
        if linked.get('returncode') != 0 or 'error' in linked or not is_elf(probe_exe):
            return finish('FAIL', 'probe-link', 'could not link full-word observer')
        observed = process([probe_exe], cwd, timeout)
        result['steps']['probe_execute'] = observed
        if observed.get('returncode') != 0 or 'error' in observed:
            return finish('FAIL', 'probe-runtime', 'full-word observer failed')
        actual = bytes.fromhex(observed['stdout_hex'])
        result['actual'] = int.from_bytes(actual, 'little') if len(actual) == 8 else None
        if actual != case.expected.to_bytes(8, 'little'):
            return finish('FAIL', 'word-mismatch',
                          f'expected 0x{case.expected:016x}, got bytes {actual.hex()}')
        return finish('PASS', 'full-word')


def read_corpus(directory):
    if not directory.exists():
        return []
    cases = []
    for path in sorted(directory.glob('*.json')):
        data = json.loads(path.read_text(encoding='utf-8'))
        case = Case(**data['case'])
        if (not isinstance(case.name, str) or not isinstance(case.source, str)
                or (case.expected is not None and
                    (type(case.expected) is not int or not 0 <= case.expected <= MASK))
                or case.key != path.stem):
            raise ValueError(f'invalid corpus entry: {path}')
        cases.append(case)
    return cases


def remember(directory, case, result):
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / (case.key + '.json')
    # Write atomically; an interrupted run must not poison future regressions.
    # A previous failure's evidence is retained, not silently rewritten.
    if target.exists():
        return False
    data = {'case': asdict(case), 'first_failure': result}
    fd, name = tempfile.mkstemp(prefix='.pending-', dir=directory)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
            f.write('\n')
        try:
            os.link(name, target)
            return True
        except FileExistsError:
            return False
    finally:
        os.unlink(name)


def seed_for(directory, initial, grow):
    state = directory / 'next-seed'
    if not grow or not state.exists():
        return initial
    return int(state.read_text(encoding='ascii').strip())


def advance_seed(directory, seed):
    directory.mkdir(parents=True, exist_ok=True)
    fd, pending = tempfile.mkstemp(prefix='.seed-', dir=directory)
    try:
        with os.fdopen(fd, 'w', encoding='ascii') as f:
            f.write(str(seed + 1) + '\n')
        os.replace(pending, directory / 'next-seed')
    finally:
        if os.path.exists(pending):
            os.unlink(pending)


def file_digest(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def run(args, console):
    compiler = shutil.which(str(args.compiler)) if args.compiler else None
    cc = shutil.which(args.cc)
    if compiler:
        compiler = str(Path(compiler).resolve())
    if cc:
        cc = str(Path(cc).resolve())
    if (platform.system(), platform.machine()) != ('Linux', 'x86_64'):
        reason = 'requires Linux x86-64'
    elif not compiler:
        reason = 'no executable bootstrap compiler configured (use --compiler)'
    elif not cc:
        reason = 'GNU-compatible cc required for full-word probe'
    else:
        reason = None
    grow = getattr(args, 'grow', False)
    seed = seed_for(args.corpus, args.seed, grow)
    replay = read_corpus(args.corpus)
    cases = list({case.key: case for case in [*fixtures(seed, args.count), *replay]}.values())
    report = {'compiler': compiler, 'compiler_sha256': file_digest(compiler) if compiler else None,
              'cc': cc, 'seed': seed, 'generated': args.count,
              'replayed': len(replay), 'new_regressions': 0, 'cases': [], 'blocker': reason}
    console.write(f'Monad native selftest · {len(cases)} cases · seed {seed} · {len(replay)} replayed')
    if reason:
        console.status('BLOCKED', 'native executable acceptance', reason)
        report['summary'] = {'PASS': 0, 'FAIL': 0, 'BLOCKED': len(cases)}
        report['exit_code'] = int(args.require_native or args.compiler is not None)
        return report
    try:
        for i, case in enumerate(cases, 1):
            result = run_case(case, compiler, cc, args.timeout)
            report['cases'].append(result)
            if result['status'] != 'PASS':
                console.status(result['status'], case.name, result['detail'])
                if result['status'] == 'FAIL' and remember(args.corpus, case, result):
                    report['new_regressions'] += 1
            elif not console.live:
                console.status('PASS', case.name, f'{result["seconds"]:.3f}s · {result["kind"]}')
            console.progress('native selftest', i, len(cases))
    finally:
        console.finish()
    summary = {s: sum(c['status'] == s for c in report['cases'])
               for s in ('PASS', 'FAIL', 'BLOCKED')}
    report['summary'] = summary
    successful = [c['steps']['compile']['seconds'] for c in report['cases']
                  if c['status'] == 'PASS' and c['kind'] == 'full-word']
    if successful:
        report['compile_seconds'] = {'median': statistics.median(successful),
                                     'min': min(successful), 'max': max(successful),
                                     'count': len(successful)}
        console.write(f'Median compile + assemble: {statistics.median(successful):.3f}s '
                      f'({len(successful)} successful executable cases)')
    report['exit_code'] = int(bool(summary['FAIL'] or summary['BLOCKED']))
    # Only a completed run can advance. Failures are already preserved.
    # This is test-corpus growth, never automatic compiler-source mutation.
    if grow and not summary['BLOCKED']:
        advance_seed(args.corpus, seed)
        report['next_seed'] = seed + 1
    console.write(f'{summary["PASS"]} passed · {summary["FAIL"]} failed · '
                  f'{summary["BLOCKED"]} blocked · {report["new_regressions"]} new regressions')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', default=os.environ.get('MONAD_BOOTSTRAP'),
                        help='path/name of actual Compiler.Driver.Cli executable')
    parser.add_argument('--cc', default='cc', help='GNU-compatible C toolchain executable')
    parser.add_argument('--seed', type=int, default=360036)
    parser.add_argument('--grow', action='store_true',
                        help='advance persisted seed after a completed native run')
    parser.add_argument('--count', type=int, default=32, help='generated differential programs')
    parser.add_argument('--timeout', type=float, default=15, help='seconds per subprocess')
    parser.add_argument('--corpus', type=Path, default=Path('.compiler-state/corpus'))
    parser.add_argument('--json', type=Path, help='write detailed evidence report')
    parser.add_argument('--require-native', action='store_true', help='fail on blocked native execution')
    parser.add_argument('--ui', choices=('auto', 'plain', 'live'), default='auto')
    args = parser.parse_args()
    if args.count < 0 or not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error('count must be nonnegative and timeout must be finite and positive')
    try:
        report = run(args, Console(args.ui))
        if args.json:
            args.json.parent.mkdir(parents=True, exist_ok=True)
            args.json.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        return report['exit_code']
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f'native selftest: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())

#!/usr/bin/env python3
"""Cycle 36 host contracts, NOT native Monad compiler results.

Generated assembly in this test is deliberately synthetic. GNU cc really links
and Linux really executes it; the tests establish whether the new observer
distinguishes rejection, invalid artifacts, wrong low/high bits and correct
execution without claiming the Monad implementation generated those bytes.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import argparse
import io
import json
import os
import shutil
import stat
import sys

INTEGRATION = Path(__file__).resolve().parents[1] / 'Integration'
DRIVER = INTEGRATION.parents[1] / 'Driver'
sys.path[:0] = [str(INTEGRATION), str(DRIVER)]
import native
import check
from Console import Console
from Host import process
from compile import compile_file

# Test-only compiler protocol adapter. Not a source parser, compiler, or oracle.
# Modes deliberately produce different failures for the harness to distinguish.
STUB = r'''#!/usr/bin/env python3
import pathlib, subprocess, sys, time
source, flag, output = sys.argv[1:]
mode = pathlib.Path(source).read_text().strip()
if mode == "reject":
    sys.exit(2)
if mode == "rejectwithasm":
    pathlib.Path(output + ".s").write_text("assembler failed")
    sys.exit(2)
if mode == "crash":
    sys.exit(3)
if mode == "timeout":
    time.sleep(10)
if mode == "garbage":
    pathlib.Path(output).write_text("not ELF")
    sys.exit(0)
value = {"ok": 4294967338, "wronghigh": 42, "wronglow": 43,
         "nosidecar": 4294967338, "badsidecar": 4294967338}.get(mode, 42)
sidecar = pathlib.Path(output + ".s")
sidecar.write_text(f"""
.text
monad_main:
  movabsq ${value}, %rax
  ret
.globl _start
_start:
  call monad_main
  movq %rax, %rdi
  movq $60, %rax
  syscall
.section .note.GNU-stack,"",@progbits
""")
subprocess.run(["cc", "-x", "assembler", "-nostdlib", "-no-pie",
                str(sidecar), "-o", output], check=True)
if mode == "nosidecar":
    sidecar.unlink()
if mode == "badsidecar":
    sidecar.write_text("invalid assembler syntax...\n")
'''


def main():
    cc = shutil.which('cc')
    # The reference suite is not allowed to quietly report native success
    # without cc. Its assembly-based subtests explicitly report a blocker.
    assert native.fixtures(42, 4) == native.fixtures(42, 4)
    assert native.fixtures(42, 4)[-4:] != native.fixtures(43, 4)[-4:]
    all_cases = native.fixtures(360036, 32)
    assert len({c.key for c in all_cases}) == len(all_cases) == 227
    assert native.word('add', native.MASK, 1) == 0
    assert native.word('mul', native.HIGH, 2) == native.MASK - 1
    assert native.word('bitXor', native.MASK, native.MASK) == 0
    root = INTEGRATION.parents[2]
    inv = check.Inventory([root])
    closure = inv.closure('Compiler.Driver.Cli')
    assert not closure.missing and not closure.declarations
    stream = io.StringIO()
    Console('plain', stream).status('PASS', 'plain')
    assert '\x1b' not in stream.getvalue()
    stream = io.StringIO()
    Console('live', stream).progress('live', 1, 2)
    assert '1/2' in stream.getvalue()
    with TemporaryDirectory(prefix='cycle36-contracts-') as name:
        work = Path(name)
        failure = {'status': 'FAIL', 'kind': 'word-mismatch'}
        case = native.Case('test', 'bad', 42)
        corpus = work / 'regressions'
        assert native.remember(corpus, case, failure)
        assert not native.remember(corpus, case, {'kind': 'new'})
        assert native.read_corpus(corpus) == [case]
        assert native.seed_for(corpus, 360036, True) == 360036
        native.advance_seed(corpus, 360036)
        assert native.seed_for(corpus, 9, True) == 360037
        assert native.seed_for(corpus, 9, False) == 9
        assert json.loads((corpus / (case.key + '.json')).read_text())['first_failure'] == failure
        (corpus / 'bad.json').write_text('{}')
        try:
            native.read_corpus(corpus)
        except (ValueError, KeyError):
            pass
        else:
            raise AssertionError('malformed corpus accepted')
        assert 'error' in process([str(work / 'absent')], work, 0.5)
        timeout = process([sys.executable, '-c', 'import time; time.sleep(10)'], work, 0.05)
        assert timeout['error'] == 'timeout'
        if not cc or sys.platform != 'linux' or os.uname().machine != 'x86_64':
            print('BLOCKED synthetic ELF harness contracts: Linux x86-64/cc unavailable')
            return 1
        compiler = work / 'synthetic protocol adapter'
        compiler.write_text(STUB)
        compiler.chmod(0o700)
        contracts = [
            ('ok', 4294967338, 'PASS', 'full-word'),
            ('wronghigh', 4294967338, 'FAIL', 'word-mismatch'),
            ('wronglow', 4294967338, 'FAIL', 'exit-mismatch'),
            ('reject', None, 'PASS', 'rejected'),
            ('crash', None, 'FAIL', 'rejection-contract'),
            ('rejectwithasm', None, 'FAIL', 'rejection-contract'),
            ('ok', None, 'FAIL', 'rejection-contract'),
            ('reject', 42, 'FAIL', 'compile-rejected'),
            ('garbage', 42, 'FAIL', 'invalid-artifact'),
            ('nosidecar', 4294967338, 'FAIL', 'missing-assembly'),
            ('badsidecar', 4294967338, 'FAIL', 'probe-link'),
            ('timeout', 42, 'FAIL', 'compile-process'),
        ]
        for mode, expected, status, kind in contracts:
            result = native.run_case(native.Case(mode, mode, expected), str(compiler), cc,
                                     0.05 if mode == 'timeout' else 5)
            assert (result['status'], result['kind']) == (status, kind), result
        # Test orchestration only with a deliberately tiny synthetic suite:
        # wrong-high-word failure is preserved and replayed on the next seed.
        campaign = work / 'campaign'
        args = argparse.Namespace(compiler=str(compiler), cc=cc, seed=7, count=0,
                                  timeout=5, corpus=campaign, require_native=True, grow=True)
        synthetic_case = native.Case('bad-high-word', 'wronghigh', 4294967338)
        with patch.object(native, 'fixtures', return_value=[synthetic_case]):
            first = native.run(args, Console('plain', io.StringIO()))
        assert first['summary'] == {'PASS': 0, 'FAIL': 1, 'BLOCKED': 0}
        assert first['next_seed'] == 8 and first['new_regressions'] == 1
        with patch.object(native, 'fixtures', return_value=[]):
            second = native.run(args, Console('plain', io.StringIO()))
        assert second['seed'] == 8 and second['replayed'] == 1
        assert second['new_regressions'] == 0 and second['next_seed'] == 9
        console = Console('plain', io.StringIO())
        source, destination = work / 'source file', work / 'output file'
        source.write_text('ok')
        destination.write_text('previous')
        assert compile_file(source, destination, str(compiler), 5, False, console) == 0
        assert native.is_elf(destination)
        assert process([destination], work, 5)['returncode'] == 42
        old = destination.read_bytes()
        source.write_text('garbage')
        assert compile_file(source, destination, str(compiler), 5, False, console) == 1
        assert destination.read_bytes() == old
        source.write_text('reject')
        assert compile_file(source, destination, str(compiler), 5, False, console) == 1
        assert destination.read_bytes() == old
        assert compile_file(source, source, str(compiler), 5, False, console) == 1
        assert source.read_text() == 'reject'
        hardlink = work / 'same input'
        os.link(source, hardlink)
        assert compile_file(source, hardlink, str(compiler), 5, False, console) == 1
        assert hardlink.read_text() == 'reject'
        source.write_text('ok')
        assembly = work / 'saved assembly.s'
        assert compile_file(source, assembly, str(compiler), 5, True, console) == 0
        assert 'monad_main:' in assembly.read_text()
        assert stat.S_ISREG(assembly.stat().st_mode)
    print(f'PASS {len(contracts)} synthetic process/ELF contracts, including high-word mismatch')
    print('PASS corpus retention, deterministic seed, atomic publication, source alias protection, CLI inventory')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
